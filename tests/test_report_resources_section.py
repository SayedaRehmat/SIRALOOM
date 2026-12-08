"""The report lists the resources it was produced with and states a negative result plainly.

Local HG002 walkthrough: the methodology said the report records the exact resource versions,
but resource_versions was empty and nothing was printed.
"""
from types import SimpleNamespace

from backend.app.reporting.service import _resource_versions_html, _result_statement, report_resource_versions


def test_resource_versions_come_from_the_frozen_resource_plan():
    analysis = SimpleNamespace(
        configuration={"resource_plan": {"selected": [
            {"capability": "ANNOTATION_ENGINE", "resource_id": "r1", "name": "Ensembl VEP 116", "provider": "VEP",
             "version": "116", "checksum": "abc", "execution": {"qualification_version": "q-2026-12"}},
            {"capability": "POPULATION", "resource_id": None},
        ]}},
        toolchain_profile_id="bcftools-1.25-htslib-1.25-linux-64", workflow_id="variant-v1", workflow_version="2.1",
    )
    versions = report_resource_versions(analysis)
    assert versions["ANNOTATION_ENGINE"]["version"] == "116"
    assert versions["ANNOTATION_ENGINE"]["qualification_version"] == "q-2026-12"
    assert "POPULATION" not in versions
    assert versions["TOOLCHAIN"]["version"] == "bcftools-1.25-htslib-1.25-linux-64"
    html = _resource_versions_html(versions)
    assert "Ensembl VEP 116" in html and "q-2026-12" in html and "Annotation engine" in html


def test_negative_result_is_stated_with_its_limits():
    text = _result_statement({"reportable_findings_count": 0})
    assert "No variant in the laboratory's interpretation scope met the reporting criteria" in text
    assert "1 reportable" in _result_statement({"reportable_findings_count": 1})
