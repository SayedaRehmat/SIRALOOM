"""Downloads the public reference data a laboratory needs and prepares it for the page Reference data.

Started by ``./siraloomctl fetch-references`` inside the worker image, so nothing has to be installed on the server.
Everything comes from the publishers. A run that was interrupted goes on where it stopped; a finished file is not
downloaded again. Without internet on the SIRALOOM server: run it on another computer and copy the folder.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

GNOMAD = "https://gnomad-public-us-east-1.s3.amazonaws.com/release/4.1"
CHROMOSOMES = [f"chr{c}" for c in [*range(1, 23), "X", "Y"]]
# What SIRALOOM reads from gnomAD; the full files are ten times as large.
KEEP = ("AC,AN,AF,nhomalt,AC_mid,AN_mid,AF_mid,nhomalt_mid,grpmax,AC_grpmax,AN_grpmax,AF_grpmax,nhomalt_grpmax,fafmax_faf95_max,"
        "fafmax_faf95_max_gen_anc,AN_afr,AN_amr,AN_eas,AN_nfe,AN_sas").split(",")
NCBI = "https://ftp.ncbi.nlm.nih.gov/genomes/all/GCA/000/001/405/GCA_000001405.15_GRCh38/seqs_for_alignment_pipelines.ucsc_ids/"
FASTA = "GCA_000001405.15_GRCh38_full_plus_hs38d1_analysis_set.fna.gz"
HPO = "https://github.com/obophenotype/human-phenotype-ontology/releases/latest/download/"
MONARCH = "https://data.monarchinitiative.org/exomiser/data/"
EXOMISER = ("15.1.0", "2512")
VEP_RELEASE = "116"     # the release of the annotation program delivered with SIRALOOM; program and cache must be the same
GNOMAD_RELEASE = "4.1"
ENSEMBL = "https://ftp.ensembl.org/pub/"
PART = 64 * 1024 * 1024
GNOMAD_FOLDER = "gnomad-v4.1-exomes"

# name: (what it is, disk space needed in GB, needed for every laboratory)
ITEMS = {
    "reference": ("Reference genome GRCh38 (NCBI)", 2, True),
    "vep": ("Ensembl VEP 116 with its cache", 28, True),
    "gnomad": ("gnomAD v4.1 exomes: population frequencies", 40, True),
    "clinvar": ("ClinVar, this month's release", 7, True),
    "hpo": ("Human Phenotype Ontology, diseases and genes", 1, True),
    "clingen": ("ClinGen gene-disease validity and dosage lists", 1, True),
    "alphamissense": ("AlphaMissense scores (CC BY 4.0)", 1, False),
    "exomiser": ("Exomiser 15.1.0 with data 2512 (AGPL-3.0), gene ranking by symptoms", 150, False),
}
_print = threading.Lock()


def say(text: str) -> None:
    with _print:
        print(f"{datetime.datetime.now():%H:%M:%S}  {text}", flush=True)


def _open(url: str, headers: dict[str, str] | None = None, method: str = "GET"):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "siraloom-reference-data", **(headers or {})}, method=method), timeout=90)


def _pause(attempt: int) -> float:
    """Longer each time, and different for each connection: refused together, they must not come back together."""
    return min(60, 3 * 2 ** attempt) * random.uniform(0.4, 1.4)  # noqa: S311 - no secret


def _connections(url: str) -> int:
    """Publishers limit the speed of each connection; NCBI answers 503 when one address opens many."""
    return 3 if ".ncbi.nlm.nih.gov/" in url else 16


def _range(url: str, target: Path, start: int, end: int) -> None:
    for attempt in range(12):
        try:
            with _open(url, {"Range": f"bytes={start}-{end}"}) as answer, target.open("r+b") as out:
                if answer.status != 206:
                    raise OSError(f"the server answered {answer.status} instead of a part")
                out.seek(start)
                left = end - start + 1
                while left:
                    block = answer.read(min(1 << 20, left))
                    if not block:
                        raise OSError("the connection ended early")
                    out.write(block)
                    left -= len(block)
            return
        except OSError as error:
            if attempt == 11:
                raise
            if attempt >= 3:                       # a short refusal is normal and needs no line for each connection
                say(f"  {target.name}: {error}; trying again")
            time.sleep(_pause(attempt))


def download(url: str, target: Path, *, md5: str | None = None) -> Path:
    """The complete file or an error; never a half one under the final name."""
    if target.is_file():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    partial, done_file = target.with_name(target.name + ".partial"), target.with_name(target.name + ".parts")
    with _open(url, method="HEAD") as head:
        size = int(head.headers.get("Content-Length") or 0)
        parts = head.headers.get("Accept-Ranges") == "bytes" and size > PART
        url = head.url
    say(f"{target.name}: {size / 1e9:.1f} GB" if size > 1e8 else target.name)
    if not parts:
        for attempt in range(8):
            try:
                with _open(url) as answer, partial.open("wb") as out:
                    shutil.copyfileobj(answer, out, 1 << 20)
                if size and partial.stat().st_size != size:
                    raise OSError("the connection ended early")
                break
            except OSError as error:
                if attempt == 7:
                    raise
                say(f"  {target.name}: {error}; trying again")
                time.sleep(_pause(attempt))
    else:
        done = set(json.loads(done_file.read_text())["done"]) if done_file.is_file() and partial.is_file() and json.loads(done_file.read_text())["size"] == size else set()
        if not done:
            with partial.open("wb") as out:
                out.truncate(size)
        lock, starts, told = threading.Lock(), range(0, size, PART), time.time()

        def one(start: int) -> None:
            nonlocal told
            _range(url, partial, start, min(start + PART, size) - 1)
            with lock:
                done.add(start)
                done_file.write_text(json.dumps({"size": size, "done": sorted(done)}))
                if time.time() - told > 60:
                    told = time.time()
                    say(f"  {target.name}: {100 * len(done) * PART // size} %")

        with cf.ThreadPoolExecutor(_connections(url)) as pool:
            for future in [pool.submit(one, s) for s in starts if s not in done]:
                future.result()
    if md5 and _digest(partial, "md5") != md5:
        partial.unlink()
        done_file.unlink(missing_ok=True)
        raise OSError(f"{target.name} does not have the publisher's checksum. Start the command again.")
    partial.replace(target)
    done_file.unlink(missing_ok=True)
    return target


def _digest(path: Path, kind: str) -> str:
    digest = hashlib.new(kind, usedforsecurity=False) if kind == "md5" else hashlib.new(kind)
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 22), b""):
            digest.update(block)
    return digest.hexdigest()


def _text(url: str) -> str:
    with _open(url) as answer:
        return answer.read().decode("utf-8", "replace")


def _run(*command: str) -> None:
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"{command[0]} failed: {done.stderr[-600:]}")


# --- One function for each item ----------------------------------------------------------------------------------------

def reference(folder: Path) -> None:
    sums = download(NCBI + "md5checksums.txt", folder / "reference/md5checksums.txt").read_text()
    found = re.search(rf"([0-9a-f]{{32}})\s+\./{re.escape(FASTA)}\s", sums + "\n")
    download(NCBI + FASTA, folder / "reference" / FASTA, md5=found[1] if found else None)


def vep(folder: Path) -> Path:
    name = f"homo_sapiens_vep_{VEP_RELEASE}_GRCh38.tar.gz"
    return download(f"{ENSEMBL}release-{VEP_RELEASE}/variation/indexed_vep_cache/{name}", folder / "vep" / name)


def _gnomad_chromosome(folder: Path, chromosome: str) -> None:
    final = folder / f"gnomad.exomes.v4.1.slim.{chromosome}.vcf.gz"
    if final.is_file() and Path(f"{final}.tbi").is_file():
        return
    name = f"gnomad.exomes.v4.1.sites.{chromosome}.vcf.bgz"
    source = download(f"{GNOMAD}/vcf/exomes/{name}", folder / "work" / name)
    temporary = folder / "work" / final.name
    _run("bcftools", "annotate", "--threads", "2", "-x", "^" + ",".join(f"INFO/{f}" for f in KEEP), "-Oz", "-o", str(temporary), str(source))
    _run("tabix", "-f", "-p", "vcf", str(temporary))
    Path(f"{temporary}.tbi").replace(f"{final}.tbi")
    temporary.replace(final)
    source.unlink()
    say(f"gnomAD {chromosome} is ready")


def make_pack(folder: Path) -> str:
    """Writes pack.json beside the prepared gnomAD files. The folder can then be given to other laboratories on a disk or a server."""
    files = sorted(p for p in folder.glob("gnomad.*") if p.is_file())
    wanted = {f"gnomad.exomes.v4.1.slim.{c}.vcf.gz{end}" for c in CHROMOSOMES for end in ("", ".tbi")}
    wanted |= {f"gnomad.exomes.v4.1.allele_number_sites.tsv.gz{end}" for end in ("", ".tbi")}
    if {p.name for p in files} != wanted:
        raise RuntimeError(f"The gnomAD folder is not complete: {', '.join(sorted(wanted - {p.name for p in files})) or 'unknown files in it'}")
    pack = {"content": "gnomAD v4.1 exomes, all sites, reduced to the values that SIRALOOM reads", "source": GNOMAD, "fields": KEEP,
            "files": [{"name": p.name, "size": p.stat().st_size, "sha256": _digest(p, "sha256")} for p in files]}
    target = folder / "pack.json"
    target.write_text(json.dumps(pack, indent=1))
    return _digest(target, "sha256")


def from_pack(source: str, checksum: str, folder: Path) -> None:
    """The prepared files (6 GB) in place of the publisher's (180 GB). Every byte is compared with the checksum given by hand."""
    online = source.startswith("https://")
    folder = folder / GNOMAD_FOLDER
    folder.mkdir(parents=True, exist_ok=True)

    def get(name: str) -> Path:
        target = folder / name
        if online:
            return download(f"{source.rstrip('/')}/{name}", target)
        if not target.is_file():
            partial = target.with_name(name + ".partial")
            shutil.copyfile(Path(source) / name, partial)
            partial.replace(target)
        return target

    (folder / "pack.json").unlink(missing_ok=True)
    listing = get("pack.json")
    if _digest(listing, "sha256") != checksum.strip().lower():
        listing.unlink()
        raise RuntimeError("The checksum of the pack is not the one you gave. Nothing was installed; ask the sender.")
    pack = json.loads(listing.read_text())
    if not set(KEEP) <= set(pack["fields"]):
        raise RuntimeError("This pack was made for another version of SIRALOOM. Ask for a new one, or download from the publisher.")
    for item in pack["files"]:
        if Path(item["name"]).name != item["name"]:
            raise RuntimeError("The pack names a file outside its folder.")
        target = get(item["name"])
        if target.stat().st_size != item["size"] or _digest(target, "sha256") != item["sha256"]:
            target.unlink()
            raise OSError(f"{item['name']} was damaged on the way and removed. Start the command again.")
        say(f"  {item['name']} is correct")


def gnomad(folder: Path) -> None:
    folder = folder / GNOMAD_FOLDER
    (folder / "work").mkdir(parents=True, exist_ok=True)
    table = folder / "gnomad.exomes.v4.1.allele_number_sites.tsv.gz"
    if not Path(f"{table}.tbi").is_file():
        source = download(f"{GNOMAD}/tsv/exomes/gnomad.exomes.v4.1.allele_number_all_sites.tsv.bgz", folder / "work/an_all_sites.tsv.bgz")
        say("gnomAD: table of the positions that were examined")
        script = Path(__file__).with_name("derive_gnomad_allele_number_sites.sh")
        done = subprocess.run(["bash", str(script), "exomes", str(folder / "work/an")], env={**os.environ, "SOURCE_FILE": str(source)}, capture_output=True, text=True)
        if done.returncode:
            raise RuntimeError(f"The gnomAD position table could not be made: {done.stderr[-600:]}")
        (folder / "work/an" / table.name).replace(table)
        (folder / "work/an" / f"{table.name}.tbi").replace(f"{table}.tbi")
        source.unlink()
    workers = max(1, min(6, (os.cpu_count() or 2) // 2, shutil.disk_usage(folder).free // (22 * 10**9)))
    with cf.ThreadPoolExecutor(workers) as pool:
        for future in [pool.submit(_gnomad_chromosome, folder, c) for c in CHROMOSOMES]:
            future.result()
    shutil.rmtree(folder / "work")


def clinvar(folder: Path) -> None:
    base = "https://ftp.ncbi.nlm.nih.gov/pub/clinvar/xml/"
    names = sorted(set(re.findall(r"ClinVarVCVRelease_\d{4}-\d{2}(?:-\d{2})?\.xml\.gz", _text(base))))
    name = names[-1] if names else "ClinVarVCVRelease_00-latest.xml.gz"
    note = _text(base + name + ".md5")
    md5 = re.search(r"\b[0-9a-f]{32}\b", note)
    download(base + name, folder / "clinvar" / name, md5=md5[0] if md5 else None)
    (folder / "clinvar" / f"{name}.md5").write_text(note)


def hpo(folder: Path) -> None:
    for name in ("hp.obo", "phenotype.hpoa", "genes_to_disease.txt"):
        (folder / "hpo" / name).unlink(missing_ok=True)       # one release for all three
        download(HPO + name, folder / "hpo" / name)


def clingen(folder: Path) -> None:
    today = datetime.date.today().isoformat()
    download("https://search.clinicalgenome.org/kb/gene-validity/download", folder / "clingen" / f"Clingen-Gene-Disease-Summary-{today}.csv")
    download("https://ftp.clinicalgenome.org/ClinGen_gene_curation_list_GRCh38.tsv", folder / "clingen/ClinGen_gene_curation_list_GRCh38.tsv")


def alphamissense(folder: Path) -> None:
    target = download("https://storage.googleapis.com/dm_alphamissense/AlphaMissense_hg38.tsv.gz", folder / "predictors/AlphaMissense_hg38.tsv.gz")
    if not Path(f"{target}.tbi").is_file():
        _run("tabix", "-s", "1", "-b", "2", "-e", "2", "-f", "-S", "1", str(target))


def exomiser(folder: Path, version: str = EXOMISER[0], data: str = EXOMISER[1]) -> None:
    home = folder / "exomiser"
    if not (home / f"exomiser-cli-{version}/exomiser-cli-{version}.jar").is_file():
        archive = download(f"https://github.com/exomiser/Exomiser/releases/download/{version}/exomiser-cli-{version}-distribution.zip", home / "cli.zip")
        with zipfile.ZipFile(archive) as packed:
            packed.extractall(home)
        archive.unlink()
    for part in ("hg38", "phenotype"):
        if (home / f"{data}_{part}").is_dir():
            continue
        archive = download(f"{MONARCH}{data}_{part}.zip", home / f"{data}_{part}.zip")
        say(f"Exomiser: unpacking {data}_{part}")
        unpacked = home / "unpacking"
        shutil.rmtree(unpacked, ignore_errors=True)
        with zipfile.ZipFile(archive) as packed:
            packed.extractall(unpacked)
        inside = unpacked / f"{data}_{part}"
        (inside if inside.is_dir() else unpacked).replace(home / f"{data}_{part}")
        shutil.rmtree(unpacked, ignore_errors=True)
        archive.unlink()


def main() -> int:
    parser = argparse.ArgumentParser(prog="siraloomctl fetch-references", description="Downloads public reference data from the publishers.",
                                     epilog="Items: " + "; ".join(f"{k} = {v[0]}, about {v[1]} GB" for k, v in ITEMS.items()))
    parser.add_argument("items", nargs="*", metavar="ITEM", help="default: everything every laboratory needs")
    parser.add_argument("--folder", type=Path, default=Path("/data/references"), help=argparse.SUPPRESS)
    parser.add_argument("--pack", metavar="FOLDER_OR_ADDRESS", help="take gnomAD from a prepared pack (6 GB in place of 180 GB)")
    parser.add_argument("--pack-checksum", metavar="SHA256", help="checksum of the pack, given to you with it")
    parser.add_argument("--make-pack", action="store_true", help="make a pack of the gnomAD files that are here, for other laboratories")
    args = parser.parse_args()
    if args.make_pack:
        say("Reading the gnomAD files")
        print(f"The pack is the folder {GNOMAD_FOLDER}. Its checksum: {make_pack(args.folder / GNOMAD_FOLDER)}")
        return 0
    if args.pack and not re.fullmatch(r"[0-9a-fA-F]{64}", (args.pack_checksum or "").strip()):
        parser.error("--pack needs --pack-checksum with the 64 characters given to you with the pack")
    if args.pack and "://" in args.pack and not args.pack.startswith("https://"):
        parser.error("--pack needs a folder or an https address")
    wrong = [i for i in args.items if i not in ITEMS]
    if wrong:
        parser.error(f"unknown item {wrong[0]}. Possible: {', '.join(ITEMS)}")
    items = args.items or [k for k, v in ITEMS.items() if v[2]]
    done_file = args.folder / ".siraloom-fetched.json"
    done = json.loads(done_file.read_text()) if done_file.is_file() else {}
    needed = sum(7 if i == "gnomad" and args.pack else ITEMS[i][1] for i in items if i not in done)
    free = shutil.disk_usage(args.folder).free / 1e9
    if free < needed:
        print(f"Not enough free disk space in the reference folder: about {needed} GB needed, {free:.0f} GB free.", file=sys.stderr)
        return 1
    failed = []
    for item in items:
        say(f"== {ITEMS[item][0]}")
        try:
            from_pack(args.pack, args.pack_checksum, args.folder) if item == "gnomad" and args.pack else globals()[item](args.folder)
            done[item] = datetime.datetime.now().isoformat(timespec="seconds")
            done_file.write_text(json.dumps(done, indent=1))
        except (OSError, RuntimeError, zipfile.BadZipFile) as error:
            failed.append(item)
            say(f"FAILED {item}: {error}")
    for path in [args.folder, *args.folder.rglob("*")]:       # the services read them as another user
        if not path.is_symlink():
            path.chmod(path.stat().st_mode | (0o755 if path.is_dir() else 0o644))
    if failed:
        say(f"Not complete: {', '.join(failed)}. Start the same command again; what is finished is kept.")
        return 1
    say("Finished. Next: open the page Reference data in SIRALOOM, install each source and let the laboratory director approve it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
