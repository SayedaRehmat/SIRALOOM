"""The public data behind the automatic points: genes (MANE), dosage sensitivity (ClinGen), population (gnomAD-SV).

The laboratory installs the publishers' files; nothing is downloaded or delivered here. Every reader fails when a file
does not look as expected, instead of reading less.
"""
from __future__ import annotations

import gzip
import hashlib
import re
import subprocess
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.app.cnv.calls import PRIMARY, chromosome_name
from backend.app.cnv.points import GAIN, LOSS


class SourceError(ValueError):
    """A source file is missing, changed or not in the published form."""


def _text(path: Path):
    return gzip.open(path, "rt", encoding="utf-8", errors="replace") if path.name.endswith("gz") else path.open(encoding="utf-8", errors="replace")


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def checked(path: str | None, sha256: str | None) -> Path:
    file = Path(str(path or ""))
    if not file.is_file():
        raise SourceError(f"{file.name or 'A source file'} is not on the server")
    if not sha256 or file_sha256(file) != str(sha256).lower():
        raise SourceError(f"{file.name} is not the approved file: its SHA-256 differs")
    return file


@dataclass(frozen=True)
class Interval:
    chromosome: str
    start: int
    end: int

    def overlap(self, start: int, end: int) -> int:
        return max(0, min(self.end, end) - max(self.start, start) + 1)


# --- Genes ----------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Gene(Interval):
    symbol: str = ""
    transcript: str = ""
    strand: str = "+"
    exons: tuple[tuple[int, int], ...] = ()       # in the order of transcription
    coding: tuple[tuple[int, int], ...] = ()      # with the stop codon, in the order of transcription


class GeneModel:
    """Protein-coding genes with their MANE Select transcript: one transcript for each gene, the same in RefSeq and Ensembl."""

    def __init__(self, genes: list[Gene]):
        self.genes = {g.symbol: g for g in genes}
        self._by_chromosome: dict[str, list[Gene]] = defaultdict(list)
        for gene in sorted(genes, key=lambda g: (g.start, g.end)):
            self._by_chromosome[gene.chromosome].append(gene)
        self._starts = {c: [g.start for g in rows] for c, rows in self._by_chromosome.items()}

    def overlapping(self, chromosome: str, start: int, end: int) -> list[Gene]:
        rows = self._by_chromosome.get(chromosome, [])
        return [g for g in rows[:bisect_right(self._starts.get(chromosome, []), end)] if g.end >= start]

    @classmethod
    def read(cls, path: str | Path) -> GeneModel:
        path, parts = Path(path), {}
        attribute = re.compile(r'(\w+) "([^"]*)"')
        with _text(path) as lines:
            for line in lines:
                if line.startswith("#"):
                    continue
                row = line.rstrip("\n").split("\t")
                if len(row) != 9:
                    raise SourceError(f"{path.name} is not a GTF file")
                if row[2] not in {"transcript", "exon", "CDS", "stop_codon"} or not re.search(r"MANE[_ ]Select", row[8]):
                    continue
                given = dict(attribute.findall(row[8]))
                key = given.get("transcript_id")
                chromosome = chromosome_name(row[0])
                if not key or chromosome not in PRIMARY:
                    continue
                if given.get("gene_type", given.get("gene_biotype", "protein_coding")) != "protein_coding":
                    continue
                refseq = re.search(r"\bNM_\d+\.\d+", row[8])
                entry = parts.setdefault(key, {"name": refseq[0] if refseq else key, "exon": [], "CDS": [], "stop_codon": [], "row": None, "given": given})
                if row[2] == "transcript":
                    entry["row"] = (chromosome, int(row[3]), int(row[4]), row[6])
                else:
                    entry[row[2]].append((int(row[3]), int(row[4])))
        genes = []
        for key, entry in parts.items():
            if not entry["CDS"] and key.startswith("NR_"):
                continue    # RefSeq's name for a transcript that is not translated
            if entry["row"] is None or not entry["exon"] or not entry["CDS"]:
                raise SourceError(f"{path.name}: transcript {key} is incomplete")
            chromosome, start, end, strand = entry["row"]
            given, forward = entry["given"], strand == "+"
            genes.append(Gene(chromosome, start, end, symbol=given.get("gene_name") or given.get("gene") or given["gene_id"],
                              transcript=entry["name"], strand=strand,
                              exons=tuple(sorted(entry["exon"], reverse=not forward)),
                              coding=tuple(sorted(_joined(entry["CDS"] + entry["stop_codon"]), reverse=not forward))))
        if not genes:
            raise SourceError(f"{path.name} names no MANE Select transcript")
        return cls(genes)


def _joined(parts: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Coding parts with the stop codon attached to the part it continues."""
    result: list[tuple[int, int]] = []
    for start, end in sorted(set(parts)):
        if result and start <= result[-1][1] + 1:
            result[-1] = (result[-1][0], max(end, result[-1][1]))
        else:
            result.append((start, end))
    return result


# --- Dosage sensitivity -----------------------------------------------------------------------------------------------

SUFFICIENT, UNLIKELY, RECESSIVE = 3, 40, 30
SCORE_TEXT = {0: "no evidence", 1: "little evidence", 2: "some evidence", 3: "sufficient evidence",
              30: "gene associated with autosomal recessive phenotype", 40: "dosage sensitivity unlikely"}


@dataclass(frozen=True)
class DosageEntry(Interval):
    name: str = ""
    identifier: str = ""                 # ISCA-… for a region, the NCBI gene number for a gene
    is_region: bool = False
    scores: dict = field(default_factory=dict)          # LOSS / GAIN -> score or None
    diseases: dict = field(default_factory=dict)        # LOSS / GAIN -> MONDO identifier
    evaluated: str | None = None

    def is_established(self, kind: str) -> bool:
        return self.scores.get(kind) == SUFFICIENT


class DosageMap:
    """ClinGen's gene and region curation lists (tab-separated files of the ClinGen FTP site)."""

    def __init__(self, entries: list[DosageEntry], release: str, build: str):
        self.entries, self.release, self.build = entries, release, build
        self.genes = {e.name: e for e in entries if not e.is_region}
        self.regions = [e for e in entries if e.is_region]

    def overlapping_regions(self, chromosome: str, start: int, end: int) -> list[DosageEntry]:
        return [r for r in self.regions if r.chromosome == chromosome and r.overlap(start, end)]

    def overlapping_genes(self, chromosome: str, start: int, end: int) -> list[DosageEntry]:
        return [g for g in self.genes.values() if g.chromosome == chromosome and g.overlap(start, end)]

    @classmethod
    def read(cls, genes: str | Path, regions: str | Path) -> DosageMap:
        gene_rows, gene_release, gene_build = _dosage_table(Path(genes), "Gene Symbol", "Gene ID", is_region=False)
        region_rows, region_release, region_build = _dosage_table(Path(regions), "ISCA Region Name", "ISCA ID", is_region=True)
        if gene_build != region_build:
            raise SourceError("The ClinGen gene list and region list are of different genome versions")
        return cls(gene_rows + region_rows, min(gene_release, region_release), gene_build)


def dosage_release(text: str) -> tuple[str | None, str | None]:
    """(date, genome version) from the comment lines of a ClinGen curation list."""
    head = "\n".join(line for line in text.splitlines()[:12] if line.startswith("#"))
    date = re.search(r"(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*,?\s*(\d{4})", head)
    iso = re.search(r"(20\d\d-\d\d-\d\d)", head)
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    build = "GRCh38" if re.search(r"GRCh38|hg38", head, re.I) else "GRCh37" if re.search(r"GRCh37|hg19", head, re.I) else None
    return (iso[1] if iso else f"{date[3]}-{months.index(date[2]) + 1:02d}-{int(date[1]):02d}" if date else None), build


def _dosage_table(path: Path, name_column: str, id_column: str, *, is_region: bool) -> tuple[list[DosageEntry], str, str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    release, build = dosage_release(text)
    if not release or not build:
        raise SourceError(f"{path.name} does not say its date and genome version")
    header, rows = None, []
    for line in text.splitlines():
        cells = line.split("\t")
        if line.startswith("#"):
            names = [c.strip().lstrip("#").strip() for c in cells]
            if name_column in names and "Genomic Location" in names:
                header = {n: i for i, n in enumerate(names)}
                missing = {"Haploinsufficiency Score", "Triplosensitivity Score", id_column} - set(header)
                if missing:
                    raise SourceError(f"{path.name} has no column {', '.join(sorted(missing))}")
            continue
        if not line.strip():
            continue
        if header is None:
            raise SourceError(f"{path.name} is not a ClinGen dosage curation list")

        def cell(column: str) -> str:
            index = header.get(column)
            return cells[index].strip() if index is not None and index < len(cells) else ""

        place = re.fullmatch(r"(?:chr)?(\w+):\s*(\d+)\s*-\s*(\d+)", cell("Genomic Location"))
        if place is None or chromosome_name(place[1]) not in PRIMARY:
            continue    # "tbd": ClinGen gives no position in this genome version
        rows.append(DosageEntry(
            chromosome_name(place[1]), int(place[2]), int(place[3]), name=cell(name_column), identifier=cell(id_column),
            is_region=is_region, evaluated=cell("Date Last Evaluated") or None,
            scores={LOSS: _dosage_score(cell("Haploinsufficiency Score"), path), GAIN: _dosage_score(cell("Triplosensitivity Score"), path)},
            diseases={LOSS: cell("Haploinsufficiency Disease ID") or None, GAIN: cell("Triplosensitivity Disease ID") or None}))
    if not rows:
        raise SourceError(f"{path.name} holds no curated entry with a position")
    return rows, release, build


def _dosage_score(value: str, path: Path) -> int | None:
    if value in {"", "Not yet evaluated", "-1"}:
        return None
    if not value.isdigit() or int(value) not in SCORE_TEXT:
        raise SourceError(f"{path.name} holds an unknown dosage score: {value!r}")
    return int(value)


# --- Population -------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class PopulationCnv(Interval):
    kind: str = LOSS
    identifier: str = ""
    frequency: float = 0.0
    count: int | None = None
    number: int | None = None
    homozygotes: int | None = None
    counts_people: bool = False      # multiallelic site: people with this change, not alleles


@dataclass(frozen=True)
class PopulationBreak:
    """A change of gnomAD without a change of the copy number."""
    identifier: str
    frequency: float
    count: int | None
    number: int | None


class PopulationMap:
    """gnomAD structural variants (sites VCF with its index), asked with bcftools."""

    FIELDS = ("%POS", "%INFO/END", "%ID", "%FILTER", "%INFO/SVTYPE", "%INFO/AC", "%INFO/AN", "%INFO/AF", "%INFO/N_HOMALT",
              "%INFO/CN_STATUS", "%INFO/CN_FREQ", "%INFO/CN_COUNT", "%INFO/CN_NUMBER")

    def __init__(self, path: str | Path, *, bcftools: str = "bcftools", minimum_frequency: float = 0.0, timeout: int = 600):
        self.path, self.bcftools, self.minimum_frequency, self.timeout = Path(path), bcftools, minimum_frequency, timeout
        if not self.path.is_file():
            raise SourceError(f"{self.path.name} is not on the server")
        self._prefix: str | None = None

    def _run(self, *arguments: str) -> str:
        done = subprocess.run([self.bcftools, *arguments], capture_output=True, text=True, timeout=self.timeout)
        if done.returncode:
            raise SourceError(f"{self.path.name} could not be read: {done.stderr.strip()[:300]}")
        return done.stdout

    def check(self) -> None:
        header = self._run("view", "-h", str(self.path))
        missing = [name for name in ("SVTYPE", "END", "AF", "AC", "AN", "CN_FREQ", "CN_STATUS") if f"##INFO=<ID={name}," not in header]
        if missing:
            raise SourceError(f"{self.path.name} is not a gnomAD structural-variant file: no {', '.join(missing)}")

    def _chromosome(self, chromosome: str) -> str:
        if self._prefix is None:
            names = {line.split("\t")[0] for line in self._run("index", "--stats", str(self.path)).splitlines()}
            self._prefix = "chr" if any(n.startswith("chr") for n in names) else ""
        return f"{self._prefix}{chromosome}"

    def overlapping(self, chromosome: str, start: int, end: int, kind: str) -> list[PopulationCnv]:
        wanted = "DEL" if kind == LOSS else "DUP"
        text = self._run("query", "-r", f"{self._chromosome(chromosome)}:{start}-{end}", "-i", f'INFO/SVTYPE="{wanted}" || INFO/SVTYPE="CNV"',
                         "-f", "\\t".join(self.FIELDS) + "\\n", str(self.path))
        found = [record for line in text.splitlines() if (record := _population_record(line.split("\t"), chromosome, kind)) is not None]
        return [r for r in found if r.frequency >= self.minimum_frequency and r.overlap(start, end)]


    def similar_break(self, types: set[str], chromosome: str, position: int, other_chromosome: str, other_position: int, *, within: int) -> PopulationBreak | None:
        """The most frequent change of these types whose two ends lie within ``within`` bases of the given ones."""
        chosen = " || ".join(f'INFO/SVTYPE="{t}"' for t in sorted(types))
        text = self._run("query", "-r", f"{self._chromosome(chromosome)}:{max(1, position - within)}-{position + within}", "-i", chosen, "-f",
                         "%POS\\t%ID\\t%INFO/SVTYPE\\t%INFO/END\\t%INFO/CHR2\\t%INFO/END2\\t%INFO/AC\\t%INFO/AN\\t%INFO/AF\\n", str(self.path))
        best = None
        for line in text.splitlines():
            start, identifier, kind, end, second, second_end, count, number, frequency = line.split("\t")
            place = (chromosome_name(second), second_end) if second not in {".", ""} and second_end not in {".", ""} else (chromosome, end)
            if abs(int(start) - position) > within or frequency in {".", ""} or (
                    kind != "INS" and (place[0] != other_chromosome or not place[1].isdigit() or abs(int(place[1]) - other_position) > within)):
                continue
            found = PopulationBreak(identifier, float(frequency), _whole(count), _whole(number))
            best = found if best is None or found.frequency > best.frequency else best
        return best


def _population_record(cells: list[str], chromosome: str, kind: str) -> PopulationCnv | None:
    position, end, identifier, filters, svtype, count, number, frequency, homozygotes, status, frequencies, counts, people = cells
    if filters not in {"PASS", ".", "MULTIALLELIC"} or not end.isdigit():
        return None
    place = (chromosome, int(position) + 1, int(end))
    if svtype != "CNV":
        if frequency in {".", ""}:
            return None
        return PopulationCnv(*place, kind=kind, identifier=identifier, frequency=float(frequency), count=_whole(count),
                             number=_whole(number), homozygotes=_whole(homozygotes))
    if status in {".", ""} or chromosome in {"X", "Y"}:
        return None     # normal copy number differs by sex: the file does not split it
    chosen = [i for i, copies in enumerate(status.split(",")) if (int(copies) < 2 if kind == LOSS else int(copies) > 2)]
    shares, numbers = frequencies.split(","), counts.split(",")
    if not chosen:
        return None
    return PopulationCnv(*place, kind=kind, identifier=identifier, frequency=sum(float(shares[i]) for i in chosen),
                         count=sum(int(numbers[i]) for i in chosen), number=_whole(people), counts_people=True,
                         homozygotes=int(numbers[status.split(",").index("0")]) if "0" in status.split(",") else 0)


def _whole(value: Any) -> int | None:
    return int(value) if str(value).isdigit() else None


@dataclass(frozen=True)
class CatalogEntry(Interval):
    """One record of a public catalog of copy numbers seen in other people."""

    kind: str = LOSS
    identifier: str = ""
    observed: int = 0          # people (or samples) in whom the record was seen
    studied: int = 0           # people the study looked at, when the file states it
    study: str = ""

    @property
    def frequency(self) -> float:
        return self.observed / self.studied if self.studied else 0.0


@dataclass(frozen=True)
class CnvCatalog:
    """A public catalog of copy numbers: the Database of Genomic Variants (DGV) or DECIPHER's population file.

    Both say the same kind of thing in different words: a region, whether copies were lost or gained, and in how many
    people it was seen. **SIRALOOM shows what a catalog holds; it does not score with it.** The ACMG/ClinGen standard
    (Riggs 2020, PMID 31690835) scores section 2 against ClinGen's curated regions and section 4O against a population
    frequency the laboratory can defend, and a catalog of heterogeneous studies is not that. A reviewer reads these
    counts the way they read a publication.

    DGV: the `GRCh38_hg38_variants_*.txt` table (Lappalainen 2013, PMID 23193291, MacDonald 2014, PMID 24174537), free
    to use with attribution. DECIPHER: the population copy-number file (Firth 2009, PMID 19344873), which needs a
    license agreement for commercial use: the laboratory's decision, never the software's.
    """

    name: str                                   # DGV or DECIPHER, as the laboratory installed it
    version: str
    by_chromosome: dict[str, tuple[CatalogEntry, ...]] = field(default_factory=dict)

    def overlapping(self, chromosome: str, start: int, end: int, *, kind: str | None = None,
                    share: float | None = None) -> tuple[CatalogEntry, ...]:
        """Records that cover at least `share` of the call and are at least `share` covered by it (both directions).

        Half of each is the convention public comparisons of structural variants use; it is not a published threshold,
        so it sits with every other limit in `backend/app/domain/laboratory_limits.py` as `cnv.catalog_overlap`, where
        the laboratory can see it and change it.
        """
        from backend.app.domain.laboratory_limits import default as limit

        share = limit("cnv.catalog_overlap") if share is None else share
        mine = end - start + 1
        found = []
        for entry in self.by_chromosome.get(str(chromosome).removeprefix("chr"), ()):
            if kind is not None and entry.kind != kind:
                continue
            shared = min(end, entry.end) - max(start, entry.start) + 1
            if shared > 0 and shared >= share * mine and shared >= share * (entry.end - entry.start + 1):
                found.append(entry)
        return tuple(found)

    def seen_in(self, chromosome: str, start: int, end: int, *, kind: str | None = None,
                share: float | None = None) -> dict | None:
        """What to show a reviewer: how many records match, in how many people, and the largest study behind them."""
        entries = self.overlapping(chromosome, start, end, kind=kind, share=share)
        if not entries:
            return None
        studied = max((e.studied for e in entries), default=0)
        observed = max((e.observed for e in entries), default=0)
        return {"catalog": self.name, "version": self.version, "records": len(entries), "people": observed,
                "studied": studied or None, "frequency": round(observed / studied, 5) if studied else None,
                "examples": [e.identifier for e in entries[:5] if e.identifier],
                "statement": (f"{self.name}: {len(entries)} record(s) covering this change, seen in up to {observed} "
                              + (f"of {studied} people" if studied else "people")
                              + ". A catalog of many studies is read like a publication, not as a frequency that scores.")}

    @classmethod
    def read_dgv(cls, path: str | Path, *, version: str = "") -> CnvCatalog:
        """The DGV variants table: tab separated, with a header naming `variantsubtype`, `chr`, `start`, `end`."""
        rows: dict[str, list[CatalogEntry]] = {}
        for row in _table(path, "DGV"):
            subtype = (row.get("variantsubtype") or row.get("varianttype") or "").strip().lower()
            kind = LOSS if "loss" in subtype or "deletion" in subtype else GAIN if (
                "gain" in subtype or "duplication" in subtype or "insertion" in subtype) else ""
            place, start, end = row.get("chr"), row.get("start"), row.get("end")
            if not kind or not place or not str(start).isdigit() or not str(end).isdigit():
                continue
            rows.setdefault(str(place).removeprefix("chr"), []).append(CatalogEntry(
                str(place).removeprefix("chr"), int(start), int(end), kind=kind,
                identifier=str(row.get("variantaccession") or "").strip(),
                observed=_whole(row.get("observedgains") if kind == GAIN else row.get("observedlosses")),
                studied=_whole(row.get("samplesize")), study=str(row.get("reference") or "").strip()))
        if not rows:
            raise SourceError("The DGV table holds no record that this reader understands")
        return cls("DGV", version or "as installed", {c: tuple(v) for c, v in rows.items()})

    @classmethod
    def read_decipher(cls, path: str | Path, *, version: str = "") -> CnvCatalog:
        """DECIPHER's population copy-number file: tab separated, with `#population_cnv_id`, `chr`, `start`, `end`,
        `deletion_observations`, `duplication_observations`, `observations`."""
        rows: dict[str, list[CatalogEntry]] = {}
        for row in _table(path, "DECIPHER"):
            place, start, end = row.get("chr") or row.get("chromosome"), row.get("start"), row.get("end")
            if not place or not str(start).isdigit() or not str(end).isdigit():
                continue
            studied = _whole(row.get("observations") or row.get("sample_size"))
            identifier = str(row.get("#population_cnv_id") or row.get("population_cnv_id") or "").strip()
            for kind, column in ((LOSS, "deletion_observations"), (GAIN, "duplication_observations")):
                observed = _whole(row.get(column))
                if observed:
                    rows.setdefault(str(place).removeprefix("chr"), []).append(CatalogEntry(
                        str(place).removeprefix("chr"), int(start), int(end), kind=kind, identifier=identifier,
                        observed=observed, studied=studied, study="DECIPHER population"))
        if not rows:
            raise SourceError("The DECIPHER population file holds no record that this reader understands")
        return cls("DECIPHER", version or "as installed", {c: tuple(v) for c, v in rows.items()})


def _whole(value) -> int:
    text = str(value or "").strip()
    return int(text) if text.isdigit() else 0


def _table(path: str | Path, what: str):
    """Rows of a tab-separated public table, with lowercase column names. Reads a plain or gzipped file."""
    import csv as _csv
    import gzip as _gzip
    import io as _io

    file = Path(path)
    if not file.is_file():
        raise SourceError(f"The {what} file is not on the server: {path}")
    try:
        opener = _gzip.open(file, "rt", encoding="utf-8", errors="replace") if file.suffix == ".gz" \
            else file.open("rt", encoding="utf-8", errors="replace")
        with opener as handle:
            text = handle.read()
    except (OSError, EOFError) as exc:
        raise SourceError(f"The {what} file cannot be read: {exc}") from exc
    reader = _csv.DictReader(_io.StringIO(text), delimiter="\t")
    for row in reader:
        yield {str(k or "").strip().lower(): v for k, v in row.items()}
