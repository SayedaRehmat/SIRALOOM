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
    assert nr.look() == {"clinvar": {"release": "2026-12", "error": None, "can_download": True}, "hpo": {"release": None, "error": "timed out", "can_download": False}}


@pytest.mark.parametrize("key,path", [("clinvar", "internet:../../etc"), ("omim", "internet:2026-12"), ("clinvar", "internet:latest")])
def test_nothing_else_can_be_downloaded(key, path):
    with pytest.raises(ds.DataSourceError):
        nr.wanted(key, path)
    assert nr.wanted("clinvar", "/data/references/x.gz") is None and nr.wanted("clinvar", "internet:2026-12") == "2026-12"


def test_clinvar_is_fetched_with_the_publishers_checksum_and_forgotten_afterwards(tmp_path, monkeypatch):
    asked = {}

    def download(url, target, *, md5=None):
        asked.update(url=url, md5=md5)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"x")
        return target
    value = hashlib.md5(b"x").hexdigest()
    monkeypatch.setattr(nr, "_tools", lambda: SimpleNamespace(_text=lambda _u: f"{value}  file\n", download=download, VEP_RELEASE="116", GNOMAD_RELEASE="4.1"))
    monkeypatch.setitem(nr.SPACE_GB, "clinvar", 0)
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


@pytest.mark.parametrize("key,offered,used,newer", [
    ("vep", "117", "116+REVEL+CADD", True), ("vep", "116", "116+REVEL", False), ("gnomad", "4.1.1", "4.1-2", False), ("gnomad", "4.2", "4.1", True),
    ("exomiser", "15.1.0-2512", "14.0.0-2406", True), ("exomiser", "15.1.0-2512", "15.1.0-2512-3", False), ("exomiser", "15.1.0-2602", "15.1.0-2512", True)])
def test_numbered_releases_are_compared_by_their_numbers(key, offered, used, newer):
    assert nr.is_newer(key, offered, used) is newer


def test_a_release_this_siraloom_cannot_read_is_named_but_not_downloaded():
    assert nr.can_download("vep", "116") and not nr.can_download("vep", "117") and not nr.can_download("gnomad", "5.0")
    assert nr.note("vep", {"release": "117", "can_download": False}) == "NEEDS_SIRALOOM_UPDATE"
    assert nr.note("gnomad", {"release": "4.1.1", "can_download": False}) == "SAME_FREQUENCIES"
    with pytest.raises(ds.DataSourceError):
        nr.wanted("vep", "internet:117")


def test_publishers_lists_are_read(monkeypatch):
    pages = {"https://data/": "2406_hg38.zip 2406_phenotype.zip 2512_hg38.zip 2512_phenotype.zip 2602_hg38.zip", nr.GNOMAD_LIST: "<Prefix>release/4.1/</Prefix><Prefix>release/4.1.2/</Prefix><Prefix>release/lr/</Prefix>",
             f"{nr.GNOMAD_LIST}4.1.2/vcf/exomes/": "", f"{nr.GNOMAD_LIST}4.1/vcf/exomes/": "<Key>x</Key>", "https://ens/": 'release-9/ release-116/ release-117/'}

    class Answer:
        url = "https://github.com/exomiser/Exomiser/releases/tag/15.2.0"
        __enter__ = lambda self: self  # noqa: E731
        __exit__ = lambda self, *_a: None  # noqa: E731

    def ask(url, *, method):
        if "release-117" in url:
            raise OSError("404")
        return Answer()
    monkeypatch.setattr(nr, "_tools", lambda: SimpleNamespace(_text=pages.__getitem__, _open=ask, MONARCH="https://data/", ENSEMBL="https://ens/", EXOMISER=("15.1.0", "2512")))
    assert nr._exomiser() == "15.2.0-2512"      # 2602 is not complete yet
    assert nr._gnomad() == "4.1"                # 4.1.2 holds no exome frequencies
    assert nr._vep() == "116"                   # the folder of 117 is there, its cache is not


def test_exomiser_is_downloaded_unpacked_and_found_by_the_page(tmp_path, monkeypatch):
    """Program and data from the publisher, over the same code as in the laboratory; small archives stand in for 90 GB."""
    import shutil
    import zipfile

    tools, store = nr._tools(), tmp_path / "publisher"
    store.mkdir()
    for name, member in (("exomiser-cli-15.2.0-distribution.zip", "exomiser-cli-15.2.0/exomiser-cli-15.2.0.jar"), ("2602_hg38.zip", "2602_hg38/2602_hg38_variants.mv.db"),
                         ("2602_phenotype.zip", "2602_phenotype/2602_phenotype.h2.db")):
        with zipfile.ZipFile(store / name, "w") as z:
            z.writestr(member, "x")

    def download(url, target, *, md5=None):
        target.parent.mkdir(parents=True, exist_ok=True)
        return Path(shutil.copy(store / url.rsplit("/", 1)[1], target))
    monkeypatch.setattr(tools, "download", download)
    monkeypatch.setattr(nr, "_tools", lambda: tools)
    monkeypatch.setitem(nr.SPACE_GB, "exomiser", 0)
    jar = nr.fetch(tmp_path / "cache", "exomiser", "15.2.0-2602")
    parts = ds.exomiser_parts(jar, ds.scan([nr.folder(tmp_path / "cache", "exomiser", "15.2.0-2602")]))
    assert jar.is_file() and parts["release"] == "2602"
    nr.forget(tmp_path / "cache", "exomiser", "internet:15.2.0-2602")
    assert jar.is_file()      # analyses read it where it is


def test_too_little_disk_space_is_said_before_the_download(tmp_path, monkeypatch):
    monkeypatch.setitem(nr.SPACE_GB, "exomiser", 10**9)
    with pytest.raises(ds.DataSourceError, match="Not enough free disk space"):
        nr.fetch(tmp_path, "exomiser", "15.1.0-2512")


def test_a_new_laboratory_is_offered_the_release_this_siraloom_can_read():
    """Seen on a new server: gnomAD could not be downloaded at all, because the newest is 4.1.1 (N278)."""
    newest = {"release": "4.1.1", "error": None, "can_download": False}
    fresh = nr.offer("gnomad", newest, None)
    assert (fresh["release"], fresh["can_download"], fresh["newer"], fresh["note"]) == ("4.1", True, True, None)
    has = nr.offer("gnomad", newest, "4.1-2")
    assert (has["release"], has["newer"], has["note"]) == ("4.1.1", False, "SAME_FREQUENCIES")
    old_vep = nr.offer("vep", {"release": "117", "error": None, "can_download": False}, "115+REVEL")
    assert (old_vep["release"], old_vep["newer"]) == ("116", True)
    assert nr.offer("vep", {"release": "117", "error": None, "can_download": False}, "116")["note"] == "NEEDS_SIRALOOM_UPDATE"


def test_a_running_download_says_how_far_it_is(tmp_path):
    import json

    place = nr.folder(tmp_path, "vep", "116") / "vep"
    place.mkdir(parents=True)
    assert nr.percent_done(tmp_path, "vep", "internet:116") is None and nr.percent_done(tmp_path, "vep", "/data/x") is None
    part = nr._tools().PART
    (place / "cache.tar.gz.parts").write_text(json.dumps({"size": part * 8, "done": [0, part]}))
    assert nr.percent_done(tmp_path, "vep", "internet:116") == 25
    (place / "cache.tar.gz.parts").write_text("{")
    assert nr.percent_done(tmp_path, "vep", "internet:116") is None
