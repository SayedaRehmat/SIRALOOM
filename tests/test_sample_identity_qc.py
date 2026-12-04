import random
import shutil
import subprocess
from pathlib import Path

import pytest

from backend.app.domain.sample_identity_qc import (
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
