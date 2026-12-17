"""ClinGen SVI BA1 exception list: common pathogenic or uncertain variants are never classified Benign on frequency."""
import pytest

from backend.app.acmg.assessment_service import SVI_BA1_EXCEPTIONS, _svi_ba1_exception


@pytest.mark.parametrize("gene,hgvs", [
    ("HFE", "ENST00000357618.10:c.845G>A"),
    ("HFE", "NM_000410.4:c.187C>G"),
    ("GJB2", "NM_004004.6:c.109G>A"),
    ("BTD", "c.1330G>C"),
    ("ACAD9", "NM_014049.5:c.-44_-41dupTAAG"),
    ("ACAD9", "ENST00000308982.12:c.-44_-41dup"),
    ("acads", "c.511C>T"),
])
def test_listed_variants_match(gene, hgvs):
    assert _svi_ba1_exception(gene, hgvs)


@pytest.mark.parametrize("gene,hgvs", [("HFE", "c.846G>A"), ("GJB2", "c.35delG"), (None, "c.845G>A"), ("HFE", None)])
def test_other_variants_do_not_match(gene, hgvs):
    assert not _svi_ba1_exception(gene, hgvs)


def test_list_has_the_nine_published_variants():
    assert len(SVI_BA1_EXCEPTIONS) == 9
