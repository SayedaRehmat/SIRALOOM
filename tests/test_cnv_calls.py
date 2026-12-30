"""Reading copy-number calls as the common callers write them."""
from collections import Counter

import pytest

from backend.app.cnv.calls import read_calls
from tests.cnv_data import VCF_HEAD, record


def _read(tmp_path, *lines, sex=None):
    path = tmp_path / "c.vcf"
    path.write_text(VCF_HEAD + "".join(lines))
    left_out = Counter()
    return list(read_calls(path, sample="S1", sex=sex, left_out=left_out)), dict(left_out)


def test_a_deletion_and_a_duplication(tmp_path):
    (loss, gain), left_out = _read(tmp_path, record("1", 101, 200), record("X", 501, 900, "<DUP:TANDEM>", copies=3), sex="FEMALE")
    assert (loss.kind, loss.start, loss.end, loss.length, loss.zygosity, loss.copy_number) == ("LOSS", 101, 200, 100, "HETEROZYGOUS", 1)
    assert (gain.kind, gain.chromosome, gain.alternate) == ("GAIN", "X", "<DUP>") and not left_out


@pytest.mark.parametrize("caller,line,expected", [
    ("DRAGEN", "chr1\t100\tDRAGEN:LOSS\tN\t<DEL>\t99\tPASS\tSVLEN=-100;SVTYPE=CNV;END=200\tGT:SM:CN:BC:PE\t0/1:0.5:1:9:0,0\n", ("LOSS", 101, 200, "HETEROZYGOUS")),
    ("DRAGEN, both copies", "chr1\t100\tx\tN\t<DEL>\t99\tPASS\tEND=200\tGT:CN\t1/1:0\n", ("LOSS", 101, 200, "HOMOZYGOUS_ALTERNATE")),
    ("GATK gCNV", "chr1\t100\tCNV_1\tN\t<DEL>,<DUP>\t88\t.\tEND=200\tGT:CN:NP\t2:3:7\n", ("GAIN", 101, 200, "HETEROZYGOUS")),
    ("GATK gCNV loss", "chr1\t100\tCNV_1\tN\t<DEL>,<DUP>\t88\t.\tEND=200\tGT:CN:NP\t1:1:7\n", ("LOSS", 101, 200, "HETEROZYGOUS")),
    ("Manta", "chr1\t100\tMantaDEL\tC\t<DEL>\t999\tPASS\tSVTYPE=DEL;SVLEN=-100;CIPOS=-5,5\tGT:PR\t0/1:9,9\n", ("LOSS", 101, 200, "HETEROZYGOUS")),
    ("copy number only", "chr1\t100\tx\tN\t<CNV>\t.\tPASS\tEND=200\tCN\t4\n", ("GAIN", 101, 200, "NOT_DETERMINED")),
])
def test_the_forms_of_the_callers(tmp_path, caller, line, expected):
    (call,), _ = _read(tmp_path, line)
    assert (call.kind, call.start, call.end, call.zygosity) == expected
    assert call.genotype


def test_what_is_not_read_is_counted_with_its_reason(tmp_path):
    calls, left_out = _read(
        tmp_path, "chr1\t9\tx\tA\tG\t.\tPASS\t.\tGT\t0/1\n", "chr1\t9\tx\tN\t<INV>\t.\tPASS\tEND=99\tGT\t0/1\n", "chr1\t9\tx\tN\tN[chr2:5[\t.\tPASS\t.\tGT\t0/1\n",
        "chr1\t9\tx\tN\t.\t.\tPASS\tEND=99\tGT:CN\t./.:2\n", record("1", 10, 99, filters="cnvQual"), record("1", 10, 99, genotype="0/0", copies=2),
        record("Un_KI270302v1", 10, 99), "chr1\t9\tx\tN\t<DEL>\t.\tPASS\t.\tGT\t0/1\n", record("X", 10, 99, "<CNV>", genotype="./.", copies=1),
        record("1", 10, 99, "<CNV>", genotype="./.", copies=2))
    assert not calls
    assert left_out == {"SEQUENCE_VARIANT": 1, "OTHER_STRUCTURAL_VARIANT": 2, "NO_COPY_NUMBER_CHANGE": 2, "FILTERED_BY_THE_CALLER": 1,
                        "NOT_CARRIED_BY_THE_SAMPLE": 1, "OUTSIDE_PRIMARY_CHROMOSOMES": 1, "END_UNKNOWN": 1, "DIRECTION_UNKNOWN": 1}


def test_the_x_chromosome_depends_on_the_sex(tmp_path):
    one_copy = record("X", 10, 99, "<CNV>", genotype="./.", copies=1)
    assert _read(tmp_path, one_copy, sex="MALE") == ([], {"NO_COPY_NUMBER_CHANGE": 1})
    (call,), _ = _read(tmp_path, one_copy, sex="FEMALE")
    assert call.kind == "LOSS"
    (call,), _ = _read(tmp_path, record("X", 10, 99, copies=0, genotype="1"), sex="MALE")
    assert call.zygosity == "HEMIZYGOUS"
    assert _read(tmp_path, record("Y", 10, 99, copies=0), sex="FEMALE") == ([], {"CHROMOSOME_NOT_EXPECTED_IN_THIS_SEX": 1})


def test_a_file_of_another_sample_is_refused(tmp_path):
    path = tmp_path / "c.vcf"
    path.write_text(VCF_HEAD)
    with pytest.raises(ValueError, match="Sample S2"):
        list(read_calls(path, sample="S2"))
