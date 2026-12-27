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
        return render_html({**DATA, "language": "en", "technical_quality": {"observation_snapshot": rows}}).decode()

    assert "(×2)" not in seen("A", "A")
    assert "(×2)" in seen("A", "B")
