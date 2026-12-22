"""A record with "*" beside a real variant: the variant belongs to the patient and must be analysed.

GATK writes ALT "*,G" with genotype 1/2 when one copy of a position is deleted and the other is changed. Setting such
records aside removed 17,666 real variants of a GATK genome (NIST truth-set comparison, 22 December 2026).
"""
import shutil

import pytest

from backend.app.domain.normalization import iter_normalized_vcf
from backend.app.domain.vcf_tools import normalize_vcf_with_bcftools, route_vcf_records

HEADER = (
    "##fileformat=VCFv4.2\n##contig=<ID=chr1,length=60>\n"
    '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">\n'
    '##FORMAT=<ID=AD,Number=R,Type=Integer,Description="Allelic depths">\n'
    "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tHG002\n"
)
SEQUENCE = "GATTACAGTGGACCTTGACGTACGATCGATTGCATGCCATTGACCGATACGGATTACAGC"


def _route(tmp_path, records):
    source = tmp_path / "in.vcf"
    source.write_text(HEADER + "".join(records), encoding="utf-8")
    return route_vcf_records(source, tmp_path / "routed")


def test_only_records_with_nothing_but_a_star_are_set_aside(tmp_path):
    routing = _route(tmp_path, [
        "chr1\t8\t.\tGTGGA\tG\t50\t.\t.\tGT:AD\t0/1:9,9\n",
        "chr1\t10\t.\tG\t*,C\t50\t.\t.\tGT:AD\t1/2:0,9,9\n",
        "chr1\t11\t.\tG\t*\t50\t.\t.\tGT:AD\t0/1:9,9\n",
    ])
    assert routing["sequence_records"] == 2
    assert routing["star_alleles_beside_variants"] == 1
    assert routing["spanning_deletion_records"] == 1
    assert routing["record_reconciliation"]["balanced"] is True


@pytest.mark.skipif(shutil.which("bcftools") is None, reason="needs bcftools")
@pytest.mark.parametrize("alts, genotype, depths, selected", [
    ("*,C", "1/2", "0,7,6", {"C": "6"}),
    ("C,*", "1/2", "0,7,6", {"C": "7"}),
    ("C,*,T", "1/3", "0,7,0,6", {"C": "7", "T": "6"}),
    ("*,C", "0/2", "8,0,6", {"C": "6"}),
])
def test_the_variant_beside_a_star_is_normalized_with_its_own_genotype(tmp_path, alts, genotype, depths, selected):
    reference = tmp_path / "ref.fa"
    reference.write_text(f">chr1\n{SEQUENCE}\n", encoding="utf-8")
    (tmp_path / "ref.fa.fai").write_text("chr1\t60\t6\t60\t61\n", encoding="utf-8")
    base = SEQUENCE[9]
    routing = _route(tmp_path, [
        f"chr1\t8\t.\t{SEQUENCE[7:12]}\t{SEQUENCE[7]}\t50\t.\t.\tGT:AD\t0/1:9,9\n",
        f"chr1\t10\t.\t{base}\t{alts}\t50\t.\t.\tGT:AD\t{genotype}:{depths}\n",
    ])
    output = tmp_path / "out.vcf.gz"
    stats = normalize_vcf_with_bcftools(routing["sequence_path"], output, reference_fasta=reference)
    assert stats["source_child_reconciliation"]["balanced"] is True

    variants = list(iter_normalized_vcf(str(output), "GRCh38"))
    assert all(v.alternate != "*" for v in variants)
    here = {v.alternate: v for v in variants if v.position == 10}
    assert set(here) == set(selected)
    for alternate, depth in selected.items():
        call = here[alternate].sample_call
        assert call["source_genotype"] == genotype
        assert call["selected_alt_dosage"] == 1            # one copy: never shown as homozygous
        assert call["original_source_alt_index"] == alts.split(",").index(alternate) + 1
        assert depth in str(call)


@pytest.mark.skipif(shutil.which("bcftools") is None, reason="needs bcftools")
def test_a_variant_is_not_set_aside_with_a_symbolic_or_wildcard_neighbour(tmp_path):
    reference = tmp_path / "ref.fa"
    reference.write_text(f">chr1\n{SEQUENCE}\n", encoding="utf-8")
    (tmp_path / "ref.fa.fai").write_text("chr1\t60\t6\t60\t61\n", encoding="utf-8")
    routing = _route(tmp_path, [
        f"chr1\t10\t.\t{SEQUENCE[9]}\tC,<DEL>\t50\t.\tEND=30\tGT:AD\t1/2:0,7,6\n",
        f"chr1\t12\t.\t{SEQUENCE[11]}\tG,<NON_REF>\t50\t.\t.\tGT:AD\t./1:0,7,0\n",
        f"chr1\t14\t.\t{SEQUENCE[13]}\tG,<NON_REF>\t50\t.\t.\tGT:AD\t0/2:7,0,7\n",
    ])
    assert routing["sequence_records"] == 2
    assert routing["symbolic_alleles_beside_variants"] == 1       # listed as not interpreted; the report gate counts it
    assert routing["gvcf_unresolved_variant_records"] == 1        # the genotype names only "some other allele"
    assert routing["set_aside_called_variants"] == {}
    output = tmp_path / "out.vcf.gz"
    normalize_vcf_with_bcftools(routing["sequence_path"], output, reference_fasta=reference)
    assert [(v.position, v.alternate) for v in iter_normalized_vcf(str(output), "GRCh38")] == [(10, "C"), (12, "G")]
