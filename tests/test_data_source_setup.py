"""Setting up reference data on screen: files are recognized, the contract is written for the laboratory, the director approves."""
import gzip
import hashlib
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.acmg import expert_panels
from backend.app.api.v1 import clingen
from backend.app.api.v1 import resources as api
from backend.app.application import data_source_setup as setup
from backend.app.auth.principal import Principal
from backend.app.config import settings
from backend.app.domain import data_sources as ds
from backend.app.domain.resource_source_contract import validate_execution_contract, validate_source_contract
from backend.app.domain.resource_staging import stage_local_artifact
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.data_source_installs import DataSourceInstall
from backend.app.infrastructure.db.models import ClinGenSpecification, Organization, Resource, ResourceQualification, ResourceStaging, User

HPO = "format-version: 1.2\ndata-version: hp/releases/2026-12-09\nontology: hp\n\n[Term]\nid: HP:0000001\nname: All\n"
HPOA = "#description: x\n#version: 2026-12-01\n#hpo-version: http://purl.obolibrary.org/obo/hp/releases/2026-11-30/hp.json\n"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    refs = tmp_path / "references"
    refs.mkdir()
    (refs / "hp.obo").write_text(HPO)
    monkeypatch.setattr(settings, "resource_staging_local_source_roots", str(refs))
    monkeypatch.setattr(settings, "resource_cache_root", str(tmp_path / "cache"))
    return refs


@pytest.fixture
def lab(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    quiet = lambda _db: SimpleNamespace(record=lambda **_kw: None)  # noqa: E731
    monkeypatch.setattr(api, "AuditService", quiet)
    monkeypatch.setattr("backend.app.infrastructure.audit.service.AuditService", quiet)
    monkeypatch.setattr("backend.app.domain.resources._record_resource_adoption_audit", lambda *_a, **_k: None)
    monkeypatch.setattr(api, "_queue_reanalysis_scan", lambda _org: False)
    # The queue: the jobs are done by the test instead.
    monkeypatch.setattr("backend.app.infrastructure.queue.celery_app.run_resource_staging_task", SimpleNamespace(apply_async=lambda **_k: None))
    monkeypatch.setattr("backend.app.infrastructure.queue.celery_app.run_resource_qualification_task", SimpleNamespace(apply_async=lambda **_k: None))
    with Session(engine) as db:
        organization = Organization(id=uuid4(), name="Lab")
        user = User(id=uuid4(), organization_id=organization.id, display_name="Sam", role="bioinformatician", status="ACTIVE")
        db.add_all([organization, user])
        db.commit()
        person = lambda role: Principal(user_id=user.id, organization_id=organization.id, role=role, subject="t")  # noqa: E731
        yield SimpleNamespace(db=db, person=person)


def _start(lab, source, path, **options):
    values = {"release": None, "licence": None, "predictors": [], "predictor_licences": {}} | options
    return setup.start(lab.db, principal=lab.person("bioinformatician"), source_key=source, path=str(path), **values)


def _copy(lab):
    row = lab.db.scalar(select(ResourceStaging))
    stage_local_artifact(lab.db, row, source_path=row.source_uri)
    lab.db.commit()


def _qualify(lab, install, status, checks):
    row = lab.db.scalar(select(ResourceQualification).where(ResourceQualification.resource_id == install.resource_id))
    row.status, row.checks_json = status, checks
    if status == "QUALIFIED":
        lab.db.get(Resource, install.resource_id).status = "QUALIFIED"
    lab.db.commit()


def test_a_file_is_installed_and_used_only_after_the_director_approved(folder, lab):
    install = _start(lab, "hpo", folder / "hp.obo")
    assert setup.advance(lab.db, install.id) == "COPYING"
    _copy(lab)
    assert setup.advance(lab.db, install.id) == "CHECKING"
    assert setup.advance(lab.db, install.id) == "CHECKING"  # not finished: nothing happens
    _qualify(lab, install, "QUALIFIED", {"passed": True, "release_probes": {"hpo": {"checks": {"terms": 1}, "review": ["HP:1 missing"]}}})
    assert setup.advance(lab.db, install.id) == "AWAITING_APPROVAL"
    entry = next(s for s in setup.overview(lab.db, install.organization_id)["sources"] if s["key"] == "hpo")
    assert entry["active"] is None and "Please look at: HP:1 missing" in entry["install"]["checks"]
    with pytest.raises(HTTPException):
        setup.decide(lab.db, install_id=install.id, principal=lab.person("lab_director"), approve=True, reason="ok")
    done = setup.decide(lab.db, install_id=install.id, principal=lab.person("lab_director"), approve=True, reason="Reviewed under SOP-1")
    resource = lab.db.get(Resource, install.resource_id)
    assert (done.status, resource.status, resource.version) == ("ACTIVE", "ACTIVE", "2026-12-09")
    assert resource.location != str(folder / "hp.obo") and hashlib.sha256(HPO.encode()).hexdigest() == resource.checksum


def test_a_refused_check_is_explained_and_can_be_repeated(folder, lab):
    install = _start(lab, "hpo", folder / "hp.obo")
    with pytest.raises(HTTPException) as twice:
        _start(lab, "hpo", folder / "hp.obo")
    assert twice.value.status_code == 409
    setup.advance(lab.db, install.id)
    _copy(lab)
    setup.advance(lab.db, install.id)
    _qualify(lab, install, "BLOCKED", {"passed": False, "activation_blockers": ["HPO_RELEASE_TOO_FEW_TERMS"]})
    assert setup.advance(lab.db, install.id) == "FAILED"
    assert "test file" in install.error and "HPO_RELEASE_TOO_FEW_TERMS" in install.error
    again = _start(lab, "hpo", folder / "hp.obo")
    assert setup.advance(lab.db, again.id) in {"COPYING", "CHECKING"} and again.resource_id == install.resource_id


def test_an_unexpected_error_ends_the_installation_visibly(folder, lab, monkeypatch):
    install = _start(lab, "hpo", folder / "hp.obo")
    monkeypatch.setattr(ds, "build", lambda *_a, **_k: {}["missing"])
    assert setup.advance(lab.db, install.id) == "FAILED" and "KeyError" in lab.db.get(DataSourceInstall, install.id).error


def test_the_same_file_after_a_refusal_gets_its_own_version(folder, lab):
    payload = ds.build(ds.BY_KEY["hpo"], folder / "hp.obo", cache=folder.parent / "cache", listing=ds.scan([folder]))
    organization = lab.person("x").organization_id
    lab.db.add(Resource(id=uuid4(), organization_id=organization, name=payload["name"], provider="HPO", resource_type="PHENOTYPE_ONTOLOGY",
                        version="2026-12-09", access_method="LOCAL", checksum=payload["checksum"], status="REJECTED", metadata_json=payload["metadata"]))
    lab.db.commit()
    first = payload["location"]
    fresh = setup._free_version(lab.db, organization, payload)
    assert fresh["version"] == "2026-12-09-2" and fresh["location"] != first
    assert fresh["metadata"]["source_contract"]["release_identity"] == fresh["version"]
    assert fresh["metadata"]["execution"]["location"] == fresh["location"]


GENES = "ncbi_gene_id\tgene_symbol\tassociation_type\tdisease_id\tsource\nNCBIGene:1\tASXL1\tMENDELIAN\tOMIM:605039\tx\nNCBIGene:1\tASXL1\tUNKNOWN\tORPHA:1\tx\n"


@pytest.mark.parametrize("key,name,text,release", [
    ("hpo", "hp.obo", HPO, "2026-12-09"), ("hpoa", "phenotype.hpoa", HPOA, "2026-12-01"),
    ("clingen_validity", "Clingen-Gene-Disease-Summary.csv", '"CLINGEN GENE DISEASE VALIDITY CURATIONS",""\n"FILE CREATED: 2026-12-02",""\n', "2026-12-02"),
    ("clinvar", "ClinVarVCVRelease_2026-12.xml.gz", "x", "2026-12"),
])
def test_contracts_written_for_the_laboratory_are_valid(tmp_path, key, name, text, release):
    path = tmp_path / name
    path.write_bytes(gzip.compress(text.encode()) if name.endswith(".gz") else text.encode())
    source = ds.BY_KEY[key]
    if key == "hpoa":
        (tmp_path / "genes_to_disease.txt").write_text(GENES)
    listing = ds.scan([tmp_path])
    assert [f["release"] for f in ds.find_files(source, listing)] == [release]
    payload = ds.build(source, path, cache=tmp_path / "cache", listing=listing)
    contract = validate_source_contract(payload["metadata"]["source_contract"])
    assert contract.release_identity == payload["version"] == release
    validate_execution_contract(payload["metadata"]["execution"], resource_provider=payload["provider"],
                                resource_access_method="LOCAL", resource_location=payload["location"], resource_organization_id=uuid4())


def test_licensed_sources_need_a_licence_and_damaged_files_are_refused(tmp_path):
    omim = tmp_path / "genemap2.txt"
    omim.write_text("# Generated: 2026-12-01\n")
    build = lambda licence: ds.build(ds.BY_KEY["omim"], omim, cache=tmp_path / "c", listing=ds.scan([tmp_path]), licence=licence)  # noqa: E731
    with pytest.raises(ds.DataSourceError, match="license"):
        build(" ")
    assert validate_source_contract(build("Contract 7")["metadata"]["source_contract"]).license_status == "VERIFIED"
    (tmp_path / "genemap2.txt.md5").write_text("0" * 32 + "  genemap2.txt\n")
    with pytest.raises(ds.DataSourceError, match="damaged"):
        build("Contract 7")
    (tmp_path / "genemap2.txt.md5").write_text(hashlib.md5(omim.read_bytes()).hexdigest() + "  genemap2.txt\n")
    assert build("Contract 7")["metadata"]["source_contract"]["checksum_status"] == "PUBLISHED_AND_VERIFIED"


def test_files_of_other_kinds_are_not_offered(tmp_path):
    (tmp_path / "patients.csv").write_text("name,date\n")
    (tmp_path / "go.obo").write_text("data-version: releases/2026-01-01/go\n[Term]\n")
    with gzip.open(tmp_path / "patient.vcf.gz", "wt") as handle:
        handle.write("##fileformat=VCFv4.2\n")
    with gzip.open(tmp_path / "gnomad.exomes.v4.1.sites.vcf.gz", "wt") as handle:
        handle.write("##fileformat=VCFv4.2\n")
    found = {s.key: ds.find_files(s, ds.scan([tmp_path])) for s in ds.SOURCES}
    assert {k for k, v in found.items() if v and k != "hpo"} == {"gnomad"}
    assert found["gnomad"][0]["problem"] == "INDEX_MISSING" and found["gnomad"][0]["release"] == "4.1"


def test_the_laboratorys_own_rule_sets_are_enough_for_the_required_rules(folder, lab):
    install = _start(lab, "clingen_rules", setup.OWN_RULES)
    assert setup.advance(lab.db, install.id) == "COPYING"
    resource = lab.db.get(Resource, install.resource_id)
    assert resource.metadata_json["selection_mode"] == "PER_GENE_VALIDATED_SPECIFICATIONS"
    _copy(lab)
    assert json.loads(ds.Path(resource.location).read_text())["schema"] == ds.CSPEC_SCHEMA


def _raw(specification_id, version, gene, text="Allele frequency < 0.0001", state="Released", **content):
    return {"entId": specification_id, "entType": "SequenceVariantInterpretation", "entIri": f"https://x/{specification_id}", "entContent": {
        "version": version, "title": f"Rules for {gene}", "states": [{"name": state, "current": True}], "genes": [gene], "diseases": ["MONDO:1"],
        "criteria": {"PM2": {"criterion": "PM2", "strengths": ["Supporting"], "specification_text": [{"strength": "Supporting", "text": text}]}}, **content}}


def _panels(*entities):
    return {"schema": expert_panels.SCHEMA, "retrieved_at": "2026-12-20T00:00:00+00:00", "retrieved_from": "test", "entities": list(entities)}


def test_approved_expert_panel_rules_are_the_ones_analyses_may_use(folder, lab, monkeypatch):
    from backend.app.acmg.assessment_service import ACMGSpecificationAssessmentService
    from backend.app.acmg.specification_selection import ClinGenSpecificationSelector

    monkeypatch.setattr(clingen, "scientific_governance_roles", lambda: frozenset({"lab_director"}))
    monkeypatch.setattr(clingen, "AuditService", lambda _db: SimpleNamespace(record=lambda **_kw: None))
    expert_panels.write(_panels(_raw("GN1", "1.0", "GENEA"), _raw("GN2", "1.0", "GENEB")), folder / "clingen-expert-panels-new.json.gz")
    monkeypatch.setattr(expert_panels, "DELIVERED", folder / "clingen-expert-panels-new.json.gz")
    director = lab.person("lab_director")
    assert clingen.import_expert_panels(clingen.ExpertPanelImport(source="COPY"), lab.db, director)["added"] == 2
    assert clingen.import_expert_panels(clingen.ExpertPanelImport(source="COPY"), lab.db, director) == {"added": 0, "already_present": 2, "completed": 0, "not_read": []}
    assert clingen.expert_panels(lab.db, director)["waiting"] == 2
    approval = clingen.ExpertPanelApproval(reason="Reviewed by the director", validation_reference="SOP-1")
    result = clingen.approve_expert_panels(approval, lab.db, director)
    assert (result["approved"], result["being_put_in_use"]) == (2, True)

    install = lab.db.scalar(select(DataSourceInstall))
    assert setup.advance(lab.db, install.id) == "COPYING"
    _copy(lab)
    assert setup.advance(lab.db, install.id) == "CHECKING"
    _qualify(lab, install, "QUALIFIED", {"passed": True})
    assert setup.advance(lab.db, install.id) == "ACTIVE"   # the director already approved the rules
    assert clingen.expert_panels(lab.db, director)["in_use"] == 2
    scope = ACMGSpecificationAssessmentService().governed_scope(lab.db.get(Resource, install.resource_id))
    chosen = ClinGenSpecificationSelector().select(lab.db, gene="GENEA", disease="MONDO:1", allowed=scope.allowed)
    assert chosen.selected.specification_id == "GN1"
    assert setup.put_rules_in_use(lab.db, principal=director, reason="Nothing changed") is False


def test_a_new_version_waits_for_approval_and_then_replaces_the_old_one(folder, lab, monkeypatch):
    monkeypatch.setattr(clingen, "scientific_governance_roles", lambda: frozenset({"lab_director"}))
    monkeypatch.setattr(clingen, "AuditService", lambda _db: SimpleNamespace(record=lambda **_kw: None))
    director, approval = lab.person("lab_director"), clingen.ExpertPanelApproval(reason="Reviewed by the director", validation_reference="SOP-1")
    expert_panels.import_all(lab.db, _panels(_raw("GN1", "1.0", "GENEA")), actor="x", origin="COPY")
    clingen.approve_expert_panels(approval, lab.db, director)
    expert_panels.import_all(lab.db, _panels(_raw("GN1", "2.0", "GENEA")), actor="x", origin="COPY")
    rows = lambda: {r.version: r.validation_status for r in lab.db.scalars(select(ClinGenSpecification))}  # noqa: E731
    assert rows() == {"1.0": "APPROVED_FOR_AUTOMATION", "2.0": "UNVALIDATED"}
    clingen.approve_expert_panels(approval, lab.db, director)
    assert rows() == {"1.0": "SUPERSEDED", "2.0": "APPROVED_FOR_AUTOMATION"}


def test_the_registry_is_read_for_the_released_rule_set_only():
    raws = {"GN1": _raw("GN1", "1.0", "A"), "GN2": _raw("GN2", "2.0", "B", state="Pilot Rules In Prep"),
            "GN3": _raw("GN3", "1.0", "C", legacyReplaced=True), "GN4": _raw("GN4", "1.0", "D", state="Pilot Rules In Prep")}
    parse = lambda raw: expert_panels.CSpecClient._parse_entity(raw, fallback_type="SequenceVariantInterpretation")  # noqa: E731

    class Registry:
        base_url = "test"
        list_entities = staticmethod(lambda *_a, **_k: [parse({"entId": k}) for k in raws])
        get_entity = staticmethod(lambda _t, i, **_k: parse(raws[i]))
        get_sequence_variant_interpretation_version = staticmethod(lambda i, v, **_k: parse(_raw(i, v, "B")))

        @staticmethod
        def _get(path, **_k):
            if "GN4" in path:
                raise expert_panels.CSpecClientError("error 500")
            return {"data": [{"@id": "https://x/GN2/version/2.0"}, {"@id": "https://x/GN2/version/1.0"}]}

    document = expert_panels.fetch(Registry())
    assert [(s.specification_id, s.version) for s in expert_panels.snapshots(document)] == [("GN1", "1.0"), ("GN2", "1.0")]
    assert document["not_read"] == []


def test_a_rule_set_read_more_completely_waits_for_approval_again(lab):
    document = _panels(_raw("GN1", "1.0", "GENEA"))
    expert_panels.import_all(lab.db, document, actor="x", origin="COPY")
    row = lab.db.scalar(select(ClinGenSpecification))
    row.criteria = {"PM2": {**row.criteria["PM2"], "specification_text": []}}
    row.validated_for_automation, row.validation_status = True, "APPROVED_FOR_AUTOMATION"
    lab.db.commit()
    assert expert_panels.import_all(lab.db, document, actor="x", origin="COPY")["completed"] == 1
    assert row.criteria["PM2"]["specification_text"] and row.validation_status == "UNVALIDATED"


def test_every_panel_in_the_delivered_copy_has_its_published_text():
    """25 older rule sets (ATM, CDH1, VHL, GJB2 ...) carry no approval status; their text was dropped before."""
    from backend.app.acmg.cutoff_proposals import propose_for_criterion

    rules = {g: s.criteria for s in expert_panels.snapshots(expert_panels.read(expert_panels.DELIVERED)) for g in s.gene_scope}
    assert all(sum(bool(e["strengths"]) for e in criteria.values()) >= 8 for criteria in rules.values())
    value = lambda gene, code: next(iter(propose_for_criterion(code, rules[gene][code])["options"][0]["parameters"].values()))  # noqa: E731
    assert (value("CDH1", "BA1"), value("ATM", "BA1"), value("VHL", "BA1"), value("RPE65", "BA1")) == (0.002, 0.005, 0.000156, 0.008)


def test_the_delivered_copy_can_be_read():
    snapshots = expert_panels.snapshots(expert_panels.read(expert_panels.DELIVERED))
    assert len(snapshots) > 100 and any("PAH" in s.gene_scope for s in snapshots)


def test_vep_archive_is_unpacked_once_with_the_scores_the_laboratory_chose(tmp_path, monkeypatch):
    import tarfile

    inner = tmp_path / "in/homo_sapiens/116_GRCh38"
    inner.mkdir(parents=True)
    (inner / "info.txt").write_text("species\thomo_sapiens\n")
    archive = tmp_path / "homo_sapiens_vep_116_GRCh38.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(tmp_path / "in/homo_sapiens", "homo_sapiens")
    program = tmp_path / "vep"
    program.write_text("x")
    monkeypatch.setattr(ds, "vep_program", lambda: program)
    build = lambda names: ds.build(ds.BY_KEY["vep"], archive, cache=tmp_path / "c", listing=ds.scan([tmp_path]), predictors=names)  # noqa: E731
    payload = build([])
    tools = payload["metadata"]["execution"]["toolchain"]
    assert payload["version"] == "116" and (ds.Path(tools["cache_dir"]) / "homo_sapiens/116_GRCh38/info.txt").is_file()
    assert json.loads(ds.Path(tools["cache_manifest"]).read_text())["source_artifact_sha256"] == payload["checksum"]
    with pytest.raises(ds.DataSourceError, match="CADD"):
        build(["CADD"])


def test_a_cut_off_file_is_refused(tmp_path):
    whole = gzip.compress(b"##fileformat=VCFv4.1\n") + ds._BGZF_END
    path = tmp_path / "hgmd_pro_2026.4_hg38.vcf.gz"
    (tmp_path / f"{path.name}.tbi").write_bytes(b"x")
    path.write_bytes(whole)
    assert not ds.cut_off(path)
    path.write_bytes(whole[:-5])
    with pytest.raises(ds.DataSourceError, match="cut off"):
        ds.build(ds.BY_KEY["hgmd"], path, cache=tmp_path / "c", listing=ds.scan([tmp_path]), licence="L")


def test_disease_annotations_need_the_gene_list(tmp_path):
    path = tmp_path / "phenotype.hpoa"
    path.write_text(HPOA)
    with pytest.raises(ds.DataSourceError, match="genes_to_disease"):
        ds.build(ds.BY_KEY["hpoa"], path, cache=tmp_path / "c", listing=ds.scan([tmp_path]))


@pytest.mark.parametrize("key,capability", [("clinvar", "CLINICAL_DATABASE"), ("omim", "GENE_DISEASE"), ("hgmd", "LITERATURE_VARIANT_DATABASE")])
def test_what_the_page_installs_is_accepted_by_the_program_that_reads_it(key, capability, tmp_path):
    """ClinVar installed on the page was approved, but every analysis refused it: it said LOCAL where the reader wanted LOCAL_ONLY."""
    from backend.app.domain.resource_profile_resolver import runtime_adapter_accepts

    file = tmp_path / "release-file.gz"
    file.write_bytes(b"x")
    payload = ds.registration(ds.BY_KEY[key], file, cache=tmp_path / "cache", release="2026-12", licence="L-1",
                              toolchain={"tabix_executable": "/usr/bin/tabix"} if key == "hgmd" else None)
    contract = SimpleNamespace(**{"toolchain": {}, **payload["metadata"]["execution"]})
    assert runtime_adapter_accepts(capability, SimpleNamespace(contract=contract))


# --- the laboratory's own population file (N268), scores added later (N269) ---------------------------------------------------------------

OWN = ("##fileformat=VCFv4.2\n##INFO=<ID=AC,Number=A,Type=Integer,Description=\"x\">\n##INFO=<ID=AN,Number=1,Type=Integer,Description=\"x\">\n"
       "##INFO=<ID=AC_Hom,Number=A,Type=Integer,Description=\"x\">\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO{more}\n")


def test_a_patients_file_or_one_without_people_is_never_taken_for_a_population():
    name = ds.Path("middle_east.vcf.gz")
    assert ds.own_population_fields(name, OWN.format(more="")) == {"AC": "AC", "AN": "AN", "HOM_ALT": "AC_Hom"}
    assert not ds.own_population_fields(name, OWN.format(more="\tFORMAT\tPATIENT-1"))
    assert not ds.own_population_fields(name, OWN.format(more="").replace("ID=AN,", "ID=XX,"))
    assert not ds.own_population_fields(ds.Path("gnomad.exomes.vcf.gz"), OWN.format(more=""))


def test_every_score_is_shown_also_without_a_file(tmp_path):
    names = [p["name"] for p in ds.find_predictors(ds.scan([tmp_path]), everything=True)]
    assert names == list(ds.PREDICTOR_FILES) and not ds.find_predictors(ds.scan([tmp_path]))
    assert set(ds.PREDICTOR_HINTS) == set(ds.PREDICTOR_FILES) and "REVEL" in ds.LICENSED_PREDICTORS


def test_scores_can_only_be_changed_with_a_license_and_an_installed_vep(folder, lab, monkeypatch):
    from fastapi import HTTPException

    with pytest.raises(HTTPException, match="Install Ensembl VEP first"):
        _start(lab, "vep", setup.INSTALLED, predictors=["CADD"])
    file = folder / "vep.tar.gz"
    file.write_bytes(b"x")
    used = SimpleNamespace(location=str(file), metadata_json={"execution": {"toolchain": {"plugins": [{"name": "AlphaMissense"}, {"name": "NMD"}]}}})
    monkeypatch.setattr(setup, "_active_vep", lambda *_a: used)
    with pytest.raises(HTTPException, match="CADD may only be used with a license"):
        _start(lab, "vep", setup.INSTALLED, predictors=["AlphaMissense", "CADD"])
    with pytest.raises(HTTPException, match="already in use"):
        _start(lab, "vep", setup.INSTALLED, predictors=["AlphaMissense"])


def test_the_copy_number_sources_are_recognized_checked_and_read(tmp_path, monkeypatch):
    """The three public files for copy-number variants: found by name, written as a contract, opened by the analysis with that contract."""
    from backend.app.cnv import knowledge, probe
    from tests.cnv_data import write_sources

    refs = tmp_path / "refs"
    refs.mkdir()
    mane, genes, regions = write_sources(refs)
    (refs / "gnomad.v4.1.sv.sites.vcf.gz").write_bytes(gzip.compress(b"##source=gnomad\n"))
    listing = ds.scan([refs])
    assert [(f["file"], f["release"]) for f in ds.find_files(ds.BY_KEY["mane"], listing)] == [(mane.name, "1.4")]
    assert [f["release"] for f in ds.find_files(ds.BY_KEY["clingen_dosage"], listing)] == ["2026-12-20"]
    assert [(f["release"], f["problem"]) for f in ds.find_files(ds.BY_KEY["gnomad_sv"], listing)] == [("4.1", "INDEX_MISSING")]
    assert ds.find_files(ds.BY_KEY["gnomad"], listing) == []      # not offered as the source for SNV frequencies

    for key, file, read in (("mane", mane, knowledge.open_genes), ("clingen_dosage", genes, knowledge.open_dosage)):
        payload = ds.build(ds.BY_KEY[key], file, cache=tmp_path / "cache", listing=listing)
        validate_source_contract(payload["metadata"]["source_contract"])
        contract = validate_execution_contract(payload["metadata"]["execution"], resource_provider=payload["provider"], resource_access_method="LOCAL",
                                               resource_location=payload["location"], resource_organization_id=uuid4())
        placed = SimpleNamespace(location=str(file), toolchain=contract.toolchain)
        assert read(placed)
        file.write_bytes(file.read_bytes() + b"\n")                # changed after the approval
        assert probe.probe(payload["provider"], placed)["blockers"] == [f"{payload['provider']}_RELEASE_UNREADABLE"]
    regions.unlink()
    with pytest.raises(ds.DataSourceError, match="region_curation_list"):
        ds.build(ds.BY_KEY["clingen_dosage"], genes, cache=tmp_path / "cache", listing=ds.scan([refs]))


def test_the_mitochondrial_file_of_gnomad_is_recognized_checked_and_read(tmp_path):
    from backend.app.mito import probe
    from tests.mito_data import gnomad

    refs = tmp_path / "refs"
    refs.mkdir()
    file = gnomad(refs / "gnomad.genomes.v3.1.sites.chrM.vcf.bgz")
    listing = ds.scan([refs])
    assert [(f["file"], f["release"], f["problem"]) for f in ds.find_files(ds.BY_KEY["gnomad_mt"], listing)] == [(file.name, "3.1", None)]
    assert ds.find_files(ds.BY_KEY["gnomad"], listing) == []      # not offered as the source for the other chromosomes
    payload = ds.build(ds.BY_KEY["gnomad_mt"], file, cache=tmp_path / "cache", listing=listing)
    validate_source_contract(payload["metadata"]["source_contract"])
    contract = validate_execution_contract(payload["metadata"]["execution"], resource_provider=payload["provider"], resource_access_method="LOCAL",
                                           resource_location=payload["location"], resource_organization_id=uuid4())
    placed = SimpleNamespace(location=str(file), toolchain=contract.toolchain)
    assert probe.probe(placed)["blockers"] == ["GNOMAD_MT_TOO_FEW_ENTRIES"]            # seven variants are not gnomAD
    file.write_bytes(file.read_bytes() + b"\n")
    assert probe.probe(placed)["blockers"] == ["GNOMAD_MT_RELEASE_UNREADABLE"]
    from backend.app.domain.system_readiness import resource_data_issues

    assert resource_data_issues(SimpleNamespace(provider="GNOMAD_MT", location=str(file))) == []       # read whole: no index is published or needed
    assert resource_data_issues(SimpleNamespace(provider="gnomad-local-tabix", location=str(file)))
