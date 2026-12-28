"""Printed pages get separated: whose report a page belongs to stands on every one of them."""
import shutil
import subprocess

import pytest

from backend.app.reporting.service import render_html, render_pdf

DATA = {"case_id": "c", "case_identifier": "LAB-7", "analysis_id": "a", "findings": [], "methodology": "m", "limitations": "word " * 6000,
        "patient": {"full_name": 'Ann "O</style>" Test', "date_of_birth": "2020-01-02", "medical_record_number": "MRN-7"}}


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="poppler is not installed")
@pytest.mark.parametrize("language", ["en", "ar"])
def test_the_patient_and_the_page_number_stand_on_every_page(language):
    data = {**DATA, "language": language}
    assert render_html(data).decode().count("</style>") == 1        # a name cannot end the style sheet
    text = subprocess.run(["pdftotext", "-layout", "-", "-"], input=render_pdf(data), capture_output=True, check=True).stdout.decode()
    pages = text.split("\f")[:-1]
    assert len(pages) > 3
    for number, text in enumerate(pages, 1):
        assert "MRN-7" in text and "LAB-7" in text and "2020-01-02" in text
        assert f"{number}/{len(pages)}" in text.replace(" ", "")


def test_a_check_that_ran_again_is_not_counted_twice_but_a_second_sample_is():
    def seen(*samples):
        rows = [{"metric_name": "sex_check", "source": "bcftools", "source_version": "1", "artifact": {"sha256": "a"}, "metadata": {"sample": s}} for s in samples]
        return render_html({**DATA, "language": "en", "report_type": "ANALYTICAL", "technical_quality": {"observation_snapshot": rows}}).decode()

    assert "(×2)" not in seen("A", "A")
    assert "(×2)" in seen("A", "B")


def test_a_confirmation_by_a_second_method_is_printed_and_escaped():
    from backend.app.reporting.arabic import arabic_page
    from backend.app.reporting.service import _confirmation_html

    done = {"status": "COMPLETED", "method": "Sanger <b>", "result": "CONFIRMED", "laboratory": "Lab", "accession": "S-1", "performed_at": "2026-12-27T07:00:00"}
    assert "Sanger &lt;b&gt;, CONFIRMED, Lab, S-1, 2026-12-27" in _confirmation_html(done)
    assert "Pending" in _confirmation_html({"status": "PENDING", "method": "Sanger"}) and "Sanger" not in _confirmation_html({"status": "PENDING", "method": "Sanger"})
    assert _confirmation_html(None) == _confirmation_html({"status": "NOT_CONFIGURED"}) == ""
    assert "Confirmation by" not in arabic_page(f"<html><head></head><body>{_confirmation_html(done)}</body></html>")
