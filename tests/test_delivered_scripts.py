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


def test_the_program_has_no_form_that_the_compiler_of_the_package_gets_wrong():
    """Cython 3.3.2 refuses a star in ``except``, and makes wrong code (a crash or a wrong number) of ``[a or (b and c) for …]``.
    Inside ``any`` and ``all`` it is right."""
    import ast

    wrong = []
    for path in sorted((SOURCE / "backend/app").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        fine = {id(a) for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") in {"any", "all"} for a in n.args}
        for n in ast.walk(tree):
            star = isinstance(n, ast.ExceptHandler) and isinstance(n.type, ast.Tuple) and any(isinstance(e, ast.Starred) for e in n.type.elts)
            nested = isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp)) and id(n) not in fine and isinstance(n.elt, ast.BoolOp) and any(
                isinstance(x, ast.BoolOp) for v in n.elt.values for x in (v, getattr(v, "operand", None)))
            if star or nested:
                wrong.append(f"{path.relative_to(SOURCE)}:{n.lineno}")
    assert wrong == []
