"""Moving a GRCh37 file to GRCh38: right or set aside, never silently wrong."""
import gzip
import shutil
from pathlib import Path

import pytest

from backend.app.domain import build_conversion as bc

BCFTOOLS = shutil.which("bcftools") or "/opt/bio/bin/bcftools"
#          0         1         2         3
#          0123456789012345678901234567890123456789
NEW = {"1": "ACGTACGTTTGCAACCGGTTAGGCATTTTTGCACGTACGTAC", "2": "GGGGCCCCAAAATTTTACGTGCAT"}
MAP = [("1", 0, 24, "1", 0, 1), ("1", 24, 10, "1", 30, 1),            # GRCh38 has 6 more bases after position 24
       ("2", 0, 10, "2", 19, -1)]                                       # the other strand


@pytest.fixture
def positions(tmp_path):
    path = tmp_path / "map.gz"
    path.write_bytes(gzip.compress("\n".join("\t".join(map(str, m)) for m in MAP).encode()))
    return bc.PositionMap(path)


@pytest.fixture
def converter(positions):
    return bc.Converter(lambda c: NEW[c], {"1": "chr1", "2": "chr2"}, positions)


def _r(chromosome, position, ref, alt, info=".", fmt="GT:AD:DP:GQ:PL", sample="0/1:10,12:22:99:1,2,3"):
    return [chromosome, str(position), ".", ref, alt, "50", "PASS", info, fmt, sample]


def test_a_plain_variant_keeps_everything_but_its_place(converter):
    assert converter.record(_r("1", 5, "A", "G", "AF=0.5")) == ["chr1", "5", ".", "A", "G", "50", "PASS", "AF=0.5", "GT:AD:DP:GQ:PL", "0/1:10,12:22:99:1,2,3"]
    assert converter.record(_r("chr1", 27, "C", "G"))[:2] == ["chr1", "33"]           # behind the added bases


def test_the_other_strand(converter):
    # GRCh37 2:1 is GRCh38 2:20 read backwards: T there, A here
    assert NEW["2"][19] == "T"
    assert converter.record(_r("2", 1, "A", "C"))[:5] == ["chr2", "20", ".", "T", "G"]
    # deletion ACG>A at GRCh37 1-3: GRCh38 18-20 is CGT, the deleted bases are CG and the base before is A
    moved = converter.record(_r("2", 1, "ACG", "A"))
    assert moved[:5] == ["chr2", "17", ".", "ACG", "A"]
    # the changed sequence is the same one, read on the other strand
    before, after = NEW["2"], NEW["2"][:16] + moved[4] + NEW["2"][16 + len(moved[3]):]
    assert after == before[:17] + before[19:]


def test_a_new_reference_base_changes_the_genotype_not_the_patient(converter):
    # GRCh37 said G at position 5, GRCh38 says A
    assert converter.record(_r("1", 5, "G", "A", sample="1/1:0,30:30:90:9,9,0")) == ""                    # A on both copies: nothing left
    assert converter.record(_r("1", 5, "G", "A", sample="0|1:10,12:22:99:1,2,3"))[3:] == ["A", "G", "50", "PASS", "SIRALOOM_NEW_REFERENCE_BASE", "GT:AD:DP:GQ", "1|0:12,10:22:99"]
    assert converter.record(_r("1", 5, "G", "T", sample="0/1:10,12:22:99:1,2,3"))[3:] == ["A", "G,T", "50", "PASS", "SIRALOOM_NEW_REFERENCE_BASE", "GT:AD:DP:GQ", "1/2:0,10,12:22:99"]
    assert converter.record(_r("1", 5, "G", "A,T", sample="1/2:0,10,12:22:99:x"))[4:10:5] == ["G,T", "0/2:10,0,12:22:99"]
    assert converter.record(_r("1", 5, "G", "A", sample="./.:.:.:.:."))[9] == "./.:.:.:."          # not known stays not known
    assert converter.counts["new_reference_base"] >= 4 and converter.counts["now_reference"] >= 1


def test_what_is_not_certain_is_set_aside(converter):
    assert converter.record(_r("1", 24, "GC", "G")) == "CROSSES_CHANGE"                # over the added bases
    assert converter.record(_r("1", 36, "A", "G")) == "NO_PLACE"
    assert converter.record(_r("3", 1, "A", "G")) == "NO_PLACE"
    assert converter.record(_r("GL000191.1", 1, "A", "G")) == "NOT_CHROMOSOME"
    assert converter.record(_r("1", 5, "GC", "G")) == "OTHER_BASES"                    # no single base: no genotype can be written again
    assert converter.record(_r("1", 5, "A", "<DEL>", "END=9")) == "STRUCTURAL"
    assert converter.record(_r("1", 5, "A", "A[2:7[")) == "STRUCTURAL"
    converter.old_mitochondrion = True
    assert converter.record(_r("chrM", 5, "A", "G")) == "OLD_MITOCHONDRION"


def test_an_insertion_in_a_repeat_that_became_longer_is_another_change(positions):
    # T repeat at 25-29 of GRCh38; the added bases lie inside it
    converter = bc.Converter(lambda c: NEW[c], {"1": "chr1"}, positions)
    assert converter.record(_r("1", 20, "T", "TA"))[:2] == ["chr1", "20"]              # A follows, then G: the repeat ends inside
    assert NEW["1"][22:24] == "GC"
    assert converter.record(_r("1", 23, "G", "GC")) == "CROSSES_CHANGE"                # touches the place that changed


def test_reference_blocks_of_a_gvcf(converter):
    out = converter.record(_r("1", 2, "C", "<NON_REF>", "END=20", "GT:DP", "0/0:30"))
    assert (out[1], out[7]) == ("2", "END=20")
    out = converter.record(_r("2", 1, "A", ".", "END=5", "GT:DP", "0/0:30"))
    assert (out[1], out[3], out[7]) == ("16", NEW["2"][15], "END=20")
    assert converter.record(_r("1", 20, "T", ".", "END=30", "GT:DP", "0/0:30")) == "CROSSES_CHANGE"


def _file(path: Path, rows, contigs="##contig=<ID=1>\n##contig=<ID=2>\n"):
    text = "##fileformat=VCFv4.2\n##FORMAT=<ID=GT,Number=1,Type=String,Description=\"g\">\n##INFO=<ID=DP,Number=1,Type=Integer,Description=\"d\">\n##source=GATK\n##reference=hg19.fa\n" + contigs + "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS1\n"
    path.write_text(text + "".join("\t".join(r) + "\n" for r in rows))
    return path


def _convert(tmp_path, positions, monkeypatch, rows, name="a", **more):
    monkeypatch.setattr(bc, "PositionMap", lambda *a: positions)
    monkeypatch.setattr(bc, "CHROMOSOMES", ("1", "2"))
    folder = tmp_path / name
    folder.mkdir()
    counts = bc.convert_vcf(_file(folder / "in.vcf", rows, **more), folder / "out.vcf.gz", folder / "aside.vcf.gz", bcftools=BCFTOOLS, sequence=lambda c: NEW[c],
                            names={"1": "chr1", "2": "chr2"}, lengths={c: len(s) for c, s in NEW.items()}, scratch=folder)
    read = lambda p: [line for line in gzip.decompress(p.read_bytes()).decode().splitlines()]      # noqa: E731
    return counts, read(folder / "out.vcf.gz"), read(folder / "aside.vcf.gz"), folder


@pytest.mark.skipif(not Path(BCFTOOLS).is_file(), reason="needs bcftools")
def test_a_whole_file(tmp_path, positions, monkeypatch):
    rows = [_r("2", 1, "A", "C", fmt="GT", sample="0/1"), _r("1", 27, "C", "G", fmt="GT", sample="0/1"), _r("1", 5, "A", "G", fmt="GT", sample="1/1"),
            _r("1", 24, "GC", "G", "DP=3", fmt="GT", sample="0/1"), _r("GL1", 1, "A", "G", fmt="GT", sample="0/1"), _r("1", 5, "G", "A", fmt="GT", sample="1/1")]
    counts, moved, aside, folder = _convert(tmp_path, positions, monkeypatch, rows)
    assert (counts["records"], counts["moved"], counts["set_aside"], counts["now_reference"]) == (6, 3, 2, 1)
    assert counts["records"] == counts["moved"] + counts["set_aside"] + counts["now_reference"]            # nothing disappears without a count
    assert [line.split("\t")[:2] for line in moved if line[0] != "#"] == [["chr1", "5"], ["chr1", "33"], ["chr2", "20"]]
    assert "##source=GATK" in moved and "##reference=GRCh38" in moved and not any("hg19" in line for line in moved)
    left = [line.split("\t") for line in aside if line[0] != "#"]
    assert [(f[1], f[7]) for f in left] == [("24", "SIRALOOM_SET_ASIDE=CROSSES_CHANGE;DP=3"), ("1", "SIRALOOM_SET_ASIDE=NOT_CHROMOSOME")]
    _, _, _, again = _convert(tmp_path, positions, monkeypatch, rows, "b")
    for name in ("out.vcf.gz", "aside.vcf.gz"):                         # a repetition after a crash gives the same bytes
        assert (folder / name).read_bytes() == (again / name).read_bytes()


@pytest.mark.skipif(not Path(BCFTOOLS).is_file(), reason="needs bcftools")
def test_a_file_that_is_not_grch37_is_refused(tmp_path, positions, monkeypatch):
    wrong = [_r("1", n % 20 + 1, "A" if NEW["1"][n % 20] != "A" else "C", "G" if NEW["1"][n % 20] != "G" else "T", fmt="GT", sample="0/1") for n in range(60)]
    with pytest.raises(bc.ConversionRefused, match="does not fit GRCh37: only 0 %"):
        _convert(tmp_path, positions, monkeypatch, wrong)
    with pytest.raises(bc.ConversionRefused, match="No variant"):
        _convert(tmp_path, positions, monkeypatch, [_r("GL1", 1, "A", "G")], "b")


@pytest.mark.parametrize("old,place,new", [
    ("7", 117199646, 117559592),        # CFTR p.Phe508del region
    ("17", 41245466, 43093449),         # BRCA1
    ("17", 36104650, 37744659),         # HNF1B: missing in the Ensembl map, present in the NCBI one
    ("10", 48388000, None),             # RBP3: only in the NCBI map, on the other strand
    ("14", 24731000, None),             # TGM1: only in the Ensembl map
    ("X", 153780000, None), ("MT", 1555, 1555)])
def test_known_places_in_the_real_map(old, place, new):
    found = bc.PositionMap().find(old, place - 1, place)
    assert not isinstance(found, str), found
    assert found[0] == old and (new is None or found[1] + 1 == new)
