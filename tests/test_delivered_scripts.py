"""Every script the program loads while it runs is part of the package that is sold (N233)."""
import re
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_scripts_loaded_by_the_program_are_delivered():
    delivered = runpy.run_path(str(ROOT / "scripts/release/protect_code.py"))["SCRIPTS"]
    names = {n for p in (ROOT / "backend/app").rglob("*.py") for n in re.findall(r'delivered_script\("([^"]+)"\)', p.read_text(encoding="utf-8"))}
    assert {"generate_vep_cache_manifest", "reference.build_ncbi_grch38_reference_package"} <= names
    for name in names:
        path = f"scripts/{name.replace('.', '/')}.py"
        assert (ROOT / path).is_file()
        assert any(path == d or path.startswith(d + "/") for d in delivered), f"{path} is missing in the package"
