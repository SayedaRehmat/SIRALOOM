import random
import shutil
import subprocess
from pathlib import Path

import pytest

from backend.app.domain.sample_identity_qc import (
    SexCall,
    apply_caller_ploidy,
    count_x_genotype_ploidy,
    evaluate_sex,
    evaluate_trio,
    parse_guess_ploidy,
    parse_mendelian2,
    run_sex_check,
    run_trio_check,
)

BCFTOOLS = shutil.which("bcftools")
needs_bcftools = pytest.mark.skipif(BCFTOOLS is None, reason="pinned bcftools not on PATH")


def _trio_vcf(tmp_path: Path, *, unrelated_father: bool) -> str:
    rng = random.Random(7)
    lines = ["##fileformat=VCFv4.2", "##contig=<ID=chr1,length=248956422>", "##contig=<ID=chrX,length=156040895>",
             '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">',
             "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tKID\tMOM\tDAD"]
    gts = ["0/0", "0/1", "1/1"]
    for i in range(400):
        mom, dad = rng.choice(gts), rng.choice(gts)
        kid = f"{rng.choice(mom.split('/'))}/{rng.choice(dad.split('/'))}"
        if unrelated_father:
            dad = rng.choice(gts)
        kid = "/".join(sorted(kid.split("/")))
        lines.append(f"chr1\t{100000 + i * 1000}\t.\tA\tG\t50\tPASS\t.\tGT\t{kid}\t{mom}\t{dad}")
    for i in range(300):  # male child and father haploid-like (homozygous) on chrX non-PAR
        mom = rng.choice(gts)
        allele = rng.choice(mom.split("/"))
        dad = rng.choice(["0/0", "1/1"])
        lines.append(f"chrX\t{3000000 + i * 400000}\t.\tA\tG\t50\tPASS\t.\tGT\t{allele}/{allele}\t{mom}\t{dad}")
    plain = tmp_path / "trio.vcf"
    plain.write_text("\n".join(lines) + "\n")
    out = str(tmp_path / "trio.vcf.gz")
    subprocess.run([BCFTOOLS, "view", "-Oz", "-o", out, str(plain)], check=True)
    subprocess.run([BCFTOOLS, "index", "-t", out], check=True)
    return out


@needs_bcftools
def test_sex_check_infers_sex_and_flags_discordance(tmp_path):
    vcf = _trio_vcf(tmp_path, unrelated_father=False)
    calls = run_sex_check(BCFTOOLS, vcf, genome_build="GRCh38")
    result = {r["sample"]: r for r in evaluate_sex(calls, {"KID": "MALE", "MOM": "FEMALE", "DAD": "FEMALE"})}
    assert result["KID"]["inferred_sex"] == "MALE" and result["KID"]["status"] == "CONSISTENT"
    assert result["MOM"]["inferred_sex"] == "FEMALE" and result["MOM"]["status"] == "CONSISTENT"
    assert result["DAD"]["status"] == "DISCORDANT"


@needs_bcftools
def test_trio_check_distinguishes_true_trio_from_wrong_father(tmp_path):
    true_trio = run_trio_check(BCFTOOLS, _trio_vcf(tmp_path, unrelated_father=False), child="KID", father="DAD", mother="MOM")
    assert true_trio.inconsistent == 0 and true_trio.consistent > 0
    other = tmp_path / "other"
    other.mkdir()
    swapped = run_trio_check(BCFTOOLS, _trio_vcf(other, unrelated_father=True), child="KID", father="DAD", mother="MOM")
    assert swapped.error_rate > 0.05
    assert evaluate_trio(swapped, max_error_rate=0.02)["status"] == "INCONSISTENT"
    assert evaluate_trio(true_trio, max_error_rate=0.02)["status"] == "CONSISTENT"
    assert evaluate_trio(true_trio, max_error_rate=None)["status"] == "REQUIRES_REVIEW"


def test_parsers_read_bcftools_plugin_output():
    calls = parse_guess_ploidy("# header\nSEX\tKID\tM\t-0.30\t-0.60\t300\t0.30\n")
    assert calls[0].sample == "KID" and calls[0].predicted_sex == "M" and calls[0].sites == 300
    trio = parse_mendelian2("ngood\t433\nnmerr\t3\n", "KID", "DAD", "MOM")
    assert trio.error_rate == round(3 / 436, 6)


def _haploid_male_vcf(tmp_path: Path) -> str:
    """DRAGEN writes male chrX genotypes as haploid; HG002's exome had 746 haploid and 17 diploid calls."""
    lines = ["##fileformat=VCFv4.2", "##contig=<ID=chrX,length=156040895>",
             '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">',
             "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tHG002"]
    lines += [f"chrX\t{1000000 + i * 100}\t.\tA\tG\t50\tPASS\t.\tGT\t0/1" for i in range(10)]  # PAR1: ignored
    lines += [f"chrX\t{3000000 + i * 400000}\t.\tA\tG\t50\tPASS\t.\tGT\t1" for i in range(300)]
    lines += [f"chrX\t{3000200 + i * 400000}\t.\tC\tT\t50\tPASS\t.\tGT\t0/1" for i in range(7)]
    header, records = lines[:4], sorted(lines[4:], key=lambda line: int(line.split("\t")[1]))
    plain = tmp_path / "male.vcf"
    plain.write_text("\n".join(header + records) + "\n")
    out = str(tmp_path / "male.vcf.gz")
    subprocess.run([BCFTOOLS, "view", "-Oz", "-o", out, str(plain)], check=True)
    subprocess.run([BCFTOOLS, "index", "-t", out], check=True)
    return out


@needs_bcftools
def test_haploid_chrx_calls_from_the_caller_give_a_male_sex_call(tmp_path):
    vcf = _haploid_male_vcf(tmp_path)
    ploidy = count_x_genotype_ploidy(BCFTOOLS, vcf, genome_build="GRCh38")
    assert ploidy == {"HG002": (300, 7)}
    calls = apply_caller_ploidy(run_sex_check(BCFTOOLS, vcf, genome_build="GRCh38"), ploidy)
    result = evaluate_sex(calls, {"HG002": "MALE"})[0]
    assert result["inferred_sex"] == "MALE" and result["status"] == "CONSISTENT"
    assert result["method"] == "CALLER_HAPLOID_X" and result["haploid_x_genotypes"] == 300


def test_diploid_chrx_calls_keep_the_guess_ploidy_result():
    calls = [SexCall("MOM", "F", -0.4, 300)]
    out = apply_caller_ploidy(calls, {"MOM": (0, 300)})
    assert out[0].predicted_sex == "F" and out[0].method == "GUESS_PLOIDY"
    # Too few calls to rely on the caller's ploidy.
    assert apply_caller_ploidy([SexCall("X", "F", -0.1, 5)], {"X": (5, 0)})[0].method == "GUESS_PLOIDY"


@needs_bcftools
@pytest.mark.parametrize("filter_value", ["PASS", "."])
def test_files_of_callers_that_apply_no_filter_are_checked_too(tmp_path, filter_value):
    """GATK, FreeBayes and bcftools write "." when no filter was applied: their files had "0 comparable sites", so a
    swapped or contaminated sample was not noticed."""
    from backend.app.domain.sample_identity_qc import AB_MIN_SITES, run_allele_balance_screen, run_fingerprint

    lines = ["##fileformat=VCFv4.2", "##contig=<ID=chr1,length=248956422>", '##FORMAT=<ID=GT,Number=1,Type=String,Description="g">',
             '##FORMAT=<ID=AD,Number=R,Type=Integer,Description="d">', "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tKID"]
    lines += [f"chr1\t{100000 + i * 1000}\t.\tA\tG\t50\t{filter_value}\t.\tGT:AD\t0/1:15,14" for i in range(AB_MIN_SITES + 100)]
    plain, out = tmp_path / "a.vcf", str(tmp_path / "a.vcf.gz")
    plain.write_text("\n".join(lines) + "\n")
    subprocess.run([BCFTOOLS, "view", "-Oz", "-o", out, str(plain)], check=True)
    assert len(run_fingerprint(BCFTOOLS, out, "KID")) > 0
    assert run_allele_balance_screen(BCFTOOLS, out, "KID")["status"] == "PASS"


@needs_bcftools
def test_a_man_with_some_heterozygous_calls_on_chrx_is_a_man(tmp_path):
    """The man of a GATK exome trio had 115 heterozygous genotypes, from similar sequence elsewhere, among 1,442 sites:
    guess-ploidy said woman, and the page showed a sex mismatch for a correct sample."""
    from backend.app.domain.sample_identity_qc import apply_x_heterozygosity, count_x_variant_genotypes

    def sample(het, hom, ref):
        return ["0/1"] * het + ["1/1"] * hom + ["0/0"] * ref

    man, woman = sample(115, 821, 495), sample(703, 480, 248)
    lines = ["##fileformat=VCFv4.2", "##contig=<ID=chrX,length=156040895>", '##FORMAT=<ID=GT,Number=1,Type=String,Description="g">',
             "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tMAN\tWOMAN"]
    lines += [f"chrX\t{3000000 + i * 100000}\t.\tA\tG\t50\tPASS\t.\tGT\t{m}\t{w}" for i, (m, w) in enumerate(zip(man, woman))]
    plain, out = tmp_path / "x.vcf", str(tmp_path / "x.vcf.gz")
    plain.write_text("\n".join(lines) + "\n")
    subprocess.run([BCFTOOLS, "view", "-Oz", "-o", out, str(plain)], check=True)
    subprocess.run([BCFTOOLS, "index", "-t", out], check=True)
    calls = apply_x_heterozygosity(run_sex_check(BCFTOOLS, out, genome_build="GRCh38"),
                                   count_x_variant_genotypes(BCFTOOLS, out, genome_build="GRCh38"))
    result = {r["sample"]: r for r in evaluate_sex(calls, {"MAN": "MALE", "WOMAN": "FEMALE"})}
    assert {k: v["status"] for k, v in result.items()} == {"MAN": "CONSISTENT", "WOMAN": "CONSISTENT"}
    between = apply_x_heterozygosity([SexCall("S", "F", -0.1, 500)], {"S": (30, 70)})
    assert evaluate_sex(between, {"S": "FEMALE"})[0]["status"] == "INSUFFICIENT_DATA"   # not a claim in either direction
