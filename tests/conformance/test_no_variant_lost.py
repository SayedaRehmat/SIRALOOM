"""Every DNA change that a caller reports for the patient must come out of normalization.

The older generated-file test only counted records ("each has one disposition"), and a set-aside record satisfied it.
That is how variants next to "*" were lost without a failing test. Here the expected answer is computed without the
router: each written-out allele named by a genotype, normalized by the pure-Python normaliser, must be in the result.
"""
import gzip
import os
import random
import shutil

import pytest

from backend.app.domain.normalization import normalize_alleles
from backend.app.domain.reference import FastaReference
from backend.app.domain.vcf_tools import normalize_vcf_with_bcftools, route_vcf_records
from tests.conformance.vcf_fuzz import REF_SEQ, reference

CASES = int(os.environ.get("SIRALOOM_FUZZ_CASES", "120"))
COMPANIONS = ["*", "<DEL>", "<DUP>", "<INS>", "<CNV>", "<NON_REF>", "<STR12>", "BND"]
INFO = [".", "DP=20", "SVTYPE=DEL;END={end}", "RU=AC;RPA=4,5", "SVTYPE=INDEL", "CN=1"]
FORMATS = ["GT", "GT:CN", "GT:DP"]


def _record(rng, pos, samples):
    base = REF_SEQ[pos - 1]
    ref = REF_SEQ[pos - 1:pos + rng.choice([0, 0, 0, 1, 4])]
    choices = [b + ref[1:] for b in "ACGT" if b != base] + [ref + "TT", ref + "ACACAC", base if len(ref) > 1 else base + "G"]
    alts = rng.sample(choices, rng.choice([0, 1, 1, 1, 2]))
    companions = rng.sample(COMPANIONS, rng.choice([0, 1, 1, 2]) if alts else 1)
    wildcard = rng.choice(["<NON_REF>", "<*>"])      # a file uses one of the two names, never both
    alts += [{"BND": f"{base}]chr1:20]", "<NON_REF>": wildcard}.get(c, c) for c in companions]
    if rng.random() < 0.5:
        rng.shuffle(alts)
    fmt = rng.choice(FORMATS)
    calls = []
    for _ in range(samples):
        alleles = [rng.choice([str(rng.randint(0, len(alts)))] * 5 + ["."]) for _ in range(rng.choice([2, 2, 2, 1]))]
        calls.append(rng.choice("/|").join(alleles))
    line = ["chr1", str(pos), ".", ref, ",".join(alts), "50", "PASS", rng.choice(INFO).format(end=pos + 20), fmt,
            *[c + (":2" if ":" in fmt else "") for c in calls]]
    named = {int(a) for c in calls for a in c.replace("|", "/").split("/") if a not in {".", "0"}}
    return line, [(pos, ref, alts[i - 1]) for i in named if set(alts[i - 1]) <= set("ACGT")]


@pytest.mark.skipif(shutil.which("bcftools") is None, reason="needs bcftools")
@pytest.mark.parametrize("seed", range(CASES))
def test_every_called_dna_change_is_normalized(tmp_path, seed):
    rng = random.Random(seed)
    samples = rng.choice([1, 1, 3])
    records = [_record(rng, pos, samples) for pos in sorted(rng.sample(range(2, len(REF_SEQ) - 30), 15))]
    header = [
        "##fileformat=VCFv4.2", f"##contig=<ID=chr1,length={len(REF_SEQ)}>",
        '##INFO=<ID=DP,Number=1,Type=Integer,Description="Depth">',
        '##INFO=<ID=END,Number=1,Type=Integer,Description="End">',
        '##INFO=<ID=SVTYPE,Number=1,Type=String,Description="Type">',
        '##INFO=<ID=RU,Number=1,Type=String,Description="Repeat unit (GATK)">',
        '##INFO=<ID=RPA,Number=.,Type=Integer,Description="Repeats per allele (GATK)">',
        '##INFO=<ID=CN,Number=1,Type=Integer,Description="Copy number">',
        '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">',
        '##FORMAT=<ID=CN,Number=1,Type=Integer,Description="Copy number">',
        '##FORMAT=<ID=DP,Number=1,Type=Integer,Description="Depth">',
        "\t".join("#CHROM POS ID REF ALT QUAL FILTER INFO FORMAT".split() + [f"S{i}" for i in range(samples)]),
    ]
    source = tmp_path / "in.vcf"
    source.write_text("\n".join(header + ["\t".join(line) for line, _ in records]) + "\n", encoding="utf-8")
    fasta = reference(tmp_path)

    genome = FastaReference(str(fasta))
    expected = set()
    for _line, called in records:
        for pos, ref, alt in called:
            variant = normalize_alleles(chrom="chr1", pos1=pos, ref=ref, alt=alt, reference=genome).variant
            expected.add((variant.position, variant.reference, variant.alternate))

    routing = route_vcf_records(source, tmp_path / "routed", reference_contig_lengths={"chr1": len(REF_SEQ)})
    assert routing["record_reconciliation"]["balanced"]
    assert routing["set_aside_called_variants"] == {}
    found = set()
    if routing["sequence_path"]:
        output = tmp_path / "out.vcf.gz"
        normalize_vcf_with_bcftools(routing["sequence_path"], output, reference_fasta=fasta)
        with gzip.open(output, "rt") as handle:
            rows = [line.split("\t", 5) for line in handle if not line.startswith("#")]
        assert all(set(row[4]) <= set("ACGTN") for row in rows)
        found = {(int(row[1]), row[3], row[4]) for row in rows}
    assert expected <= found, f"lost: {sorted(expected - found)}"
