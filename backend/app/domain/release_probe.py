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
