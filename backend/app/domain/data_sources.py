"""The reference data a laboratory can install, how its files are recognized, and how a file becomes a registration.

The registry (resources, staging, qualification, approval) needs an exact contract for every source. A laboratory
should not write that contract by hand: it copies the publisher's file to the server's references folder, picks it on
the screen, and this module reads the release from the file and writes the contract.
"""
from __future__ import annotations

import gzip
import hashlib
import importlib
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MAX_DEPTH = 5
MAX_ENTRIES = 20_000
OWN_POPULATION_HOME = "https://laboratory.invalid/own-population-frequencies"   # no publisher: the file is made by the laboratory
CSPEC_SCHEMA = "siraloom.clingen-cspec-registry-snapshot.v1"
NCBI_FASTA = "GCA_000001405.15_GRCh38_full_plus_hs38d1_analysis_set.fna.gz"
GNOMAD_DATASETS = {"JOINT": "_joint", "EXOMES": "", "GENOMES": ""}
# name -> (file keys, licence the laboratory must hold)
PREDICTOR_FILES = {
    "REVEL": {"file": re.compile(r"revel.*grch38.*\.tsv\.gz$", re.I)},
    "AlphaMissense": {"file": re.compile(r"alphamissense_hg38\.tsv\.gz$", re.I)},
    "SpliceAI": {"snv": re.compile(r"spliceai_scores.*snv.*hg38.*\.vcf\.gz$", re.I),
                 "indel": re.compile(r"spliceai_scores.*indel.*hg38.*\.vcf\.gz$", re.I)},
    "CADD": {"snv": re.compile(r"(whole_genome_snvs|cadd.*snv).*\.tsv\.gz$", re.I),
             "indels": re.compile(r"(gnomad.*indel|cadd.*indel).*\.tsv\.gz$", re.I)},
}
GNOMAD_MT_FILE = re.compile(r"gnomad\.genomes\.v(\d+(?:\.\d+)*)\.sites\.chrM\.vcf\.b?gz$", re.IGNORECASE)
GNOMAD_SV_FILE = re.compile(r"gnomad\.v(\d+(?:\.\d+)*)\.sv\..*sites.*\.vcf\.b?gz$", re.I)
# REVEL too: free for non-commercial use, a commercial laboratory needs the permission of its authors.
LICENSED_PREDICTORS = frozenset({"SpliceAI", "CADD", "REVEL"})
PREDICTOR_HINTS = {   # name -> (files to put in the folder, where they come from)
    "AlphaMissense": ("AlphaMissense_hg38.tsv.gz + .tbi", "https://storage.googleapis.com/dm_alphamissense/AlphaMissense_hg38.tsv.gz"),
    "REVEL": ("new_tabbed_revel_grch38.tsv.gz + .tbi", "https://sites.google.com/site/revelgenomics/downloads"),
    "SpliceAI": ("spliceai_scores.raw.snv.hg38.vcf.gz, spliceai_scores.raw.indel.hg38.vcf.gz + .tbi", "https://basespace.illumina.com/s/otSPW8hnhaZR"),
    "CADD": ("whole_genome_SNVs.tsv.gz, gnomad.genomes.r4.0.indel.tsv.gz + .tbi", "https://cadd.gs.washington.edu/download"),
}


class DataSourceError(ValueError):
    """The file cannot be used; the message is shown to the laboratory."""


@dataclass(frozen=True)
class DataSource:
    key: str
    provider: str
    resource_type: str
    name: str
    publisher: str
    home: str
    download: str
    file_hint: str
    need: str  # REQUIRED | RECOMMENDED | OPTIONAL
    pattern: re.Pattern | None
    execution_version: str
    dataset: str
    genome_build: str | None = None
    licensed: bool = False
    licence_url: str | None = None
    terms: str | None = None
    indexed: bool = False


SOURCES: tuple[DataSource, ...] = (
    DataSource("reference", "SIRALOOM_REFERENCE", "REFERENCE_PACKAGE", "GRCh38 NCBI analysis set (full_plus_hs38d1)", "NCBI",
               "https://www.ncbi.nlm.nih.gov/genome/",
               "https://ftp.ncbi.nlm.nih.gov/genomes/all/GCA/000/001/405/GCA_000001405.15_GRCh38/seqs_for_alignment_pipelines.ucsc_ids/" + NCBI_FASTA,
               NCBI_FASTA + " + md5checksums.txt", "REQUIRED", re.compile(re.escape(NCBI_FASTA) + "$"), "", "", "GRCh38"),
    DataSource("vep", "VEP", "ANNOTATION_ENGINE", "Ensembl VEP GRCh38", "Ensembl",
               "https://www.ensembl.org/info/docs/tools/vep/",
               "https://ftp.ensembl.org/pub/release-116/variation/indexed_vep_cache/homo_sapiens_vep_116_GRCh38.tar.gz",
               "homo_sapiens_vep_116_GRCh38.tar.gz", "REQUIRED",
               re.compile(r"homo_sapiens(?:_merged|_refseq)?_vep_(\d+)_GRCh38.*\.tar\.gz$"), "", "Ensembl VEP cache", "GRCh38"),
    DataSource("gnomad", "gnomad-local-tabix", "POPULATION", "gnomAD", "Broad Institute gnomAD",
               "https://gnomad.broadinstitute.org/", "https://gnomad.broadinstitute.org/downloads",
               "gnomad.exomes.v4.1….vcf.gz + .tbi", "REQUIRED", re.compile(r".*\.vcf\.b?gz$", re.I), "vcf-tabix", "gnomAD", "GRCh38", indexed=True),
    DataSource("lab_population", "INTERNAL_LAB_POPULATION", "POPULATION_SECONDARY", "Own population frequencies", "Your laboratory",
               OWN_POPULATION_HOME, OWN_POPULATION_HOME, "my-population.vcf.gz + .tbi (AC and AN, or AF; no patient columns)", "OPTIONAL", re.compile(r".*\.vcf\.b?gz$", re.I), "",
               "Own population frequencies", "GRCh38", indexed=True),
    DataSource("clingen_rules", "CLINGEN", "ACMG_RULE_SPECIFICATION", "ClinGen expert-panel specifications", "ClinGen",
               "https://cspec.clinicalgenome.org/", "https://cspec.clinicalgenome.org/cspec/", "", "REQUIRED",
               re.compile(r".*cspec.*\.json$", re.I), "", "ClinGen CSpec registry snapshot", "GRCh38"),
    DataSource("clinvar", "NCBI ClinVar", "EVIDENCE", "NCBI ClinVar VCV XML", "NCBI ClinVar",
               "https://www.ncbi.nlm.nih.gov/clinvar/", "https://ftp.ncbi.nlm.nih.gov/pub/clinvar/xml/",
               "ClinVarVCVRelease_YYYY-MM.xml.gz + .md5", "RECOMMENDED",
               re.compile(r"ClinVarVCVRelease_(\d{4}-\d{2}(?:-?\d{2})?|00-latest)\.xml\.gz$"), "release-xml-v1", "ClinVar VCV XML", "GRCh38"),
    DataSource("hpo", "HPO", "PHENOTYPE_ONTOLOGY", "Human Phenotype Ontology", "Human Phenotype Ontology",
               "https://hpo.jax.org/", "https://github.com/obophenotype/human-phenotype-ontology/releases", "hp.obo", "RECOMMENDED",
               re.compile(r".*\.obo$"), "OBO", "HPO"),
    DataSource("hpoa", "HPOA", "DISEASE_PHENOTYPE_ASSOCIATION", "HPO disease annotations", "Human Phenotype Ontology",
               "https://hpo.jax.org/data/annotations", "https://github.com/obophenotype/human-phenotype-ontology/releases",
               "phenotype.hpoa + genes_to_disease.txt", "RECOMMENDED", re.compile(r".*\.hpoa(\.gz)?$"), "HPOA_TSV", "HPOA",
               licence_url="https://hpo.jax.org/license", terms="HPO license (hpo.jax.org/license)"),
    DataSource("clingen_validity", "ClinGen Gene-Disease Validity", "EVIDENCE", "ClinGen Gene-Disease Validity", "ClinGen",
               "https://search.clinicalgenome.org/kb/gene-validity", "https://search.clinicalgenome.org/kb/gene-validity/download",
               "Clingen-Gene-Disease-Summary-….csv", "RECOMMENDED", re.compile(r".*\.csv$", re.I), "GeneValidity",
               "ClinGen Gene-Disease Validity"),
    DataSource("omim", "OMIM", "GENE_DISEASE", "OMIM genemap2", "Johns Hopkins University (OMIM)", "https://omim.org/",
               "https://omim.org/downloads", "genemap2.txt", "OPTIONAL", re.compile(r"genemap2.*\.txt$", re.I), "genemap2",
               "OMIM genemap2.txt", licensed=True, licence_url="https://omim.org/help/agreement"),
    DataSource("hgmd", "HGMD", "LITERATURE_VARIANT_DATABASE", "HGMD Professional", "QIAGEN Digital Insights (HGMD)",
               "https://www.hgmd.cf.ac.uk/", "https://my.qiagendigitalinsights.com/", "hgmd_pro_….vcf.gz + .tbi", "OPTIONAL",
               re.compile(r"hgmd.*\.vcf\.b?gz$", re.I), "professional-vcf", "HGMD Professional VCF", "GRCh38",
               licensed=True, licence_url="https://digitalinsights.qiagen.com/", indexed=True),
    DataSource("exomiser", "EXOMISER", "PHENOTYPE_PRIORITISATION", "Exomiser", "Monarch Initiative (Exomiser)",
               "https://github.com/exomiser/Exomiser", "https://github.com/exomiser/Exomiser/releases",
               "exomiser-cli-….jar + data folders (…_hg38, …_phenotype)", "OPTIONAL", re.compile(r"exomiser-cli-([\d.]+)\.jar$"), "",
               "Exomiser data", "GRCh38"),
    DataSource("mane", "MANE", "GENE_MODEL", "MANE gene list", "NCBI and EMBL-EBI (MANE)", "https://www.ncbi.nlm.nih.gov/refseq/MANE/",
               "https://ftp.ncbi.nlm.nih.gov/refseq/MANE/MANE_human/current/", "MANE.GRCh38.v….ensembl_genomic.gtf.gz", "OPTIONAL",
               re.compile(r"MANE\.GRCh38\.v(\d+\.\d+)\.(?:ensembl|refseq)_genomic\.gtf\.gz$"), "gtf-v1", "MANE Select", "GRCh38"),
    DataSource("clingen_dosage", "CLINGEN_DOSAGE", "DOSAGE_SENSITIVITY", "ClinGen dosage sensitivity", "ClinGen",
               "https://search.clinicalgenome.org/kb/gene-dosage", "https://ftp.clinicalgenome.org/",
               "ClinGen_gene_curation_list_GRCh38.tsv + ClinGen_region_curation_list_GRCh38.tsv", "OPTIONAL",
               re.compile(r"ClinGen_gene_curation_list_GRCh38.*\.tsv$", re.I), "curation-list-v1", "ClinGen Dosage Sensitivity", "GRCh38"),
    DataSource("gnomad_sv", "GNOMAD_SV", "STRUCTURAL_POPULATION", "gnomAD structural variants", "Broad Institute gnomAD",
               "https://gnomad.broadinstitute.org/", "https://gnomad.broadinstitute.org/downloads", "gnomad.v4.1.sv.sites.vcf.gz + .tbi", "OPTIONAL",
               GNOMAD_SV_FILE, "sv-sites-vcf", "gnomAD SV", "GRCh38", indexed=True),
    DataSource("gnomad_mt", "GNOMAD_MT", "MITOCHONDRIAL_POPULATION", "gnomAD mitochondrial variants", "Broad Institute gnomAD",
               "https://gnomad.broadinstitute.org/", "https://gnomad.broadinstitute.org/downloads#v3-mitochondrial-dna", "gnomad.genomes.v3.1.sites.chrM.vcf.bgz", "OPTIONAL",
               GNOMAD_MT_FILE, "chrM-sites-vcf", "gnomAD mtDNA", "GRCh38"),
)
BY_KEY = {s.key: s for s in SOURCES}


def delivered_script(name: str):
    """A preparation script delivered with SIRALOOM (folder ``scripts``), also when the worker was started elsewhere."""
    root = str(Path(__file__).resolve().parents[3])
    if root not in sys.path:
        sys.path.append(root)
    return importlib.import_module(f"scripts.{name}")


@dataclass
class Listing:
    """One walk of the references folders, shared by all sources."""
    files: list[Path] = field(default_factory=list)
    dirs: list[Path] = field(default_factory=list)
    truncated: bool = False


def scan(roots: list[Path], *, exclude: list[Path] = ()) -> Listing:
    out, seen = Listing(), 0
    skip = {p.resolve() for p in exclude}
    for root in roots:
        if not root.is_dir() or root.resolve() in skip:
            continue
        for base, dirs, files in os.walk(root):
            here = Path(base)
            depth = len(here.relative_to(root).parts)
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and (here / d).resolve() not in skip)
            out.dirs += [here / d for d in dirs]
            # An unpacked VEP cache or Exomiser release holds thousands of files that are never picked one by one.
            dirs[:] = [] if depth >= MAX_DEPTH else [d for d in dirs if not re.search(r"^\d+_GRCh3\d$|_hg38$|_hg19$|_phenotype$", d)]
            for name in sorted(files):
                seen += 1
                if seen > MAX_ENTRIES:
                    out.truncated = True
                    return out
                out.files.append(here / name)
    return out


def _head(path: Path, size: int = 65536) -> str:
    try:
        with (gzip.open(path, "rb") if path.name.endswith(("gz",)) else path.open("rb")) as handle:
            return handle.read(size).decode("utf-8", "replace")
    except (OSError, EOFError):
        return ""


def _index(path: Path) -> bool:
    return any(Path(f"{path}{s}").is_file() for s in (".tbi", ".csi"))


def read_release(source: DataSource, path: Path, text: str | None = None) -> str | None:
    """The release as the file itself (or its published name) states it; None when this is not such a file."""
    text = _head(path) if text is None else text
    if source.key == "hpo":
        found = re.search(r"^data-version: (?:hp/)?releases/(\d{4}-\d{2}-\d{2})", text, re.M)
    elif source.key == "hpoa":
        found = re.search(r"^#version: (\d{4}-\d{2}-\d{2})", text, re.M)
    elif source.key == "omim":
        found = re.search(r"^# Generated: (\d{4}-\d{2}-\d{2})", text, re.M)
    elif source.key == "clingen_validity":
        if "GENE DISEASE VALIDITY" not in text[:2000].upper():
            return None
        found = re.search(r"FILE CREATED: (\d{4}-\d{2}-\d{2})", text)
    elif source.key == "hgmd":
        found = re.search(r"(20\d{2}[._]\d)", path.name)
        return found[1].replace("_", ".") if found else ""
    elif source.key == "gnomad":
        if "gnomad" not in path.name.lower() and "gnomad" not in text[:20000].lower() and not re.search(r"ID=(AF_joint|AF_grpmax)", text):
            return None
        found = re.search(r"v(\d\.\d(?:\.\d)?)", path.name) or re.search(r"gnomad[^\n]{0,80}?v?(\d\.\d(?:\.\d)?)", text, re.I)
        return found[1] if found else ""
    elif source.key == "lab_population":
        return "" if own_population_fields(path, text) else None
    elif source.key == "clingen_rules":
        return "" if CSPEC_SCHEMA in text else None
    elif source.key == "clingen_dosage":
        from backend.app.cnv.sources import dosage_release

        return dosage_release(text)[0]
    else:
        found = source.pattern.match(path.name) if source.pattern and source.pattern.groups else None
        if not found and source.key != "reference":
            return None
        return found[1] if found else "GCA_000001405.15"
    return found[1] if found else ("" if source.key in {"omim", "clingen_validity"} else None)


def own_population_fields(path: Path, text: str) -> dict[str, str]:
    """The frequency columns of a population file of the laboratory; empty for every other VCF.

    A patient's file has allele counts too, but also genotype columns: those are never offered here.
    """
    columns = re.search(r"^#CHROM.*$", text, re.M)
    if not columns or len(columns[0].split("\t")) > 8 or "gnomad" in path.name.lower() or "hgmd" in path.name.lower():
        return {}
    known = {name.lower(): name for name in re.findall(r"^##INFO=<ID=([^,>]+)", text, re.M)}
    if any(name.startswith("gnomad") or name in {"af_joint", "af_grpmax"} for name in known):
        return {}
    fields = {"AC": known.get("ac"), "AN": known.get("an"), "AF": known.get("af"),
              "HOM_ALT": next((known[n] for n in ("nhomalt", "ac_hom", "hom", "hom_alt", "homalt") if n in known), None)}
    # A frequency without the number of people behind it proves nothing, so AN is needed.
    return {k: v for k, v in fields.items() if v} if fields["AN"] and (fields["AC"] or fields["AF"]) else {}


def _same_genome(path: Path, cache: Path) -> int:
    """Compares the reference bases of up to 500 rows with GRCh38. A file of GRCh37 would silently match nothing, or the wrong variant."""
    fasta = next((f for f in sorted((cache / "SIRALOOM_REFERENCE").glob("*/sequences/*.fa")) if Path(f"{f}.fai").is_file()), None)
    tabix, samtools = shutil.which("tabix"), shutil.which("samtools")
    if fasta is None or not tabix or not samtools:
        raise DataSourceError("Install the reference genome first: the bases of this file are compared with it.")
    names = subprocess.run([tabix, "-l", str(path)], capture_output=True, text=True).stdout.split()
    rows: list[tuple[str, int, str]] = []
    for name in names:
        bare = name.removeprefix("chr")
        if not re.fullmatch(r"\d{1,2}|X|Y", bare):
            continue
        with subprocess.Popen([tabix, str(path), name], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as reader:
            for line in itertools.islice(reader.stdout, 0, 2000, 20):
                f = line.split("\t", 4)
                if len(f) == 5 and f[1].isdigit() and re.fullmatch(r"[ACGTacgt]{1,50}", f[3]):
                    rows.append((f"chr{bare}", int(f[1]), f[3].upper()))
            reader.kill()
    if not rows:
        raise DataSourceError("No readable row with a chromosome 1 to 22, X or Y was found in this file.")
    rows = rows[::max(1, len(rows) // 500)][:500]
    asked = subprocess.run([samtools, "faidx", str(fasta), *[f"{c}:{p}-{p + len(r) - 1}" for c, p, r in rows]], capture_output=True, text=True)
    bases = ["".join(part.split("\n")[1:]).upper() for part in asked.stdout.split(">")[1:]]
    if asked.returncode or len(bases) != len(rows):
        raise DataSourceError("The positions of this file do not exist in GRCh38. It was probably made with another genome version.")
    wrong = sum(base != row[2] for base, row in zip(bases, rows, strict=True))
    if wrong > len(rows) * 0.02:
        raise DataSourceError(f"{wrong} of {len(rows)} compared rows do not have the reference base of GRCh38. The file was probably made with another "
                              "genome version (GRCh37). Convert it to GRCh38 first.")
    return len(rows)


def gnomad_dataset(path: Path, text: str) -> str:
    if re.search(r"ID=AF_joint\b", text):
        return "JOINT"
    return "GENOMES" if "genomes" in path.name.lower() else "EXOMES"


def find_files(source: DataSource, listing: Listing) -> list[dict[str, Any]]:
    out = []
    for path in listing.files:
        if not source.pattern or not source.pattern.match(path.name):
            continue
        text = _head(path) if source.key not in {"vep", "clinvar", "exomiser", "reference"} else ""
        release = read_release(source, path, text)
        if release is None or (source.key == "gnomad" and ("hgmd" in path.name.lower() or GNOMAD_SV_FILE.match(path.name) or GNOMAD_MT_FILE.match(path.name))):
            continue
        item = {"path": str(path), "file": path.name, "release": release or None, "size_bytes": path.stat().st_size, "problem": None}
        if source.indexed and not _index(path):
            item["problem"] = "INDEX_MISSING"
        if source.key == "gnomad":
            item["dataset"] = gnomad_dataset(path, text)
        if source.key == "exomiser" and not exomiser_parts(path, listing):
            item["problem"] = "EXOMISER_PARTS_MISSING"
        if source.key == "clingen_dosage" and region_list(path, listing) is None:
            item["problem"] = "REGION_LIST_MISSING"
        out.append(item)
    if source.key == "gnomad":
        out = _join_chromosomes(out)
    return sorted(out, key=lambda i: (i["release"] or "", i["file"]), reverse=True)


_ONE_CHROMOSOME = re.compile(r"^(?P<set>.+?)\.(?P<chromosome>chr(?:[1-9]|1\d|2[0-2]|X|Y|M))\.(?P<end>vcf\.b?gz)$")


def chromosome_set(path: Path, files: list[Path]) -> dict[str, Path]:
    """gnomAD publishes one file for each chromosome. All files of the same set and folder, by chromosome."""
    own = _ONE_CHROMOSOME.match(path.name)
    if not own:
        return {}
    found = {}
    for other in files:
        match = _ONE_CHROMOSOME.match(other.name)
        if match and other.parent == path.parent and (match["set"], match["end"]) == (own["set"], own["end"]):
            found[match["chromosome"]] = other
    order = [f"chr{c}" for c in [*range(1, 23), "X", "Y", "M"]]
    return {c: found[c] for c in order if c in found}


def _join_chromosomes(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Show the files of one set as one choice."""
    paths, out, done = [Path(i["path"]) for i in items], [], set()
    for item in items:
        members = chromosome_set(Path(item["path"]), paths)
        if len(members) < 2:
            out.append(item)
            continue
        first = str(next(iter(members.values())))
        if first in done:
            continue
        done.add(first)
        rows = [i for i in items if i["path"] in {str(p) for p in members.values()}]
        out.append({**item, "path": first, "file": f"{_ONE_CHROMOSOME.match(Path(first).name)['set']} ({len(members)} chromosomes)",
                    "size_bytes": sum(r["size_bytes"] for r in rows), "problem": next((r["problem"] for r in rows if r["problem"]), None)})
    return out


def find_predictors(listing: Listing, everything: bool = False) -> list[dict[str, Any]]:
    """Score files that the annotation tool can read together with the VEP cache."""
    out = []
    for name, files in PREDICTOR_FILES.items():
        found = {key: next((p for p in listing.files if rx.search(p.name)), None) for key, rx in files.items()}
        if not any(found.values()):
            if everything:
                out.append({"name": name, "licensed": name in LICENSED_PREDICTORS, "problem": "NOT_FOUND", "files": {}})
            continue
        missing = [k for k, p in found.items() if p is None]
        problem = "FILE_MISSING" if missing else ("INDEX_MISSING" if any(not _index(p) for p in found.values()) else None)
        out.append({"name": name, "licensed": name in LICENSED_PREDICTORS, "problem": problem,
                    "files": {k: str(p) for k, p in found.items() if p}})
    return out


# Exomiser runs on the worker, whose image has Java; the API that looks for the files has none.
WORKER_JAVA = "/usr/bin/java"


def exomiser_parts(jar: Path, listing: Listing) -> dict[str, str] | None:
    releases = {}
    for folder in listing.dirs:
        found = re.fullmatch(r"(\d{4})_(hg38|phenotype)", folder.name)
        if found:
            releases.setdefault((str(folder.parent), found[1]), set()).add(found[2])
    complete = sorted((k for k, v in releases.items() if v == {"hg38", "phenotype"}), key=lambda k: k[1])
    java = next((str(d / "bin/java") for d in listing.dirs if (d / "bin/java").is_file()), None) or shutil.which("java") or WORKER_JAVA
    return {"data_directory": complete[-1][0], "release": complete[-1][1], "java": java} if complete else None


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def digests(path: Path) -> tuple[str, str]:
    sha, md5 = hashlib.sha256(), hashlib.md5(usedforsecurity=False)
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            sha.update(block)
            md5.update(block)
    return sha.hexdigest(), md5.hexdigest()


_BGZF_END = bytes.fromhex("1f8b08040000000000ff0600424302001b0003000000000000000000")


def cut_off(path: Path) -> bool:
    """A bgzip file ends with a fixed empty block; without it the copy or download stopped before the end."""
    if not re.search(r"\.b?gz$", path.name) or not _index(path):
        return False
    with path.open("rb") as handle:
        handle.seek(max(0, path.stat().st_size - len(_BGZF_END)))
        return handle.read() != _BGZF_END


def published_md5(path: Path) -> str | None:
    note = Path(f"{path}.md5")
    found = re.search(r"\b([0-9a-fA-F]{32})\b", note.read_text(errors="replace")) if note.is_file() else None
    return found[1].lower() if found else None


def _segment(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("._") or "file"


def registration(source: DataSource, path: Path, *, cache: Path, release: str, licence: str | None = None,
                 toolchain: dict[str, Any] | None = None, version: str | None = None, dataset: str | None = None, execution_version: str | None = None,
                 extra_derivation: dict[str, Any] | None = None, extra_metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    """The payload of POST /resources for one publisher file."""
    if not release:
        raise DataSourceError("The release of this file could not be read. Enter it.")
    if source.licensed and not (licence or "").strip():
        raise DataSourceError(f"{source.name} may only be used with a license. Enter the license reference.")
    version = version or release
    sha, md5 = digests(path)
    expected = published_md5(path)
    if expected and expected != md5:
        raise DataSourceError("The file does not match the publisher's checksum (.md5). It is damaged or incomplete; download it again.")
    location = str(cache / _segment(source.provider) / _segment(f"{version}-{sha[:12]}") / path.name)
    contract: dict[str, Any] = {
        "publisher": source.publisher, "canonical_source_url": source.home, "artifact_url": source.download,
        "release_identity": version, "access_mode": "LICENSE_REQUIRED" if source.licensed else "LOCAL_ONLY",
        "license_status": "VERIFIED" if source.licensed else "NOT_REQUIRED", "authority_evidence_url": source.home,
        **({"license_url": source.licence_url} if source.licence_url else {}),
    }
    if expected:
        contract |= {"checksum_status": "PUBLISHED_AND_VERIFIED",
                     "published_checksum": {"algorithm": "MD5", "value": expected, "file": f"{path.name}.md5"}}
    else:
        contract |= {"checksum_status": "LABORATORY_DERIVED", "derivation": {
            "parent_release": f"{source.name} {release}", "parent_artifacts": [{"url": source.download}],
            "method": "publisher file placed on the server by the laboratory; the publisher gives no checksum next to it, "
                      "so its SHA-256 was calculated at installation",
            "tools": {"siraloom": "data source setup"}, "derived_sha256": sha, "scope": path.name, **(extra_derivation or {})}}
    return {
        "name": source.name, "provider": source.provider, "resource_type": source.resource_type, "version": version,
        "genome_build": source.genome_build, "access_method": "LOCAL", "checksum": sha, "location": location, "status": "CANDIDATE",
        "license_text": (licence or "").strip() or source.terms,
        **({"population_definition": f"{dataset or source.dataset} {release}"} if source.key == "gnomad" else {}),
        "metadata": {"source_contract": contract, **(extra_metadata or {}), "execution": {
            "provider_id": source.provider, "provider_version": execution_version or source.execution_version or release,
            "access_method": "LOCAL", "location": location, "dataset": dataset or source.dataset,
            **({"toolchain": toolchain} if toolchain else {})}},
    }


def region_list(genes: Path, listing: Listing) -> Path | None:
    """ClinGen's list of regions that belongs to a list of genes: in the same folder."""
    return next((p for p in listing.files if p.parent == genes.parent and re.match(r"ClinGen_region_curation_list_GRCh38.*\.tsv$", p.name, re.I)), None)


def _keep(file: Path, folder: Path) -> Path:
    """A second file of a source, kept unchanged beside it in the laboratory's own resource folder."""
    kept = folder / file.name
    if not kept.is_file():
        kept.parent.mkdir(parents=True, exist_ok=True)
        partial = kept.with_suffix(".partial")
        shutil.copyfile(file, partial)
        partial.replace(kept)
    return kept


def build(source: DataSource, path: Path, *, cache: Path, listing: Listing, release: str | None = None, licence: str | None = None,
          predictors: list[str] = (), predictor_licences: dict[str, str] | None = None, progress=lambda _s: None) -> dict[str, Any]:
    """Everything a source needs besides its file; runs in the worker because it reads and unpacks large files."""
    if cut_off(path):
        raise DataSourceError(f"{path.name} is cut off: its end is missing. Copy or download it again.")
    text = "" if source.key in {"vep", "clinvar", "exomiser", "reference"} else _head(path)
    release = (read_release(source, path, text) or "").strip() or (release or "").strip()
    common: dict[str, Any] = {"cache": cache, "release": release, "licence": licence}
    if source.key == "hpo":
        return registration(source, path, **common, dataset=release, toolchain={"sha256": sha256(path), "release": release})
    if source.key == "hpoa":
        ontology = re.search(r"^#hpo-version:.*?(\d{4}-\d{2}-\d{2})", text, re.M)
        if not ontology:
            raise DataSourceError("The file does not say which HPO release it belongs to.")
        genes = next((p for p in listing.files if p.name == "genes_to_disease.txt" and p.parent == path.parent), None) \
            or next((p for p in listing.files if p.name == "genes_to_disease.txt"), None)
        if genes is None:
            raise DataSourceError("genes_to_disease.txt was not found. It is published next to phenotype.hpoa and says which gene causes "
                                  "which disease; without it the disease annotations cannot be used for a gene. Copy it to the same folder.")
        kept = _keep(genes, cache / "HPOA" / _segment(f"{release}-genes-{sha256(genes)[:12]}"))
        return registration(source, path, **common, dataset=release, toolchain={
            "sha256": sha256(path), "release": release, "hpo_release": ontology[1],
            "gene_list": str(kept), "gene_list_sha256": sha256(kept)})
    if source.key in {"mane", "gnomad_mt"}:
        return registration(source, path, **common, toolchain={"sha256": sha256(path)})
    if source.key == "clingen_dosage":
        regions = region_list(path, listing)
        if regions is None:
            raise DataSourceError("ClinGen_region_curation_list_GRCh38.tsv was not found. ClinGen publishes it next to the gene list; many known "
                                  "deletions and duplications are named only there. Copy it to the same folder.")
        kept = _keep(regions, cache / source.provider / _segment(f"{release}-regions-{sha256(regions)[:12]}"))
        return registration(source, path, **common, toolchain={"sha256": sha256(path), "region_list": str(kept), "region_list_sha256": sha256(kept)})
    if source.key == "clingen_validity":
        return registration(source, path, **common, toolchain={"delimiter": ","})
    if source.key == "clingen_rules":
        common["release"] = release or sha256(path)[:12]
        return registration(source, path, **common, extra_metadata={"selection_mode": "PER_GENE_VALIDATED_SPECIFICATIONS"})
    if source.key == "hgmd":
        tabix = shutil.which("tabix")
        return registration(source, path, **common, toolchain={"tabix_executable": tabix} if tabix else None)
    if source.key == "lab_population":
        fields = own_population_fields(path, text)
        if not fields:
            raise DataSourceError("This file has no allele number (AN) with an allele count (AC) or frequency (AF), or it holds genotype columns "
                                  "of single people. Only a file with totals can be used.")
        progress("CHECKING_FILES")
        checked = _same_genome(path, cache)
        return registration(source, path, **common, execution_version=release, extra_derivation={
            "method": "population file made and supplied by the laboratory; its SHA-256 was calculated at installation",
            "reference_bases_compared": checked}, toolchain={
            "info_fields": fields, "contig_policy": "CHR_PREFIX", "population_code": "OWN_POPULATION", "population_label": f"Own population ({release})"})
    if source.key == "gnomad":
        kind = gnomad_dataset(path, text)
        dataset = f"gnomAD v{release} {kind.lower()}"
        tools: dict[str, Any] = {"field_suffix": GNOMAD_DATASETS[kind]}
        derivation: dict[str, Any] = {}
        table = next((p for p in listing.files if "allele_number" in p.name and p.name.endswith((".tsv.gz", ".tsv.bgz"))
                      and kind.lower() in p.name and release in p.name and _index(p)), None)
        if table and kind != "JOINT":
            progress("CHECKING_FILES")
            tools |= {"allele_number_sites": str(table), "allele_number_sites_dataset": dataset,
                      "frequency_vcf_scope": "COMPLETE_WITHIN_ALLELE_NUMBER_REGIONS"}
            derivation["allele_number_sites_sha256"] = sha256(table)
        members = chromosome_set(path, listing.files)
        if len(members) > 1:
            progress("CHECKING_FILES")
            for file in members.values():
                if not _index(file):
                    raise DataSourceError(f"{file.name} has no index (.tbi).")
                if cut_off(file):
                    raise DataSourceError(f"{file.name} is cut off: its end is missing. Copy or download it again.")
            tools |= {"chromosome_files": {c: str(p) for c, p in members.items()},
                      "chromosome_files_sha256": {c: sha256(p) for c, p in members.items()}}
        return registration(source, path, **common, dataset=dataset, toolchain=tools, extra_derivation=derivation)
    if source.key == "exomiser":
        parts = exomiser_parts(path, listing)
        if not parts:
            raise DataSourceError("The Exomiser data folders (…_hg38 and …_phenotype) or Java were not found next to it.")
        common["release"] = f"{release}-{parts['release']}"
        return registration(source, path, **common, dataset=f"Exomiser data {parts['release']}", execution_version=release, toolchain={
            "java_binary": parts["java"], "jar": str(path), "jar_sha256": sha256(path), "data_directory": parts["data_directory"],
            "exomiser_version": release, "genome_data_version": parts["release"], "phenotype_data_version": parts["release"],
            "assembly": "GRCh38", "max_heap": "12g"})
    if source.key == "vep":
        return registration(source, path, **common, version="+".join([release, *predictors]), execution_version=release, toolchain=_vep_toolchain(
            path, release, cache, listing, list(predictors), predictor_licences or {}, progress))
    return registration(source, path, **common)


def vep_program() -> Path | None:
    found = next((p for p in ("/opt/vep/bin/vep", "/usr/local/bin/vep") if Path(p).is_file()), None) or shutil.which("vep")
    return Path(found) if found else None


def _unpack(archive: Path, target: Path, wanted: str) -> None:
    """Unpack into a new folder and rename it when complete, so an interrupted unpacking is never used."""
    partial = target.with_name(target.name + ".partial")
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir(parents=True)
    needed = archive.stat().st_size * 2
    if shutil.disk_usage(partial).free < needed:
        raise DataSourceError(f"Not enough free disk space to unpack the annotation cache (about {needed // 2**30 + 1} GB needed).")
    with tarfile.open(archive, "r:gz") as tar:
        tar.extractall(partial, filter="data")
    if not (partial / wanted).is_dir():
        raise DataSourceError(f"The archive does not contain {wanted}.")
    partial.replace(target)


def _vep_toolchain(archive: Path, release: str, cache: Path, listing: Listing, predictors: list[str],
                   licences: dict[str, str], progress) -> dict[str, Any]:
    program = vep_program()
    if program is None:
        raise DataSourceError("The annotation program (VEP) is not installed in the worker.")
    inside = re.match(r"(homo_sapiens(?:_merged|_refseq)?)_vep", archive.name)[1] + f"/{release}_GRCh38"
    archive_sha = sha256(archive)
    folder = cache / "VEP" / f"{release}-{archive_sha[:12]}-unpacked"
    if not (folder / inside).is_dir():
        progress("UNPACKING")
        folder.parent.mkdir(parents=True, exist_ok=True)
        _unpack(archive, folder, inside)
    manifest = folder.with_name(folder.name + "-manifest.json")
    if not manifest.is_file():
        progress("CHECKING_FILES")
        document = delivered_script("generate_vep_cache_manifest").build_manifest(folder, cache_version=release, species=inside.split("/")[0], assembly="GRCh38",
                                  source_artifact_sha256=archive_sha)
        temporary = manifest.with_suffix(".partial")
        temporary.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")
        temporary.replace(manifest)
    modules = next((p for p in sorted(Path("/opt/vep/share").glob("ensembl-vep-*")) if (p / "NMD.pm").is_file()), None)
    plugins, available = [], {p["name"]: p for p in find_predictors(listing)}
    if modules:
        plugins.append({"name": "NMD", "version": release, "module_sha256": sha256(modules / "NMD.pm"), "files": {}, "files_sha256": {}})
    for name in predictors:
        found = available.get(name)
        if not found or found["problem"]:
            raise DataSourceError(f"The files of {name} are missing or have no index.")
        for file in found["files"].values():
            if cut_off(Path(file)):
                raise DataSourceError(f"{Path(file).name} is cut off: its end is missing. Copy or download it again.")
        if modules is None or not (modules / f"{name}.pm").is_file():
            raise DataSourceError(f"The installed annotation program cannot read {name}.")
        if found["licensed"] and not (licences.get(name) or "").strip():
            raise DataSourceError(f"{name} may only be used with a license. Enter the license reference.")
        progress("CHECKING_FILES")
        version = re.search(r"v?(\d+(?:\.\d+)+)", " ".join(Path(f).name for f in found["files"].values()))
        if name == "CADD":   # its indel file is named after gnomAD ("…r4.0.indel…"): the release stands in the first line
            version = re.search(r"CADD\s+\S*?v(\d+(?:\.\d+)+)", _head(Path(found["files"]["snv"]))[:500])
        plugins.append({"name": name, "version": version[1] if version else {"REVEL": "1.3", "AlphaMissense": "2023"}.get(name, "as supplied"),
                        "module_sha256": sha256(modules / f"{name}.pm"), "files": found["files"],
                        "files_sha256": {k: sha256(Path(f)) for k, f in found["files"].items()},
                        **({"licence": {"status": "VERIFIED", "reference": licences[name].strip()}} if found["licensed"] else {})})
    fasta = next((p for p in listing.files if re.fullmatch(r"Homo_sapiens\.GRCh38\.dna\.\w+\.fa\.gz", p.name)
                  and Path(f"{p}.fai").is_file() and Path(f"{p}.gzi").is_file()), None)
    return {"vep_binary": str(program), "vep_binary_sha256": sha256(program), "cache_dir": str(folder), "cache_version": release,
            "assembly": "GRCh38", "cache_manifest": str(manifest), "cache_manifest_sha256": sha256(manifest),
            "cache_artifact_sha256": archive_sha, **({"dir_plugins": str(modules), "plugins": plugins} if plugins else {}),
            **({"fasta": str(fasta)} if fasta else {})}
