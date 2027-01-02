"""Files offered for installation that look right and are not (N465, N466)."""
from pathlib import Path

import pytest

from backend.app.domain import data_sources as d


def _listing(tmp_path, *names):
    for n in names:
        (tmp_path / n).write_bytes(b"")
        (tmp_path / f"{n}.tbi").write_bytes(b"")
    return d.scan([tmp_path])


def _gnomad(tmp_path, monkeypatch, *names):
    monkeypatch.setattr(d, "_head", lambda *_a: "##INFO=<ID=AF_grpmax")
    return sorted(i["file"] for i in d.find_files(d.BY_KEY["gnomad"], _listing(tmp_path, *names)))


@pytest.mark.parametrize("name", ["gnomad.v4.1.sv.sites.vcf.gz", "gnomad.v4.1.cnv.all.vcf.gz", "gnomad.genomes.v3.1.sites.chrM.vcf.bgz",
                                  "gnomad.exomes.r2.1.1.sites.vcf.bgz", "gnomad.genomes.v2.1.1.sites.vcf.gz", "spliceai_scores.raw.snv.hg38.vcf.gz"])
def test_files_that_hold_something_else_are_not_offered_as_gnomad(tmp_path, monkeypatch, name):
    assert _gnomad(tmp_path, monkeypatch, name, "gnomad.exomes.v4.1.sites.vcf.bgz") == ["gnomad.exomes.v4.1.sites.vcf.bgz"]


def test_the_lifted_release_and_the_set_of_chromosomes_stay(tmp_path, monkeypatch):
    lifted = "gnomad.exomes.r2.1.1.sites.liftover_grch38.vcf.bgz"
    assert _gnomad(tmp_path, monkeypatch, lifted, "gnomad.exomes.v4.1.sites.chr20.vcf.bgz", "gnomad.exomes.v4.1.sites.chrX.vcf.bgz") == [
        "gnomad.exomes.r2.1.1.sites.liftover_grch38.vcf.bgz", "gnomad.exomes.v4.1.sites (2 chromosomes)"]


@pytest.mark.parametrize("names,expected,problem", [
    (["masked.snv", "masked.indel", "raw.snv", "raw.indel"], ("raw.snv", "raw.indel"), None),
    (["masked.snv", "masked.indel", "raw.snv"], ("masked.snv", "masked.indel"), None),
    (["masked.snv", "raw.indel"], (None, "raw.indel"), "FILE_MISSING")])
def test_the_two_spliceai_files_are_of_the_same_kind(tmp_path, names, expected, problem):
    found = next(p for p in d.find_predictors(_listing(tmp_path, *(f"spliceai_scores.{n}.hg38.vcf.gz" for n in names))) if p["name"] == "SpliceAI")
    full = {k: f"spliceai_scores.{v}.hg38.vcf.gz" for k, v in zip(("snv", "indel"), expected) if v}
    assert {k: Path(v).name for k, v in found["files"].items()} == full and found["problem"] == problem
