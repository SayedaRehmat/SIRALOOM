"""Every script the program loads while it runs is part of the package that is sold (N233)."""
import os
import re
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(os.environ.get("SIRALOOM_SOURCE_ROOT") or ROOT)  # the compiled program has no source text; the release check gives the repository


def test_scripts_loaded_by_the_program_are_delivered():
    delivered = runpy.run_path(str(ROOT / "scripts/release/protect_code.py"))["SCRIPTS"]
    names = {n for p in (SOURCE / "backend/app").rglob("*.py") for n in re.findall(r'delivered_script\("([^"]+)"\)', p.read_text(encoding="utf-8"))}
    assert {"generate_vep_cache_manifest", "reference.build_ncbi_grch38_reference_package"} <= names
    for name in names:
        path = f"scripts/{name.replace('.', '/')}.py"
        assert (ROOT / path).is_file()
        assert any(path == d or path.startswith(d + "/") for d in delivered), f"{path} is missing in the package"


def test_a_test_that_reads_the_text_of_the_program_says_so():
    """All tests also run on the compiled program, which has no text: the second build of package rc103 stopped at one (N507)."""
    for path in sorted((ROOT / "tests").rglob("test_*.py")):
        for block in re.split(r"\n(?=@|def |async def |class )", re.sub(r"\n(@[^\n]+)\n(?=@|def |async def )", r"\n\1 ", path.read_text(encoding="utf-8"))):
            if "inspect.get" + "source(" in block:
                assert "needs_source" in block.split("def ")[0], f"{path.name}: {block[:120]}"
