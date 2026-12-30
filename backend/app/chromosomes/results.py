"""Results about the number of chromosomes, whatever file they come from, as copies of each chromosome.

Read are DRAGEN's ploidy caller (``.ploidy.vcf.gz``) and ploidy estimator (``.ploidy_estimation_metrics.csv``), GATK's contig ploidy
(``contig_ploidy.tsv``) and what a person typed in (karyotype, FISH, QF-PCR, microarray). SIRALOOM does not count reads itself.
X and Y are read only when they were ordered: they can show something nobody asked about.
"""
from __future__ import annotations
from backend.app.domain.laboratory_limits import default as limit

import csv
import io
import json
import re
import zlib
from dataclasses import dataclass, field

AUTOSOMES = tuple(str(n) for n in range(1, 23))
FORM = "siraloom_chromosome_result"
KARYOTYPES = {"46,XX": (2, 0), "46,XY": (1, 1), "45,X": (1, 0), "47,XXX": (3, 0), "47,XXY": (2, 1), "47,XYY": (1, 2),
              "48,XXXX": (4, 0), "48,XXXY": (3, 1), "48,XXYY": (2, 2), "48,XYYY": (1, 3), "49,XXXXX": (5, 0), "49,XXXXY": (4, 1)}
MAX_TEXT = 20 * 1024 * 1024
# SIRALOOM's choice: how far a copy number must be from the normal one, when the file itself does not say what is changed.
GENOME, EXOME = 0.3, 0.7
# A call that DRAGEN marks as unreliable, with a smaller shift of the depth, is noise: so were all 294 such calls in 3,202 public genomes.
NOISE = limit("chromosome.noise")


class ChromosomeResultError(ValueError):
    pass


@dataclass
class Counts:
    source: str
    copies: dict[str, float]                 # chromosome, copies (an average over all cells)
    sample: str | None = None
    changed: set[str] | None = None          # what the caller calls changed; None: only the numbers are known
    unreliable: set[str] = field(default_factory=set)
    smallest: float = GENOME
    shows_mosaic: bool = True
    doubts: list[str] = field(default_factory=list)
    lines: list[tuple[str, float]] = field(default_factory=list)      # sex chromosomes as typed in: karyotype, share of the cells
    stated: dict[str, tuple[int, float]] = field(default_factory=dict)   # as typed in: chromosome, copies and share of the cells
    entered: bool = False
    usual: dict[str, int] = field(default_factory=dict)      # X and Y the caller compared with
    sex_chromosomes: bool = True             # ordered, and read

    def as_dict(self) -> dict:
        return {"source": self.source, "copies": {k: round(v, 3) for k, v in self.copies.items()}, "sample": self.sample,
                "unreliable": sorted(self.unreliable), "sex_chromosomes": self.sex_chromosomes}


def parse(content: bytes, *, filename: str, sample: str, sex_chromosomes: bool, noise: float | None = None) -> Counts:
    text = _text(content)
    if text.lstrip().startswith("{"):
        result = _entered(text)
    elif text.startswith("##fileformat=VCF"):
        result = _ploidy_vcf(text, NOISE if noise is None else noise)
    elif "PLOIDY ESTIMATION" in text:
        result = _ploidy_metrics(text)
    elif re.search(r"^CONTIG\tPLOIDY\tPLOIDY_GQ", text, re.MULTILINE):
        result = _contig_ploidy(text)
    else:
        raise ChromosomeResultError("This file is not known. SIRALOOM reads the ploidy VCF and the ploidy metrics of DRAGEN, and the contig ploidy of GATK")
    if result.sample is not None and result.sample != sample:
        raise ChromosomeResultError(f"The file belongs to the sample {result.sample}, not to {sample}")
    if not sex_chromosomes:
        result.sex_chromosomes, result.lines = False, []
        for name in ("X", "Y"):
            result.copies.pop(name, None)
            result.unreliable.discard(name)
            (result.changed or set()).discard(name)
    return result


def _text(content: bytes) -> str:
    if content[:2] == b"\x1f\x8b":
        parts, size, rest = [], 0, content
        try:
            while rest[:2] == b"\x1f\x8b" and size <= MAX_TEXT:      # a bgzip file has many members
                reader = zlib.decompressobj(31)
                part = reader.decompress(rest, MAX_TEXT + 1 - size)
                if not reader.eof and size + len(part) <= MAX_TEXT:
                    raise ChromosomeResultError("The file is damaged")
                parts.append(part)
                size, rest = size + len(part), reader.unused_data
        except zlib.error as exc:
            raise ChromosomeResultError("The file is damaged") from exc
        if size > MAX_TEXT:
            raise ChromosomeResultError("The file is too large for a result about chromosomes")
        content = b"".join(parts)
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ChromosomeResultError("The file is damaged") from exc


def _name(value: str) -> str:
    return re.sub(r"^chr", "", value.strip(), flags=re.IGNORECASE).upper()


def _number(value, what: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = -1.0
    if not 0 <= number < 1000:       # also refuses "nan" and "inf"
        raise ChromosomeResultError(f"The file is damaged: no number for {what}")
    return number


def _complete(copies: dict[str, float]) -> None:
    missing = [c for c in AUTOSOMES if c not in copies]
    if missing:
        raise ChromosomeResultError(f"The file has no result for these chromosomes: {', '.join(missing)}")


def _ploidy_vcf(text: str, noise: float = NOISE) -> Counts:
    header = dict(re.findall(r"^##(\w+)=(.*?)\r?$", text, re.MULTILINE))
    if header.get("source") != "DRAGEN_PLOIDY":
        raise ChromosomeResultError("This VCF is not from the ploidy caller of DRAGEN. Its name ends in .ploidy.vcf.gz")
    normal = header.get("referenceSexKaryotype")
    if normal not in {"XX", "XY"}:
        raise ChromosomeResultError("The file is damaged: no number for referenceSexKaryotype")
    version = re.search(r"SW: *(?:\d+\.)*?(\d+\.\d+\.\d+)(?![\d.])", header.get("DRAGENVersion", ""))
    copies: dict[str, float] = {}
    sample, changed, unreliable = None, set(), set()
    for line in text.splitlines():
        fields = line.split("\t")
        if line.startswith("#CHROM"):
            if len(fields) != 10:
                raise ChromosomeResultError("The file must hold one sample")
            sample = fields[9].strip()
        if line.startswith("#") or not line.strip():
            continue
        if sample is None or len(fields) != 10:
            raise ChromosomeResultError("The file is damaged")
        name = _name(fields[0])
        if name not in {*AUTOSOMES, "X", "Y"}:
            continue
        depth = dict(zip(fields[8].split(":"), fields[9].split(":"))).get("NDC")
        usual = 2 if name in AUTOSOMES else normal.count(name)
        ratio = _number(depth, f"chromosome {name}")
        copies[name] = ratio * usual
        if fields[4] in {"<DUP>", "<DEL>"}:
            if fields[6] in {"PASS", "."}:
                changed.add(name)
            elif abs(ratio - 1) >= noise:
                unreliable.add(name)
    _complete(copies)
    if "X" not in copies or (normal == "XY" and "Y" not in copies):
        raise ChromosomeResultError("The file has no result for these chromosomes: X, Y")
    copies.setdefault("Y", 0.0)       # the caller leaves Y out when it found no Y
    return Counts("DRAGEN ploidy caller" + (f" {version[1]}" if version else ""), copies, sample, changed, unreliable, usual={"X": normal.count("X"), "Y": normal.count("Y")})


def _ploidy_metrics(text: str) -> Counts:
    values = {row[2].strip(): row[3].strip() for row in csv.reader(io.StringIO(text)) if len(row) >= 4 and row[0].strip() == "PLOIDY ESTIMATION"}
    copies = {}
    for key, value in values.items():
        found = re.fullmatch(r"(\d+|X|Y)(?: median)? / Autosomal (?:ratio|median)", key)
        if found:
            copies[found[1]] = 2 * _number(value, f"chromosome {found[1]}")
    _complete(copies)
    if sum(copies[c] for c in AUTOSOMES) == 0:
        raise ChromosomeResultError("DRAGEN could not measure the depth of this sample; the file has no result")
    if "X" not in copies or "Y" not in copies:
        raise ChromosomeResultError("The file has no result for these chromosomes: X, Y")
    skewness = values.get("Coverage skewness")
    exome = skewness is None or _number(skewness, "Coverage skewness") > 0.2       # DRAGEN: up to 0.2 is a whole genome
    return Counts("DRAGEN ploidy estimator", copies, smallest=EXOME if exome else GENOME, shows_mosaic=not exome)


def _contig_ploidy(text: str) -> Counts:
    sample = re.search(r"^@RG\t(?:.*\t)?SM:([^\t\r\n]+)", text, re.MULTILINE)
    table = text[re.search(r"^CONTIG\t", text, re.MULTILINE).start():]
    copies, unreliable = {}, set()
    for row in csv.DictReader(io.StringIO(table), delimiter="\t"):
        name = _name(row["CONTIG"])
        if name in {*AUTOSOMES, "X", "Y"}:
            copies[name] = _number(row["PLOIDY"], f"chromosome {name}")
            if _number(row["PLOIDY_GQ"], f"chromosome {name}") < 20:
                unreliable.add(name)
    _complete(copies)
    if "X" not in copies or "Y" not in copies:
        raise ChromosomeResultError("The file has no result for these chromosomes: X, Y")
    return Counts("GATK contig ploidy", copies, sample[1].strip() if sample else None, None, unreliable, smallest=0.5, shows_mosaic=False)


def _entered(text: str) -> Counts:
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ChromosomeResultError("The file is damaged") from exc
    if not isinstance(data, dict) or data.get(FORM) != 1:
        raise ChromosomeResultError("This file is not known. SIRALOOM reads the ploidy VCF and the ploidy metrics of DRAGEN, and the contig ploidy of GATK")
    copies = {c: 2.0 for c in data["examined"]}
    changed, stated = set(), {}
    for item in data["changes"]:
        name = item["chromosome"]
        if name not in copies:
            raise ChromosomeResultError(f"Chromosome {name} was not among the examined ones")
        if name in changed:
            raise ChromosomeResultError(f"Chromosome {name} is entered twice")
        copies[name] = 2 + (item["copies"] - 2) * item["percent"] / 100
        changed.add(name)
        stated[name] = (item["copies"], item["percent"] / 100)
    lines = [(line["karyotype"], line["percent"] / 100) for line in data["sex_lines"]]
    if lines:
        if abs(sum(share for _k, share in lines) - 1) > 0.005 or len({k for k, _s in lines}) != len(lines):
            raise ChromosomeResultError("The cell lines must be different and add up to 100%")
        copies["X"], copies["Y"] = (sum(KARYOTYPES[k][n] * share for k, share in lines) for n in (0, 1))
    if not copies:
        raise ChromosomeResultError("Enter a result")
    # What a person typed in is a decision of the laboratory: also a small share counts.
    return Counts(str(data["method"]), copies, changed=changed, lines=lines, stated=stated, entered=True, sex_chromosomes=bool(lines))
