"""ISCN 2020 names: the cytogenetic name a karyotype or microarray report carries, beside the HGVS name."""
from __future__ import annotations

import gzip

import pytest

from backend.app.chromosomes.interpret import interpret, iscn_name
from backend.app.chromosomes.results import parse
from backend.app.domain.iscn import (
    BandError,
    CytoBands,
    array_name,
    installed_bands,
    karyotype,
    mosaic,
    rearrangement_name,
)
from tests.test_chromosomes import _typed, _vcf

ROWS = [("chr7", 0, 2800000, "p22.3"), ("chr7", 72000000, 77500000, "q11.23"), ("chr9", 130000000, 133000000, "q34.1"),
        ("chr22", 21000000, 23000000, "q11.23"), ("chr3", 50000000, 55000000, "p21.1"), ("chr3", 180000000, 190000000, "q27.1"),
        ("chr5", 130000000, 140000000, "q31.1")]


def _file(folder, *, zipped: bool = False, rows=ROWS) -> str:
    text = "".join(f"{c}\t{s}\t{e}\t{n}\tgneg\n" for c, s, e, n in rows)
    path = folder / ("cytoBand.txt.gz" if zipped else "cytoBand.txt")
    if zipped:
        path.write_bytes(gzip.compress(text.encode()))
    else:
        path.write_text(text)
    return str(path)


@pytest.fixture
def bands(tmp_path) -> CytoBands:
    return CytoBands.read(_file(tmp_path))


def test_a_band_is_read_from_the_file_of_the_build(bands):
    assert bands.band("7", 72726578) == "q11.23"
    assert bands.band("chr7", 72726578) == "q11.23"
    assert bands.band("7", 50) == "p22.3"
    assert bands.band("7", 90000000) is None, "outside every band: no guess"
    assert bands.band("13", 1) is None


def test_a_change_inside_one_band_and_across_two(bands):
    assert bands.span("7", 72726578, 74139390) == "q11.23"
    assert bands.span("3", 51000000, 185000000) == "p21.1q27.1"


def test_the_file_may_be_compressed(tmp_path):
    assert CytoBands.read(_file(tmp_path, zipped=True)).band("7", 72726578) == "q11.23"


def test_a_missing_or_empty_file_is_refused(tmp_path):
    with pytest.raises(BandError):
        CytoBands.read(tmp_path / "nothing.txt")
    empty = tmp_path / "empty.txt"
    empty.write_text("track name=x\n")
    with pytest.raises(BandError):
        CytoBands.read(empty)


def test_the_name_of_a_copy_number_follows_iscn_2020(bands):
    """ISCN 2020, chapter 13: arr[build] band(start_end)xcopies, with thousands separators."""
    assert array_name(bands, chromosome="7", start=72726578, end=74139390,
                      copies=1) == "arr[GRCh38] 7q11.23(72,726,578_74,139,390)x1"
    assert array_name(bands, chromosome="chr3", start=51000000, end=185000000,
                      copies=3) == "arr[GRCh38] 3p21.1q27.1(51,000,000_185,000,000)x3"


def test_without_a_band_file_no_name_is_invented(bands):
    assert array_name(None, chromosome="7", start=72726578, end=74139390, copies=1) is None
    assert array_name(bands, chromosome="13", start=1, end=2, copies=1) is None, "no band for that chromosome"
    assert rearrangement_name(None, kind="TRANSLOCATION", chromosome="9", position=1) is None


def test_the_name_of_a_rearrangement_follows_iscn_2020(bands):
    assert rearrangement_name(bands, kind="TRANSLOCATION", chromosome="9", position=131000000,
                              other_chromosome="22", other_position=22000000) == "t(9;22)(q34.1;q11.23)"
    assert rearrangement_name(bands, kind="INVERSION", chromosome="3", position=51000000,
                              other_position=185000000) == "inv(3)(p21.1q27.1)"
    assert rearrangement_name(bands, kind="INSERTION", chromosome="5", position=131000000) == "ins(5)(q31.1)"
    assert rearrangement_name(bands, kind="SOMETHING_ELSE", chromosome="5", position=131000000) is None


def test_a_karyotype_counts_the_chromosomes():
    assert karyotype(x_copies=2, y_copies=0) == "46,XX"
    assert karyotype(x_copies=1, y_copies=1) == "46,XY"
    assert karyotype(x_copies=1, y_copies=0) == "45,X"
    assert karyotype(x_copies=2, y_copies=1) == "47,XXY"
    assert karyotype(x_copies=1, y_copies=1, autosome_changes={"21": 3}) == "47,XY,+21"
    assert karyotype(x_copies=2, y_copies=0, autosome_changes={"7": 1}) == "45,XX,-7"
    assert karyotype(x_copies=2, y_copies=0, autosome_changes={"21": 3, "7": 1}) == "46,XX,-7,+21"
    assert karyotype(x_copies=1, y_copies=1, autosome_changes={"8": 4}) == "48,XY,+8,+8"


def test_a_mixture_of_cell_lines_is_written_as_iscn_writes_it():
    """ISCN 2020, chapter 11: mos, each line with its count in brackets, largest first as given."""
    assert mosaic([("47,XX,+21", 25), ("46,XX", 75)]) == "mos 47,XX,+21[25]/46,XX[75]"
    assert mosaic([("46,XX", 100)]) == "46,XX"
    assert mosaic([("46,XX", 100), ("47,XX,+21", 0.2)]) == "46,XX", "a line below half a percent is not written"
    assert mosaic([]) == ""


def _iscn_of(data, ordered=True) -> str | None:
    counts = parse(data, filename="x", sample="S1", sex_chromosomes=ordered)
    return iscn_name(counts, interpret(counts)[1])


def test_a_chromosome_result_carries_its_iscn_without_any_band_file():
    assert _iscn_of(_vcf()) == "46,XX"
    assert _iscn_of(_vcf(reference="XY", c21=1.5)) == "47,XY,+21"
    assert _iscn_of(_vcf(reference="XY", c7=0.5)) == "45,XY,-7"
    assert _iscn_of(_vcf(reference="XY", c21=1.5, c18=1.5)) == "48,XY,+18,+21"


def test_a_typed_karyotype_and_a_mixture_keep_their_shares():
    assert _iscn_of(_typed(changes=[("21", 3, 100)], lines=[("46,XX", 100)])) == "47,XX,+21"
    assert _iscn_of(_typed(changes=[("21", 3, 25)], lines=[("46,XX", 100)])) == "mos 47,XX,+21[25]/46,XX[75]"
    assert _iscn_of(_typed(lines=[("45,X", 80), ("46,XX", 20)])) == "mos 45,X[80]/46,XX[20]"


def test_nothing_is_written_where_siraloom_cannot_know_which_line_carries_the_change():
    assert _iscn_of(_typed(changes=[("21", 3, 30)], lines=[("45,X", 50), ("46,XX", 50)])) is None
    assert _iscn_of(_vcf(), ordered=False) is None, "the sex chromosomes were not read: no karyotype"


def test_the_laboratory_installs_the_band_file(tmp_path, monkeypatch):
    import backend.app.domain.iscn as module
    from backend.app.config import settings

    module._CACHE.clear()
    monkeypatch.setattr(settings, "cytogenetic_bands_file", None, raising=False)
    assert installed_bands() is None
    module._CACHE.clear()
    monkeypatch.setattr(settings, "cytogenetic_bands_file", _file(tmp_path), raising=False)
    assert installed_bands().band("7", 72726578) == "q11.23"
    module._CACHE.clear()
    monkeypatch.setattr(settings, "cytogenetic_bands_file", str(tmp_path / "gone.txt"), raising=False)
    assert installed_bands() is None, "a bad path must not stop an analysis"
    module._CACHE.clear()


def test_a_copy_number_call_is_named_in_both_nomenclatures(tmp_path, monkeypatch):
    import backend.app.domain.iscn as module
    from backend.app.cnv.calls import CnvCall
    from backend.app.cnv.workflow import hgvs, iscn_of
    from backend.app.config import settings

    call = CnvCall(kind="LOSS", chromosome="7", start=72726578, end=74139390, alternate="<DEL>", record_id=None,
                   genotype="0/1", copy_number=1, zygosity="HETEROZYGOUS", quality=None, filters="PASS")
    module._CACHE.clear()
    monkeypatch.setattr(settings, "cytogenetic_bands_file", _file(tmp_path), raising=False)
    assert iscn_of(call) == "arr[GRCh38] 7q11.23(72,726,578_74,139,390)x1"
    assert hgvs(call) == "NC_000007.14:g.72726578_74139390del"
    module._CACHE.clear()
    monkeypatch.setattr(settings, "cytogenetic_bands_file", None, raising=False)
    assert iscn_of(call) is None
    module._CACHE.clear()
