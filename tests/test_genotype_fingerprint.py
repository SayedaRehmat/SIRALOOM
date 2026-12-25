"""Hazard A6: genotype fingerprint to catch the same person under two cases, or a swapped file.

Measured on public GIAB samples (chr1, first ~50 Mb): same person across technologies (HG003 Illumina
DeepVariant vs PacBio DeepTrio) 0.987 / 0.990, HG002 GIAB truth vs DeepTrio 1.0 / 0.999; parent-child
(HG002-HG003) about 0.81 / 0.75; unrelated (HG003-HG004) about 0.69 / 0.62.
"""
import random

from backend.app.domain.sample_identity_qc import compare_fingerprints, genotype_fingerprint


def _person(seed, n=3000):
    rng = random.Random(seed)
    return {("1", 64 * rng.randint(1, 4_000_000), "A"): rng.choice(["0/1", "1/1"]) for _ in range(n)}


def _vcf_rows(person, keep=1.0, seed=0):
    rng = random.Random(seed)
    return [("chr" + c, str(p), a, gt) for (c, p, a), gt in person.items() if rng.random() < keep]


def test_same_person_from_two_files_is_recognised():
    me = _person(1)
    a = genotype_fingerprint(_vcf_rows(me, keep=0.97, seed=2))
    b = genotype_fingerprint(_vcf_rows(me, keep=0.97, seed=3))
    assert compare_fingerprints(a, b)["status"] == "SAME_PERSON"


def test_unrelated_people_are_different():
    shared = _person(5, 1500)                                   # common variants both carry
    me = {**_person(1, 1500), **shared}
    other = {**_person(9, 1500), **shared}
    assert compare_fingerprints(genotype_fingerprint(_vcf_rows(me)), genotype_fingerprint(_vcf_rows(other)))["status"] == "DIFFERENT"


def test_only_autosomes_at_sampled_positions_are_used_and_small_files_are_not_judged():
    rows = [("chrX", "64", "A", "0/1"), ("chr1", "65", "A", "0/1"), ("chr1", "128", "A", "0/0"), ("chr1", "192", "A", "1|1")]
    assert genotype_fingerprint(rows) == ["1:192:A:1/1"]
    assert compare_fingerprints(["1:64:A:0/1"], ["1:64:A:0/1"])["status"] == "INSUFFICIENT_DATA"
