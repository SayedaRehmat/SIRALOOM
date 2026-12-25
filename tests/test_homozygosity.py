"""Related parents and one chromosome from one parent, seen in the patient's own variant file."""
import random
import shutil
import subprocess

import pytest

from backend.app.domain.homozygosity import measure, parse_regions, stretch_note, summary


def _rg(chromosome, start, end, markers):
    return f"RG\tS1\t{chromosome}\t{start}\t{end}\t{end - start}\t{markers}\t60.0"


def test_short_sparse_and_sex_chromosome_stretches_do_not_count():
    text = "\n".join(["# RG header", _rg("chr1", 1_000_000, 40_000_000, 900), _rg("chr2", 1, 2_000_000, 500),
                      _rg("chr3", 1, 9_000_000, 20), _rg("chr4", 1, 60_000_000, 120), _rg("chrX", 1, 90_000_000, 900)])
    assert [(r["chromosome"], r["markers"]) for r in parse_regions(text)] == [("1", 900)]


def test_what_the_reviewer_reads():
    def said(*regions):
        return summary([{"chromosome": c, "start": a * 10**6, "end": b * 10**6, "markers": 900} for c, a, b in regions], sample="S1", sites=20_000)
    assert "no sign that the parents are related" in said()["message"]
    related = said(("1", 10, 60), ("5", 60, 110), ("9", 80, 130), ("12", 20, 50))
    assert related["percent"] == 6.26 and "first cousins" in related["message"] and related["one_chromosome"] is None
    one = said(("15", 20, 101))
    assert one["one_chromosome"] == "15" and "uniparental disomy" in one["message"] and "imprinted" in one["message"]
    assert "imprinted" not in said(("2", 20, 101))["message"]
    assert summary([], sample="S1", sites=300)["status"] == "INSUFFICIENT_DATA"


def test_the_position_of_a_variant_in_a_stretch():
    regions = [{"chromosome": "1", "start": 10_000_000, "end": 45_000_000, "markers": 900}]
    assert "35 million" in stretch_note(regions, "chr1", 20_000_000)
    assert stretch_note(regions, "chr1", 50_000_000) is None and stretch_note(regions, "chr2", 20_000_000) is None


def test_only_a_homozygous_candidate_gets_the_note():
    from uuid import UUID

    from backend.app.application.triage import TriageRequest, triage_rows
    from tests.test_triage import pop, row

    rows = [{**row("ASPA", "missense_variant", chrom="chr17"), "position": 3_500_000} for _ in range(2)]
    result = triage_rows(rows, {UUID(r["variant_id"]): pop(None) for r in rows},
                         {UUID(r["variant_id"]): {"zygosity": z} for r, z in zip(rows, ("HOMOZYGOUS_ALTERNATE", "HETEROZYGOUS"))},
                         TriageRequest(), identical_stretches=[{"chromosome": "17", "start": 1, "end": 12_000_000, "markers": 500}])
    assert sorted(sum("both copies are identical" in r for r in v["tier_reasons"]) for v in result["variants"]) == [0, 1]


BCFTOOLS = shutil.which("bcftools") or shutil.which("bcftools", path="/opt/siraloom-bio/bin:/opt/conda/bin")


@pytest.mark.skipif(BCFTOOLS is None, reason="bcftools is not installed here")
def test_the_real_tool_finds_the_stretch_across_several_chromosomes(tmp_path):
    from backend.app.domain.sample_identity_qc import _run

    random.seed(3)
    plain = tmp_path / "a.vcf"
    with plain.open("w") as out:
        out.write("##fileformat=VCFv4.2\n" + "".join(f"##contig=<ID=chr{c},length=100000000>\n" for c in (1, 2, 3))
                  + '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS1\n')
        for c in (1, 2, 3):
            for position in range(10_000, 60_000_000, 20_000):
                identical = c == 2 and 10_000_000 <= position <= 40_000_000
                genotype = "1/1" if identical or random.random() < 0.35 else "0/1"
                out.write(f"chr{c}\t{position}\t.\tA\tG\t50\tPASS\t.\tGT\t{genotype}\n")
    vcf = str(tmp_path / "a.vcf.gz")
    subprocess.run([BCFTOOLS, "view", "-Oz", "-o", vcf, str(plain)], check=True)
    subprocess.run([BCFTOOLS, "index", "-t", vcf], check=True)
    found = measure(_run, BCFTOOLS, vcf, "S1")
    assert [r["chromosome"] for r in found["regions"]] == ["2"]
    assert 28 <= (found["regions"][0]["end"] - found["regions"][0]["start"]) / 1e6 <= 32
    assert found["status"] == "INSUFFICIENT_DATA" and "only 3 of 22 chromosomes" in found["message"]     # no percentage from a part
