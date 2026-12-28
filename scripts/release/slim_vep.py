"""Leaves only what Ensembl VEP uses in its folder: slim_vep.py /opt/vep /opt/conda. Used while the worker image is built.

The conda package of VEP brings a C compiler, a MySQL server, Java, Python and about thirty alignment and structure
programs along, because one of its Perl packages can start them. SIRALOOM starts only VEP itself, offline, with files.
What is not there needs no security update and no license check. The second folder holds the tested BCFtools with the
current htslib and zlib: VEP reads its compressed files through those instead of its own older copies.
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

PROGRAMS = {"perl", "perl5.32.1", "vep", "filter_vep", "vep_install", "vep_convert_cache", "haplo", "variant_recoder"}
FROM_HTSLIB = {"tabix", "bgzip", "htsfile"}
SHARED = ("libhts.so.3", "libz.so.1")
# Connections to a database or a website: SIRALOOM always starts VEP with --offline.
NETWORK = {"perl-dbd-mysql", "perl-dbd-pg", "perl-net-ssleay", "perl-io-socket-ssl", "perl-lwp-protocol-https", "perl-mozilla-ca"}
KEEP = {"ensembl-vep", "_openmp_mutex", "tzdata"}


def _needed(paths, root: Path) -> set[Path]:
    """The libraries inside the folder that these files load."""
    found = set()
    for path in paths:
        out = subprocess.run(["ldd", str(path)], capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "LD_LIBRARY_PATH": str(root / "lib")}).stdout
        for library in re.findall(r"=> (/\S+)", out):
            if Path(library).is_relative_to(root):
                found.add(Path(library).resolve().relative_to(root.resolve()))
    return found


def main(root: Path, htslib: Path) -> None:
    root = root.resolve()
    packages = {record: json.loads(record.read_text()) for record in (root / "conda-meta").glob("*.json")}
    if "ensembl-vep" not in {p["name"] for p in packages.values()}:
        raise SystemExit(f"{root} is not a VEP folder")
    newest = {name: (htslib / "lib" / name).resolve(strict=True) for name in SHARED}

    kept_perl = {r for r, p in packages.items() if (p["name"] == "perl" or p["name"].startswith("perl-")) and p["name"] not in NETWORK}
    binaries = [root / "bin/perl", *(root / f for r in kept_perl for f in packages[r]["files"] if f.endswith(".so"))]
    libraries = {str(p) for p in _needed([b for b in binaries if b.exists()], root)}
    keep = kept_perl | {r for r, p in packages.items() if p["name"] in KEEP or (p["name"] not in {"htslib", "libzlib"} and libraries & set(p["files"]))}
    staying = {f for r in keep for f in packages[r]["files"]}

    for record in packages.keys() - keep:
        for name in packages[record]["files"]:
            path = root / name
            if name not in staying and (path.is_symlink() or path.is_file()):
                path.unlink()
        record.unlink()
    for path in (root / "bin").iterdir():
        if path.name not in PROGRAMS and not path.is_dir():
            path.unlink()
    for name, library in newest.items():
        (root / "lib" / name).unlink(missing_ok=True)
        (root / "lib" / name).symlink_to(library)
    for name in FROM_HTSLIB:
        (root / "bin" / name).symlink_to(htslib / "bin" / name)
    for folder in ("compiler_compat", "include", "man", "pkgs", "x86_64-conda-linux-gnu"):
        shutil.rmtree(root / folder, ignore_errors=True)
    for path in sorted((p for p in root.rglob("*") if p.is_dir() and not p.is_symlink()), key=lambda p: -len(p.parts)):
        if not any(path.iterdir()):
            path.rmdir()
    print(f"{len(keep)} packages stay, {len(packages) - len(keep)} are removed: " + ", ".join(sorted(packages[r]["name"] for r in packages.keys() - keep)))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
