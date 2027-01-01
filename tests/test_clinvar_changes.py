"""Which finished cases a new ClinVar release really concerns (N315)."""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.domain import clinvar_changes
from backend.app.domain.clinvar_changes import GONE, NEW, changed_variants
from backend.app.infrastructure.db.models import Annotation, ArchivedVariant, Classification, Variant


@pytest.fixture
def world(monkeypatch):
    engine = create_engine("sqlite://")
    for model in (Variant, Annotation, ArchivedVariant, Classification):
        model.__table__.create(engine)
    db = Session(engine)
    variants = {}
    for n in range(4):
        v = Variant(id=uuid4(), genome_build="GRCh38", chromosome="1", position=n + 1, reference="A", alternate="C", normalization_status="NORMALIZED",
                    canonical_key=f"GRCh38:1:{n + 1}:A:C")
        db.add(v)
        variants[n] = v.id

    def case(*rows):
        analysis = uuid4()
        for n, known, dosage in rows:
            db.add(Annotation(id=uuid4(), variant_id=variants[n], analysis_id=analysis, provider_name="VEP", provider_version="1", payload={"normalized": {"gene_symbol": f"G{n}"}},
                              scope_facts={"clinvar_known_disease": True} if known else {}, sample_call={"selected_alt_dosage": dosage}))
        return analysis
    release = {"keys": []}
    from backend.app.adapters.evidence import clinvar
    monkeypatch.setattr(clinvar, "disease_keys_of_release", lambda _path: release["keys"])
    resource = SimpleNamespace(id=uuid4(), version="2027-01", genome_build="GRCh38", provider="NCBI ClinVar")
    yield SimpleNamespace(db=db, variants=variants, case=case, release=release, resource=resource)
    db.close()


@pytest.mark.parametrize("result, listed", [("PATHOGENIC", True), ("VUS", True), ("LIKELY_BENIGN", False)])
def test_only_variants_that_became_or_stopped_being_disease_causing(world, result, listed):
    """An uncertain variant can stand in the signed report too: "nothing important changed" was wrong for it (seen on the screen)."""
    world.release["keys"] = ["GRCh38:1:1:A:C", "GRCh38:1:2:A:C"]
    new, same, relative, nothing, lost = world.case((0, False, 1)), world.case((1, True, 1)), world.case((0, False, 0)), world.case((3, False, 1)), world.case((2, True, 1))
    signed = world.case((2, True, 1))
    world.db.add(Classification(id=uuid4(), variant_id=world.variants[2], analysis_id=signed, version=1, framework_name="ACMG", framework_version="1", result=result,
                                specification_provider="x", specification_id="x", specification_version="1", criterion_ids=[], metadata_json={}, state="FINAL",
                                review_status="APPROVED", review_version=1))
    world.db.flush()
    found = changed_variants(world.db, world.resource, {new, same, relative, nothing, lost, signed})
    assert {a: [(r["gene"], r["change"]) for r in rows] for a, rows in found.items()} == {
        new: [("G0", NEW)], same: [], relative: [], nothing: [], lost: [], signed: [("G2", GONE)] if listed else []}


def test_what_cannot_be_compared_is_left_out(world):
    analysis, archived = world.case((0, False, 1)), uuid4()
    world.db.add(ArchivedVariant(variant_id=world.variants[0], analysis_id=archived))
    world.db.flush()
    world.release["keys"] = None                                                 # the index of the release is not finished
    assert changed_variants(world.db, world.resource, {analysis}) == {}
    world.release["keys"] = ["GRCh38:1:1:A:C"]
    assert set(changed_variants(world.db, world.resource, {analysis, archived})) == {analysis}
    assert not clinvar_changes.is_clinvar(None) and clinvar_changes.is_clinvar(world.resource)
