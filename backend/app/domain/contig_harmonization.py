"""Chromosome-name harmonisation between a delivered VCF and the analysis reference.

Callers and laboratories name the same chromosome differently: ``1`` (Ensembl, 1000 Genomes,
b37/hs37d5), ``chr1`` (UCSC, GRCh38 analysis set), ``NC_000001.11`` (RefSeq), ``CM000663.2``
(GenBank), ``MT`` / ``chrM`` for the mitochondrion, and occasionally ``Chr1`` or ``CHR1``.
These are different names for the same sequence, not different data, so SIRALOOM renames them
to the reference's own names instead of refusing the file.

The renaming is only ever applied when it is provably the same sequence:

* every name maps to exactly one reference contig (a file that uses both ``1`` and ``chr1``
  is refused: the two would merge);
* a RefSeq or GenBank accession maps only when its version belongs to the analysis build
  (``NC_000001.10`` is GRCh37 and is never renamed to a GRCh38 ``chr1``);
* a contig length declared in the file's header must equal the reference contig's length
  (this is what separates GRCh37 ``1`` from GRCh38 ``chr1`` and hg19 ``chrM`` from rCRS);
* after renaming, every record's REF allele is still checked against the reference sequence
  by the normal validation, so a wrong build cannot pass.

The delivered file is never modified: a renamed working copy is written to the analysis scratch
directory, and the mapping is recorded in the normalisation step, the audit trail and the report.
"""

from __future__ import annotations

import gzip
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

CONTIG_HARMONIZATION_VERSION = "1"

_AUTOSOMES = [str(n) for n in range(1, 23)]

# RefSeq accession versions per assembly (GRC assembly reports, GCF_000001405.25 / .39).
_REFSEQ_VERSIONS = {
    "GRCh37": [10, 11, 11, 11, 9, 11, 13, 10, 11, 10, 9, 11, 10, 8, 9, 9, 10, 9, 9, 10, 8, 10],
    "GRCh38": [11, 12, 12, 12, 10, 12, 14, 11, 12, 11, 10, 12, 11, 9, 10, 10, 11, 10, 10, 11, 9, 11],
}
_REFSEQ_XY = {"GRCh37": {"X": "NC_000023.10", "Y": "NC_000024.9"},
              "GRCh38": {"X": "NC_000023.11", "Y": "NC_000024.10"}}
_GENBANK_VERSION = {"GRCh37": 1, "GRCh38": 2}


def _accession_table(build: str) -> dict[str, str]:
    """Accession → bare chromosome name for one assembly (empty for an unknown build)."""
    if build not in _REFSEQ_VERSIONS:
        return {}
    table: dict[str, str] = {}
    for index, version in enumerate(_REFSEQ_VERSIONS[build], start=1):
        table[f"NC_{index:06d}.{version}"] = str(index)
    for name, accession in _REFSEQ_XY[build].items():
        table[accession] = name
    genbank_version = _GENBANK_VERSION[build]
    for offset, name in enumerate([*_AUTOSOMES, "X", "Y"]):
        table[f"CM{663 + offset:06d}.{genbank_version}"] = name
    # The revised Cambridge Reference Sequence is the mitochondrion of both GRCh37 and GRCh38.
    table["NC_012920.1"] = "MT"
    table["J01415.2"] = "MT"
    return table


class ContigHarmonizationError(ValueError):
    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code


@dataclass
class ContigHarmonization:
    mapping: dict[str, str] = field(default_factory=dict)
    unresolved: list[str] = field(default_factory=list)
    output_path: Path | None = None
    records_renamed: int = 0

    @property
    def applied(self) -> bool:
        return bool(self.mapping)

    def as_metadata(self) -> dict:
        return {
            "version": CONTIG_HARMONIZATION_VERSION,
            "applied": self.applied,
            "mapping": dict(sorted(self.mapping.items())),
            "records_renamed": self.records_renamed,
            "unresolved_contigs": sorted(self.unresolved),
            "verification": [
                "single reference contig per name",
                "accession version belongs to the analysis build",
                "declared header length equals reference length",
                "every REF allele re-checked against the reference after renaming",
            ],
        }


def _bare(name: str) -> str:
    lowered = name.lower()
    bare = name[3:] if lowered.startswith("chr") else name
    upper = bare.upper()
    if upper in {"M", "MT"}:
        return "MT"
    if upper in {"X", "Y"}:
        return upper
    return bare.lstrip("0") if bare.isdigit() else bare


def _candidates(name: str, reference_contigs: set[str], build: str) -> list[str]:
    """Reference contigs that are the same chromosome as ``name`` under another naming style."""
    accession = _accession_table(build).get(name)
    if accession is None and re.fullmatch(r"(?:NC_|CM|J0)\d+\.\d+", name, re.IGNORECASE):
        # An accession of another assembly (or not a primary chromosome): never renamed.
        return []
    bare = accession or _bare(name)
    if not (bare in _AUTOSOMES or bare in {"X", "Y", "MT"}):
        return []
    found = []
    for candidate in reference_contigs:
        if _bare(candidate) == bare and not re.fullmatch(r"(?:NC_|CM|J0)\d+\.\d+", candidate):
            found.append(candidate)
    return sorted(found)


def _open_text(path: Path):
    with path.open("rb") as probe:
        magic = probe.read(2)
    if magic == b"\x1f\x8b":
        return gzip.open(path, "rt", encoding="utf-8", newline="")
    return path.open("r", encoding="utf-8", newline="")


_CONTIG_HEADER = re.compile(r"^##contig=<(.*)>\s*$")


def _header_contig(line: str) -> tuple[str | None, int | None]:
    match = _CONTIG_HEADER.match(line)
    if not match:
        return None, None
    contig_id = length = None
    for part in re.split(r",(?=[A-Za-z_]+=)", match.group(1)):
        key, _, value = part.partition("=")
        if key == "ID":
            contig_id = value
        elif key == "length" and value.isdigit():
            length = int(value)
    return contig_id, length


def plan_contig_harmonization(
    vcf_path: str | Path,
    reference_contig_lengths: dict[str, int],
    reference_build: str,
) -> ContigHarmonization:
    """Decide the renaming for ``vcf_path`` without writing anything.

    Reads the header and the CHROM column once. Names already in the reference are kept;
    names with no provable counterpart are left for the normal validation (non-primary
    contigs are routed out there; anything else is refused with its reason).
    """
    path = Path(vcf_path)
    reference = set(reference_contig_lengths)
    declared: dict[str, int | None] = {}
    record_contigs: list[str] = []
    seen: set[str] = set()
    with _open_text(path) as handle:
        for line in handle:
            if line.startswith("##"):
                contig_id, length = _header_contig(line)
                if contig_id is not None:
                    declared[contig_id] = length
                continue
            if line.startswith("#"):
                continue
            chrom = line.split("\t", 1)[0]
            if chrom not in seen:
                seen.add(chrom)
                record_contigs.append(chrom)
    result = ContigHarmonization()
    targets: dict[str, str] = {}
    # Names used by records first: those decide; header-only names are renamed only when harmless.
    for name in [*record_contigs, *(n for n in declared if n not in seen)]:
        used = name in seen
        if name in reference:
            previous = targets.get(name)
            if previous is not None and previous != name:
                if not used:
                    continue
                raise ContigHarmonizationError(
                    f"The file uses both {previous!r} and {name!r}, which are the same reference chromosome "
                    f"{name!r}. Records would merge; the file must use one naming style.",
                    code="CONTIG_NAMING_MIXED",
                )
            targets[name] = name
            continue
        candidates = _candidates(name, reference, reference_build)
        if not candidates:
            if used:
                result.unresolved.append(name)
            continue
        if len(candidates) > 1:
            raise ContigHarmonizationError(
                f"Chromosome {name!r} matches several reference contigs ({', '.join(candidates)}); "
                "the reference package itself is ambiguous. Use a reference with one name per chromosome.",
                code="CONTIG_NAMING_AMBIGUOUS",
            )
        target = candidates[0]
        declared_length = declared.get(name)
        if declared_length is not None and declared_length != reference_contig_lengths[target]:
            if not used:
                # Declared in the header only (callers copy their whole alignment reference); no
                # record uses it, so it is left as it is.
                continue
            raise ContigHarmonizationError(
                f"Chromosome {name!r} is declared with length {declared_length:,} in the file, but the "
                f"reference's {target!r} has length {reference_contig_lengths[target]:,}: this is a "
                f"different genome build, not a different name. Use a {reference_build} file or select "
                "the reference package of the file's build.",
                code="VCF_CONTIG_LENGTH_MISMATCH",
            )
        previous = targets.get(target)
        if previous is not None and previous != name:
            if not used:
                continue
            raise ContigHarmonizationError(
                f"The file uses both {previous!r} and {name!r}, which are the same reference chromosome "
                f"{target!r}. Records would merge; the file must use one naming style.",
                code="CONTIG_NAMING_MIXED",
            )
        targets[target] = name
        result.mapping[name] = target
    return result


def _bgzip_executable(bcftools_executable: str | None) -> str | None:
    if bcftools_executable:
        sibling = Path(bcftools_executable).parent / "bgzip"
        if sibling.is_file():
            return str(sibling)
    return shutil.which("bgzip")


def write_harmonized_vcf(
    vcf_path: str | Path,
    plan: ContigHarmonization,
    output_dir: str | Path,
    *,
    bcftools_executable: str | None = None,
) -> Path:
    """Write a renamed copy of ``vcf_path`` (bgzip when available) and return its path."""
    if not plan.applied:
        return Path(vcf_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / "contig-harmonized.vcf.gz"
    mapping = plan.mapping
    bgzip = _bgzip_executable(bcftools_executable)
    renamed = 0
    process = None
    try:
        if bgzip:
            sink = output.open("wb")
            process = subprocess.Popen([bgzip, "-c"], stdin=subprocess.PIPE, stdout=sink)
            writer = process.stdin

            def emit(text: str) -> None:
                writer.write(text.encode("utf-8"))
        else:
            sink = gzip.open(output, "wt", encoding="utf-8", newline="", compresslevel=3)  # noqa: SIM115 (closed below)
            writer = None

            def emit(text: str) -> None:
                sink.write(text)

        emitted_contigs: set[str] = set()
        with _open_text(Path(vcf_path)) as handle:
            for line in handle:
                if line.startswith("##contig="):
                    contig_id, _ = _header_contig(line)
                    if contig_id in mapping:
                        line = line.replace(f"ID={contig_id}", f"ID={mapping[contig_id]}", 1)
                        contig_id = mapping[contig_id]
                    if contig_id is not None:
                        if contig_id in emitted_contigs:
                            continue  # the header declared both names of one chromosome
                        emitted_contigs.add(contig_id)
                elif not line.startswith("#"):
                    chrom, sep, rest = line.partition("\t")
                    target = mapping.get(chrom)
                    if target is not None:
                        line = f"{target}{sep}{rest}"
                        renamed += 1
                emit(line)
        if process is not None:
            process.stdin.close()
            code = process.wait()
            sink.close()
            if code != 0:
                raise ContigHarmonizationError(
                    f"bgzip failed while writing the renamed VCF (exit {code})", code="CONTIG_HARMONIZATION_WRITE_FAILED"
                )
        else:
            sink.close()
    except BaseException:
        if process is not None and process.poll() is None:
            process.kill()
        output.unlink(missing_ok=True)
        raise
    plan.output_path = output
    plan.records_renamed = renamed
    return output


def harmonize_contig_names(
    vcf_path: str | Path,
    reference_contig_lengths: dict[str, int],
    reference_build: str,
    output_dir: str | Path,
    *,
    bcftools_executable: str | None = None,
) -> ContigHarmonization:
    plan = plan_contig_harmonization(vcf_path, reference_contig_lengths, reference_build)
    if plan.applied:
        write_harmonized_vcf(vcf_path, plan, output_dir, bcftools_executable=bcftools_executable)
    return plan
