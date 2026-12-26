"""VEP's answers are reused for the next patient, and only when VEP still gives them."""
import json
from dataclasses import replace

import pytest

from backend.app.adapters.annotation.vep import VEPProvider
from backend.app.config import settings
from backend.app.domain.provider_contract import ProviderRawResult
from backend.app.domain.schemas import CanonicalVariant
from tests.test_vep_provider import _contract


def _variant(position, alt="G"):
    return CanonicalVariant(chromosome="chr1", position=position, reference="A", alternate=alt, genome_build="GRCh38")


class FakeVEP(VEPProvider):
    """Answers like the program: a record for each line, naming the line; counts what it was asked."""

    symbol = "GENE"

    def verify_local_runtime(self, build):
        return {"status": "VERIFIED"}

    def execute(self, request):
        variants = request.payload["variants"]
        self.asked = getattr(self, "asked", []) + [len(variants)]
        records = [{"id": f"SIRALOOM_{i}", "input": f"{v.chromosome}\t{v.position}\tSIRALOOM_{i}\t{v.reference}\t{v.alternate}\t.\tPASS\t.",
                    "transcript_consequences": [{"transcript_id": f"T{v.position}", "gene_symbol": self.symbol, "gene_id": "G", "canonical": 1,
                                                 "consequence_terms": ["missense_variant"]}]}
                   for i, v in enumerate(variants) if v.position != 666]
        skipped = {i: "too odd" for i, v in enumerate(variants) if v.position == 666}
        return ProviderRawResult("annotate", records, "f" * 64, {"observed_at": "2026-01-01T00:00:00+00:00", "vep_skipped_reasons": skipped})


@pytest.fixture
def vep(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "resource_cache_root", str(tmp_path))
    monkeypatch.setattr("shutil.disk_usage", lambda _p: type("U", (), {"free": 10 ** 13})())
    provider = FakeVEP(_contract())
    provider.fasta_sha256 = "d" * 64
    return provider


def _facts(rows):
    return [{k: v for k, v in r.items() if k != "_siraloom_annotation_provenance"} for r in rows]


def test_the_second_patient_gets_the_same_answers_without_asking_everything_again(vep):
    first = [_variant(p) for p in range(100, 200)]
    second = [_variant(5000), *first[::-1], _variant(666)]
    fresh = _facts(vep.annotate(second, {"genome": "GRCh38"}))
    settings_off = settings.annotation_reuse_max_gb
    vep.asked = []
    vep.annotate(first, {"genome": "GRCh38"})
    reused = vep.annotate(second, {"genome": "GRCh38"})
    assert _facts(reused) == fresh and settings_off > 0
    assert vep.asked[-1] <= 7                                    # one that VEP refuses each time, five asked again as a check
    provenance = reused[0]["_siraloom_annotation_provenance"]
    assert provenance["answers_checked_again"] == 5 and provenance["answers_reused"] == 96


def test_a_difference_discards_the_stored_answers_and_annotates_everything_anew(vep):
    batch = [_variant(p) for p in range(100, 150)]
    vep.annotate(batch, {"genome": "GRCh38"})
    vep.symbol = "OTHER"                                         # the program answers differently under the same name
    rows = vep.annotate(batch, {"genome": "GRCh38"})
    assert {r["gene_symbol"] for r in rows} == {"OTHER"} and vep.asked[-1] == 50
    assert not list((vep._answer_store("GRCh38").root).glob("*/*.sqlite3"))


def test_another_configuration_reads_nothing_and_a_damaged_entry_counts_as_missing(vep):
    import sqlite3

    batch = [_variant(p) for p in range(100, 150)]
    vep.annotate(batch, {"genome": "GRCh38"})
    other = FakeVEP(replace(_contract(), provider_version="116"))
    other.fasta_sha256 = vep.fasta_sha256
    other.annotate(batch, {"genome": "GRCh38"})
    assert other.asked == [50]
    file = next(vep._answer_store("GRCh38").folder.glob("*.sqlite3"))
    with sqlite3.connect(file) as db:
        db.execute("UPDATE answers SET answer = substr(answer, 1, 20) || x'00'")
    vep.asked = []
    vep.annotate(batch, {"genome": "GRCh38"})
    assert vep.asked == [50]
    file.write_bytes(b"not a database")
    assert len(vep.annotate(batch, {"genome": "GRCh38"})) == 50


def test_not_reused_without_the_checksum_of_the_genome_or_when_switched_off(vep, monkeypatch):
    vep.fasta_sha256 = None
    assert vep._answer_store("GRCh38") is None
    vep.fasta_sha256 = "d" * 64
    monkeypatch.setattr(settings, "annotation_reuse_max_gb", 0)
    assert vep._answer_store("GRCh38") is None


def test_the_store_holds_no_patient(vep):
    vep.annotate([_variant(100)], {"genome": "GRCh38"})
    store = vep._answer_store("GRCh38")
    answer = store.read([("chr1", 100, "A", "G")])[("chr1", 100, "A", "G")]
    assert "id" not in answer and "input" not in answer
    assert set(json.loads((store.folder / "configuration.json").read_text())) >= {"program_sha256", "fasta_sha256", "plugins"}


def test_a_tool_that_the_server_stops_for_lack_of_memory_is_run_again(tmp_path, monkeypatch):
    """Exit -9: three exomes ended as failed after the memory ran out for a moment; only 137 counted as "try again"."""
    import subprocess

    from backend.app.adapters.annotation.vep import VEPProviderError

    class Killed:
        pid, returncode = 1, -9

        def __init__(self, *_a, **_k):
            pass

        def communicate(self, timeout=None):
            return "", ""

    monkeypatch.setattr(subprocess, "Popen", Killed)
    provider = VEPProvider(_contract())
    with pytest.raises(VEPProviderError, match="ran out of memory") as error:
        provider.execute(provider.prepare_request("annotate", {"variants": [_variant(1)], "genome_build": "GRCh38"}))
    assert error.value.retryable
