"""New releases of the public sources: what the publisher offers now, and fetching one from the page Reference data.

Only when a person presses the button, and only plain downloads: nothing about the laboratory or a patient is sent.
A server without internet works as before, with files copied to the references folder.
"""
from __future__ import annotations

import json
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
NUMBERED = {"vep": re.compile(r"\d{2,3}"), "gnomad": re.compile(r"\d+\.\d+(\.\d+)?"), "exomiser": re.compile(r"\d+\.\d+\.\d+-\d{4}")}
GNOMAD_LIST = "https://gnomad-public-us-east-1.s3.amazonaws.com/?list-type=2&delimiter=/&prefix=release/"
EXOMISER_PROGRAM = "https://github.com/exomiser/Exomiser/releases/latest"
SPACE_GB = {"vep": 85, "gnomad": 75, "exomiser": 150, "clinvar": 14}   # download, unpacked and SIRALOOM's own copy
# gnomAD 4.1.1 (March 2026) changed gene constraint values and loss-of-function flags, which SIRALOOM does not read. Its frequencies are those of 4.1
# (publisher's news of 30 March 2026; 4,000 records of chromosome 21 compared).
SAME_FREQUENCIES = {"4.1.1": "4.1"}
OPEN_PREDICTOR = "AlphaMissense"
KEPT = {"gnomad", "exomiser"}   # analyses read these files where they were downloaded to, so they stay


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


def _vep() -> str:
    tools = _tools()
    for release in sorted({int(n) for n in re.findall(r"release-(\d+)/", tools._text(tools.ENSEMBL))}, reverse=True)[:3]:
        try:   # Ensembl opens the folder of a release before the annotation cache is in it
            with tools._open(f"{tools.ENSEMBL}release-{release}/variation/indexed_vep_cache/homo_sapiens_vep_{release}_GRCh38.tar.gz", method="HEAD"):
                return str(release)
        except OSError:
            continue
    raise OSError("no annotation cache in the publisher's list")


def _gnomad() -> str:
    """The newest release with exome frequencies for GRCh38; some releases hold only other tables."""
    tools = _tools()
    names = sorted({n for n in re.findall(r"<Prefix>release/(\d+(?:\.\d+)+)/</Prefix>", tools._text(GNOMAD_LIST))}, key=_numbers, reverse=True)
    for name in names[:4]:
        if "<Key>" in tools._text(f"{GNOMAD_LIST}{name}/vcf/exomes/"):
            return name
    raise OSError("no release in the publisher's list")


def _exomiser() -> str:
    tools = _tools()
    parts: dict[str, set[str]] = {}
    for data, part in re.findall(r"(\d{4})_(hg38|phenotype)\.zip", tools._text(tools.MONARCH)):
        parts.setdefault(data, set()).add(part)
    complete = [data for data, found in parts.items() if len(found) == 2]
    if not complete:
        raise OSError("no release in the publisher's list")
    try:
        with tools._open(EXOMISER_PROGRAM, method="HEAD") as answer:
            program = re.search(r"/(\d+\.\d+\.\d+)$", answer.url)
    except OSError:
        program = None
    return f"{program[1] if program else tools.EXOMISER[0]}-{max(complete)}"


def _numbers(value: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", value))


LATEST = {"clinvar": _clinvar, "hpo": _hpo, "hpoa": _hpo, "clingen_validity": _clingen, "vep": _vep, "gnomad": _gnomad, "exomiser": _exomiser}


def can_download(source_key: str, release: str) -> bool:
    """VEP needs the program of the same release, gnomAD a preparation written for its layout: both come with SIRALOOM."""
    tools = _tools()
    return {"vep": release == tools.VEP_RELEASE, "gnomad": release == tools.GNOMAD_RELEASE}.get(source_key, True)


def is_newer(source_key: str, offered: str, used: str | None) -> bool:
    if not used:
        return True
    if source_key in NUMBERED:
        found = NUMBERED[source_key].match(used)
        if found and source_key == "gnomad" and SAME_FREQUENCIES.get(offered) == found[0]:
            return False
        return bool(found) and _numbers(offered) > _numbers(found[0])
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
            release = LATEST[key]()
            return key, {"release": release, "error": None, "can_download": can_download(key, release)}
        except (OSError, ValueError) as exc:
            return key, {"release": None, "error": str(exc)[:200], "can_download": False}
    with ThreadPoolExecutor(len(LATEST)) as pool:
        return dict(pool.map(ask, LATEST))


def offer(source_key: str, answer: dict, used: str | None) -> dict:
    """What the page shows: the newest release, or the newest one this SIRALOOM can read when that helps the laboratory.

    A new laboratory was offered only gnomAD 4.1.1, which this version does not prepare, and could not download any gnomAD.
    """
    tools = _tools()
    if answer["release"] and not answer["can_download"]:
        readable = {"vep": tools.VEP_RELEASE, "gnomad": tools.GNOMAD_RELEASE}.get(source_key)
        if readable and is_newer(source_key, readable, used):
            answer = {**answer, "release": readable, "can_download": True}
    newer = bool(answer["release"]) and is_newer(source_key, answer["release"], used)
    return {**answer, "note": note(source_key, answer), "used": used, "newer": newer and answer["can_download"]}


def wanted(source_key: str, path: str) -> str | None:
    """The release named by ``internet:<release>``; None when this is a file."""
    if not path.startswith(PREFIX):
        return None
    release = path[len(PREFIX):]
    if source_key not in LATEST or not NUMBERED.get(source_key, RELEASE).fullmatch(release) or not can_download(source_key, release):
        raise ds.DataSourceError("This release cannot be downloaded here.")
    return release


def folder(cache: Path, source_key: str, release: str) -> Path:
    return cache / "downloads" / f"{source_key}-{release}"


def fetch(cache: Path, source_key: str, release: str) -> Path:
    tools, target = _tools(), folder(cache, source_key, release)
    needed = SPACE_GB.get(source_key, 1)
    target.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(target).free / 1e9
    if free < needed:
        raise ds.DataSourceError(f"Not enough free disk space: about {needed} GB needed, {free:.0f} GB free.")
    try:
        if source_key == "vep":
            return tools.vep(target)
        if source_key == "gnomad":
            tools.gnomad(target)
            return min((target / tools.GNOMAD_FOLDER).glob("*.vcf.gz"))
        if source_key == "exomiser":
            program, data = release.split("-")
            tools.exomiser(target, program, data)
            return target / "exomiser" / f"exomiser-cli-{program}" / f"exomiser-cli-{program}.jar"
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


def note(source_key: str, answer: dict) -> str | None:
    """Why the newest release is not offered for download."""
    if source_key == "clingen_validity" and answer["release"]:
        return "DAILY"
    if not answer["release"] or answer["can_download"]:
        return None
    if source_key == "gnomad" and answer["release"] in SAME_FREQUENCIES:
        return "SAME_FREQUENCIES"
    return "NEEDS_SIRALOOM_UPDATE"


def percent_done(cache: Path, source_key: str, path: str) -> int | None:
    """How far a download is, from the files it writes; a page that only says "downloading" for an hour looks broken."""
    if not path.startswith(PREFIX):
        return None
    place = folder(cache, source_key, path[len(PREFIX):])
    try:
        if source_key == "gnomad":
            return min(99, 100 * len(list(place.rglob("gnomad.exomes.*.slim.*.vcf.gz"))) // 24)
        size = done = 0
        for parts in place.rglob("*.parts"):
            state = json.loads(parts.read_text())
            size, done = size + state["size"], done + len(state["done"]) * _tools().PART
        return min(99, 100 * done // size) if size else None
    except (OSError, ValueError, KeyError):   # just being written, or finished in this moment
        return None


def fetch_open_predictor(cache: Path) -> list[Path]:
    """AlphaMissense may be used by everybody (CC BY 4.0), so the page can fetch it; the other scores need a license or a registration."""
    target = cache / "downloads"
    try:
        _tools().alphamissense(target)
    except (OSError, RuntimeError) as exc:
        raise ds.DataSourceError("The server could not download AlphaMissense. Download it on another computer and copy it to the references folder.") from exc
    return sorted((target / "predictors").iterdir())


def forget(cache: Path, source_key: str, path: str) -> None:
    """The installed copy is kept in the registry; the download itself is not needed any more."""
    if path.startswith(PREFIX) and source_key not in KEPT:
        shutil.rmtree(folder(cache, source_key, path[len(PREFIX):]), ignore_errors=True)
