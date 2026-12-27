"""New releases from the publishers, asked for and fetched on the page Reference data (N236, N237)."""
import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.app.application import new_releases as nr
from backend.app.config import settings
from backend.app.domain import data_sources as ds


@pytest.mark.parametrize("key,offered,used,newer", [
    ("clinvar", "2026-12", "2026-11", True), ("clinvar", "2026-12", "2026-12", False), ("clinvar", "2026-12", "2026-12-2", False),
    ("clinvar", "2026-12", None, True), ("hpo", "2026-12-09", "2026-09-01", True), ("hpo", "2026-12-09", "2026-12-09-2", False),
    ("hpoa", "2026-09-01", "2026-09-02", False), ("hpoa", "2026-12-09", "2026-12-03", False), ("hpoa", "2026-12-09", "2026-09-02", True),
    ("hpo", "2026-09-01", "2026-12-09", False), ("clingen_validity", "2026-12-27", "2026-12-26", False), ("clingen_validity", "2027-01-26", "2026-12-26", True)])
def test_only_a_later_release_is_called_new(key, offered, used, newer):
    assert nr.is_newer(key, offered, used) is newer


def test_one_silent_publisher_does_not_hide_the_others(monkeypatch):
    def silent():
        raise OSError("timed out")
    monkeypatch.setattr(nr, "LATEST", {"clinvar": lambda: "2026-12", "hpo": silent})
    assert nr.look() == {"clinvar": {"release": "2026-12", "error": None}, "hpo": {"release": None, "error": "timed out"}}


@pytest.mark.parametrize("key,path", [("clinvar", "internet:../../etc"), ("omim", "internet:2026-12"), ("clinvar", "internet:latest")])
def test_nothing_else_can_be_downloaded(key, path):
    with pytest.raises(ds.DataSourceError):
        nr.wanted(key, path)
    assert nr.wanted("clinvar", "/data/references/x.gz") is None and nr.wanted("clinvar", "internet:2026-12") == "2026-12"


def test_clinvar_is_fetched_with_the_publishers_checksum_and_forgotten_afterwards(tmp_path, monkeypatch):
    asked = {}

    def download(url, target, *, md5=None):
        asked.update(url=url, md5=md5)
        target.parent.mkdir(parents=True)
        target.write_bytes(b"x")
        return target
    value = hashlib.md5(b"x").hexdigest()
    monkeypatch.setattr(nr, "_tools", lambda: SimpleNamespace(_text=lambda _u: f"{value}  file\n", download=download))
    path = nr.fetch(tmp_path, "clinvar", "2026-12")
    assert asked["md5"] == value and asked["url"].endswith("/ClinVarVCVRelease_2026-12.xml.gz") and ds.published_md5(path) == value
    nr.forget(tmp_path, "clinvar", "internet:2026-12")
    assert not path.parent.exists()
    keep = tmp_path / "own.gz"
    keep.write_text("x")
    nr.forget(tmp_path, "clinvar", str(keep))
    assert keep.is_file()


def test_the_folder_of_existing_data_is_named_only_when_it_holds_something(tmp_path, monkeypatch):
    from backend.app.application import data_source_setup as setup

    own, other = tmp_path / "references", tmp_path / "existing"
    own.mkdir(), other.mkdir()
    monkeypatch.setattr(settings, "resource_staging_local_source_roots", str(own))
    monkeypatch.setattr(settings, "existing_references_root", str(other))
    monkeypatch.setattr(settings, "resource_cache_root", str(tmp_path / "cache"))
    assert setup.roots() == [own]
    (other / "hp.obo").write_text("format-version: 1.2\ndata-version: hp/releases/2026-12-09\n")
    assert setup.roots() == [own, other]
    assert ds.find_files(ds.BY_KEY["hpo"], setup.listing())[0]["path"] == str(other / "hp.obo")


def test_every_installation_form_connects_the_folder_of_existing_data():
    root = Path(__file__).resolve().parents[1] / "deploy/compose"
    for name in ("docker-compose.yml", "apptainer-engine"):
        text = (root / name).read_text()
        assert "SIRALOOM_EXISTING_REFERENCES_DIR" in text and "/data/existing-references:ro" in text
