"""The worker image carries only what VEP uses (N300)."""
import importlib.util
import json
import os
from pathlib import Path

import pytest

SOURCE = Path(os.environ.get("SIRALOOM_SOURCE_ROOT") or Path(__file__).resolve().parents[1]) / "scripts/release/slim_vep.py"


@pytest.mark.skipif(not SOURCE.exists(), reason="the build scripts are not part of the compiled program")
def test_unused_packages_go_and_shared_files_stay(tmp_path):
    spec = importlib.util.spec_from_file_location("slim_vep", SOURCE)
    slim = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(slim)
    vep, tools = tmp_path / "vep", tmp_path / "conda"
    packages = {"ensembl-vep": ["bin/vep", "share/vep/NMD.pm"], "perl": ["bin/perl", "lib/shared.txt"], "perl-json": ["lib/perl5/JSON.pm"],
                "perl-dbd-mysql": ["lib/perl5/mysql.pm"], "gcc_impl_linux-64": ["bin/gcc", "lib/shared.txt", "libexec/gcc/cc1"], "htslib": ["bin/tabix", "lib/libhts.so.3"]}
    for name, files in packages.items():
        for file in files:
            (vep / file).parent.mkdir(parents=True, exist_ok=True)
            (vep / file).write_text(name)
        (vep / "conda-meta").mkdir(exist_ok=True)
        (vep / f"conda-meta/{name}.json").write_text(json.dumps({"name": name, "files": files}))
    for file in ("lib/libhts.so.3", "lib/libz.so.1", "bin/tabix", "bin/bgzip", "bin/htsfile"):
        (tools / file).parent.mkdir(parents=True, exist_ok=True)
        (tools / file).write_text("current")
    slim.main(vep, tools)
    assert not (vep / "bin/gcc").exists() and not (vep / "libexec").exists() and not (vep / "lib/perl5/mysql.pm").exists()
    assert all((vep / f).exists() for f in ("bin/vep", "bin/perl", "lib/perl5/JSON.pm", "lib/shared.txt", "share/vep/NMD.pm"))
    assert (vep / "lib/libhts.so.3").read_text() == (vep / "bin/tabix").read_text() == "current"
    assert {p.stem for p in (vep / "conda-meta").iterdir()} == {"ensembl-vep", "perl", "perl-json"}
