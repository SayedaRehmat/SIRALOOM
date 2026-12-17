"""New data releases are accepted by what they contain (known-answer probes), not refused by name."""
from __future__ import annotations

import shutil
import sqlite3
import subprocess
from types import SimpleNamespace

import pytest

from backend.app.adapters.evidence.clinvar import _variant_key
from backend.app.adapters.population.gnomad import LocalGnomADTabixProvider
from backend.app.domain.release_probe import (
    CLINVAR_KNOWN_ANSWERS,
    GNOMAD_KNOWN_ANSWERS,
    probe_clinvar_index,
    probe_gnomad,
)

needs_tabix = pytest.mark.skipif(not (shutil.which("bgzip") and shutil.which("tabix")), reason="htslib not installed")


def _gnomad(tmp_path, *, suffix="_joint", info_ids=("AC", "AN", "AF", "nhomalt"), afs=None, renamed=False):
    afs = afs or {"rs1801133": 0.3, "C282Y": 0.03, "rs429358": 0.15, "F508del": 0.007}
    header = ["##fileformat=VCFv4.2"]
    for base in info_ids:
        header.append(f'##INFO=<ID={base}{suffix},Number=A,Type=Float,Description="x">')
    for contig in ("chr1", "chr6", "chr7", "chr19"):
        header.append(f"##contig=<ID={contig},length=250000000>")
    header.append("#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO")
    rows = []
    for (chrom, pos, ref, alt, _label, _range), af in zip(GNOMAD_KNOWN_ANSWERS, afs.values()):
        an = 1_000_000
        ac = int(af * an)
        key = "AlleleCount" if renamed else f"AC{suffix}"
        rows.append((chrom, pos, f"{chrom}\t{pos}\t.\t{ref}\t{alt}\t.\tPASS\t{key}={ac};AN{suffix}={an};AF{suffix}={ac / an:.6e};nhomalt{suffix}=0"))
    order = {"chr1": 1, "chr6": 6, "chr7": 7, "chr19": 19}
    rows.sort(key=lambda r: (order[r[0]], r[1]))
    plain = tmp_path / "gnomad.vcf"
    plain.write_text("\n".join(header + [r[2] for r in rows]) + "\n")
    subprocess.run(["bgzip", "-f", str(plain)], check=True)
    subprocess.run(["tabix", "-p", "vcf", f"{plain}.gz"], check=True)
    return SimpleNamespace(
        provider_id=LocalGnomADTabixProvider.provider_id, provider_version=LocalGnomADTabixProvider.provider_version,
        access_method="LOCAL", location=f"{plain}.gz", toolchain={"field_suffix": suffix}, dataset="joint",
        execution_scope="RELEASE_PROBE",
    )


@needs_tabix
def test_new_gnomad_release_with_the_known_layout_passes(tmp_path):
    probe = probe_gnomad(_gnomad(tmp_path))
    assert probe["status"] == "PASS", probe
    assert all(v["outcome"] == "EXPECTED" for v in probe["variants"])


@needs_tabix
def test_release_with_renamed_fields_is_blocked_with_reason(tmp_path):
    probe = probe_gnomad(_gnomad(tmp_path, info_ids=("AlleleCount", "AN", "AF", "nhomalt"), renamed=True))
    assert probe["status"] == "BLOCKED"
    assert "GNOMAD_RELEASE_FIELDS_MISSING" in probe["blockers"]
    assert probe["missing_info_fields"] == ["AC_joint"]


@needs_tabix
def test_implausible_known_frequency_goes_to_the_director_not_a_block(tmp_path):
    probe = probe_gnomad(_gnomad(tmp_path, afs={"a": 0.9, "b": 0.03, "c": 0.15, "d": 0.007}))
    assert probe["status"] == "REVIEW"
    assert probe["blockers"] == []
    assert "MTHFR" in probe["review"][0]


def _clinvar(tmp_path, rows):
    path = tmp_path / "clinvar.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE clinvar_records (variant_key TEXT, record_type TEXT, classification TEXT)")
        db.executemany("INSERT INTO clinvar_records VALUES (?, ?, ?)", rows)
    return path


def _filler(n, classification="Benign"):
    return [(f"GRCh38|chr2|{i}|A|G", "VCV", classification) for i in range(n)]


def test_clinvar_release_with_known_answers_passes(tmp_path):
    known = [(_variant_key("GRCh38", c, p, r, a), "VCV", "Pathogenic") for c, p, r, a, *_ in CLINVAR_KNOWN_ANSWERS]
    probe = probe_clinvar_index(_clinvar(tmp_path, known + _filler(100_001)), "GRCh38")
    assert probe["status"] == "PASS", probe


def test_clinvar_layout_read_with_empty_classifications_is_blocked(tmp_path):
    probe = probe_clinvar_index(_clinvar(tmp_path, _filler(1000, classification="")), "GRCh38")
    assert probe["blockers"] == ["CLINVAR_RELEASE_CLASSIFICATIONS_UNREADABLE"]


def test_clinvar_changed_known_answer_is_listed_for_review(tmp_path):
    known = [(_variant_key("GRCh38", c, p, r, a), "VCV", "Pathogenic") for c, p, r, a, *_ in CLINVAR_KNOWN_ANSWERS]
    known[2] = (known[2][0], "VCV", "Conflicting classifications of pathogenicity")
    probe = probe_clinvar_index(_clinvar(tmp_path, known + _filler(100_001)), "GRCh38")
    assert probe["status"] == "REVIEW" and probe["blockers"] == []
    assert "HFE" in probe["review"][0]


def test_full_clinvar_release_missing_every_known_variant_is_blocked(tmp_path):
    probe = probe_clinvar_index(_clinvar(tmp_path, _filler(100_001)), "GRCh38")
    assert "CLINVAR_RELEASE_KNOWN_VARIANTS_NOT_FOUND" in probe["blockers"]
