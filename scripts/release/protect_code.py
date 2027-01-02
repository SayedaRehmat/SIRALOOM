"""The program as it is delivered: compiled, with the license key sealed in it, and without the source text.

    python scripts/release/protect_code.py --source . --out /protected [--key PUBLIC_KEY]
    python scripts/release/protect_code.py --check      (every change on GitHub: can the program still be compiled?)

* The program becomes machine code (Cython, then gcc); a few modules that cannot, become Python byte code.
  Neither needs the source text, which is not in the package.
* With --key the license check cannot be changed by a setting. Without it the result is a test package and says so.

This makes reading and changing the program hard, not impossible. The contract with the laboratory does the rest.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import py_compile
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# Byte code instead: the table definitions, and the modules that are started with "python -m".
NOT_COMPILED = ("backend/app/cli.py", "backend/app/infrastructure/db/", "backend/app/infrastructure/helper_pool.py", "backend/app/integration/mllp_listener.py")
DELIVERED = ("alembic.ini", "migrations", "workflows", "configs")
SCRIPTS = ("scripts/__init__.py", "scripts/start_api.sh", "scripts/start_worker.sh", "scripts/start_beat.sh",
           "scripts/start_api_with_worker.sh", "scripts/resources",
           # used by the page Reference data (delivered_script in backend/app/domain/data_sources.py)
           "scripts/generate_vep_cache_manifest.py", "scripts/reference/build_ncbi_grch38_reference_package.py")
DIRECTIVES = "language_level=3,binding=True,annotation_typing=False,embedsignature=False,emit_code_comments=False"
# The function that runs an analysis is long and deep: with Python's usual limit Cython stopped at it (package rc103).
CYTHON = "import sys; sys.setrecursionlimit(5000); from Cython.Compiler.Main import setuptools_main; sys.exit(setuptools_main())"
LICENSE = "backend/app/platform/license.py"
WORK = "backend/app/workflows/variant.py"        # the same key a second time, inside the function that makes the results
CANCELED = "deploy/vendor/canceled-licenses.txt"
CANCELED_ONLINE = "frontend/public/licenses/canceled.json"   # the list on the website, made with the license maker


def canceled_licenses(source: Path) -> tuple[str, ...]:
    lines = (line.split("#")[0].strip() for line in (source / CANCELED).read_text(encoding="utf-8").splitlines())
    online = source / CANCELED_ONLINE
    numbers = json.loads(online.read_text(encoding="utf-8"))["payload"]["licenses"] if online.is_file() else []
    return tuple(sorted({line for line in lines if line} | {str(n) for n in numbers}))


def seal(text: str, key: str, canceled: tuple[str, ...] = (), built: str = "") -> str:
    """The key goes into the license module before it is compiled."""
    for line, value in (('SEALED_KEY = ""', f"SEALED_KEY = {key!r}"), ("TEST_PACKAGE = False", f"TEST_PACKAGE = {not key}"),
                        ("CANCELED_LICENSES = ()", f"CANCELED_LICENSES = {canceled!r}"),
                        ('BUILT_ON = ""', f"BUILT_ON = {built!r}")):
        if text.count(line) != 1:
            raise SystemExit(f"{LICENSE}: the line {line} was not found exactly once")
        text = text.replace(line, value)
    return text


def seal_work(text: str, key: str) -> str:
    line = 'sealed = "NOT SEALED"'
    if text.count(line) != 1:
        raise SystemExit(f"{WORK}: the line {line} was not found exactly once")
    return text.replace(line, f"sealed = {key!r}") if key else text


def is_compiled(relative: Path) -> bool:
    return relative.name != "__init__.py" and not relative.as_posix().startswith(NOT_COMPILED)


def to_c(module: str, source: Path, c_file: Path) -> list[str]:
    return [sys.executable, "-c", CYTHON, "-X", DIRECTIVES, "--module-name", module, str(source), "-o", str(c_file)]


def check(source: Path, jobs: int) -> int:
    """Only the first half of the work, without the C compiler: a problem is seen before the change is merged."""
    chosen = sorted((p for p in (source / "backend").rglob("*.py") if is_compiled(p.relative_to(source))), key=lambda p: -p.stat().st_size)

    def one(path: Path) -> str:
        relative = path.relative_to(source)
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run(to_c(".".join(relative.with_suffix("").parts), relative, Path(folder) / "module.c"), cwd=source, capture_output=True, text=True)
        return f"{relative}: {done.stderr[-1500:]}" if done.returncode else ""

    with ThreadPoolExecutor(jobs) as pool:
        problems = [p for p in pool.map(one, chosen) if p]
    print("\n".join(problems) or f"{len(chosen)} modules can be compiled")
    return 1 if problems or not chosen else 0


def compile_module(root: Path, relative: Path) -> str:
    source, c_file = root / relative, (root / relative).with_suffix(".c")
    module = ".".join(relative.with_suffix("").parts)
    target = source.with_name(source.stem + sysconfig.get_config_var("EXT_SUFFIX"))
    steps = (to_c(module, relative, relative.with_suffix(".c")),
             ["gcc", "-shared", "-fPIC", "-O1", "-g0", "-w", "-fwrapv", "-fno-strict-aliasing", "-s",
              "-I", sysconfig.get_paths()["include"], str(relative.with_suffix(".c")), "-o", str(target.relative_to(root))])
    for step in steps:   # relative paths: the same source gives the same file wherever it is built
        done = subprocess.run(step, cwd=root, capture_output=True, text=True)
        if done.returncode:
            return f"{relative}: {done.stderr[-1500:]}"
    c_file.unlink()
    source.unlink()
    return ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("."))
    parser.add_argument("--out", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--key", default=os.environ.get("SIRALOOM_LICENSE_PUBLIC_KEY", ""))
    parser.add_argument("--tests-out", type=Path, help="Where the one module that the tests need in an open form is written")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    args = parser.parse_args()
    if args.check:
        return check(args.source.resolve(), args.jobs)
    if not args.out:
        parser.error("--out is needed")
    key = args.key.strip()
    if key:
        # A damaged key would refuse every license of every laboratory.
        if len(base64.urlsafe_b64decode(key + "=" * (-len(key) % 4))) != 32:
            raise SystemExit("The license key is not a public key made by: siraloom license keygen")
    if args.out.exists() and any(args.out.iterdir()):
        raise SystemExit(f"{args.out} is not empty")
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(args.source / "backend", args.out / "backend", ignore=ignore)
    for name in (*DELIVERED, *SCRIPTS):
        origin, target = args.source / name, args.out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(origin, target, ignore=ignore) if origin.is_dir() else shutil.copy2(origin, target)
    license_file = args.out / LICENSE
    license_file.write_text(seal(license_file.read_text(encoding="utf-8"), key, canceled_licenses(args.source),
                                 time.strftime("%Y-%m-%d", time.gmtime()) if key else ""), encoding="utf-8")

    work = args.out / WORK
    if args.tests_out:      # the tests seal and open the license themselves; this one module lets them. It is in no package.
        target = args.tests_out / WORK
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(work, target)
    work.write_text(seal_work(work.read_text(encoding="utf-8"), key), encoding="utf-8")

    started = time.monotonic()
    files = [p.relative_to(args.out) for p in sorted((args.out / "backend").rglob("*.py"))]
    chosen = sorted((f for f in files if is_compiled(f)), key=lambda f: -(args.out / f).stat().st_size)   # the largest first
    with ThreadPoolExecutor(args.jobs) as pool:
        open_copy = [pool.submit(compile_module, args.tests_out, Path(WORK))] if args.tests_out else []
        problems = [p for p in pool.map(lambda f: compile_module(args.out, f), chosen) if p] + [p for f in open_copy if (p := f.result())]
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    for relative in files:
        if is_compiled(relative) or relative.name == "__init__.py":   # the package files only name the packages
            continue
        source = args.out / relative
        py_compile.compile(str(source), cfile=str(source.with_suffix(".pyc")), dfile=str(relative), doraise=True,
                           invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        source.unlink()
    left = [str(p.relative_to(args.out)) for p in (args.out / "backend").rglob("*.py") if p.name != "__init__.py"]
    if left:
        raise SystemExit(f"Source text left in the package: {left[:5]}")
    print(f"{len(chosen)} modules compiled, {'sealed with the license key' if key else 'TEST PACKAGE without a license key'}, "
          f"{time.monotonic() - started:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
