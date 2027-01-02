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


def test_a_changed_person_gene_list_or_source_is_named():
    """Customer walk: a report limited to a gene panel replaced one of all genes and said that nothing had changed."""
    from backend.app.reporting.revision import describe_other_changes

    before = {"patient": {"full_name": "A", "date_of_birth": "2001-01-01"}, "test_scope": {"gene_panels": []},
              "resource_versions": {"CLINICAL_DATABASE": {"name": "ClinVar", "version": "2026-11"}}}
    after = {"patient": {"full_name": "A", "date_of_birth": "2001-01-10"}, "test_scope": {"gene_panels": [{"name": "Epilepsy", "version": "2"}]},
             "resource_versions": {"CLINICAL_DATABASE": {"name": "ClinVar", "version": "2026-12"}}}
    changes = describe_other_changes(before, after)
    assert changes == ["Patient or order details corrected: date of birth", "Genes examined: Epilepsy v2 (before: all genes in the file)",
                       "ClinVar: version 2026-12 (before: 2026-11)"]
    assert describe_other_changes(after, after) == []
    assert "Also different" in revision_html({"replaces_version": 1, "changes": [], "other_changes": changes})


def test_the_genes_of_a_panel_are_listed_in_the_report():
    from backend.app.reporting.service import _test_scope_html

    text = _test_scope_html({"gene_panels": [{"name": "Epilepsy", "version": "2", "source": "LABORATORY"}], "genes": ["KCNQ2", "SCN1A"]})
    assert "Epilepsy v2 (laboratory panel)" in text and "Genes examined (2):</strong> KCNQ2, SCN1A" in text


def test_a_physician_reads_the_class_in_words():
    from backend.app.reporting.service import _classes_in_words, _unbroken

    page = "<strong>LIKELY_PATHOGENIC</strong><h2>ASXL1 — VUS</h2><td>MET</td><p>A text about PATHOGENIC changes</p><td>BENIGN</td>"
    assert _classes_in_words(page) == ("<strong>Likely pathogenic</strong><h2>ASXL1 — Variant of uncertain significance (VUS)</h2><td>MET</td>"
                                       "<p>A text about PATHOGENIC changes</p><td>Benign</td>")
    assert _unbroken("NM_015338.6:c.1210C>T") == "<bdi dir='ltr'>NM_015338.6:<span style='white-space:nowrap'>c.1210C&gt;T</span></bdi>"


def test_a_source_that_is_missing_now_the_criteria_and_the_findings_are_named():
    """Pilot validation: ClinVar had been switched off by mistake, and the new report said that nothing had changed."""
    from backend.app.reporting.arabic import PATTERNS
    from backend.app.reporting.revision import describe_other_changes
    from backend.app.reporting.service import _data_sources_html

    before = {"findings": [{**_finding("a", "VUS"), "acmg_applied_criteria": ["PS2", "PM2"]}], "phenotype_context": [{"hpo_id": "HP:1", "label": "Seizure"}],
              "resource_versions": {"CLINICAL_DATABASE": {"name": "NCBI ClinVar VCV XML", "version": "2026-12"}, "TOOLCHAIN": {"name": "t", "version": "1"}}}
    after = {"findings": [{**_finding("a", "VUS"), "acmg_applied_criteria": ["PM6", "PM2"]}], "phenotype_context": [{"hpo_id": "HP:2", "label": "Hypotonia"}],
             "resource_versions": {"POPULATION_SECONDARY": {"name": "Own population frequencies", "version": "2026-12-30"}, "TOOLCHAIN": {"name": "t", "version": "2"}}}
    changes = describe_other_changes(before, after)
    assert changes == ["NCBI ClinVar VCV XML: not used any more (before: 2026-12)", "Own population frequencies: used now, not before (2026-12-30)",
                       "ASXL1 NM_1:c.1A>G: criteria PM2, PM6 (before: PM2, PS2)", "Clinical findings added: Hypotonia", "Clinical findings removed: Seizure"]
    assert all(any(p.match(c) for p, _ in PATTERNS) for c in changes)
    assert "Not used in this analysis:</strong> <span>NCBI ClinVar," in _data_sources_html(after["resource_versions"])
    assert "Not used" not in _data_sources_html({"CLINICAL_DATABASE": {"name": "c"}, "CLINGEN_GENE_DISEASE_VALIDITY": {"name": "v"}, "DISEASE_PHENOTYPE_ASSOCIATION": {"name": "h"}})


def test_a_changed_condition_is_named_also_when_the_class_changed():
    def content(result, disease):
        return {"findings": [{"canonical_key": "k", "gene": "ASXL1", "hgvs": {"c": "c.1A>G"}, "classification": result,
                              "conditions": [{"disease": disease}], "reportability": {"disposition": "REPORT"}}]}
    changes = describe_changes(content("VUS", "A"), content("PATHOGENIC", "B"))
    assert len(changes) == 2 and "class changed" in changes[0] and "condition changed" in changes[1]
