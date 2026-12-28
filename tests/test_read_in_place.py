"""Files of the laboratory that are too large to copy (N276)."""
import os
from types import SimpleNamespace

from backend.app.domain.system_readiness import read_in_place, resource_file_issues


def test_a_file_replaced_after_the_check_stops_new_analyses(tmp_path):
    folder, own = tmp_path / "lab", tmp_path / "cache"
    (folder / "ex/2512_hg38").mkdir(parents=True), own.mkdir()
    score, index, copied, data = folder / "cadd.tsv.gz", folder / "cadd.tsv.gz.tbi", own / "x", folder / "ex/2512_hg38/v.db"
    for f in (score, index, copied, data):
        f.write_text("one")
    toolchain = {"plugins": [{"files": {"snv": str(score)}}], "cache": str(copied), "data_directory": str(folder / "ex"), "genome_data_version": "2512"}
    kept = read_in_place(toolchain, [folder])
    assert set(kept) == {str(score), str(data)}
    resource = SimpleNamespace(location=None, provider="VEP", genome_build="GRCh38", metadata_json={"execution": {"toolchain": toolchain}, "read_in_place": kept})
    assert resource_file_issues(resource) == []
    score.write_text("two")
    os.utime(score, (1, 1))
    data.unlink()
    problems = resource_file_issues(resource)
    assert any("was changed after it was checked" in p and "cadd" in p for p in problems) and any("v.db" in p for p in problems)
