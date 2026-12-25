"""The patient's own reads: shown for every candidate, with a note when gnomAD would not trust the call."""
import pytest

from backend.app.domain.read_support import read_support
from backend.app.domain.vcf import parse_vcf


def call(zygosity="HETEROZYGOUS", failed=None, **values):
    return {"zygosity": zygosity, "format_values": {k: str(v) for k, v in values.items()}, **({"failed_filters": failed} if failed else {})}


def test_a_good_call_has_numbers_and_no_note():
    assert read_support(call(AD="21,15", AF="0.4167", DP=36, GQ=49)) == {
        "depth": 36, "variant_reads": 15, "fraction": 0.417, "genotype_quality": 49, "failed_filters": None, "notes": []}
    assert read_support(call(VAF="0.5", DP=30, GQ=50))["fraction"] == 0.5     # DeepVariant
    assert read_support({"zygosity": "HETEROZYGOUS", "format_values": {}}) is None and read_support(None) is None


@pytest.mark.parametrize(("sample", "note"), [
    (call(AD="88,12", DP=100, GQ=60), "Only 12% of the reads carry the variant"),
    (call(AD="3,3", DP=6, GQ=40), "Low read depth (6)"),
    (call(AD="20,15", DP=35, GQ=8), "Low genotype quality (8)"),
    (call(AD="20,15", DP=35, GQ=48, failed="LowDepth;DRAGENSnpHardQUAL"), "unreliable (LowDepth, DRAGENSnpHardQUAL)"),
])
def test_a_doubtful_call_says_why(sample, note):
    assert [n for n in read_support(sample)["notes"] if note in n] and len(read_support(sample)["notes"]) == 1


def test_a_single_copy_needs_fewer_reads_and_odd_values_do_not_break():
    assert read_support(call("HEMIZYGOUS", AD="0,6", DP=6, GQ=30))["notes"] == []
    odd = read_support(call(AD="10,5,5", DP=".", GQ="x", AF="0.25,0.25"))
    assert (odd["depth"], odd["fraction"], odd["genotype_quality"], odd["notes"]) == (20, None, None, [])


def test_the_callers_own_filter_reaches_the_sample_call(tmp_path):
    path = tmp_path / "a.vcf"
    path.write_text("##fileformat=VCFv4.2\n##contig=<ID=chr1,length=1000>\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS1\n"
                    "chr1\t10\t.\tA\tG\t5\tLowDepth\t.\tGT:DP\t0/1:4\nchr1\t20\t.\tA\tG\t50\tPASS\t.\tGT:DP\t0/1:40\n")
    calls = [r.sample_calls["S1"] for r in parse_vcf(str(path), sample_name="S1")]
    assert calls[0]["failed_filters"] == "LowDepth" and "failed_filters" not in calls[1]


@pytest.mark.parametrize(("chromosome", "position", "expected"), [
    ("chr7", 5973420, True),       # PMS2 exon 15, shared with PMS2CL
    ("5", 70951946, True),         # SMN1 exon 7, c.840
    ("chr17", 43045712, False),    # BRCA1
    ("chr12", 25245350, False),    # KRAS codon 12
    ("chrUn", 5, False),
])
def test_positions_that_exist_twice_in_the_genome(chromosome, position, expected):
    from types import SimpleNamespace

    from backend.app.domain.read_support import reads_at
    from backend.app.domain.repeated_regions import NOTE, in_repeated_region

    assert in_repeated_region("GRCh38", chromosome, position) is expected
    variant = SimpleNamespace(genome_build="GRCh38", chromosome=chromosome, position=position, reference="C")
    assert (NOTE in (reads_at(variant, None) or {"notes": []})["notes"]) is expected
    assert not in_repeated_region("GRCh37", chromosome, position)


def test_the_edges_of_a_region_are_one_based(monkeypatch):
    from backend.app.domain import repeated_regions

    monkeypatch.setattr(repeated_regions, "_regions", lambda: {"1": ([10], [20])})     # bases 11 to 20
    found = {p: repeated_regions.in_repeated_region("GRCh38", "1", p) for p in (10, 11, 20, 21)}
    assert found == {10: False, 11: True, 20: True, 21: False}
    assert repeated_regions.in_repeated_region("GRCh38", "1", 9, "ACG")


def test_the_laboratory_can_set_its_own_limits():
    from backend.app.domain.laboratory_policy import LaboratoryPolicyError, _validate
    from backend.app.domain.read_support import ReadLimits

    value = {"depth": 20, "depth_one_copy": 10, "genotype_quality": 30, "heterozygous_fraction": 0.3}
    limits = ReadLimits(**_validate("READ_LIMITS", {**value, "unknown": 1}))
    weak = call(AD="14,5", DP=19, GQ=25)
    assert read_support(weak)["notes"] == [] and len(read_support(weak, limits)["notes"]) == 3
    for wrong in ({}, {**value, "depth": -1}, {**value, "heterozygous_fraction": 0.7}, {**value, "genotype_quality": "x"}):
        with pytest.raises(LaboratoryPolicyError):
            _validate("READ_LIMITS", wrong)


def test_two_different_changes_at_one_place_share_the_reads():
    """15 reads: 8 with one insertion, 7 with another. The split record says AD 0,8, which is not 100%."""
    support = read_support({**call(AD="0,8", DP=15, GQ=33), "source_alt_count": 2, "zygosity": "MULTIPLE_ALTERNATE_ALLELES"})
    assert (support["variant_reads"], support["depth"], support["fraction"]) == (8, 15, 0.533)


def test_a_mans_x_chromosome_is_a_single_copy_for_the_vcf_reader_too():
    from backend.app.domain.vcf import _zygosity

    assert read_support(call(_zygosity("1"), AD="0,6", DP=6, GQ=30))["notes"] == []
