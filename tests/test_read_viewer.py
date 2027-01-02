"""The address that opens a patient's reads."""
from urllib.parse import parse_qs, urlsplit

import pytest

from backend.app.domain import build_conversion as bc
from backend.app.domain.read_viewer import check_template, reads_address, to_grch37

ARGS = {"chromosome": "chr17", "position": 43093449, "length": 3, "sample": "S & 1/a", "case": "ÄB-1", "moved": False}


def test_igv_on_the_own_computer_is_the_default():
    found = reads_address(None, **ARGS)
    assert found["note"] is None and found["url"].startswith("http://localhost:60151/goto?")
    assert parse_qs(urlsplit(found["url"]).query) == {"locus": ["chr17:43093399-43093501"], "genome": ["hg38"]}


def test_a_laboratory_that_works_with_grch37_gets_that_genome():
    """N473: the viewer opened GRCh38 at a GRCh37 position."""
    found = reads_address(None, **ARGS, build="GRCh37")
    assert parse_qs(urlsplit(found["url"]).query) == {"locus": ["chr17:43093399-43093501"], "genome": ["hg19"]} and found["note"] is None


def test_the_laboratory_viewer_gets_encoded_values():
    url = reads_address("https://viewer.lab.example/open?f={sample}.bam&c={case}&p={position}&x={chromosome}", **ARGS)["url"]
    assert parse_qs(urlsplit(url).query) == {"f": ["S & 1/a.bam"], "c": ["ÄB-1"], "p": ["43093449"], "x": ["chr17"]}
    assert urlsplit(url).hostname == "viewer.lab.example"


def test_reads_of_a_moved_file_open_at_the_old_position():
    found = reads_address(None, **{**ARGS, "moved": True})
    assert parse_qs(urlsplit(found["url"]).query) == {"locus": ["chr17:41245416-41245518"], "genome": ["hg19"]} and "GRCh37: chr17:41245466" in found["note"]
    assert reads_address(None, **{**ARGS, "position": 1, "moved": True})["url"] is None


def test_there_and_back_is_the_same_place():
    forward = bc.PositionMap()
    for chromosome, position in (("7", 117199646), ("17", 36104650), ("10", 48388000), ("14", 24731000), ("X", 153780000), ("MT", 1555), ("1", 145000000)):
        found = forward.find(chromosome, position - 1, position)
        assert not isinstance(found, str)
        assert to_grch37(found[0], found[1] + 1) == (chromosome, position)


@pytest.mark.parametrize("wrong", ["javascript:alert({position})", "file:///x/{locus}", "https://{sample}.evil.example/{locus}", "https://a.b/x", "https://a.b/{locus}?k={password}",
                                   "https://u:p@a.b/{locus}", "https://a.b/{locus} x", "", "https:///{locus}"])
def test_an_address_that_cannot_work_or_is_dangerous(wrong):
    with pytest.raises(ValueError):
        check_template(wrong)


def test_the_setting():
    from backend.app.domain.laboratory_policy import LaboratoryPolicyError, _validate

    assert _validate("READ_VIEWER", {"address": " http://localhost:60151/load?locus={locus} "}) == {"address": "http://localhost:60151/load?locus={locus}"}
    assert _validate("READ_VIEWER", {"address": ""}) == {"address": ""}
    with pytest.raises(LaboratoryPolicyError):
        _validate("READ_VIEWER", {"address": "ftp://x/{locus}"})
