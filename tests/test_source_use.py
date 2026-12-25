"""A source that is approved but gives nothing must be named, not hidden behind "no data" at each variant."""
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from backend.app.adapters.annotation.vep import _intergenic, plugin_predictions
from backend.app.adapters.phenotype.hpoa import HPOAProvider
from backend.app.domain.source_use import doubtful_sources, source_use
from backend.app.evidence.engine import EvidenceEngine
from backend.app.workflows.variant import _installed_as


class _Db:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, _query):
        return self.rows


def _use(capability, statuses):
    resource = uuid4()
    analysis = SimpleNamespace(id=uuid4(), configuration={"resource_plan": {"selected": [
        {"capability": capability, "resource_id": str(resource), "name": "Source", "version": "1"}]}})
    return source_use(_Db([(resource, s) for s in statuses]), analysis)


def test_used_silent_unasked_and_failed_sources():
    assert _use("CLINICAL_DATABASE", ["SUCCESS", "NO_DATA"])[0]["status"] == "USED"
    silent = _use("CLINICAL_DATABASE", ["NO_DATA"] * 100)
    assert silent[0]["status"] == "NO_ANSWER" and doubtful_sources(silent)[0]["code"] == "SOURCE_WITHOUT_ANSWER"
    assert doubtful_sources(_use("LITERATURE_VARIANT_DATABASE", ["NO_DATA"] * 100)) == []  # few variants are in HGMD
    unasked = _use("GENE_DISEASE", [])
    assert unasked[0]["status"] == "NOT_ASKED" and doubtful_sources(unasked)[0]["code"] == "SOURCE_NOT_USED"
    assert _use("GENE_DISEASE", ["FAILED"])[0]["status"] == "FAILED"


def test_a_release_installed_again_is_the_same_release():
    assert _installed_as("2026-12-09", "2026-12-09") and _installed_as("2026-12-09-2", "2026-12-09")
    assert not _installed_as("2026-12-10", "2026-12-09") and not _installed_as("2026-12-09-x", "2026-12-09")


def test_gene_list_prefers_proven_diseases(tmp_path: Path):
    path = tmp_path / "genes_to_disease.txt"
    path.write_text("ncbi_gene_id\tgene_symbol\tassociation_type\tdisease_id\tsource\n1\tASXL1\tMENDELIAN\tOMIM:605039\tx\n"
                    "1\tASXL1\tUNKNOWN\tORPHA:1\tx\n2\tONLY\tUNKNOWN\tORPHA:2\tx\n")
    genes = HPOAProvider._read_gene_list(path, HPOAProvider._sha256(path))
    assert genes == {"ASXL1": ("OMIM:605039",), "ONLY": ("ORPHA:2",)}


def test_a_disease_found_for_one_gene_is_not_shown_at_another_or_without_gene():
    row = {"disease_id": "OMIM:1", "disease_name": "D", "hpo_id": "HP:1", "aspect": "P"}
    build = lambda gene: EvidenceEngine().build_hpoa_disease_phenotype_evidence(  # noqa: E731
        variant_id=uuid4(), gene=gene, gene_disease_records=[{"gene": "ASXL1", "disease_id": "OMIM:1", "found_by": "GENE"}],
        annotations_by_disease={"OMIM:1": [row]}, provenance={"resource_version": "1"})
    assert len(build("ASXL1")) == 1 and build("AHCY") == [] and build(None) == []


def test_scores_between_genes_are_read():
    record = {"intergenic_consequences": [{"cadd_phred": 4.2, "cadd_raw": 0.3}]}
    assert plugin_predictions(_intergenic(record), [{"name": "CADD"}])["CADD"]["cadd_phred"] == 4.2
