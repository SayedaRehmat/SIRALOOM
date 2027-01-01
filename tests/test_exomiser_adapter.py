import json

import pytest

from backend.app.adapters.phenotype.exomiser import (
    ExomiserError,
    ExomiserRunner,
    build_phenopacket,
    parse_gene_results,
)


def test_phenopacket_contains_observed_and_excluded_terms():
    packet = build_phenopacket(sample_id="P1", present=["HP:0001250", "HP:0001263"], excluded=["HP:0000252"])
    feats = packet["phenotypicFeatures"]
    assert [f["type"]["id"] for f in feats] == ["HP:0001250", "HP:0001263", "HP:0000252"]
    assert feats[-1]["excluded"] is True


@pytest.mark.parametrize("terms", [[], ["HP:123"], ["seizure"]])
def test_phenopacket_rejects_missing_or_invalid_terms(terms):
    with pytest.raises(ExomiserError):
        build_phenopacket(sample_id="P1", present=terms)


def test_parse_keeps_best_score_per_gene_and_ranks():
    lines = [
        json.dumps({"geneSymbol": "SCN1A", "modeOfInheritance": "AUTOSOMAL_DOMINANT", "combinedScore": 0.95, "priorityScore": 0.9, "variantScore": 1.0}),
        json.dumps({"geneSymbol": "SCN1A", "modeOfInheritance": "AUTOSOMAL_RECESSIVE", "combinedScore": 0.40, "priorityScore": 0.9, "variantScore": 0.5}),
        json.dumps({"geneSymbol": "TTN", "modeOfInheritance": "AUTOSOMAL_DOMINANT", "combinedScore": 0.10, "priorityScore": 0.2, "variantScore": 0.7}),
    ]
    results = parse_gene_results(lines)
    assert [(r.gene_symbol, r.rank, r.combined_score, r.mode_of_inheritance) for r in results] == [
        ("SCN1A", 1, 0.95, "AUTOSOMAL_DOMINANT"), ("TTN", 2, 0.10, "AUTOSOMAL_DOMINANT")]


def test_runner_requires_pinned_contract(tmp_path):
    base = {"java_binary": "/usr/bin/java", "jar": "/opt/exomiser/exomiser-cli.jar", "jar_sha256": "a" * 64,
            "data_directory": "/data/references/exomiser", "exomiser_version": "15.1.0",
            "genome_data_version": "2512", "phenotype_data_version": "2512"}
    runner = ExomiserRunner(base)
    cmd = runner.command(phenopacket=tmp_path / "p.json", vcf=tmp_path / "x.vcf.gz", assembly="GRCh38", output_dir=tmp_path / "o", ped=None)
    assert "-Dexomiser.hg38.data-version=2512" in cmd and "-Dexomiser.phenotype.data-version=2512" in cmd
    assert cmd[cmd.index("--assembly") + 1] == "GRCh38" and "analyse" in cmd
    assert cmd[cmd.index("--output-format") + 1] == "TSV_GENE"
    for key, value in (("jar_sha256", "short"), ("genome_data_version", "latest"), ("data_directory", "relative/path")):
        with pytest.raises(ExomiserError):
            ExomiserRunner({**base, key: value})


def test_hpo_terms_split_present_and_excluded():
    from types import SimpleNamespace
    from uuid import uuid4
    from backend.app.application import phenotype_prioritisation as pp

    rows = [
        SimpleNamespace(hpo_id="HP:0001250", canonical_hpo_id=None, ontology_resolution=None, phenotype_status="PRESENT", present=True),
        SimpleNamespace(hpo_id="HP:0000252", canonical_hpo_id=None, ontology_resolution=None, phenotype_status="EXCLUDED", present=False),
        SimpleNamespace(hpo_id="HP:0001263", canonical_hpo_id="HP:0001263", ontology_resolution=None, phenotype_status="UNKNOWN", present=True),
    ]
    db = SimpleNamespace(scalars=lambda _q: SimpleNamespace(all=lambda: rows))
    assert pp.case_hpo_terms(db, uuid4()) == {"present": ["HP:0001250"], "excluded": ["HP:0000252"]}


def test_request_run_requires_active_resource_and_hpo(monkeypatch):
    from types import SimpleNamespace
    from uuid import uuid4
    from backend.app.application import phenotype_prioritisation as pp

    analysis = SimpleNamespace(id=uuid4(), case_id=uuid4(), reference_build="GRCh38")
    monkeypatch.setattr(pp, "active_prioritisation_resource", lambda *a: None)
    with pytest.raises(pp.PrioritisationError, match="No approved phenotype prioritization resource"):
        pp.request_run(None, analysis=analysis, organization_id=uuid4(), user_id=uuid4())
    monkeypatch.setattr(pp, "active_prioritisation_resource", lambda *a: SimpleNamespace(id=uuid4()))
    monkeypatch.setattr(pp, "case_hpo_terms", lambda *a: {"present": [], "excluded": []})
    with pytest.raises(pp.PrioritisationError, match="at least one observed HPO term"):
        pp.request_run(None, analysis=analysis, organization_id=uuid4(), user_id=uuid4())


def test_exomiser_qualification_checks_jar_java_data_and_pairing(tmp_path):
    from types import SimpleNamespace

    from backend.app.domain.resource_qualification import _qualify_exomiser

    jar = tmp_path / "exomiser-cli-15.1.0.jar"
    jar.write_bytes(b"jar")
    import hashlib

    digest = hashlib.sha256(b"jar").hexdigest()
    java = tmp_path / "java"
    java.write_text('#!/bin/sh\necho \'openjdk version "21.0.13.1" 2026-11-17 LTS\' >&2\n')
    java.chmod(0o755)
    (tmp_path / "data" / "2512_hg38").mkdir(parents=True)
    toolchain = {"java_binary": str(java), "jar": str(jar), "jar_sha256": digest, "data_directory": str(tmp_path / "data"),
                 "exomiser_version": "15.1.0", "genome_data_version": "2512", "phenotype_data_version": "2512"}
    resource = SimpleNamespace(checksum=digest, genome_build="GRCh38")
    blockers, checks = [], {}
    _qualify_exomiser(resource, SimpleNamespace(toolchain=toolchain), jar, blockers, checks)
    assert blockers == ["EXOMISER_DATA_RELEASE_MISSING"]          # the phenotype release is not installed
    (tmp_path / "data" / "2512_phenotype").mkdir()
    blockers, checks = [], {}
    _qualify_exomiser(resource, SimpleNamespace(toolchain=toolchain), jar, blockers, checks)
    assert blockers == [] and checks["exomiser"]["status"] == "VERIFIED"
    java.write_text('#!/bin/sh\necho \'openjdk version "17.0.2"\' >&2\n')
    blockers, checks = [], {}
    _qualify_exomiser(resource, SimpleNamespace(toolchain=toolchain), jar, blockers, checks)
    assert "EXOMISER_JAVA_21_REQUIRED" in blockers



def test_parse_gene_tsv_keeps_best_row_per_gene_by_header_name():
    from backend.app.adapters.phenotype.exomiser import parse_gene_tsv

    lines = [
        "#RANK\tID\tGENE_SYMBOL\tENTREZ_GENE_ID\tMOI\tP-VALUE\tEXOMISER_GENE_COMBINED_SCORE\tEXOMISER_GENE_PHENO_SCORE\tEXOMISER_GENE_VARIANT_SCORE",
        "1\tKCNT1_AD\tKCNT1\t57582\tAD\t0.0001\t0.98\t0.95\t1.0",
        "2\tFBN1_AD\tFBN1\t2200\tAD\t0.01\t0.70\t0.6\t0.9",
        "3\tKCNT1_AR\tKCNT1\t57582\tAR\t0.2\t0.40\t0.95\t0.2",
    ]
    results = parse_gene_tsv(lines)
    assert [(r.gene_symbol, r.rank, r.mode_of_inheritance) for r in results] == [("KCNT1", 1, "AD"), ("FBN1", 2, "AD")]


def test_parse_gene_tsv_rejects_unknown_layout():
    import pytest

    from backend.app.adapters.phenotype.exomiser import ExomiserError, parse_gene_tsv

    with pytest.raises(ExomiserError):
        parse_gene_tsv(["#RANK\tSYMBOL\tSCORE", "1\tX\t0.5"])


def _execute_with(monkeypatch, analysis, artifact, runner_run, extra=None, toolchain_seen=None):
    from types import SimpleNamespace
    from uuid import uuid4

    from backend.app.application import phenotype_prioritisation as pp
    from backend.app.infrastructure.db.models import Analysis, Artifact, Resource, Specimen
    from backend.app.infrastructure.db.phenotype_prioritisation import PhenotypePrioritisationRun

    run = SimpleNamespace(id=uuid4(), status="QUEUED", analysis_id=analysis.id, resource_id=uuid4(),
                          hpo_terms={"present": ["HP:0001250"], "excluded": []}, results=[], provenance={}, error=None,
                          completed_at=None)
    specimen = SimpleNamespace(metadata_json={"vcf_sample_name": "S1"})
    objects = {PhenotypePrioritisationRun: run, Analysis: analysis, Artifact: artifact, Specimen: specimen,
               Resource: SimpleNamespace(id=run.resource_id, version="15.1.0-2512", metadata_json={}), **(extra or {})}

    class DB:
        def get(self, model, _key):
            return objects.get(model)

        def commit(self):
            pass

        def rollback(self):
            pass

    class Runner:
        def __init__(self, toolchain):
            if toolchain_seen is not None:
                toolchain_seen.update(toolchain)

        def run(self, **kwargs):
            return runner_run(**kwargs)

    monkeypatch.setattr("backend.app.adapters.phenotype.exomiser.ExomiserRunner", Runner)
    monkeypatch.setattr("backend.app.workflows.variant._materialize_artifact_for_worker", lambda *_a: "/tmp/x.vcf.gz")
    monkeypatch.setattr("backend.app.application.exomiser_family.exomiser_input", lambda _db, _case, vcf, *_a: (vcf, None))
    return pp.execute_run(DB(), run.id)


def test_execute_run_reads_the_input_artifact_from_the_analysis_configuration(monkeypatch):
    """Live finding: every run crashed with "'Analysis' object has no attribute 'input_artifact_id'"."""
    from types import SimpleNamespace
    from uuid import uuid4

    artifact_id = uuid4()
    analysis = SimpleNamespace(id=uuid4(), case_id=uuid4(), reference_build="GRCh38", configuration={"input_artifact_id": str(artifact_id)})
    artifact = SimpleNamespace(id=artifact_id, specimen_id=uuid4())
    seen = {}

    def run(**kwargs):
        seen.update(kwargs)
        return [], {"exomiser_version": "15.1.0"}
    out = _execute_with(monkeypatch, analysis, artifact, run)
    assert out.status == "SUCCEEDED" and seen["sample_id"] == "S1" and seen["present"] == ["HP:0001250"]


def test_the_choice_of_the_laboratory_reaches_exomiser(monkeypatch):
    from types import SimpleNamespace
    from uuid import uuid4

    from backend.app.domain import laboratory_policy
    from backend.app.infrastructure.db.models import Case

    assert laboratory_policy._validate("PHENOTYPE_RANKING", {"mode": "human_only"}) == {"mode": "HUMAN_ONLY"}
    with pytest.raises(laboratory_policy.LaboratoryPolicyError):
        laboratory_policy._validate("PHENOTYPE_RANKING", {"mode": "mouse"})
    organization, asked, seen = uuid4(), [], {}

    def policy(_db, organization_id, key):
        asked.append((organization_id, key))
        return SimpleNamespace(value={"mode": "HUMAN_ONLY"})
    monkeypatch.setattr(laboratory_policy, "active_policy", policy)
    analysis = SimpleNamespace(id=uuid4(), case_id=uuid4(), reference_build="GRCh38", configuration={"input_artifact_id": str(uuid4())})
    artifact = SimpleNamespace(id=uuid4(), specimen_id=uuid4())
    out = _execute_with(monkeypatch, analysis, artifact, lambda **_k: ([], {}),
                        extra={Case: SimpleNamespace(organization_id=organization)}, toolchain_seen=seen)
    assert out.status == "SUCCEEDED" and asked == [(organization, "PHENOTYPE_RANKING")]
    assert seen["phenotype_evidence"] == "HUMAN_ONLY"


def test_unexpected_error_marks_the_run_failed_instead_of_running_for_ever(monkeypatch):
    from types import SimpleNamespace
    from uuid import uuid4

    analysis = SimpleNamespace(id=uuid4(), case_id=uuid4(), reference_build="GRCh38", configuration={"input_artifact_id": str(uuid4())})
    artifact = SimpleNamespace(id=uuid4(), specimen_id=uuid4())

    def boom(**_kwargs):
        raise KeyError("unexpected")
    out = _execute_with(monkeypatch, analysis, artifact, boom)
    assert out.status == "FAILED" and "KeyError" in out.error


def test_human_only_script_of_the_publisher_is_used_when_installed(tmp_path):
    jar = tmp_path / "exomiser-cli.jar"
    base = {"java_binary": "/usr/bin/java", "jar": str(jar), "jar_sha256": "a" * 64,
            "data_directory": "/data/references/exomiser", "exomiser_version": "15.1.0",
            "genome_data_version": "2512", "phenotype_data_version": "2512", "phenotype_evidence": "HUMAN_ONLY"}
    paths = {"phenopacket": tmp_path / "p.json", "vcf": tmp_path / "x.vcf.gz", "assembly": "GRCh38",
             "output_dir": tmp_path / "o", "ped": None}
    # Chosen but not installed: refused, never replaced by another setting.
    with pytest.raises(ExomiserError, match="human data only"):
        ExomiserRunner(base).command(**paths)
    script = tmp_path / "examples" / "preset-exome-analysis-human-only.yml"
    script.parent.mkdir()
    script.write_text("analysisMode: PASS_ONLY\n")
    cmd = ExomiserRunner(base).command(**paths)
    assert cmd[cmd.index("--analysis") + 1] == str(script)
    record = ExomiserRunner(base).provenance("GRCh38")
    assert record["phenotype_evidence"] == "HUMAN_ONLY" and len(record["analysis_script_sha256"]) == 64
    # All species is the default, also when the human-only script is installed.
    default = {key: value for key, value in base.items() if key != "phenotype_evidence"}
    assert "--analysis" not in ExomiserRunner(default).command(**paths)
    assert ExomiserRunner(default).provenance("GRCh38")["phenotype_evidence"] == "ALL_SPECIES"
    with pytest.raises(ExomiserError):
        ExomiserRunner({**base, "phenotype_evidence": "mouse"})


def test_exomisers_own_rank_is_kept_when_two_genes_have_the_same_score():
    from backend.app.adapters.phenotype.exomiser import parse_gene_tsv

    head = "#RANK\tGENE_SYMBOL\tMOI\tP-VALUE\tEXOMISER_GENE_COMBINED_SCORE\tEXOMISER_GENE_PHENO_SCORE\tEXOMISER_GENE_VARIANT_SCORE"
    lines = [head, "3\tAAA1\tAD\t0.02\t0.90\t0.9\t1.0", "2\tBBB1\tAD\t0.01\t0.90\t0.9\t1.0", "1\tCCC1\tAR\t0.001\t0.95\t0.9\t1.0"]
    assert [(r.gene_symbol, r.rank) for r in parse_gene_tsv(lines)] == [("CCC1", 1), ("BBB1", 2), ("AAA1", 3)]
