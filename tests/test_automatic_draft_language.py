from types import SimpleNamespace

import pytest

from backend.app.workflows.variant import _draft_language


@pytest.mark.parametrize("configuration,case_language,language", [
    ({}, "ar", "ar"), ({}, "en", "en"), ({"report_language": "bilingual"}, "ar", "bilingual"), (None, None, "en"), ({}, "fr", "en")])
def test_the_automatic_draft_speaks_the_language_of_the_case(configuration, case_language, language):
    assert _draft_language(configuration, SimpleNamespace(language=case_language)) == language
