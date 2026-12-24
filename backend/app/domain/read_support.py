"""How well the patient's own call is supported by the reads, as the caller wrote it in the file.

Every laboratory looks at this before it believes a variant. The limits are gnomAD's published ones for a high-quality
genotype (depth 10, 5 on a single copy; genotype quality 20; at least 20 % of the reads for a heterozygous call,
https://gnomad.broadinstitute.org/help/what-does-the-high-quality-genotype-mean). A call below them stays in the
analysis with a note: it can be an error, and it can be a mosaic.
"""
from __future__ import annotations

from typing import Any

MIN_DEPTH = 10
MIN_DEPTH_ONE_COPY = 5
MIN_GENOTYPE_QUALITY = 20
MIN_HETEROZYGOUS_FRACTION = 0.2


def _numbers(value: object) -> list[float]:
    try:
        return [float(x) for x in str(value).split(",")] if value not in (None, "", ".") else []
    except ValueError:
        return []


def read_support(call: dict[str, Any] | None) -> dict[str, Any] | None:
    """Depth, reads with the variant, fraction, genotype quality, failed filters and notes; None without any of them."""
    call = call or {}
    values = call.get("format_values") or {}
    alleles, depth, quality = _numbers(values.get("AD")), _numbers(values.get("DP")), _numbers(values.get("GQ"))
    alternate = int(alleles[1]) if len(alleles) == 2 else None
    total = int(depth[0]) if len(depth) == 1 else int(sum(alleles)) if len(alleles) > 1 else None
    stated = next((n for n in (_numbers(values.get(key)) for key in ("AF", "VAF")) if len(n) == 1), None)
    fraction = alleles[1] / sum(alleles) if len(alleles) == 2 and sum(alleles) > 0 else stated[0] if stated else None
    genotype_quality = int(quality[0]) if len(quality) == 1 else None
    failed = str(call.get("failed_filters") or "") or None
    if total is None and fraction is None and genotype_quality is None and failed is None:
        return None
    zygosity = str(call.get("zygosity") or "").upper()
    notes = []
    if failed:
        notes.append(f"The variant caller marked this call as unreliable ({failed.replace(';', ', ')}): check the reads")
    if total is not None and total < (MIN_DEPTH_ONE_COPY if zygosity.startswith("HEMI") else MIN_DEPTH):
        notes.append(f"Low read depth ({total}): check the reads")
    if genotype_quality is not None and genotype_quality < MIN_GENOTYPE_QUALITY:
        notes.append(f"Low genotype quality ({genotype_quality}): check the reads")
    if fraction is not None and zygosity.startswith("HET") and fraction < MIN_HETEROZYGOUS_FRACTION:
        notes.append(f"Only {fraction * 100:.0f}% of the reads carry the variant: a sequencing error or a mosaic is possible; check the reads")
    return {"depth": total, "variant_reads": alternate, "fraction": None if fraction is None else round(fraction, 3),
            "genotype_quality": genotype_quality, "failed_filters": failed, "notes": notes}


def reads_at(variant, call: dict[str, Any] | None, read_together: list[str] | tuple = ()) -> dict[str, Any] | None:
    """The read support of a stored variant, with the notes about its position and about variants next to it."""
    from backend.app.domain.repeated_regions import NOTE, in_repeated_region

    support = read_support(call)
    extra = [NOTE] if variant is not None and in_repeated_region(
        variant.genome_build, variant.chromosome, variant.position, variant.reference) else []
    extra.extend(read_together)
    if not extra:
        return support
    empty = dict.fromkeys(("depth", "variant_reads", "fraction", "genotype_quality", "failed_filters"))
    return {**(support or {**empty, "notes": []}), "notes": [*(support or {"notes": []})["notes"], *extra]}
