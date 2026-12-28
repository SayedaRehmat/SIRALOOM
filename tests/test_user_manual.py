"""The user manual: the pages are made from the text, both languages say the same, and the names in it exist on the screen."""
import re
from pathlib import Path

from scripts.dev import build_manual

ROOT = Path(__file__).resolve().parents[1]
TEXT = {language: (ROOT / "docs/product" / name).read_text(encoding="utf-8") for language, name in (("en", "USER_MANUAL.md"), ("ar", "USER_MANUAL_AR.md"))}


def test_the_pages_are_made_from_the_present_text():
    for path, page in build_manual.pages().items():
        assert path.read_text(encoding="utf-8") == page, "run scripts/dev/build_manual.py"
        for picture in re.findall(r'src="([^"]+)"', page):
            assert (path.parent / picture).is_file(), picture
        assert set(re.findall(r'href="#(c\d+)"', page)) <= set(re.findall(r'id="(c\d+)"', page))


def test_both_languages_have_the_same_parts():
    parts = {}
    for language, text in TEXT.items():
        parts[language] = [len(re.findall(p, text, re.M)) for p in (r"^## ", r"^### ", r"^\|", r"^!\[", r"^\d+\. ", r"^- ", r"^> ")]
    assert parts["en"] == parts["ar"]


def test_buttons_named_in_the_manual_exist():
    messages = (ROOT / "frontend/lib/messages.ts").read_text(encoding="utf-8")
    shown = {m.lower() for m in re.findall(r'": "((?:[^"\\\\]|\\\\.)*)"', messages)}
    names = {language: re.findall(r"(?<!\*)\*([^*\n]+)\*(?!\*)", text) for language, text in TEXT.items()}
    assert len(names["en"]) >= 10 and len(names["ar"]) >= 10
    for language, found in names.items():
        for name in found:
            assert name.lower() in shown, (language, name)


def test_the_manual_opens_without_signing_in_and_the_browser_loads_only_from_this_server():
    assert 'pathname.startsWith("/manual/")' in (ROOT / "frontend/middleware.ts").read_text()
    config = (ROOT / "frontend/next.config.ts").read_text()
    assert "default-src 'self'" in config and "frame-ancestors 'none'" in config and "unsafe-eval" not in config
    assert "/app/frontend/public" in (ROOT / "frontend/Dockerfile").read_text()
