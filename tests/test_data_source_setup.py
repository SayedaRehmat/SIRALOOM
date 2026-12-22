"""Setting up reference data on screen: files are recognised, the contract is written for the laboratory, the director approves."""
import gzip
import hashlib
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.api.v1 import resources as api
from backend.app.application import data_source_setup as setup
from backend.app.auth.principal import Principal
from backend.app.config import settings
from backend.app.domain import data_sources as ds
from backend.app.domain.resource_source_contract import validate_execution_contract, validate_source_contract
from backend.app.domain.resource_staging import stage_local_artifact
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.data_source_installs import DataSourceInstall
from backend.app.infrastructure.db.models import Organization, Resource, ResourceQualification, ResourceStaging, User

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


@pytest.mark.parametrize("key,name,text,release", [
    ("hpo", "hp.obo", HPO, "2026-12-09"), ("hpoa", "phenotype.hpoa", HPOA, "2026-12-01"),
    ("clingen_validity", "Clingen-Gene-Disease-Summary.csv", '"CLINGEN GENE DISEASE VALIDITY CURATIONS",""\n"FILE CREATED: 2026-12-02",""\n', "2026-12-02"),
    ("clinvar", "ClinVarVCVRelease_2026-12.xml.gz", "x", "2026-12"),
])
def test_contracts_written_for_the_laboratory_are_valid(tmp_path, key, name, text, release):
    path = tmp_path / name
    path.write_bytes(gzip.compress(text.encode()) if name.endswith(".gz") else text.encode())
    source = ds.BY_KEY[key]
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
    with pytest.raises(ds.DataSourceError, match="licence"):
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
