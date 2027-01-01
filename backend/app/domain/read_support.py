"""How well the patient's own call is supported by the reads, as the caller wrote it in the file.

Every laboratory looks at this before it believes a variant. The limits are gnomAD's published ones for a high-quality
genotype (depth 10, 5 on a single copy; genotype quality 20; at least 20 % of the reads for a heterozygous call,
https://gnomad.broadinstitute.org/help/what-does-the-high-quality-genotype-mean). A call below them stays in the
analysis with a note: it can be an error, and it can be a mosaic.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class ReadLimits:
    """Below these a call carries a note. The laboratory's READ_LIMITS policy can replace gnomAD's values."""

    depth: int = 10
    depth_one_copy: int = 5
    genotype_quality: int = 20
    heterozygous_fraction: float = 0.2

    @classmethod
    def checked(cls, value: dict[str, Any]) -> "ReadLimits":
        limits = cls(int(value["depth"]), int(value["depth_one_copy"]), int(value["genotype_quality"]), float(value["heterozygous_fraction"])) \
            if set(value) >= {"depth", "depth_one_copy", "genotype_quality", "heterozygous_fraction"} else None
        if limits is None:
            raise ValueError("READ_LIMITS needs depth, depth_one_copy, genotype_quality and heterozygous_fraction")
        if not (0 <= limits.depth <= 1000 and 0 <= limits.depth_one_copy <= 1000 and 0 <= limits.genotype_quality <= 99
                and 0 <= limits.heterozygous_fraction < 0.5):
            raise ValueError("Read depth must be 0 to 1000, genotype quality 0 to 99 and the share of reads 0 to below 0.5")
        return limits

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def laboratory_read_limits(db, analysis_id) -> ReadLimits:
    from backend.app.domain.laboratory_policy import READ_LIMITS, active_policy
    from backend.app.infrastructure.db.models import Analysis, Case

    analysis = db.get(Analysis, analysis_id)
    case = db.get(Case, analysis.case_id) if analysis is not None else None
    policy = active_policy(db, case.organization_id, READ_LIMITS) if case is not None else None
    return ReadLimits(**policy.value) if policy is not None else ReadLimits()


def _numbers(value: object) -> list[float]:
    try:
        return [float(x) for x in str(value).split(",")] if value not in (None, "", ".") else []
    except ValueError:
        return []


def reference_read_well(genotype: object, reads: dict[str, Any] | None, limits: ReadLimits = ReadLimits()) -> bool:
    """A relative's 0/0 rests on enough reads, and no read shows the variant. Values that the file does not have say nothing against it."""
    depth, quality, alleles = (_numbers((reads or {}).get(key)) for key in ("DP", "GQ", "AD"))
    one_copy = len([a for a in str(genotype or "").replace("|", "/").split("/") if a]) == 1
    return not ((depth and depth[0] < (limits.depth_one_copy if one_copy else limits.depth))
                or (quality and quality[0] < limits.genotype_quality) or (len(alleles) == 2 and alleles[1] > 0))


def read_support(call: dict[str, Any] | None, limits: ReadLimits = ReadLimits()) -> dict[str, Any] | None:
    """Depth, reads with the variant, fraction, genotype quality, failed filters and notes; None without any of them."""
    call = call or {}
    values = call.get("format_values") or {}
    alleles, depth, quality = _numbers(values.get("AD")), _numbers(values.get("DP")), _numbers(values.get("GQ"))
    alternate = int(alleles[1]) if len(alleles) == 2 else None
    total = int(depth[0]) if len(depth) == 1 else int(sum(alleles)) if len(alleles) > 1 else None
    stated = next((n for n in (_numbers(values.get(key)) for key in ("AF", "VAF")) if len(n) == 1), None)
    # Where the patient has two different changes, the split record's AD leaves out the reads of the other change.
    several = int(call.get("source_alt_count") or 1) > 1
    read = total if several and total else sum(alleles)
    fraction = alleles[1] / read if len(alleles) == 2 and read > 0 else stated[0] if stated else None
    genotype_quality = int(quality[0]) if len(quality) == 1 else None
    failed = str(call.get("failed_filters") or "") or None
    if total is None and fraction is None and genotype_quality is None and failed is None:
        return None
    zygosity = str(call.get("zygosity") or "").upper()
    notes = []
    if failed:
        notes.append(f"The variant caller marked this call as unreliable ({failed.replace(';', ', ')}): check the reads")
    if total is not None and total < (limits.depth_one_copy if zygosity.startswith(("HEMI", "HAPLOID")) else limits.depth):
        notes.append(f"Low read depth ({total}): check the reads")
    if genotype_quality is not None and genotype_quality < limits.genotype_quality:
        notes.append(f"Low genotype quality ({genotype_quality}): check the reads")
    if fraction is not None and zygosity.startswith("HET") and fraction < limits.heterozygous_fraction:
        notes.append(f"Only {fraction * 100:.0f}% of the reads carry the variant: a sequencing error or a mosaic is possible; check the reads")
    return {"depth": total, "variant_reads": alternate, "fraction": None if fraction is None else round(fraction, 3),
            "genotype_quality": genotype_quality, "failed_filters": failed, "notes": notes}


def reads_at(variant, call: dict[str, Any] | None, read_together: list[str] | tuple = (),
             limits: ReadLimits = ReadLimits()) -> dict[str, Any] | None:
    """The read support of a stored variant, with the notes about its position and about variants next to it."""
    from backend.app.domain.repeated_regions import NOTE, in_repeated_region

    support = read_support(call, limits)
    extra = [NOTE] if variant is not None and in_repeated_region(
        variant.genome_build, variant.chromosome, variant.position, variant.reference) else []
    extra.extend(read_together)
    if not extra:
        return support
    empty = dict.fromkeys(("depth", "variant_reads", "fraction", "genotype_quality", "failed_filters"))
    return {**(support or {**empty, "notes": []}), "notes": [*(support or {"notes": []})["notes"], *extra]}
