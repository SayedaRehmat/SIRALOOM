"""The record sieve: one unreadable record never costs the patient the whole analysis.

A delivered VCF can contain a record that breaks the VCF specification: a letter that is not a base,
a genotype pointing at an allele that does not exist, a depth written as text, a byte that is not
UTF-8, a REF that disagrees with the reference at one position. Refusing the whole file for one such
record means the laboratory cannot analyse the patient at all. Interpreting it would mean guessing.

So the record is set aside: it is not interpreted, it is listed (line, position, the exact reason and
the record as delivered), the analysis is marked for review, and the report states that these records
were not analysed. Everything else is analysed normally.

Bounded: if more than ``max(minimum_allowed, max_fraction × records)`` records are unreadable, the
file is refused with the reasons and examples. Many unreadable records mean a systematic problem
(wrong tool output, wrong reference, damaged file), which the laboratory must fix, not SIRALOOM hide.

File-level problems (no header, unsupported format version, compression damage, wrong genome build,
header not UTF-8) are never sieved: they still refuse the file with their named reason. A file whose
records are merely out of position order is sorted (bcftools sort) instead of refused.
"""

from __future__ import annotations

import gzip
import re
import shutil
import subprocess
from pathlib import Path

from backend.app.domain.vcf_validation import (
    RECORD_LEVEL_FAULT_CODES,
    StrictVCFValidationError,
    validate_vcf_reference_alleles,
    validate_vcf_strict,
)

RECORD_SIEVE_VERSION = "1"
DEFAULT_MAX_FRACTION = 0.001
DEFAULT_MINIMUM_ALLOWED = 5
_MAX_PASSES = 6
_LINE = re.compile(r"\bline (\d+)\b")


def _open_bytes(path: Path):
    with path.open("rb") as probe:
        compressed = probe.read(2) == b"\x1f\x8b"
    return gzip.open(path, "rb") if compressed else path.open("rb")


def _count_records(path: Path) -> int:
    with _open_bytes(path) as handle:
        return sum(1 for line in handle if line and not line.startswith(b"#") and line.strip())


def _write_without(source: Path, line_numbers: set[int], destination: Path) -> list[dict]:
    """Copy ``source`` without the given lines; return those lines (bytes kept as delivered).

    Each returned entry carries ``examined_record_index``: its 1-based position among the data
    records of ``source``.
    """
    import hashlib

    from backend.app.domain.vcf_compression import BGZFWriter

    removed: list[dict] = []
    record_index = 0
    with _open_bytes(source) as reader, BGZFWriter(destination) as writer:
        for line_no, line in enumerate(reader, 1):
            is_record = not line.startswith(b"#") and bool(line.strip())
            if is_record:
                record_index += 1
            if line_no in line_numbers:
                body = line.rstrip(b"\r\n")
                text = body.decode("utf-8", errors="replace")
                fields = text.split("\t")
                removed.append({
                    "chrom": fields[0] if fields else "",
                    "pos": fields[1] if len(fields) > 1 else "",
                    "record": text[:500],
                    "record_sha256": hashlib.sha256(body).hexdigest(),
                    "examined_record_index": record_index,
                })
                continue
            writer.write(line)
    return removed


def _delivered_index(examined_index: int, removed_delivered: list[int]) -> int:
    """Map a record index of a working copy back to the delivered file, given earlier removals."""
    delivered = examined_index
    for earlier in sorted(removed_delivered):
        if earlier <= delivered:
            delivered += 1
        else:
            break
    return delivered


IN_MEMORY_SORT_LIMIT = 1_000_000


def _python_sorted_copy(source: Path, destination: Path) -> None:
    """Stable sort by (contig order, POS) in memory; contig order from the header, else first use."""
    from backend.app.domain.vcf_compression import BGZFWriter

    header: list[bytes] = []
    records: list[tuple[int, int, int, bytes]] = []
    order: dict[bytes, int] = {}
    with _open_bytes(source) as reader:
        for index, line in enumerate(reader):
            if line.startswith(b"#"):
                header.append(line)
                if line.startswith(b"##contig=<ID="):
                    name = line[len(b"##contig=<ID="):].split(b",", 1)[0].split(b">", 1)[0]
                    order.setdefault(name, len(order))
                continue
            if not line.strip():
                continue
            fields = line.split(b"\t", 2)
            chrom = fields[0]
            rank = order.setdefault(chrom, len(order))
            position = int(fields[1]) if len(fields) > 1 and fields[1].isdigit() else 0
            records.append((rank, position, index, line))
    records.sort()
    with BGZFWriter(destination) as writer:
        for line in header:
            writer.write(line)
        for *_key, line in records:
            writer.write(line if line.endswith(b"\n") else line + b"\n")


def _sorted_copy(source: Path, destination: Path, bcftools: str, record_count: int) -> None:
    if record_count <= IN_MEMORY_SORT_LIMIT:
        _python_sorted_copy(source, destination)
        return
    temporary = destination.parent / "sort-tmp"
    temporary.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [bcftools, "sort", "-T", str(temporary), "-Oz", "-o", str(destination), str(source)],
        capture_output=True, text=True, timeout=7200, check=False,
    )
    shutil.rmtree(temporary, ignore_errors=True)
    if result.returncode != 0:
        raise StrictVCFValidationError(
            "The VCF's records are not in position order and could not be sorted: "
            + result.stderr.strip()[-400:],
            code="VCF_POS_ORDER_INVALID",
        )


def sieve_vcf(
    path: str | Path,
    work_dir: str | Path,
    *,
    reference_contigs: set[str] | None = None,
    reference_fasta: str | Path | None = None,
    caller_attestation: dict | None = None,
    max_fraction: float = DEFAULT_MAX_FRACTION,
    minimum_allowed: int = DEFAULT_MINIMUM_ALLOWED,
    bcftools_executable: str = "bcftools",
    prior_set_aside: int = 0,
) -> dict:
    """Return ``{"path", "set_aside", "sorted", "records", "bound", "profile"}``.

    ``path`` is the file to analyse: the delivered file itself when nothing was set aside or
    sorted, otherwise a working copy in ``work_dir``. The delivered file is never modified.
    """
    source = Path(path)
    work = Path(work_dir)
    current = source
    set_aside: list[dict] = []
    was_sorted = False
    total_records: int | None = None
    bound: int | None = None
    profile: dict | None = None
    reference_profile: dict | None = None
    for attempt in range(_MAX_PASSES):
        faults: list[dict] = []
        try:
            profile = validate_vcf_strict(
                current,
                reference_contigs=reference_contigs,
                caller_attestation=caller_attestation,
                record_faults=faults,
            )
            if reference_fasta is not None and not [f for f in faults if not f.get("order_only")]:
                reference_profile = validate_vcf_reference_alleles(current, reference_fasta, record_faults=faults)
        except StrictVCFValidationError as exc:
            readable_faults = [fault for fault in faults if not fault.get("order_only")]
            if exc.code == "VCF_EMPTY" and readable_faults:
                # Every record was unreadable: refuse with the records' own reason.
                raise StrictVCFValidationError(readable_faults[0]["message"], code=readable_faults[0]["code"]) from exc
            # Cross-record checks run after the record loop (breakend mates, spanning deletions)
            # name their line; a fault confined to that record is set aside like the others.
            match = _LINE.search(str(exc))
            if exc.code not in RECORD_LEVEL_FAULT_CODES or match is None:
                raise
            faults = [{"line_no": int(match.group(1)), "code": exc.code, "message": str(exc)}]
        record_faults = [fault for fault in faults if not fault.get("order_only")]
        order_faults = [fault for fault in faults if fault.get("order_only")]
        if not record_faults and not order_faults:
            break
        if total_records is None:
            total_records = _count_records(source)
            bound = max(minimum_allowed, int(total_records * max_fraction))
        if record_faults:
            if len(set_aside) + len(record_faults) >= total_records:
                # Nothing readable would remain: the file is refused with the record's own reason.
                first = record_faults[0]
                raise StrictVCFValidationError(first["message"], code=first["code"])
            if prior_set_aside + len(set_aside) + len(record_faults) > bound:
                examples = "; ".join(f"line {f['line_no']}: {f['code']}" for f in record_faults[:5])
                codes = sorted({f["code"] for f in [*set_aside, *record_faults]})
                raise StrictVCFValidationError(
                    f"{prior_set_aside + len(set_aside) + len(record_faults)} of {total_records} records cannot be read "
                    f"(more than the {bound} that may be set aside for review): {', '.join(codes)}. "
                    f"Examples: {examples}. This points to a systematic problem with the file or the "
                    "tool that wrote it; correct the file and upload it again.",
                    code="VCF_TOO_MANY_UNREADABLE_RECORDS",
                )
            work.mkdir(parents=True, exist_ok=True)
            destination = work / f"readable-{attempt}.vcf.gz"
            removed = _write_without(current, {f["line_no"] for f in record_faults}, destination)
            by_line = {f["line_no"]: f for f in record_faults}
            removed_so_far = [item["delivered_record_index"] for item in set_aside
                              if item.get("delivered_record_index") is not None]
            for line_no, record in zip(sorted(by_line), removed):
                fault = by_line[line_no]
                set_aside.append({
                    **record,
                    # Position in the delivered file (not meaningful once the file had to be sorted).
                    "delivered_record_index": None if was_sorted else _delivered_index(
                        record["examined_record_index"], removed_so_far
                    ),
                    "code": fault["code"],
                    "reason": fault["message"][:400],
                    "pass": attempt,
                })
            current = destination
            continue
        if order_faults:
            if was_sorted:
                raise StrictVCFValidationError(
                    "The VCF's records are still out of position order after sorting.",
                    code="VCF_POS_ORDER_INVALID",
                )
            work.mkdir(parents=True, exist_ok=True)
            destination = work / f"sorted-{attempt}.vcf.gz"
            _sorted_copy(current, destination, bcftools_executable, total_records or 0)
            current = destination
            was_sorted = True
            continue
    else:
        raise StrictVCFValidationError(
            "The VCF still had unreadable records after repeated set-aside passes.",
            code="VCF_TOO_MANY_UNREADABLE_RECORDS",
        )
    return {
        "version": RECORD_SIEVE_VERSION,
        "path": current,
        "applied": current != source,
        "set_aside": set_aside,
        "set_aside_count": len(set_aside),
        "sorted": was_sorted,
        "records": total_records,
        "bound": bound,
        "profile": profile,
        "reference_profile": reference_profile,
    }


def sieve_summary(result: dict) -> dict:
    """What is stored and shown: everything except the working path and the validation profile."""
    return {
        "version": result["version"],
        "applied": result["applied"],
        "set_aside_count": result["set_aside_count"],
        "set_aside": result["set_aside"][:200],
        "sorted": result["sorted"],
        "records": result["records"],
        "bound": result["bound"],
    }
