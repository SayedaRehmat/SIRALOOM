"""Known-answer probes for a new data release: accept new releases by what they contain, not by their name.

A laboratory will register releases SIRALOOM has never seen (gnomAD after 4.1, next month's ClinVar).
Refusing every release not on a list would stop the laboratory; accepting it unseen could silently
break interpretation (N3: a ClinVar layout read with the wrong parser left every submission's class
empty). So qualification reads the new release through the same adapter an analysis uses and checks:

* the release can be read at all, by the adapter's own code path (layout contract);
* fields SIRALOOM consumes are present (gnomAD INFO fields; ClinVar classifications filled in);
* known answers come back: variants whose population frequency or ClinVar classification is
  well established are found with plausible values.

A layout the adapter cannot read blocks activation with the reason. A known answer that differs
(a frequency outside the expected range, a classification that changed) does not block: it is
listed for the director, who approves the release with the qualification evidence in front of them.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

# GRCh38, normalized (left-aligned, minimal) representation.
GNOMAD_KNOWN_ANSWERS = [
    # chrom, pos, ref, alt, label, plausible global allele-frequency range
    ("chr1", 11796321, "G", "A", "MTHFR c.665C>T (rs1801133)", (0.10, 0.50)),
    ("chr6", 26092913, "G", "A", "HFE c.845G>A p.Cys282Tyr (rs1800562)", (0.005, 0.10)),
    ("chr19", 44908684, "T", "C", "APOE rs429358", (0.05, 0.30)),
    ("chr7", 117559590, "ATCT", "A", "CFTR c.1521_1523del p.Phe508del", (0.001, 0.03)),
]

CLINVAR_KNOWN_ANSWERS = [
    # chrom, pos, ref, alt, label, expected classification direction
    ("chr7", 117559590, "ATCT", "A", "CFTR p.Phe508del", "PATHOGENIC"),
    ("chr11", 5227002, "T", "A", "HBB c.20A>T p.Glu7Val (sickle)", "PATHOGENIC"),
    ("chr6", 26092913, "G", "A", "HFE p.Cys282Tyr", "PATHOGENIC"),
]


def _direction(classification: str | None) -> str:
    text = str(classification or "").lower()
    if "pathogenic" in text and "conflicting" not in text and "benign" not in text:
        return "PATHOGENIC"
    if "benign" in text and "pathogenic" not in text:
        return "BENIGN"
    if not text:
        return "EMPTY"
    return "OTHER"


def probe_gnomad(execution: Any, genome_build: str = "GRCh38") -> dict:
    """Read the release through ``LocalGnomADTabixProvider``; return status, blockers and findings."""
    from backend.app.adapters.population.gnomad import GnomADProviderError, LocalGnomADTabixProvider
    from backend.app.domain.schemas import CanonicalVariant

    result: dict[str, Any] = {"probe": "gnomad-known-answers-v1", "blockers": [], "review": [], "variants": []}
    if genome_build != "GRCh38":
        result["status"] = "NOT_RUN"
        result["reason"] = "known answers are defined for GRCh38"
        return result
    try:
        provider = LocalGnomADTabixProvider.from_execution_contract(execution)
        header = provider._tabix(["-H"], timeout=120)
    except (GnomADProviderError, OSError) as exc:
        result["blockers"].append("GNOMAD_RELEASE_UNREADABLE")
        result["error"] = str(exc)[:500]
        result["status"] = "BLOCKED"
        return result
    declared = {line.split("ID=", 1)[1].split(",", 1)[0] for line in header.splitlines() if line.startswith("##INFO=<ID=")}
    required = [provider._field(base) for base in ("AC", "AN", "AF")]
    missing = [field for field in required if field not in declared]
    result["required_info_fields"] = required
    if missing:
        result["blockers"].append("GNOMAD_RELEASE_FIELDS_MISSING")
        result["missing_info_fields"] = missing
    covered_contigs = {line.split("ID=", 1)[1].split(",", 1)[0] for line in header.splitlines() if line.startswith("##contig=<ID=")}
    variants = [
        CanonicalVariant(genome_build="GRCh38", chromosome=chrom, position=pos, reference=ref, alternate=alt,
                         normalization_status="NORMALIZED")
        for chrom, pos, ref, alt, _label, _range in GNOMAD_KNOWN_ANSWERS
    ]
    try:
        observations = provider.query_variants(variants)
    except (GnomADProviderError, OSError) as exc:
        result["blockers"].append("GNOMAD_RELEASE_UNREADABLE")
        result["error"] = str(exc)[:500]
        observations = [[] for _ in variants]
    for (chrom, pos, ref, alt, label, (low, high)), rows in zip(GNOMAD_KNOWN_ANSWERS, observations):
        overall = next((row for row in rows if row.population_code == "GLOBAL"), None)
        entry = {"variant": f"{chrom}:{pos} {ref}>{alt}", "label": label, "expected_af": [low, high]}
        if overall is None:
            entry["outcome"] = "NO_OBSERVATION"
        elif overall.quality_status == "SOURCE_RECORD_UNREADABLE":
            entry["outcome"] = "UNREADABLE"
            result["blockers"].append("GNOMAD_RELEASE_RECORD_LAYOUT_UNREADABLE")
        elif overall.allele_frequency is None:
            # Outside a regional/partial release (e.g. one chromosome) or absent: not a layout problem.
            entry["outcome"] = "NOT_IN_RELEASE" if covered_contigs and chrom not in covered_contigs else "ABSENT"
            if entry["outcome"] == "ABSENT":
                result["review"].append(f"{label}: not found in the release (expected frequency {low}-{high})")
        else:
            entry["allele_frequency"] = overall.allele_frequency
            entry["outcome"] = "EXPECTED" if low <= overall.allele_frequency <= high else "UNEXPECTED_FREQUENCY"
            if entry["outcome"] == "UNEXPECTED_FREQUENCY":
                result["review"].append(f"{label}: frequency {overall.allele_frequency:.4g}, expected {low}-{high}")
        result["variants"].append(entry)
    result["blockers"] = sorted(set(result["blockers"]))
    result["status"] = "BLOCKED" if result["blockers"] else ("REVIEW" if result["review"] else "PASS")
    return result


def probe_clinvar_index(index_path: str | Path, genome_build: str) -> dict:
    """Check a freshly built ClinVar index: classifications filled in and known answers found."""
    from backend.app.adapters.evidence.clinvar import _variant_key

    result: dict[str, Any] = {"probe": "clinvar-known-answers-v1", "blockers": [], "review": [], "variants": []}
    with closing(sqlite3.connect(str(index_path))) as connection:
        total = int(connection.execute("SELECT COUNT(*) FROM clinvar_records").fetchone()[0])
        empty = int(connection.execute(
            "SELECT COUNT(*) FROM clinvar_records WHERE classification IS NULL OR TRIM(classification) = ''"
        ).fetchone()[0])
        result["records"] = total
        result["records_without_classification"] = empty
        if total == 0:
            result["blockers"].append("CLINVAR_RELEASE_NO_RECORDS")
        elif empty / total > 0.5:
            # N3: a layout read with the wrong parser leaves classifications empty everywhere.
            result["blockers"].append("CLINVAR_RELEASE_CLASSIFICATIONS_UNREADABLE")
        if genome_build == "GRCh38" and total > 100_000:
            found = 0
            for chrom, pos, ref, alt, label, expected in CLINVAR_KNOWN_ANSWERS:
                rows = connection.execute(
                    "SELECT classification FROM clinvar_records WHERE variant_key = ? AND record_type = 'VCV'",
                    (_variant_key(genome_build, chrom, pos, ref, alt),),
                ).fetchall() or connection.execute(
                    "SELECT classification FROM clinvar_records WHERE variant_key = ?",
                    (_variant_key(genome_build, chrom, pos, ref, alt),),
                ).fetchall()
                directions = sorted({_direction(row[0]) for row in rows})
                entry = {"variant": f"{chrom}:{pos} {ref}>{alt}", "label": label, "expected": expected,
                         "found": directions}
                if rows:
                    found += 1
                if not rows:
                    result["review"].append(f"{label}: not found in the release")
                elif expected not in directions:
                    result["review"].append(f"{label}: classification {directions}, expected {expected}")
                result["variants"].append(entry)
            if found == 0:
                result["blockers"].append("CLINVAR_RELEASE_KNOWN_VARIANTS_NOT_FOUND")
    result["blockers"] = sorted(set(result["blockers"]))
    result["status"] = "BLOCKED" if result["blockers"] else ("REVIEW" if result["review"] else "PASS")
    return result


# --------------------------------------------------------------------------------------------------
# Every other governed source: the same principle, each read through the code path analyses use.
# --------------------------------------------------------------------------------------------------

def _result(probe: str) -> dict[str, Any]:
    return {"probe": probe, "blockers": [], "review": [], "checks": {}}


def _finish(result: dict[str, Any]) -> dict[str, Any]:
    result["blockers"] = sorted(set(result["blockers"]))
    result["status"] = "BLOCKED" if result["blockers"] else ("REVIEW" if result["review"] else "PASS")
    return result


# Region with dense, well-known coding content on GRCh38 (CFTR) used to sample score files.
_SCORE_REGION = ("chr7", 117480000, 117670000)

# Per VEP plugin score file: the column the plugin reads and the plausible value range.
_SCORE_FILE_CONTRACTS = {
    "REVEL": {"column": "revel", "low": 0.0, "high": 1.0},
    "AlphaMissense": {"column": "am_pathogenicity", "low": 0.0, "high": 1.0},
    "CADD": {"column": "phred", "low": 0.0, "high": 99.0},
    "SpliceAI": {"info": "SpliceAI", "low": 0.0, "high": 1.0},
}


def _tabix(path: str, args: list[str], timeout: int = 120) -> str:
    import subprocess

    proc = subprocess.run(["tabix", path, *args], capture_output=True, text=True, timeout=timeout, check=False)
    if proc.returncode != 0:
        raise OSError(proc.stderr.strip()[:300] or f"tabix exited {proc.returncode}")
    return proc.stdout


def missing_chromosomes(path: str, present: set[str] | None = None) -> list[str]:
    """Chromosomes 1-22 and X without any record in a tabix-indexed file (or set of files): a sign of a partial copy."""
    names = {name.strip().removeprefix("chr") for name in present or _tabix(path, ["-l"]).splitlines()}
    return [c for c in [*map(str, range(1, 23)), "X"] if c not in names]


def _partial_file_notice(result: dict[str, Any], name: str, path: str, present: set[str] | None = None) -> None:
    try:
        missing = missing_chromosomes(path, present)
    except (OSError, ValueError):
        return
    if missing:
        result.setdefault("checks", {})["missing_chromosomes"] = missing
        result.setdefault("notices", []).append(f"{name}: the file has no records for chromosome {', '.join(missing)}. Is it complete?")


def probe_score_file(plugin: str, key: str, path: str) -> dict[str, Any]:
    """A VEP plugin score file (SpliceAI, REVEL, AlphaMissense, CADD) of any release.

    The plugin finds its column by name; a release that renames it, or that changes the value
    scale, would otherwise give every variant "no score" (silently weakening PP3/BP4/splice
    criteria) or wrong scores. Reads the header and a sample of records in a known region.
    """
    result = _result(f"score-file-{plugin}-{key}")
    contract = _SCORE_FILE_CONTRACTS.get(plugin)
    if contract is None:
        return _finish(result)
    try:
        header = _tabix(path, ["-H"])
    except (OSError, ValueError) as exc:
        result["blockers"].append("SCORE_FILE_UNREADABLE")
        result["error"] = str(exc)
        return _finish(result)
    lines = header.splitlines()
    column_index: int | None = None
    if "column" in contract:
        names_line = next((line for line in reversed(lines) if line.startswith("#")), "")
        names = [name.strip().lower() for name in names_line.lstrip("#").split("\t")]
        result["checks"]["columns"] = names
        if contract["column"] not in names:
            result["blockers"].append("SCORE_FILE_COLUMN_MISSING")
            result["missing_column"] = contract["column"]
            return _finish(result)
        column_index = names.index(contract["column"])
    elif not any(line.startswith(f"##INFO=<ID={contract['info']},") for line in lines):
        result["blockers"].append("SCORE_FILE_COLUMN_MISSING")
        result["missing_column"] = f"INFO/{contract['info']}"
        return _finish(result)
    _partial_file_notice(result, plugin, path)
    chrom, start, end = _SCORE_REGION
    rows: list[str] = []
    for name in (chrom, chrom.removeprefix("chr")):
        try:
            rows = _tabix(path, [f"{name}:{start}-{end}"]).splitlines()[:500]
        except OSError:
            rows = []
        if rows:
            break
    result["checks"]["sampled_records"] = len(rows)
    if not rows:
        result["review"].append(f"{plugin}: no records in the CFTR region (a partial file, or another naming)")
        return _finish(result)
    bad = 0
    for row in rows:
        fields = row.split("\t")
        try:
            if column_index is not None:
                values = [float(fields[column_index])]
            else:
                info = dict(item.partition("=")[::2] for item in fields[7].split(";"))
                values = []
                for annotation in info[contract["info"]].split(","):
                    parts = annotation.split("|")
                    if len(parts) != 10:
                        raise ValueError("SpliceAI annotation must have 10 fields")
                    values += [float(v) for v in parts[2:6]]
            if any(not (contract["low"] <= value <= contract["high"]) for value in values):
                bad += 1
        except (IndexError, KeyError, ValueError):
            bad += 1
    result["checks"]["unreadable_or_out_of_range"] = bad
    if bad > len(rows) // 2:
        result["blockers"].append("SCORE_FILE_VALUES_UNREADABLE")
    elif bad:
        result["review"].append(f"{plugin}: {bad} of {len(rows)} sampled records unreadable or out of range")
    return _finish(result)


OMIM_KNOWN_ANSWERS = [("CFTR", "219700", "Cystic fibrosis"), ("FBN1", "154700", "Marfan syndrome"),
                      ("HBB", "603903", "Sickle cell anemia")]


def probe_omim(provider: Any) -> dict[str, Any]:
    result = _result("omim-known-answers-v1")
    found = 0
    for gene, mim, label in OMIM_KNOWN_ANSWERS:
        phenotypes = provider.query_gene(gene=gene)
        mims = {str(item.phenotype_mim or "") for item in phenotypes}
        result["checks"][gene] = sorted(mims)[:20]
        if mims:
            found += 1
        if mim not in mims:
            result["review"].append(f"OMIM {gene}: {label} ({mim}) not listed")
    if found == 0:
        result["blockers"].append("OMIM_KNOWN_GENES_NOT_FOUND")
    return _finish(result)


HGMD_KNOWN_ANSWERS = [("chr7", 117559590, "ATCT", "A", "CFTR p.Phe508del", "DM")]


def probe_hgmd(provider: Any) -> dict[str, Any]:
    result = _result("hgmd-known-answers-v1")
    for chrom, pos, ref, alt, label, expected in HGMD_KNOWN_ANSWERS:
        try:
            records = provider.query_variant(chromosome=chrom, position=pos, reference=ref, alternate=alt)
        except Exception as exc:  # noqa: BLE001 - any adapter failure here is a layout problem
            result["blockers"].append("HGMD_RELEASE_UNREADABLE")
            result["error"] = str(exc)[:300]
            return _finish(result)
        classes = sorted({record.variant_class for record in records})
        result["checks"][label] = classes
        if expected not in classes:
            result["review"].append(f"HGMD {label}: class {classes or 'not found'}, expected {expected}")
        if not classes:
            # Every HGMD release lists the most common cystic fibrosis variant. Without it the file is for GRCh37, cut off or empty.
            result["blockers"].append("HGMD_KNOWN_VARIANT_NOT_FOUND")
    if getattr(provider, "vcf_path", None):
        _partial_file_notice(result, "HGMD", str(provider.vcf_path))
    return _finish(result)


HPO_KNOWN_ANSWERS = [("HP:0000118", "Phenotypic abnormality"), ("HP:0001250", "Seizure"),
                     ("HP:0001738", "Exocrine pancreatic insufficiency")]


def probe_own_population(execution: Any) -> dict[str, Any]:
    """Reads rows of the laboratory's own population file through the reader of an analysis."""
    from types import SimpleNamespace

    from backend.app.adapters.population.secondary import LocalTabixSecondaryPopulationProvider, SecondaryPopulationProviderError

    result = _result("own-population-v1")
    try:
        provider = LocalTabixSecondaryPopulationProvider.from_execution_contract(execution)
        names, wanted = _tabix(provider.vcf_path, ["-l"]).split(), []
        for name in names[:30]:
            for line in _first_lines(provider.vcf_path, name, 200):
                f = line.split("\t")
                if len(f) >= 8:
                    wanted.append(SimpleNamespace(genome_build="GRCh38", chromosome=f"chr{f[0].removeprefix('chr')}", position=int(f[1]), reference=f[3], alternate=f[4].split(",")[0]))
        found, unreadable, _ = provider.query_many(wanted) if wanted else ({}, [], {})
    except (SecondaryPopulationProviderError, OSError, ValueError) as exc:
        result["blockers"].append("OWN_POPULATION_UNREADABLE")
        result["error"] = str(exc)[:500]
        return _finish(result)
    result["checks"].update({"rows_read": len(wanted), "with_a_frequency": sum(o.allele_frequency is not None for o in found.values()), "unreadable": len(unreadable)})
    if not wanted or len(unreadable) > len(wanted) * 0.01 or sum(o.allele_frequency is not None for o in found.values()) < len(wanted) * 0.9:
        result["blockers"].append("OWN_POPULATION_FIELDS_UNREADABLE")
        result["error"] = (unreadable or ["most rows have no usable AN, AC or AF"])[0][:500]
    people = [o.allele_number for o in found.values() if o.allele_number]
    if people:
        typical = sorted(people)[len(people) // 2] // 2
        result["review"].append(f"The file describes about {typical} people. Frequencies from few people are uncertain; a rule uses them only from the number of "
                                "alleles set in the ACMG specification.")
    return _finish(result)


def _first_lines(path: str, region: str, count: int) -> list[str]:
    import itertools
    import subprocess

    with subprocess.Popen(["tabix", str(path), region], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as reader:
        lines = [line.rstrip("\n") for line in itertools.islice(reader.stdout, count)]
        reader.kill()
    return lines


def probe_hpo_ontology(path: str | Path) -> dict[str, Any]:
    """Parse the HPO release with the analysis parser; check the root and known terms."""
    from backend.app.adapters.phenotype.hpo_obo import HPOOboProvider, HPOOntologyError

    result = _result("hpo-known-answers-v1")
    try:
        terms, release = HPOOboProvider._parse(Path(path))
    except (HPOOntologyError, OSError, UnicodeDecodeError, ValueError) as exc:
        result["blockers"].append("HPO_RELEASE_UNREADABLE")
        result["error"] = str(exc)[:300]
        return _finish(result)
    result["checks"].update({"terms": len(terms), "release": release})
    if len(terms) < 1000:
        result["blockers"].append("HPO_RELEASE_TOO_FEW_TERMS")
    for term_id, label in HPO_KNOWN_ANSWERS:
        term = terms.get(term_id)
        if term is None or term.obsolete:
            result["review"].append(f"HPO {term_id} ({label}) missing or obsolete")
        elif label.lower() not in term.label.lower():
            result["review"].append(f"HPO {term_id}: label {term.label!r}, expected {label!r}")
    if "HP:0000118" not in terms:
        result["blockers"].append("HPO_ROOT_TERM_MISSING")
    return _finish(result)


def probe_hpo_annotations(path: str | Path) -> dict[str, Any]:
    """Parse phenotype.hpoa with the analysis parser; known diseases must carry annotations."""
    from backend.app.adapters.phenotype.hpoa import HPOAError, HPOAProvider

    result = _result("hpoa-known-answers-v1")
    try:
        release, hpo_release, annotations = HPOAProvider._parse(Path(path))
    except (HPOAError, OSError, UnicodeDecodeError, ValueError) as exc:
        result["blockers"].append("HPOA_RELEASE_UNREADABLE")
        result["error"] = str(exc)[:300]
        return _finish(result)
    result["checks"].update({"diseases": len(annotations), "release": release, "hpo_release": hpo_release})
    if not annotations:
        result["blockers"].append("HPOA_RELEASE_NO_ANNOTATIONS")
    for disease in ("OMIM:219700", "OMIM:154700"):
        count = len(annotations.get(disease.casefold(), ()))
        result["checks"][disease] = count
        if count < 5:
            result["review"].append(f"HPOA {disease}: {count} annotations (expected several)")
    return _finish(result)


CLINGEN_VALIDITY_KNOWN_ANSWERS = [("MYH7", "hypertrophic cardiomyopathy"), ("FBN1", "marfan"),
                                  ("CFTR", "cystic fibrosis")]


def probe_clingen_gene_validity(provider: Any) -> dict[str, Any]:
    result = _result("clingen-gene-validity-known-answers-v1")
    found = 0
    for gene, disease in CLINGEN_VALIDITY_KNOWN_ANSWERS:
        try:
            assertions = provider.query_gene(gene=gene)
        except Exception as exc:  # noqa: BLE001 - adapter failure on a new layout
            result["blockers"].append("CLINGEN_VALIDITY_RELEASE_UNREADABLE")
            result["error"] = str(exc)[:300]
            return _finish(result)
        if assertions:
            found += 1
        matching = [a for a in assertions if disease in str(a.disease or "").lower()]
        result["checks"][gene] = [str(a.classification) for a in matching]
        if not any("definitive" in str(a.classification or "").lower() for a in matching):
            result["review"].append(f"ClinGen {gene} – {disease}: not Definitive in this release")
        if assertions and all(not a.classification for a in assertions):
            result["blockers"].append("CLINGEN_VALIDITY_CLASSIFICATIONS_UNREADABLE")
    if found == 0:
        result["blockers"].append("CLINGEN_VALIDITY_KNOWN_GENES_NOT_FOUND")
    return _finish(result)


def probe_clingen_variant_pathogenicity(provider: Any) -> dict[str, Any]:
    """ERepo export: rows readable and classifications filled in."""
    result = _result("clingen-erepo-layout-v1")
    if getattr(provider, "path", None) is None:
        result["checks"]["mode"] = "API"
        return _finish(result)
    rows = empty = 0
    try:
        for row in provider._read_rows():
            rows += 1
            if not provider._normalize_row(row).get("classification"):
                empty += 1
    except Exception as exc:  # noqa: BLE001
        result["blockers"].append("CLINGEN_EREPO_RELEASE_UNREADABLE")
        result["error"] = str(exc)[:300]
        return _finish(result)
    result["checks"].update({"rows": rows, "rows_without_classification": empty})
    if rows == 0:
        result["blockers"].append("CLINGEN_EREPO_NO_ROWS")
    elif empty > rows / 2:
        result["blockers"].append("CLINGEN_EREPO_CLASSIFICATIONS_UNREADABLE")
    return _finish(result)


EXOMISER_KNOWN_ANSWER_HPO = ["HP:0002110", "HP:0001738", "HP:0012236", "HP:0006528"]  # cystic fibrosis


def probe_exomiser_known_answer(runner: Any, assembly: str, work_dir: str | Path) -> dict[str, Any]:
    """Run Exomiser on a homozygous CFTR p.Phe508del with cystic-fibrosis phenotypes: CFTR must rank top 3.

    Used when a CLI/data pairing is not in the compatibility catalog: the pairing is accepted
    by what it does, with the director's approval, instead of refused by its version numbers.
    """
    result = _result("exomiser-known-answer-v1")
    if assembly != "GRCh38":
        result["checks"]["note"] = "known answer defined for GRCh38"
        return _finish(result)
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    vcf = work / "known-answer.vcf"
    vcf.write_text(
        "##fileformat=VCFv4.2\n##contig=<ID=chr7,length=159345973>\n"
        '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">\n'
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tPROBE\n"
        "chr7\t117559590\t.\tATCT\tA\t100\tPASS\t.\tGT\t1/1\n"
    )
    try:
        genes, _meta = runner.run(vcf=vcf, assembly=assembly, sample_id="PROBE",
                                  present=EXOMISER_KNOWN_ANSWER_HPO, excluded=[], timeout_seconds=1800)
    except Exception as exc:  # noqa: BLE001 - the pairing does not run
        result["blockers"].append("EXOMISER_KNOWN_ANSWER_RUN_FAILED")
        result["error"] = str(exc)[:500]
        return _finish(result)
    rank = next((gene.rank for gene in genes if gene.gene_symbol == "CFTR"), None)
    result["checks"]["cftr_rank"] = rank
    if rank is None or rank > 3:
        result["blockers"].append("EXOMISER_KNOWN_ANSWER_WRONG")
    else:
        result["review"].append(
            f"Exomiser pairing not in the compatibility catalog; known answer passed (CFTR rank {rank}). "
            "The laboratory director approves its use."
        )
    return _finish(result)


# GRCh38 known answers for a VEP release SIRALOOM has not seen: consequence, gene and HGVS must come back
# exactly as every recent Ensembl release reports them for these variants.
VEP_KNOWN_ANSWERS = [
    ("chr11", 5227002, "T", "A", "HBB", "missense_variant", "Glu7Val"),
    ("chr7", 117559590, "ATCT", "A", "CFTR", "inframe_deletion", "Phe508del"),
    ("chr6", 26092913, "G", "A", "HFE", "missense_variant", "Cys282Tyr"),
    ("chr20", 58909366, "G", "A", "GNAS", "missense_variant", "Arg201His"),
]


def probe_vep_known_answers(provider: Any, genome: str = "hg38") -> dict[str, Any]:
    """Annotate known variants with a VEP runtime and cache pair not in the catalog.

    The release is accepted by what it returns, with the director's approval, instead of refused by
    its number: consequence terms, gene symbol and the protein change SIRALOOM reports must be the
    established ones, and the output must parse with SIRALOOM's reader (a changed JSON layout fails here).
    """
    from backend.app.domain.schemas import CanonicalVariant

    result = _result("vep-known-answers-v1")
    variants = [CanonicalVariant(genome_build="GRCh38", chromosome=c, position=p, reference=r, alternate=a,
                                 normalization_status="NORMALIZED") for c, p, r, a, *_ in VEP_KNOWN_ANSWERS]
    saved = (getattr(provider, "persistent_execution_service", None),
             getattr(provider, "persistent_execution_required", False))
    try:
        provider.persistent_execution_service = None
        provider.persistent_execution_required = False
        payloads = [item for item in provider.annotate(variants, {"genome": genome}) if isinstance(item, dict)]
    except Exception as exc:  # noqa: BLE001 - the release does not run or its output cannot be read
        result["blockers"].append("VEP_KNOWN_ANSWER_RUN_FAILED")
        result["error"] = str(exc)[:500]
        return _finish(result)
    finally:
        provider.persistent_execution_service, provider.persistent_execution_required = saved
    by_position = {(str(item.get("chr")), int(item.get("pos") or 0)): item for item in payloads}
    wrong = 0
    found = 0
    for chrom, pos, _ref, _alt, gene, consequence, protein in VEP_KNOWN_ANSWERS:
        item = by_position.get((chrom, pos))
        if item is None or "annotation_not_available" in str(item.get("effect") or ""):
            result["checks"][gene] = "NOT_COVERED_BY_CACHE"
            continue
        found += 1
        # HGVS needs a reference FASTA bound to VEP (analyses bind the pinned reference package); when the
        # qualification run has none, consequence and gene are compared and HGVS is checked in analyses.
        hgvs_checked = bool(getattr(provider, "fasta", None)) or item.get("hgvsp") is not None
        ok = (str(item.get("gene_symbol")) == gene and consequence in str(item.get("effect") or "")
              and (not hgvs_checked or protein in str(item.get("hgvsp") or "")))
        result["checks"][gene] = {"effect": item.get("effect"), "hgvsp": item.get("hgvsp"), "ok": ok}
        if not ok:
            wrong += 1
    if found == 0:
        # A cache limited to some chromosomes: nothing to compare (not a failure of the release).
        result["review"].append("No known-answer variant is covered by this annotation cache.")
    elif wrong:
        result["blockers"].append("VEP_KNOWN_ANSWER_WRONG")
    else:
        result["review"].append(
            "VEP release not in SIRALOOM's compatibility catalog; the known answers passed "
            f"({found} variants). The laboratory director approves its use."
        )
    return _finish(result)
