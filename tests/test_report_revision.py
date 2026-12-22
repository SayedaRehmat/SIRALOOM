"""A report that replaces an earlier one says so, with the date, the differences and the reason."""
from backend.app.reporting.revision import describe_changes, readable_time, revision_html


def _finding(key, cls, gene="ASXL1", condition="Bohring-Opitz syndrome", disposition="REPORT"):
    return {"canonical_key": key, "gene": gene, "hgvs": {"c": "NM_1:c.1A>G"}, "classification": cls,
            "conditions": [{"disease": condition}], "reportability": {"disposition": disposition}}


def test_every_kind_of_difference_is_named():
    before = {"findings": [_finding("a", "VUS"), _finding("b", "PATHOGENIC", gene="B"), _finding("d", "PATHOGENIC", gene="D")]}
    after = {"findings": [_finding("a", "LIKELY_PATHOGENIC"), _finding("c", "PATHOGENIC", gene="C"), _finding("d", "PATHOGENIC", gene="D", condition="Other"),
                          _finding("x", "VUS", gene="X", disposition="DO_NOT_REPORT")]}
    assert describe_changes(before, after) == [
        "C NM_1:c.1A>G: newly reported (pathogenic)", "B NM_1:c.1A>G: no longer reported (was pathogenic)",
        "ASXL1 NM_1:c.1A>G: class changed from VUS to likely pathogenic", "D NM_1:c.1A>G: associated condition changed"]
    assert describe_changes(before, before) == []


def test_the_notice_is_printed_only_on_a_replacement_and_is_escaped():
    assert revision_html(None) == ""
    text = revision_html({"replaces_version": 3, "replaces_issued_at": "2026-12-22T22:50:01+00:00", "changes": [], "reason": "New <data>"})
    assert "replaces report version 3, issued 22 December 2026, 22:50 UTC" in text
    assert "same as before" in text and "New &lt;data&gt;" in text
    assert readable_time("not a date") == "not a date"
