"""Random family files against an independent calculation: every allele, copy number, read count and the parent it came from.

The expected values are calculated here from the original record, without the code of the program. Found with it on 31 December
2026: a parent whose genotype was read only for one copy (./0) counted as free of the variant.
"""
import random
import shutil
import subprocess

import pytest

from backend.app.application.triage import parental_origin
from backend.app.config import settings
from backend.app.domain.family_genotypes import one_call_per_allele, read_family_genotypes
from backend.app.domain.normalization import iter_normalized_vcf
from backend.app.domain.variant_identity import canonical_key, stable_variant_uuid
from backend.app.domain.vcf_tools import bcftools_available, normalize_vcf_with_bcftools

pytestmark = pytest.mark.skipif(not bcftools_available(settings.bcftools_executable) or not shutil.which("samtools"), reason="needs bcftools and samtools")
LENGTH = 20_000


def _sequence(r: random.Random) -> str:
    bases = [r.choice("ACGT") for _ in range(LENGTH)]
    for _ in range(250):                       # repeats: the same change can be written at many places
        at, unit = r.randrange(100, LENGTH - 200), "".join(r.choice("ACGT") for _ in range(r.choice([1, 1, 2, 3, 4])))
        repeat = unit * r.randrange(3, 15)
        bases[at:at + len(repeat)] = repeat
    return "".join(bases)[:LENGTH]


def _leftmost(sequence: str, position: int, ref: str, alt: str) -> tuple[int, str, str]:
    while True:
        if ref and alt and ref[-1] == alt[-1]:
            ref, alt = ref[:-1], alt[:-1]
        elif not ref or not alt:
            position -= 1
            ref, alt = sequence[position - 1] + ref, sequence[position - 1] + alt
        else:
            break
    while len(ref) > 1 and len(alt) > 1 and ref[0] == alt[0]:
        ref, alt, position = ref[1:], alt[1:], position + 1
    return position, ref, alt


def _genotype(r: random.Random, alleles: int) -> str:
    copies = [str(r.choice([0, 0, 1, *range(alleles + 1)])) for _ in range(2)]
    if r.random() < 0.1:
        copies[r.randrange(2)] = "."
    return r.choice("/|").join(copies)


def _carries(genotype: str, allele: int) -> bool | None:
    copies = genotype.replace("|", "/").split("/")
    return True if str(allele) in copies else None if "." in copies else False


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_random_family_file(tmp_path, seed):
    r = random.Random(seed)
    sequence = _sequence(r)
    fasta = tmp_path / "r.fa"
    fasta.write_text(">chr20\n" + "\n".join(sequence[i:i + 60] for i in range(0, LENGTH, 60)) + "\n")
    subprocess.run(["samtools", "faidx", str(fasta)], check=True)
    lines = ["##fileformat=VCFv4.2", f"##contig=<ID=chr20,length={LENGTH}>", '##FILTER=<ID=PASS,Description="p">',
             '##FORMAT=<ID=GT,Number=1,Type=String,Description="g">', '##FORMAT=<ID=AD,Number=R,Type=Integer,Description="a">',
             "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tKID\tMOM\tDAD"]
    expected: dict[tuple[int, str, str], list] = {}
    position = 50
    while (position := position + r.randrange(25, 90)) < LENGTH - 300:
        ref, alts = sequence[position - 1:position - 1 + r.choice([1, 1, 1, 3, 6])], []
        for _ in range(r.choice([1, 1, 2, 3])):
            alt = r.choice([r.choice("ACGT") + ref[1:], ref[0] + "".join(r.choice(ref[0] + "ACGT") for _ in range(r.randrange(1, 6))) + ref[1:], ref[0]])
            if alt != ref and alt not in alts:
                alts.append(alt)
        if not alts:
            continue
        family = [_genotype(r, len(alts)) for _ in range(3)]
        if not set(family[0]) & set("123"):
            family[0] = "0/1"
        depths = [[r.randrange(60) for _ in range(len(alts) + 1)] for _ in range(3)]
        lines.append("\t".join(["chr20", str(position), ".", ref, ",".join(alts), "50", "PASS", ".", "GT:AD",
                                *(f"{g}:{','.join(map(str, d))}" for g, d in zip(family, depths))]))
        for number, alt in enumerate(alts, 1):
            expected.setdefault(_leftmost(sequence, position, ref, alt), []).append((number, family, depths))
    source, result = tmp_path / "in.vcf", tmp_path / "out.vcf.gz"
    source.write_text("\n".join(lines) + "\n")
    normalize_vcf_with_bcftools(source, result, reference_fasta=fasta)

    family_calls: dict = {}
    for call, _ in one_call_per_allele(read_family_genotypes(settings.bcftools_executable, str(result), ["DAD", "KID", "MOM"], "GRCh38")):
        family_calls.setdefault(call.variant_id, {})[call.sample] = call
    patient = {(v.position, v.reference, v.alternate): v.sample_call for v in iter_normalized_vcf(result, "GRCh38", sample_name="KID")}
    assert len(family_calls) == len(expected) > 300
    once = {key: rows[0] for key, rows in expected.items() if len(rows) == 1}
    for key, (number, (kid, mother, father), depths) in once.items():
        calls = family_calls[stable_variant_uuid(canonical_key("GRCh38", "chr20", *key))]
        for name, genotype, depth in (("KID", kid, depths[0]), ("MOM", mother, depths[1]), ("DAD", father, depths[2])):
            assert calls[name].genotype.replace("|", "/").split("/").count("1") == genotype.replace("|", "/").split("/").count(str(number)), (key, genotype)
            assert calls[name].allele_depths == f"{depth[0]},{depth[number]}", (key, name)
        if _carries(kid, number):
            assert patient[key]["selected_alt_dosage"] == kid.replace("|", "/").split("/").count(str(number)), (key, kid)
        assert parental_origin(calls["MOM"].genotype, calls["DAD"].genotype) == {
            (True, False): "MATERNAL", (False, True): "PATERNAL", (False, False): "DE_NOVO_CANDIDATE", (True, True): "AMBIGUOUS",
            (True, None): "MATERNAL_ONE_PARENT_TESTED", (None, True): "PATERNAL_ONE_PARENT_TESTED"}.get(
                (_carries(mother, number), _carries(father, number)), "UNKNOWN"), (key, mother, father)
