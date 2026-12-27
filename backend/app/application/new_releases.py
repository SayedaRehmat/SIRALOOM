"""New releases of the public sources: what the publisher offers now, and fetching one from the page Reference data.

Only when a person presses the button, and only plain downloads: nothing about the laboratory or a patient is sent.
A server without internet works as before, with files copied to the references folder.
"""
from __future__ import annotations

import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path

from backend.app.domain import data_sources as ds

PREFIX = "internet:"
CLINVAR = "https://ftp.ncbi.nlm.nih.gov/pub/clinvar/xml/"
HPO = "https://github.com/obophenotype/human-phenotype-ontology/releases/"
CLINGEN = "https://search.clinicalgenome.org/kb/gene-validity/download"
FILES = {"hpo": ("hp.obo",), "hpoa": ("genes_to_disease.txt", "phenotype.hpoa")}   # the file to install last
RELEASE = re.compile(r"\d{4}-\d{2}(-\d{2})?")


def _tools():
    return ds.delivered_script("resources.fetch_references")


def _clinvar() -> str:
    names = re.findall(r"ClinVarVCVRelease_(\d{4}-\d{2}(?:-\d{2})?)\.xml\.gz\"", _tools()._text(CLINVAR))
    if not names:
        raise OSError("no release in the publisher's list")
    return max(names)


def _hpo() -> str:
    with _tools()._open(HPO + "latest", method="HEAD") as answer:
        found = re.search(r"/v?(\d{4}-\d{2}-\d{2})$", answer.url)
    if not found:
        raise OSError("the publisher names no release")
    return found[1]


def _clingen() -> str:
    with _tools()._open(CLINGEN, method="HEAD"):
        return datetime.now(UTC).date().isoformat()   # ClinGen writes the list anew at every download


LATEST = {"clinvar": _clinvar, "hpo": _hpo, "hpoa": _hpo, "clingen_validity": _clingen}


def is_newer(source_key: str, offered: str, used: str | None) -> bool:
    if not used:
        return True
    used = re.sub(r"^(\d{4}-\d{2}(?:-\d{2})?).*$", r"\1", used)
    if not RELEASE.fullmatch(used):
        return offered != used
    if source_key == "hpoa" and len(used) == 10:   # the date inside this file is a few days beside the release it belongs to
        return (date.fromisoformat(offered) - date.fromisoformat(used)).days > 10
    if source_key == "clingen_validity" and len(used) == 10:   # written anew every day: without this one, every day has "a new release"
        return (date.fromisoformat(offered) - date.fromisoformat(used)).days >= 28
    return offered[:len(used)] > used[:len(offered)]


def look() -> dict[str, dict[str, str | None]]:
    """What each publisher offers now; a publisher that does not answer does not hide the others."""
    def ask(key: str):
        try:
            return key, {"release": LATEST[key](), "error": None}
        except (OSError, ValueError) as exc:
            return key, {"release": None, "error": str(exc)[:200]}
    with ThreadPoolExecutor(len(LATEST)) as pool:
        return dict(pool.map(ask, LATEST))


def wanted(source_key: str, path: str) -> str | None:
    """The release named by ``internet:<release>``; None when this is a file."""
    if not path.startswith(PREFIX):
        return None
    release = path[len(PREFIX):]
    if source_key not in LATEST or not RELEASE.fullmatch(release):
        raise ds.DataSourceError("This release cannot be downloaded here.")
    return release


def folder(cache: Path, source_key: str, release: str) -> Path:
    return cache / "downloads" / f"{source_key}-{release}"


def fetch(cache: Path, source_key: str, release: str) -> Path:
    tools, target = _tools(), folder(cache, source_key, release)
    try:
        if source_key == "clinvar":
            name = f"ClinVarVCVRelease_{release}.xml.gz"
            note = tools._text(f"{CLINVAR}{name}.md5")
            published = re.search(r"\b[0-9a-f]{32}\b", note)
            if not published:
                raise ds.DataSourceError("The publisher's checksum could not be read. Try again later.")
            path = tools.download(CLINVAR + name, target / name, md5=published[0])
            Path(f"{path}.md5").write_text(note)
            return path
        if source_key in FILES:
            for name in FILES[source_key]:
                path = tools.download(f"{HPO}download/v{release}/{name}", target / name)
            return path
        return tools.download(CLINGEN, target / f"Clingen-Gene-Disease-Summary-{release}.csv")
    except OSError as exc:
        raise ds.DataSourceError("The server could not download this release from the publisher. Download it on another computer, "
                                 "copy it to the references folder and install from there.") from exc


def forget(cache: Path, source_key: str, path: str) -> None:
    """The installed copy is kept in the registry; the download itself is not needed any more."""
    if path.startswith(PREFIX):
        shutil.rmtree(folder(cache, source_key, path[len(PREFIX):]), ignore_errors=True)
