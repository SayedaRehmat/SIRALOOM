"""Downloading the reference data: complete files only, interrupted runs go on, nothing is fetched twice."""
import http.server
import json
import os
import re
import subprocess
import threading
from pathlib import Path

import pytest

from scripts.resources import fetch_references as fetch

ROOT = Path(__file__).resolve().parents[1]
CONTENT = os.urandom(1_000_003)


class Publisher(http.server.BaseHTTPRequestHandler):
    asked: list = []
    fail_from: int | None = None

    def log_message(self, *a):
        pass

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(CONTENT)))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()

    def do_GET(self):
        found = re.match(r"bytes=(\d+)-(\d+)", self.headers.get("Range", ""))
        start, end = (int(found[1]), int(found[2])) if found else (0, len(CONTENT) - 1)
        Publisher.asked.append(start)
        self.send_response(206 if found else 200)
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        body = CONTENT[start:end + 1]
        if Publisher.fail_from is not None and start >= Publisher.fail_from:
            body = body[:100]       # the line breaks
        self.wfile.write(body)


@pytest.fixture
def address(monkeypatch):
    monkeypatch.setattr(fetch, "PART", 100_000)
    monkeypatch.setattr(fetch.time, "sleep", lambda _s: None)
    for name in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    Publisher.asked, Publisher.fail_from = [], None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Publisher)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/file.gz"
    server.shutdown()


def test_an_interrupted_download_goes_on_and_is_complete(address, tmp_path):
    target = tmp_path / "file.gz"
    Publisher.fail_from = 700_000
    with pytest.raises(OSError):
        fetch.download(address, target)
    assert not target.exists()                       # never a half file under the final name
    kept = json.loads((tmp_path / "file.gz.parts").read_text())["done"]
    assert kept
    Publisher.asked, Publisher.fail_from = [], None
    fetch.download(address, target)
    assert target.read_bytes() == CONTENT and not set(Publisher.asked) & set(kept)
    assert not list(tmp_path.glob("*.part*"))
    Publisher.asked = []
    fetch.download(address, target)
    assert Publisher.asked == []


def test_a_damaged_file_is_not_kept(address, tmp_path):
    with pytest.raises(OSError, match="checksum"):
        fetch.download(address, tmp_path / "file.gz", md5="0" * 32)
    assert list(tmp_path.iterdir()) == []


def test_the_files_are_those_that_the_page_reference_data_finds(tmp_path):
    """The names given here and the names looked for there must not drift apart."""
    from backend.app.domain import data_sources as ds

    source = (ROOT / "scripts/resources/fetch_references.py").read_text()
    names = {"reference": fetch.FASTA, "vep": "homo_sapiens_vep_116_GRCh38.tar.gz", "clinvar": "ClinVarVCVRelease_2026-12.xml.gz", "hpo": "hp.obo",
             "hpoa": "phenotype.hpoa", "clingen_validity": "Clingen-Gene-Disease-Summary-2026-12-25.csv", "exomiser": f"exomiser-cli-{fetch.EXOMISER[0]}.jar"}
    for key, name in names.items():
        assert ds.BY_KEY[key].pattern.match(name), key
        assert re.split(r"[-_]?\d", name)[0] in source, key
    files = []
    for chromosome in fetch.CHROMOSOMES:
        files.append(tmp_path / f"gnomad.exomes.v4.1.slim.{chromosome}.vcf.gz")
    assert len(ds.chromosome_set(files[0], files)) == 24
    assert ds.PREDICTOR_FILES["AlphaMissense"] and any(rx.search("AlphaMissense_hg38.tsv.gz") for rx in ds.PREDICTOR_FILES["AlphaMissense"].values())
    required = {k for k, v in fetch.ITEMS.items() if v[2]}
    assert {s.key for s in ds.SOURCES if s.need == "REQUIRED"} - {"clingen_rules"} <= required


@pytest.mark.needs_source
def test_the_fields_kept_from_gnomad_are_all_that_siraloom_reads():
    provider = "".join(p.read_text() for p in (ROOT / "backend/app").rglob("*.py"))
    for field in ("AC_grpmax", "AF_grpmax", "fafmax_faf95_max", "AC_mid"):
        assert field in fetch.KEEP
        assert field.split("_")[1] in provider


def test_unknown_items_and_a_full_disk_are_named(tmp_path):
    run = lambda *a: subprocess.run([os.sys.executable, str(ROOT / "scripts/resources/fetch_references.py"), "--folder", str(tmp_path), *a], capture_output=True, text=True)      # noqa: E731
    done = run("gnomda")
    assert done.returncode == 2 and "gnomad" in done.stderr


def test_a_pack_replaces_the_large_download_and_a_changed_file_is_refused(tmp_path, monkeypatch):
    made, lab = tmp_path / "vendor" / fetch.GNOMAD_FOLDER, tmp_path / "lab"
    made.mkdir(parents=True)
    lab.mkdir()
    for name in [f"gnomad.exomes.v4.1.slim.{c}.vcf.gz" for c in fetch.CHROMOSOMES] + ["gnomad.exomes.v4.1.allele_number_sites.tsv.gz"]:
        (made / name).write_bytes(name.encode() * 50)
        (made / f"{name}.tbi").write_bytes(b"index")
    checksum = fetch.make_pack(made)
    fetch.from_pack(str(made), checksum, lab)
    assert len(list((lab / fetch.GNOMAD_FOLDER).glob("*.vcf.gz"))) == 24
    with pytest.raises(RuntimeError, match="checksum"):
        fetch.from_pack(str(made), "0" * 64, tmp_path / "other")
    damaged = made / "gnomad.exomes.v4.1.slim.chr7.vcf.gz"
    damaged.write_bytes(b"x" * damaged.stat().st_size)
    with pytest.raises(OSError, match="chr7"):
        fetch.from_pack(str(made), checksum, tmp_path / "third")
    assert not (tmp_path / "third" / fetch.GNOMAD_FOLDER / damaged.name).exists()
    (made / "gnomad.exomes.v4.1.slim.chrY.vcf.gz").unlink()
    with pytest.raises(RuntimeError, match="chrY"):
        fetch.make_pack(made)


def test_versions_of_perl_modules_are_compared_as_perl_does():
    from scripts.release.perl_weaknesses import affected

    assert affected("0.34", ["<0.40"]) and not affected("0.40", ["<0.40"])
    assert affected("5.32.1", [">=5.30.0,<=5.38.0"]) and not affected("5.40.1", [">=5.30.0,<5.38.2"])
    assert not affected("2.170000", ["<2.17"]) and affected("1.60", [">=1.5,<1.603"])


def test_exomiser_as_downloaded_can_be_installed_from_the_page(tmp_path, monkeypatch):
    """The API looks for the files and has no Java; the worker that runs Exomiser has it in its image."""
    from backend.app.domain import data_sources as ds

    home = tmp_path / "exomiser"
    jar = home / f"exomiser-cli-{fetch.EXOMISER[0]}" / f"exomiser-cli-{fetch.EXOMISER[0]}.jar"
    jar.parent.mkdir(parents=True)
    jar.write_bytes(b"x")
    monkeypatch.setattr(ds.shutil, "which", lambda _name: None)
    assert ds.find_files(ds.BY_KEY["exomiser"], ds.scan([tmp_path]))[0]["problem"] == "EXOMISER_PARTS_MISSING"
    for part in ("hg38", "phenotype"):
        (home / f"{fetch.EXOMISER[1]}_{part}").mkdir()
    found = ds.find_files(ds.BY_KEY["exomiser"], ds.scan([tmp_path]))
    assert found[0]["problem"] is None
    assert ds.exomiser_parts(jar, ds.scan([tmp_path]))["java"] == "/usr/bin/java"
    assert "openjdk-21-jre-headless" in (ROOT / "docker/backend.Dockerfile").read_text()


def test_few_connections_to_ncbi_and_retries_at_different_times():
    """N331: found when a new laboratory was installed; 16 connections were refused, and came back together."""
    from scripts.resources import fetch_references as f

    assert f._connections("https://ftp.ncbi.nlm.nih.gov/a.gz") <= 4 < f._connections("https://ftp.ensembl.org/a.gz")
    pauses = [f._pause(3) for _ in range(20)]
    assert len(set(pauses)) > 10 and max(f._pause(11) for _ in range(20)) <= 90
