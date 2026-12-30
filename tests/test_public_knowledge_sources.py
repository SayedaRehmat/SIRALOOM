"""The public sources a laboratory installs: MITOMAP, DGV and DECIPHER.

None of these files ships with SIRALOOM, and none is fetched. The laboratory installs what it is licensed for; without
a file the lane runs exactly as before. What a catalog holds is shown to the reviewer and never turned into a class.
"""
from __future__ import annotations

import gzip

import pytest

from backend.app.cnv.points import GAIN, LOSS
from backend.app.cnv.sources import CnvCatalog, SourceError
from backend.app.mito.mitomap import Mitomap

DGV = ("variantaccession\tchr\tstart\tend\tvarianttype\tvariantsubtype\treference\tsamplesize\tobservedgains\tobservedlosses\n"
       "nsv1\t7\t72700000\t74200000\tCNV\tloss\tStudy A\t1000\t0\t37\n"
       "nsv2\t7\t72500000\t74500000\tCNV\tgain\tStudy B\t2504\t12\t0\n"
       "nsv3\t1\t1000\t2000\tCNV\tloss\tStudy C\t500\t0\t5\n"
       "nsv4\tX\t5000\t6000\tCNV\tcomplex\tStudy D\t500\t1\t1\n")
DECIPHER = ("#population_cnv_id\tchr\tstart\tend\tdeletion_observations\tduplication_observations\tobservations\n"
            "P1\t7\t72710000\t74150000\t21\t3\t9625\n"
            "P2\t2\t500\t900\t4\t0\t9625\n")
MITOMAP = ("Position,Locus,Disease,Allele,RNA/Protein,Status,Homoplasmy,Heteroplasmy\n"
           "3243,MT-TL1,\"MELAS / LHON / DM\",m.3243A>G,tRNA Leu,Cfrm,+,+\n"
           "14484,MT-ND6,LHON,m.14484T>C,ND6,Confirmed,+,-\n"
           "1555,MT-RNR1,Deafness,m.1555A>G,rRNA,Reported,+,+\n"
           "8042,MT-CO2,Myopathy,m.8042delAT,CO2,Reported,+,+\n")


def _write(tmp_path, name, text, *, gzipped=False):
    path = tmp_path / name
    if gzipped:
        path.write_bytes(gzip.compress(text.encode()))
    else:
        path.write_text(text)
    return path


# --- MITOMAP ------------------------------------------------------------------------------------------------------

def test_mitomap_reads_a_table_and_finds_a_variant(tmp_path):
    table = Mitomap.read(_write(tmp_path, "mitomap.csv", MITOMAP))
    found = table.get(3243, "A", "G")
    assert len(found) == 1
    assert found[0].disease == "MELAS / LHON / DM"
    assert found[0].as_dict()["status"] == "Cfrm"


def test_mitomap_understands_its_own_word_for_a_confirmed_report(tmp_path):
    table = Mitomap.read(_write(tmp_path, "mitomap.csv", MITOMAP))
    assert table.get(3243, "A", "G")[0].confirmed is True        # MITOMAP writes "Cfrm" in its own tables
    assert table.get(14484, "T", "C")[0].confirmed is True       # and "Confirmed" in its exports
    assert table.get(1555, "A", "G")[0].confirmed is False       # "Reported" is not confirmed


def test_mitomap_says_nothing_about_a_variant_it_does_not_hold(tmp_path):
    table = Mitomap.read(_write(tmp_path, "mitomap.csv", MITOMAP))
    assert table.get(9999, "A", "G") == ()


def test_mitomap_leaves_out_a_row_it_does_not_understand(tmp_path):
    """m.8042delAT is a deletion: this reader does not guess at one, so the row is left out rather than mis-stated."""
    table = Mitomap.read(_write(tmp_path, "mitomap.csv", MITOMAP))
    assert len(table.records) == 3
    assert not any(key[0] == 8042 for key in table.records)


def test_mitomap_reads_a_gzipped_tab_separated_table(tmp_path):
    table = Mitomap.read(_write(tmp_path, "mitomap.tsv.gz", MITOMAP.replace(",", "\t"), gzipped=True))
    assert table.get(14484, "T", "C")[0].disease == "LHON"


def test_a_missing_or_unreadable_mitomap_table_is_refused(tmp_path):
    with pytest.raises(SourceError):
        Mitomap.read(tmp_path / "nothing.csv")
    with pytest.raises(SourceError):
        Mitomap.read(_write(tmp_path, "empty.csv", "Position,Disease,Allele,Status\n"))


def test_without_an_installed_table_the_lane_asks_mitomap_nothing(monkeypatch):
    from backend.app.config import settings
    from backend.app.mito import mitomap

    monkeypatch.setattr(settings, "mitomap_disease_file", None, raising=False)
    assert mitomap.installed() is None


def test_a_table_that_cannot_be_read_never_stops_an_analysis(monkeypatch, tmp_path):
    from backend.app.config import settings
    from backend.app.mito import mitomap

    broken = _write(tmp_path, "broken.csv", "nothing like a table")
    monkeypatch.setattr(settings, "mitomap_disease_file", str(broken), raising=False)
    mitomap._CACHE.clear()
    assert mitomap.installed() is None


# --- DGV and DECIPHER ----------------------------------------------------------------------------------------------

def test_dgv_is_read_and_a_matching_loss_is_found(tmp_path):
    catalog = CnvCatalog.read_dgv(_write(tmp_path, "dgv.txt", DGV))
    seen = catalog.seen_in("7", 72726578, 74139390, kind=LOSS)
    assert seen["catalog"] == "DGV" and seen["people"] == 37 and seen["studied"] == 1000
    assert seen["frequency"] == 0.037 and seen["examples"] == ["nsv1"]


def test_dgv_separates_a_loss_from_a_gain(tmp_path):
    catalog = CnvCatalog.read_dgv(_write(tmp_path, "dgv.txt", DGV))
    assert catalog.seen_in("7", 72726578, 74139390, kind=GAIN)["people"] == 12
    assert catalog.seen_in("7", 72726578, 74139390, kind=LOSS)["people"] == 37


def test_dgv_leaves_out_a_record_that_is_neither_a_loss_nor_a_gain(tmp_path):
    catalog = CnvCatalog.read_dgv(_write(tmp_path, "dgv.txt", DGV))
    assert "X" not in catalog.by_chromosome


def test_decipher_counts_losses_and_duplications_apart(tmp_path):
    catalog = CnvCatalog.read_decipher(_write(tmp_path, "dec.txt", DECIPHER))
    assert catalog.name == "DECIPHER"
    assert catalog.seen_in("chr7", 72726578, 74139390, kind=LOSS)["people"] == 21
    assert catalog.seen_in("7", 72726578, 74139390, kind=GAIN)["people"] == 3


def test_a_record_that_barely_touches_the_call_is_not_counted(tmp_path):
    """Both sides must share at least half, so a small record inside a large call is not called the same change."""
    catalog = CnvCatalog.read_dgv(_write(tmp_path, "dgv.txt", DGV))
    assert catalog.seen_in("1", 1000, 100000, kind=LOSS) is None
    assert catalog.seen_in("1", 1000, 2000, kind=LOSS)["records"] == 1


def test_the_share_that_counts_as_the_same_change_comes_from_the_limits_registry(tmp_path):
    from backend.app.domain.laboratory_limits import BY_KEY, default

    assert default("cnv.catalog_overlap") == 0.5
    assert BY_KEY["cnv.catalog_overlap"].is_a_validation is False      # the laboratory may change it
    catalog = CnvCatalog.read_dgv(_write(tmp_path, "dgv.txt", DGV))
    assert catalog.overlapping("1", 1000, 100000, kind=LOSS, share=0.01)      # a laboratory's looser share finds it
    assert not catalog.overlapping("1", 1000, 100000, kind=LOSS)              # the default does not


def test_what_a_catalog_states_says_it_is_not_a_frequency_that_scores(tmp_path):
    catalog = CnvCatalog.read_dgv(_write(tmp_path, "dgv.txt", DGV))
    statement = catalog.seen_in("7", 72726578, 74139390, kind=LOSS)["statement"]
    assert "read like a publication" in statement and "not as a frequency that scores" in statement


def test_an_empty_or_missing_catalog_is_refused(tmp_path):
    with pytest.raises(SourceError):
        CnvCatalog.read_dgv(tmp_path / "nothing.txt")
    with pytest.raises(SourceError):
        CnvCatalog.read_decipher(_write(tmp_path, "dec.txt", "#population_cnv_id\tchr\tstart\tend\n"))


def test_without_installed_files_the_copy_number_lane_shows_no_catalog(monkeypatch):
    from backend.app.cnv import catalogs
    from backend.app.config import settings

    monkeypatch.setattr(settings, "dgv_variants_file", None, raising=False)
    monkeypatch.setattr(settings, "decipher_population_file", None, raising=False)
    assert catalogs.installed_catalogs() == ()


def test_both_installed_catalogs_are_read(monkeypatch, tmp_path):
    from backend.app.cnv import catalogs
    from backend.app.config import settings

    monkeypatch.setattr(settings, "dgv_variants_file", str(_write(tmp_path, "dgv.txt", DGV)), raising=False)
    monkeypatch.setattr(settings, "decipher_population_file", str(_write(tmp_path, "dec.txt", DECIPHER)), raising=False)
    catalogs._CACHE.clear()
    assert [c.name for c in catalogs.installed_catalogs()] == ["DGV", "DECIPHER"]
