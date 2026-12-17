import pytest

from backend.app.domain.whole_file_check import WholeFileCheckError, WholeFileTally


def _tally(rows):
    tally = WholeFileTally()
    for row in rows:
        tally.add("GRCh38", *row)
    return tally


def test_records_that_are_the_same_variant_are_counted_once():
    tally = _tally([
        ("chr1", 10, "A", "G"),
        ("chr1", 20, "C", "T"),
        ("chr1", 20, "c", "t"),  # same variant written differently by the caller
        ("chr1", 20, "C", "A"),
        ("chr2", 5, "G", "GA"),
    ])
    result = tally.result()
    assert result["records"] == 5
    assert result["distinct_variants"] == 4
    assert result["duplicate_records"] == 1
    assert result["duplicate_examples"] == ["chr1:20 c>t"]
    assert result["contigs"] == {"chr1": 4, "chr2": 1}
    tally.raise_for_unusable()


def test_same_variant_on_chr_and_bare_name_is_one_identity():
    tally = _tally([("chrM", 3, "A", "G"), ("chrM", 3, "A", "G")])
    assert tally.result()["distinct_variants"] == 1


def test_out_of_order_positions_stop_the_analysis():
    tally = _tally([("chr1", 10, "A", "G"), ("chr1", 5, "A", "G")])
    with pytest.raises(WholeFileCheckError) as exc:
        tally.raise_for_unusable()
    assert exc.value.code == "NORMALIZED_VCF_UNSORTED"


def test_chromosome_returning_after_another_is_unsorted():
    tally = _tally([("chr1", 10, "A", "G"), ("chr2", 5, "A", "G"), ("chr1", 20, "A", "G")])
    assert tally.unsorted_examples == ["chr1:20 (chromosome seen earlier)"]


def test_invalid_alleles_stop_the_analysis():
    tally = _tally([("chr1", 10, "A", "<DEL>")])
    with pytest.raises(WholeFileCheckError) as exc:
        tally.raise_for_unusable()
    assert exc.value.code == "NORMALIZED_VCF_INVALID_ALLELE"


def test_long_alleles_are_listed_not_failed():
    tally = _tally([("chr1", 10, "A", "A" + "T" * 2000)])
    tally.raise_for_unusable()
    assert tally.result()["long_allele_records"] == 1


def test_memory_holds_only_the_current_position():
    tally = WholeFileTally()
    for position in range(1, 50_001):
        tally.add("GRCh38", "chr1", position, "A", "G")
    assert len(tally._keys_at_position) == 1
    assert tally.result()["distinct_variants"] == 50_000
