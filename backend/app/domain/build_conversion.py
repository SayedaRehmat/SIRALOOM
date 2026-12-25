"""Moving a VCF from the older human genome version GRCh37 (hg19) to GRCh38.

Every rule, database and transcript here is for GRCh38, and expert panels publish on it, so an older file is moved once,
at intake, and then analyzed like any other. The map of positions joins two public ones, Ensembl's assembly map and
NCBI's assembly alignment: each lacks genes that the other has. Where they disagree nothing is moved.

A record is moved only when its place in GRCh38 is certain: the whole REF allele lies in one unbroken stretch of the
map, and the bases there are the bases of the file. Where GRCh38 itself has another base than GRCh37 the
genotype is written again for the new reference base (single bases only). Every other record is set aside with its reason
in a second file; nothing disappears without a count. Cannot be known: a position where the patient has the old
reference base on both copies is not in a VCF, so a difference to the new reference base there stays unseen.
"""
from __future__ import annotations

import gzip
import io
import re
import subprocess
from bisect import bisect_right
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path

MAP = Path(__file__).with_name("data") / "GRCh37_to_GRCh38.map.tsv.gz"
CHROMOSOMES = tuple([str(i) for i in range(1, 23)] + ["X", "Y", "MT"])
OLD_MITOCHONDRION = 16571        # hg19's chrM is another sequence (NC_001807) than the one used everywhere since
COMPLEMENT = str.maketrans("ACGTNacgtn", "TGCANtgcan")
BASES = re.compile(r"[ACGTN]+")
INERT = frozenset({"*", "<*>", "<NON_REF>", "."})
MIN_AGREEING = 0.9               # below this the file is not GRCh37, whatever was chosen
RESTORED_FORMAT = ("GT", "AD", "DP", "GQ", "PS", "FT")

# Why a record was set aside.
REASONS = {
    "NO_PLACE": "This part of GRCh37 has no certain counterpart in GRCh38",
    "CROSSES_CHANGE": "The variant lies across a place where the two versions differ in length",
    "OTHER_BASES": "GRCh38 has other bases here than the file",
    "NOT_CHROMOSOME": "Not on a chromosome (1-22, X, Y, MT)",
    "OLD_MITOCHONDRION": "Uses the old mitochondrial sequence of hg19",
    "STRUCTURAL": "Structural or symbolic variant",
}


class ConversionRefused(ValueError):
    """The file as a whole cannot be moved; the message says why."""


def plain_name(chromosome: str) -> str:
    name = chromosome[3:] if chromosome.lower().startswith("chr") else chromosome
    return "MT" if name.upper() in {"M", "MT"} else name.upper()


class PositionMap:
    """Unbroken stretches of GRCh37 and their place in GRCh38."""

    def __init__(self, path: Path = MAP) -> None:
        stretches: dict[str, list[tuple[int, int, str, int, int]]] = {}
        with gzip.open(path, "rt") as lines:
            for line in lines:
                if not line.startswith("#"):
                    # start in GRCh37 (0-based), length; chromosome and place of that start in GRCh38; direction
                    source, start, length, target, place, direction = line.split()
                    stretches.setdefault(source, []).append((int(start), int(start) + int(length), target, int(place), int(direction)))
        self.stretches = {c: sorted(s) for c, s in stretches.items()}
        self.starts = {c: [s[0] for s in rows] for c, rows in self.stretches.items()}

    def find(self, chromosome: str, start: int, end: int) -> tuple[str, int, int] | str:
        """(chromosome, 0-based start, direction) of [start, end) in GRCh38, or the reason why there is none."""
        rows = self.stretches.get(chromosome)
        if not rows:
            return "NO_PLACE"
        i = bisect_right(self.starts[chromosome], start) - 1
        if i < 0 or rows[i][1] <= start:
            following = rows[i + 1][0] if i + 1 < len(rows) else end
            return "CROSSES_CHANGE" if following < end else "NO_PLACE"
        if end > rows[i][1]:
            return "CROSSES_CHANGE"
        first, _, target, place, direction = rows[i]
        return (target, place + start - first, 1) if direction == 1 else (target, place - (end - 1 - first), -1)


def turned(sequence: str) -> str:
    return sequence.translate(COMPLEMENT)[::-1]


def _genotype(value: str, order: dict[int, int]) -> str:
    parts = re.split(r"([/|])", value)
    return "".join(str(order[int(p)]) if p.isdigit() else p for p in parts)


class Converter:
    """``sequence(chromosome)`` gives the bases of a GRCh38 chromosome by its plain name (1, X, MT)."""

    def __init__(self, sequence: Callable[[str], str], names: dict[str, str], positions: PositionMap | None = None) -> None:
        self.sequence, self.names, self.positions = sequence, names, positions or PositionMap()
        self.counts: Counter = Counter()
        self.reasons: Counter = Counter()
        self.compared = self.agreeing = 0
        self.old_mitochondrion = False
        self._bases: tuple[str, str] = ("", "")

    def _chromosome(self, name: str) -> str:
        if self._bases[0] != name:
            self._bases = (name, self.sequence(name))
        return self._bases[1]

    def record(self, fields: list[str]) -> list[str] | str:
        """The moved record, "" when nothing is left to report, or the reason to set it aside."""
        chromosome = plain_name(fields[0])
        if chromosome not in CHROMOSOMES:
            return "NOT_CHROMOSOME"
        if chromosome == "MT" and self.old_mitochondrion:
            return "OLD_MITOCHONDRION"
        reference, alternates = fields[3].upper(), fields[4].split(",")
        real = [a.upper() for a in alternates if a not in INERT]
        if not BASES.fullmatch(reference) or any(not BASES.fullmatch(a) for a in real):
            return "STRUCTURAL"
        start = int(fields[1]) - 1
        end = start + len(reference)
        block_end = re.search(r"(?:^|;)END=(\d+)", fields[7]) if not real else None
        if block_end:
            end = max(end, int(block_end.group(1)))
        place = self.positions.find(chromosome, start, end)
        if isinstance(place, str):
            return place
        target, new_start, direction = place
        bases = self._chromosome(target)
        out = [self.names[target], str(new_start + 1), *fields[2:]]
        if not real:       # a stretch that equals the reference: only its place matters
            out[3] = bases[new_start:new_start + (len(reference) if not block_end else 1)].upper()
            if block_end:
                out[7] = re.sub(r"(^|;)END=\d+", rf"\g<1>END={new_start + end - start}", fields[7])
            return out
        alleles = [reference, *(a if a in INERT else a.upper() for a in alternates)]
        there = bases[new_start:new_start + len(reference)].upper()
        if direction == -1:
            alleles = [a if a in INERT else turned(a) for a in alleles]
        self.compared += 1
        self.agreeing += alleles[0] == there
        if alleles[0] != there:
            return self._other_reference(out, alleles, there)
        if len({len(a) for a in alleles if a not in INERT}) > 1 and not self._repeat_unchanged(chromosome, start, end, place, alleles, bases):
            return "CROSSES_CHANGE"
        if direction == -1 and len({len(a) for a in alleles if a not in INERT}) > 1:
            # The base before an insertion or deletion is now behind it: use the base before it in GRCh38.
            if new_start == 0 or len({a[-1] for a in alleles if a not in INERT}) != 1:
                return "CROSSES_CHANGE"
            before = bases[new_start - 1].upper()
            alleles = [a if a in INERT else before + a[:-1] for a in alleles]
            out[1] = str(new_start)
        if direction == -1:
            self.counts["other_strand"] += 1
        out[3], out[4] = alleles[0], ",".join(alleles[1:])
        return out

    def _repeat_unchanged(self, chromosome: str, start: int, end: int, place: tuple[str, int, int], alleles: list[str], bases: str) -> bool:
        """In a repeat the same insertion or deletion can be written at many places. If GRCh38 has a longer or shorter
        repeat, the place still exists but the change is another one: the whole repeat must lie in the same stretch."""
        target, new_start, direction = place
        new_end = new_start + end - start
        before = after = 1
        for other in alleles[1:]:
            if other in INERT or len(other) == len(alleles[0]):
                continue
            longer, shorter = sorted((alleles[0], other), key=len, reverse=True)
            size = len(longer) - len(shorter)
            unit = longer[-size:] if direction == -1 and longer[0] != shorter[0] else longer[1:1 + size]
            step = 0
            while step < 2000 and new_end + step < len(bases) and bases[new_end + step].upper() == unit[step % size]:
                step += 1
            after = max(after, step + 1)
            step = 0
            while step < 2000 and new_start - 1 - step >= 0 and bases[new_start - step - 1].upper() == unit[-1 - step % size]:
                step += 1
            before = max(before, step + 1)
        left, right = (before, after) if direction == 1 else (after, before)
        around = self.positions.find(chromosome, max(0, start - left), end + right)
        return not isinstance(around, str) and around[0] == target and around[2] == direction

    def _other_reference(self, out: list[str], alleles: list[str], there: str) -> list[str] | str:
        """GRCh38 has another base: the same genotype, written against the new reference base."""
        if len(there) != 1 or there not in "ACGT" or any(len(a) != 1 and a not in INERT for a in alleles) or len(out) < 10:
            return "OTHER_BASES"
        order = [there, *(a for a in alleles if a != there)]
        moved = {i: order.index(a) for i, a in enumerate(alleles)}
        keys = out[8].split(":")
        if "GT" not in keys:
            return "OTHER_BASES"
        kept = [k for k in keys if k in RESTORED_FORMAT]
        samples: list[str] = []
        used: set[int] = set()
        for sample in out[9:]:
            values = dict(zip(keys, sample.split(":"), strict=False))
            values["GT"] = _genotype(values.get("GT", "./."), moved)
            used |= {int(p) for p in re.split(r"[/|]", values["GT"]) if p.isdigit()}
            depths = values.get("AD", ".").split(",")
            if len(depths) == len(alleles):
                again = ["0"] * len(order)
                for i, depth in enumerate(depths):
                    again[moved[i]] = depth
                values["AD"] = ",".join(again)
            else:
                values["AD"] = "."
            samples.append(":".join(values.get(k, ".") for k in kept))
        self.counts["new_reference_base"] += 1
        if used <= {0} and not any("." in sample.split(":")[kept.index("GT")] for sample in samples):
            self.counts["now_reference"] += 1       # the patient has exactly the base of GRCh38 on every copy
            return ""
        out[3], out[4], out[7], out[8] = there, ",".join(order[1:]), "SIRALOOM_NEW_REFERENCE_BASE", ":".join(kept)
        return [*out[:9], *samples]


def _header(lines: list[str], names: dict[str, str], lengths: dict[str, int]) -> list[str]:
    kept = [line for line in lines if not line.startswith(("##contig=", "##reference=", "##assembly=", "#CHROM"))]
    return [*kept,
            "##reference=GRCh38",
            *(f"##contig=<ID={names[c]},length={lengths[c]},assembly=GRCh38>" for c in CHROMOSOMES if c in names),
            '##INFO=<ID=SIRALOOM_NEW_REFERENCE_BASE,Number=0,Type=Flag,Description="GRCh38 has another base than GRCh37 here; the genotype was written again">',
            "##siraloom_conversion=GRCh37 to GRCh38, Ensembl and NCBI assembly maps",
            *(line for line in lines if line.startswith("#CHROM"))]


def _lines(path: Path) -> Iterator[str]:
    with (gzip.open(path, "rt") if path.open("rb").read(2) == b"\x1f\x8b" else path.open()) as handle:
        for line in handle:
            yield line.rstrip("\r\n")


def _move_records(source: Path, converter: Converter, header: list[str], out, set_aside: Path, names: dict[str, str], lengths: dict[str, int]) -> int:
    total = 0
    with set_aside.open("wb") as raw, gzip.GzipFile("", "wb", 4, raw, mtime=0) as packed, \
            io.TextIOWrapper(packed, encoding="utf-8") as aside:      # the same bytes at every repetition
        for line in _lines(source):
            if line.startswith("#"):
                header.append(line)
                if line.startswith("##contig=") and re.search(r"ID=(chr)?M(T)?[,>]", line) and f"length={OLD_MITOCHONDRION}" in line:
                    converter.old_mitochondrion = True
                if line.startswith("#CHROM"):
                    out.write("\n".join(_header(header, names, lengths)) + "\n")
                    aside.write("\n".join([*header[:-1], '##INFO=<ID=SIRALOOM_SET_ASIDE,Number=1,Type=String,Description="Why the record could not be moved to GRCh38">', line]) + "\n")
                continue
            if not line:
                continue
            total += 1
            fields = line.split("\t")
            result = converter.record(fields)
            if isinstance(result, list):
                out.write("\t".join(result) + "\n")
                converter.counts["moved"] += 1
            elif result:
                converter.reasons[result] += 1
                fields[7] = f"SIRALOOM_SET_ASIDE={result}" + ("" if fields[7] in {"", "."} else ";" + fields[7])
                aside.write("\t".join(fields) + "\n")
    return total


def convert_vcf(source: Path, moved: Path, set_aside: Path, *, bcftools: str, sequence: Callable[[str], str], names: dict[str, str],
                lengths: dict[str, int], scratch: Path) -> dict:
    """Writes the moved file (sorted, bgzipped) and the file of the records set aside; returns the counts."""
    converter = Converter(sequence, names)
    header: list[str] = []
    # Straight into the sorter: a genome as plain text would need several GB of its own.
    complaints = scratch / "sort.log"
    with complaints.open("w") as errors:
        sorter = subprocess.Popen([bcftools, "sort", "-T", str(scratch / "sort"), "-Oz", "-o", str(moved), "-"], stdin=subprocess.PIPE,
                                  stdout=subprocess.DEVNULL, stderr=errors, text=True, encoding="utf-8")
    try:
        total = _move_records(source, converter, header, sorter.stdin, set_aside, names, lengths)
        sorter.stdin.close()
        if sorter.wait() != 0:
            raise OSError(f"Sorting the moved file failed: {complaints.read_text()[-500:]}")
    finally:
        if sorter.poll() is None:
            sorter.kill()
            sorter.wait()
    if converter.compared >= 50 and converter.agreeing / converter.compared < MIN_AGREEING:
        raise ConversionRefused(f"This file does not fit GRCh37: only {100 * converter.agreeing / converter.compared:.0f} % of its reference bases "
                                "agree. Check the genome version with the people who made the file.")
    if total and not converter.counts["moved"]:
        raise ConversionRefused("No variant of this file could be moved to GRCh38.")
    aside_total = sum(converter.reasons.values())
    return {"from": "GRCh37", "to": "GRCh38", "map": "Ensembl and NCBI assembly maps, 2019", "records": total, "moved": converter.counts["moved"],
            "set_aside": aside_total, "reasons": dict(converter.reasons.most_common()), "other_strand": converter.counts["other_strand"],
            "new_reference_base": converter.counts["new_reference_base"], "now_reference": converter.counts["now_reference"]}
