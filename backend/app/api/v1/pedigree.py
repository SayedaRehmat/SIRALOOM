import hashlib
import json
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.app.review.signed import refuse_after_signature
from backend.app.auth.authorization import (
    CASE_WRITE_ROLES,
    READ_ROLES,
    REVIEW_ROLES,
    get_accessible_analysis,
    get_analysis_variant,
    require_case_permission,
    require_role,
)
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.domain.case_change import create_case_change_candidates
from backend.app.domain.family_genotypes import SOURCE as VCF_SOURCE
from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.models import (
    Analysis,
    Case,
    Evidence,
    InheritanceAssessment,
    PedigreeMember,
    PedigreeRelationship,
    PhenotypeObservation,
    Report,
    SegregationObservation,
    Specimen,
)
from backend.app.infrastructure.db.session import get_db
from backend.app.inheritance import FamilyObservation, assess_model, fingerprint, normalize_model

router = APIRouter(tags=["pedigree-inheritance"])


def _lock_analysis_for_pedigree(db: Session, analysis_id: UUID, principal: Principal, permission: str):
    """Serialize report-contributing pedigree decisions with sign-out."""
    analysis = db.scalar(
        select(Analysis)
        .where(Analysis.id == analysis_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    case = db.get(Case, analysis.case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    require_case_permission(case, principal, db, permission)
    return analysis

class MemberInput(BaseModel):
    member_identifier: str = Field(min_length=1, max_length=100)
    relationship_to_proband: str | None = Field(default=None, max_length=100)
    sex: str | None = Field(default=None, max_length=30)
    affected_status: str = Field(default="UNKNOWN", pattern=r"^(AFFECTED|UNAFFECTED|UNKNOWN)$")
    is_proband: bool = False
    sampled: bool = False
    specimen_id: UUID | None = None
    metadata: dict = Field(default_factory=dict)

class RelationshipInput(BaseModel):
    parent_member_id: UUID
    child_member_id: UUID
    relationship_type: str = Field(default="PARENT_CHILD", max_length=50)
    metadata: dict = Field(default_factory=dict)

class SegregationInput(BaseModel):
    pedigree_member_id: UUID
    genotype: str | None = Field(default=None, max_length=50)
    zygosity: str | None = Field(default=None, max_length=50)
    phase: str | None = Field(default=None, max_length=50)
    allele_observed: str | None = Field(default=None, max_length=50)
    phenotype_status: str | None = Field(default=None, max_length=30)
    source: str = Field(default="HUMAN_REVIEW", max_length=50)
    notes: str | None = Field(default=None, max_length=5000)
    metadata: dict = Field(default_factory=dict)

class AssessmentInput(BaseModel):
    models: list[str] = Field(
        default_factory=lambda: ["AD", "AR", "X_LINKED", "MITOCHONDRIAL", "DE_NOVO"],
        min_length=1,
        max_length=6,
    )
    reviewer_note: str | None = Field(default=None, max_length=5000)


def _member(m):
    return {"id":str(m.id),"member_identifier":m.member_identifier,"relationship_to_proband":m.relationship_to_proband,"sex":m.sex,"affected_status":m.affected_status,"is_proband":m.is_proband,"sampled":m.sampled,"specimen_id":str(m.specimen_id) if m.specimen_id else None,"metadata":m.metadata_json or {}}

def _relationship(r):
    return {"id":str(r.id),"parent_member_id":str(r.parent_member_id),"child_member_id":str(r.child_member_id),"relationship_type":r.relationship_type,"metadata":r.metadata_json or {}}

def _seg(o, member=None):
    return {"id":str(o.id),"pedigree_member_id":str(o.pedigree_member_id),"member_identifier":member.member_identifier if member else None,"genotype":o.genotype,"zygosity":o.zygosity,"phase":o.phase,"allele_observed":o.allele_observed,"phenotype_status":o.phenotype_status,"source":o.source,"notes":o.notes,"metadata":o.metadata_json or {}}

def _validate_observation_members(rows, members):
    if any(row.pedigree_member_id not in members for row in rows):
        raise HTTPException(
            status_code=409,
            detail="Segregation observation member does not belong to the analysis case",
        )

def _validate_pedigree_lineage(members, relationships, case_id, db):
    member_ids = {member.id for member in members}
    if any(
        relationship.parent_member_id not in member_ids
        or relationship.child_member_id not in member_ids
        for relationship in relationships
    ):
        raise HTTPException(
            status_code=409,
            detail="Pedigree relationship members do not belong to this case",
        )

    specimen_ids = {member.specimen_id for member in members if member.specimen_id}
    if not specimen_ids:
        return
    specimens = {
        specimen.id: specimen
        for specimen in db.scalars(
            select(Specimen).where(Specimen.id.in_(specimen_ids))
        )
    }
    if any(
        specimen_id not in specimens or specimens[specimen_id].case_id != case_id
        for specimen_id in specimen_ids
    ):
        raise HTTPException(
            status_code=409,
            detail="Pedigree member specimen does not belong to this case",
        )


def _would_create_pedigree_cycle(relationships, parent_member_id, child_member_id) -> bool:
    """Check whether adding parent -> child would create an ancestry cycle."""
    children_by_parent = {}
    for relationship in relationships:
        children_by_parent.setdefault(relationship.parent_member_id, set()).add(
            relationship.child_member_id
        )

    pending = [child_member_id]
    visited = set()
    while pending:
        member_id = pending.pop()
        if member_id == parent_member_id:
            return True
        if member_id in visited:
            continue
        visited.add(member_id)
        pending.extend(children_by_parent.get(member_id, ()))
    return False


def _pedigree_context_snapshot(db: Session, case_id: UUID) -> dict:
    """Capture the case pedigree used to contextualize a segregation observation."""
    members = list(db.scalars(
        select(PedigreeMember).where(PedigreeMember.case_id == case_id)
    ))
    relationships = list(db.scalars(
        select(PedigreeRelationship).where(PedigreeRelationship.case_id == case_id)
    ))
    _validate_pedigree_lineage(members, relationships, case_id, db)
    member_by_id = {member.id: member for member in members}
    specimen_ids = {member.specimen_id for member in members if member.specimen_id}
    specimens = {
        specimen.id: specimen
        for specimen in db.scalars(select(Specimen).where(Specimen.id.in_(specimen_ids)))
    } if specimen_ids else {}
    return {
        "schema_version": 1,
        "members": sorted(
            [
                {
                    "member_identifier": member.member_identifier,
                    "relationship_to_proband": member.relationship_to_proband,
                    "sex": member.sex,
                    "affected_status": member.affected_status,
                    "is_proband": member.is_proband,
                    "sampled": member.sampled,
                    "specimen_identifier": (
                        specimens[member.specimen_id].specimen_identifier
                        if member.specimen_id in specimens else None
                    ),
                    "specimen_type": (
                        specimens[member.specimen_id].specimen_type
                        if member.specimen_id in specimens else None
                    ),
                    "metadata": member.metadata_json or {},
                }
                for member in members
            ],
            key=lambda item: item["member_identifier"],
        ),
        "relationships": sorted(
            [
                {
                    "parent_member_identifier": member_by_id[relationship.parent_member_id].member_identifier,
                    "child_member_identifier": member_by_id[relationship.child_member_id].member_identifier,
                    "relationship_type": relationship.relationship_type,
                    "metadata": relationship.metadata_json or {},
                }
                for relationship in relationships
            ],
            key=lambda item: (
                item["parent_member_identifier"],
                item["child_member_identifier"],
                item["relationship_type"],
            ),
        ),
    }

@router.get("/cases/{case_id}/pedigree")
def get_pedigree(case_id: UUID, db: Session=Depends(get_db), principal: Principal=Depends(get_current_principal)):
    case=db.get(Case,case_id)
    if not case: raise HTTPException(404,"Case not found")
    require_case_permission(case, principal, db, "read")
    members=list(db.scalars(select(PedigreeMember).where(PedigreeMember.case_id==case_id).order_by(PedigreeMember.created_at,PedigreeMember.member_identifier)))
    rels=list(db.scalars(select(PedigreeRelationship).where(PedigreeRelationship.case_id==case_id).order_by(PedigreeRelationship.created_at)))
    _validate_pedigree_lineage(members, rels, case_id, db)
    return {"case_id":str(case_id),"members":[_member(m) for m in members],"relationships":[_relationship(r) for r in rels]}

@router.post("/cases/{case_id}/pedigree/members",status_code=201)
def add_member(case_id: UUID, body: MemberInput, db: Session=Depends(get_db), principal: Principal=Depends(get_current_principal)):
    # Report drafts include the pedigree. Serialize member edits with report
    # generation and sign-out through the shared case-row lock.
    case=db.get(Case,case_id,with_for_update=True)
    if not case: raise HTTPException(404,"Case not found")
    db.refresh(case,with_for_update=True)
    require_case_permission(case, principal, db, "write")
    require_role(principal, CASE_WRITE_ROLES)
    if body.specimen_id:
        specimen = db.get(Specimen, body.specimen_id)
        if not specimen or specimen.case_id != case_id:
            raise HTTPException(status_code=404, detail="Specimen not found in this case")
    if db.scalar(select(PedigreeMember).where(PedigreeMember.case_id==case_id,PedigreeMember.member_identifier==body.member_identifier.strip())):
        raise HTTPException(409,"Pedigree member identifier already exists")
    if body.is_proband and db.scalar(select(PedigreeMember).where(PedigreeMember.case_id==case_id,PedigreeMember.is_proband.is_(True))):
        raise HTTPException(409,"A case can have only one designated proband")
    _check_person(db, case_id, body)
    row=PedigreeMember(id=uuid4(),case_id=case_id,member_identifier=body.member_identifier.strip(),relationship_to_proband=body.relationship_to_proband,sex=body.sex,affected_status=body.affected_status,is_proband=body.is_proband,sampled=body.sampled,specimen_id=body.specimen_id,metadata_json=body.metadata)
    db.add(row)
    AuditService(db).record(event_type="PEDIGREE_MEMBER_ADDED",case_id=case_id,analysis_id=None,actor_type="HUMAN",actor_id=str(principal.user_id),subject_type="PEDIGREE_MEMBER",subject_id=str(row.id),operation="CREATE",after_state=_member(row))
    create_case_change_candidates(
        db,
        case=case,
        trigger_type="PEDIGREE_UPDATE",
        reason=f"Family member context for case {case.case_identifier} changed; completed analyses may require reanalysis.",
        metadata={"change_type": "MEMBER_ADDED", "member_id": str(row.id)},
    )
    _link_to_proband(db, row, principal)
    db.commit(); return _member(row)


def _check_person(db: Session, case_id: UUID, body: MemberInput, member_id: UUID | None = None) -> None:
    """What cannot be right is refused here: inheritance, "new in the child" and the gene ranking rest on these entries."""
    others = [m for m in db.scalars(select(PedigreeMember).where(PedigreeMember.case_id == case_id)).all() if m.id != member_id]
    role, sex = str(body.relationship_to_proband or "").strip().upper(), str(body.sex or "").strip().upper()
    # Two persons recorded as "Mother" made inheritance and de novo checks use the wrong one. The tree is about genes: one of each.
    if role in {"MOTHER", "FATHER"} and any(str(m.relationship_to_proband or "").strip().upper() == role for m in others):
        raise HTTPException(409, f"This family already has a {role.lower()} of the patient. Record the genetic parent once and choose another "
                                 "relationship, such as Other, for this person.")
    if (role, sex) in {("MOTHER", "MALE"), ("FATHER", "FEMALE")}:
        raise HTTPException(409, "The relationship and the sex of this person do not fit: a mother is recorded as female and a father as male.")
    if body.is_proband and role in {"MOTHER", "FATHER"} or not body.is_proband and role == "PROBAND":
        raise HTTPException(409, "Only the patient of this case can be the proband, and the patient is not their own parent. Correct the relationship.")
    if body.specimen_id is None:
        return
    # One sample read for two persons would show the same genotype for both, for example for mother and father.
    linked = {m.id: m for m in others if m.specimen_id}
    samples = {sp.id: str((sp.metadata_json or {}).get("vcf_sample_name") or "").strip() for sp in db.scalars(
        select(Specimen).where(Specimen.id.in_({body.specimen_id, *(m.specimen_id for m in linked.values())}))).all()}
    mine = samples.get(body.specimen_id)
    for m in linked.values():
        if m.specimen_id == body.specimen_id or (mine and samples.get(m.specimen_id) == mine):
            raise HTTPException(409, f"This specimen, or its sample in the VCF, already belongs to {m.member_identifier}. Each person needs a sample of their own.")


def _link_to_proband(db: Session, row: PedigreeMember, principal: Principal) -> None:
    """"Mother" already says whose mother: the line in the family tree is drawn without a second step."""
    others = [m for m in db.scalars(select(PedigreeMember).where(PedigreeMember.case_id == row.case_id)).all() if m.id != row.id]
    role = lambda m: str(m.relationship_to_proband or "").upper()  # noqa: E731
    if row.is_proband:
        pairs = [(m, row) if role(m) in {"MOTHER", "FATHER"} else (row, m) for m in others if role(m) in {"MOTHER", "FATHER", "SON", "DAUGHTER"}]
    else:
        proband = next((m for m in others if m.is_proband), None)
        pairs = [] if proband is None else [(row, proband)] if role(row) in {"MOTHER", "FATHER"} else [(proband, row)] if role(row) in {"SON", "DAUGHTER"} else []
    if pairs:
        db.flush()
    known = {(r.parent_member_id, r.child_member_id) for r in db.scalars(select(PedigreeRelationship).where(PedigreeRelationship.case_id == row.case_id)).all()}
    for parent, child in pairs:
        if (parent.id, child.id) in known:
            continue
        link = PedigreeRelationship(id=uuid4(), case_id=row.case_id, parent_member_id=parent.id, child_member_id=child.id, relationship_type="PARENT_CHILD",
                                    metadata_json={"from": "relationship_to_proband"})
        db.add(link)
        AuditService(db).record(event_type="PEDIGREE_RELATIONSHIP_ADDED", case_id=row.case_id, analysis_id=None, actor_type="HUMAN", actor_id=str(principal.user_id),
                                subject_type="PEDIGREE_RELATIONSHIP", subject_id=str(link.id), operation="CREATE", after_state=_relationship(link),
                                reason="Follows from the recorded relationship to the proband")

def _redraw_lines(db: Session, row: PedigreeMember, principal: Principal) -> None:
    """A mother who turns out to be an aunt kept her line as a parent, and the gene ranking read it. Lines drawn by hand stay."""
    for link in db.scalars(select(PedigreeRelationship).where(PedigreeRelationship.case_id == row.case_id)).all():
        if row.id in {link.parent_member_id, link.child_member_id} and (link.metadata_json or {}).get("from") == "relationship_to_proband":
            AuditService(db).record(event_type="PEDIGREE_RELATIONSHIP_REMOVED", case_id=row.case_id, analysis_id=None, actor_type="HUMAN", actor_id=str(principal.user_id),
                                    subject_type="PEDIGREE_RELATIONSHIP", subject_id=str(link.id), operation="DELETE", before_state=_relationship(link),
                                    reason="The recorded relationship to the proband changed")
            db.delete(link)
    db.flush()
    _link_to_proband(db, row, principal)


def _editable_pedigree_case(db: Session, case_id: UUID, principal: Principal) -> Case:
    case=db.get(Case,case_id,with_for_update=True)
    if not case: raise HTTPException(404,"Case not found")
    db.refresh(case,with_for_update=True)
    require_case_permission(case, principal, db, "write")
    require_role(principal, CASE_WRITE_ROLES)
    return case


def _signed(case_id: UUID):
    return select(Report.analysis_id).where(Report.case_id==case_id,Report.status.in_(("FINAL","SUPERSEDED")),Report.analysis_id.is_not(None))


@router.put("/cases/{case_id}/pedigree/members/{member_id}")
def update_member(case_id: UUID, member_id: UUID, body: MemberInput, db: Session=Depends(get_db), principal: Principal=Depends(get_current_principal)):
    """Correct a family member (a wrong sex, status or specimen would give wrong inheritance results)."""
    case=_editable_pedigree_case(db, case_id, principal)
    row=db.get(PedigreeMember,member_id)
    if not row or row.case_id!=case_id: raise HTTPException(404,"Pedigree member not found")
    if body.specimen_id:
        specimen=db.get(Specimen,body.specimen_id)
        if not specimen or specimen.case_id!=case_id: raise HTTPException(404,"Specimen not found in this case")
    others=[PedigreeMember.case_id==case_id,PedigreeMember.id!=member_id]
    if db.scalar(select(PedigreeMember).where(*others,PedigreeMember.member_identifier==body.member_identifier.strip())):
        raise HTTPException(409,"Pedigree member identifier already exists")
    if body.is_proband and db.scalar(select(PedigreeMember).where(*others,PedigreeMember.is_proband.is_(True))):
        raise HTTPException(409,"A case can have only one designated proband")
    _check_person(db, case_id, body, member_id)
    before=_member(row)
    role=lambda value: str(value or "").strip().upper()
    redraw=role(row.relationship_to_proband)!=role(body.relationship_to_proband) or row.is_proband!=body.is_proband
    if row.specimen_id!=body.specimen_id:
        # Genotypes read for the earlier specimen belong to another person's sample.
        db.execute(delete(SegregationObservation).where(SegregationObservation.pedigree_member_id==row.id,SegregationObservation.source==VCF_SOURCE,
            SegregationObservation.analysis_id.not_in(_signed(case_id))))      # a signed analysis keeps what its report rests on
    row.member_identifier=body.member_identifier.strip(); row.relationship_to_proband=body.relationship_to_proband
    row.sex=body.sex; row.affected_status=body.affected_status; row.is_proband=body.is_proband
    row.sampled=body.sampled or bool(body.specimen_id); row.specimen_id=body.specimen_id
    if redraw:
        _redraw_lines(db, row, principal)
    AuditService(db).record(event_type="PEDIGREE_MEMBER_UPDATED",case_id=case_id,analysis_id=None,actor_type="HUMAN",actor_id=str(principal.user_id),subject_type="PEDIGREE_MEMBER",subject_id=str(row.id),operation="UPDATE",before_state=before,after_state=_member(row))
    create_case_change_candidates(db,case=case,trigger_type="PEDIGREE_UPDATE",reason=f"Family member context for case {case.case_identifier} changed; completed analyses may require reanalysis.",metadata={"change_type":"MEMBER_UPDATED","member_id":str(row.id)})
    db.commit(); return _member(row)


@router.delete("/cases/{case_id}/pedigree/members/{member_id}",status_code=204)
def remove_member(case_id: UUID, member_id: UUID, db: Session=Depends(get_db), principal: Principal=Depends(get_current_principal)):
    """Remove a member recorded by mistake, with its links and imported genotypes. Work a person recorded blocks it."""
    case=_editable_pedigree_case(db, case_id, principal)
    row=db.get(PedigreeMember,member_id)
    if not row or row.case_id!=case_id: raise HTTPException(404,"Pedigree member not found")
    if db.scalar(select(SegregationObservation.id).where(SegregationObservation.pedigree_member_id==row.id,SegregationObservation.source!=VCF_SOURCE).limit(1)):
        raise HTTPException(409,"A reviewer recorded genotypes for this family member; correct the member instead of removing it")
    if db.scalar(select(PhenotypeObservation.id).where(PhenotypeObservation.subject_member_id==row.id).limit(1)):
        raise HTTPException(409,"Clinical features are recorded for this family member; correct the member instead of removing it")
    if db.scalar(select(SegregationObservation.id).where(SegregationObservation.pedigree_member_id==row.id,SegregationObservation.analysis_id.in_(_signed(case_id))).limit(1)):
        raise HTTPException(409,"A signed report uses the genotypes of this family member; correct the member instead of removing it")
    before=_member(row)
    db.execute(delete(PedigreeRelationship).where((PedigreeRelationship.parent_member_id==row.id)|(PedigreeRelationship.child_member_id==row.id)))
    db.execute(delete(SegregationObservation).where(SegregationObservation.pedigree_member_id==row.id))
    db.delete(row)
    AuditService(db).record(event_type="PEDIGREE_MEMBER_REMOVED",case_id=case_id,analysis_id=None,actor_type="HUMAN",actor_id=str(principal.user_id),subject_type="PEDIGREE_MEMBER",subject_id=str(member_id),operation="DELETE",before_state=before)
    create_case_change_candidates(db,case=case,trigger_type="PEDIGREE_UPDATE",reason=f"Family member context for case {case.case_identifier} changed; completed analyses may require reanalysis.",metadata={"change_type":"MEMBER_REMOVED","member_id":str(member_id)})
    db.commit()


@router.delete("/cases/{case_id}/pedigree/relationships/{relationship_id}",status_code=204)
def remove_relationship(case_id: UUID, relationship_id: UUID, db: Session=Depends(get_db), principal: Principal=Depends(get_current_principal)):
    case=_editable_pedigree_case(db, case_id, principal)
    row=db.get(PedigreeRelationship,relationship_id)
    if not row or row.case_id!=case_id: raise HTTPException(404,"Pedigree relationship not found")
    before=_relationship(row); db.delete(row)
    AuditService(db).record(event_type="PEDIGREE_RELATIONSHIP_REMOVED",case_id=case_id,analysis_id=None,actor_type="HUMAN",actor_id=str(principal.user_id),subject_type="PEDIGREE_RELATIONSHIP",subject_id=str(relationship_id),operation="DELETE",before_state=before)
    create_case_change_candidates(db,case=case,trigger_type="PEDIGREE_UPDATE",reason=f"Family relationships for case {case.case_identifier} changed; completed analyses may require reanalysis.",metadata={"change_type":"RELATIONSHIP_REMOVED","relationship_id":str(relationship_id)})
    db.commit()


@router.post("/cases/{case_id}/pedigree/relationships",status_code=201)
def add_relationship(case_id: UUID, body: RelationshipInput, db: Session=Depends(get_db), principal: Principal=Depends(get_current_principal)):
    require_role(principal, CASE_WRITE_ROLES)
    # Serialize edits to one pedigree so concurrent writes cannot each pass a
    # cycle check against a stale graph and jointly create a cycle.
    case=db.get(Case,case_id,with_for_update=True)
    if not case: raise HTTPException(404,"Case not found")
    db.refresh(case,with_for_update=True)
    require_case_permission(case, principal, db, "write")
    parent=db.get(PedigreeMember,body.parent_member_id); child=db.get(PedigreeMember,body.child_member_id)
    if not parent or not child or parent.case_id!=case_id or child.case_id!=case_id or parent.id==child.id: raise HTTPException(400,"Parent and child must be distinct members in the same case")
    relationships = db.scalars(
        select(PedigreeRelationship).where(PedigreeRelationship.case_id == case_id)
    ).all()
    if _would_create_pedigree_cycle(relationships, parent.id, child.id):
        raise HTTPException(
            status_code=409,
            detail="Pedigree relationship would create a parentage cycle",
        )
    if db.scalar(select(PedigreeRelationship).where(PedigreeRelationship.case_id==case_id,PedigreeRelationship.parent_member_id==parent.id,PedigreeRelationship.child_member_id==child.id)):
        raise HTTPException(409,"Pedigree relationship already exists")
    same = [m for r in relationships if r.child_member_id == child.id and (m := db.get(PedigreeMember, r.parent_member_id)) and m.sex in {"MALE", "FEMALE"} and m.sex == parent.sex]
    if same:
        raise HTTPException(409, f"{child.member_identifier} already has a {'father' if parent.sex == 'MALE' else 'mother'} in this family: {same[0].member_identifier}. Remove that line first.")
    row=PedigreeRelationship(id=uuid4(),case_id=case_id,parent_member_id=parent.id,child_member_id=child.id,relationship_type=body.relationship_type,metadata_json=body.metadata)
    db.add(row)
    AuditService(db).record(event_type="PEDIGREE_RELATIONSHIP_ADDED",case_id=case_id,analysis_id=None,actor_type="HUMAN",actor_id=str(principal.user_id),subject_type="PEDIGREE_RELATIONSHIP",subject_id=str(row.id),operation="CREATE",after_state=_relationship(row))
    create_case_change_candidates(
        db,
        case=case,
        trigger_type="PEDIGREE_UPDATE",
        reason=f"Family relationships for case {case.case_identifier} changed; completed analyses may require reanalysis.",
        metadata={"change_type": "RELATIONSHIP_ADDED", "relationship_id": str(row.id)},
    )
    db.commit(); return _relationship(row)

@router.get("/analyses/{analysis_id}/variants/{variant_id}/segregation")
def get_segregation(analysis_id: UUID,variant_id: UUID,db: Session=Depends(get_db),principal: Principal=Depends(get_current_principal)):
    analysis=get_accessible_analysis(analysis_id,db,principal)
    require_role(principal, READ_ROLES)
    get_analysis_variant(analysis,variant_id,db)
    rows=list(db.scalars(select(SegregationObservation).where(SegregationObservation.analysis_id==analysis_id,SegregationObservation.variant_id==variant_id).order_by(SegregationObservation.created_at)))
    members={m.id:m for m in db.scalars(select(PedigreeMember).where(PedigreeMember.case_id==analysis.case_id))}
    _validate_observation_members(rows, members)
    assessments=list(db.scalars(select(InheritanceAssessment).where(InheritanceAssessment.analysis_id==analysis_id,InheritanceAssessment.variant_id==variant_id).order_by(InheritanceAssessment.created_at.desc())))
    return {"analysis_id":str(analysis_id),"variant_id":str(variant_id),"observations":[_seg(x,members.get(x.pedigree_member_id)) for x in rows],"assessments":[{"id":str(a.id),"model":a.model,"status":a.status,"rationale":a.rationale,"fingerprint":a.observation_fingerprint,"reviewer_note":a.reviewer_note,"created_by":a.created_by,"created_at":a.created_at.isoformat()} for a in assessments]}

@router.post("/analyses/{analysis_id}/variants/{variant_id}/segregation",status_code=201)
def add_segregation(analysis_id: UUID,variant_id: UUID,body: SegregationInput,db: Session=Depends(get_db),principal: Principal=Depends(get_current_principal)):
    analysis=get_accessible_analysis(analysis_id,db,principal)
    require_role(principal, CASE_WRITE_ROLES)
    analysis = _lock_analysis_for_pedigree(db, analysis_id, principal, "write")
    refuse_after_signature(db, analysis_id)
    get_analysis_variant(analysis,variant_id,db)
    member=db.get(PedigreeMember,body.pedigree_member_id)
    if not member or member.case_id!=analysis.case_id: raise HTTPException(400,"Variant and pedigree member must belong to this analysis/case")
    metadata_json = {
        **body.metadata,
        "pedigree_context_snapshot": _pedigree_context_snapshot(db, analysis.case_id),
    }
    existing=db.scalar(select(SegregationObservation).where(SegregationObservation.analysis_id==analysis_id,SegregationObservation.variant_id==variant_id,SegregationObservation.pedigree_member_id==member.id))
    if existing:
        existing.genotype=body.genotype; existing.zygosity=body.zygosity; existing.phase=body.phase; existing.allele_observed=body.allele_observed; existing.phenotype_status=body.phenotype_status; existing.source=body.source; existing.notes=body.notes; existing.metadata_json=metadata_json
        row=existing; action="UPDATE"
    else:
        row=SegregationObservation(id=uuid4(),analysis_id=analysis_id,variant_id=variant_id,pedigree_member_id=member.id,genotype=body.genotype,zygosity=body.zygosity,phase=body.phase,allele_observed=body.allele_observed,phenotype_status=body.phenotype_status,source=body.source,notes=body.notes,metadata_json=metadata_json); db.add(row); action="CREATE"
    AuditService(db).record(event_type="SEGREGATION_OBSERVATION_RECORDED",case_id=analysis.case_id,analysis_id=analysis_id,actor_type="HUMAN",actor_id=str(principal.user_id),subject_type="SEGREGATION_OBSERVATION",subject_id=str(row.id),operation=action,after_state=_seg(row,member))
    db.commit(); return _seg(row,member)

@router.post("/analyses/{analysis_id}/variants/{variant_id}/inheritance/assess")
def assess_inheritance(analysis_id: UUID,variant_id: UUID,body: AssessmentInput,db: Session=Depends(get_db),principal: Principal=Depends(get_current_principal)):
    analysis=get_accessible_analysis(analysis_id,db,principal, "review")
    require_role(principal, REVIEW_ROLES)
    models = []
    for raw_model in body.models:
        try:
            model = normalize_model(raw_model)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        if model in models:
            raise HTTPException(400, f"Duplicate inheritance model: {model}")
        models.append(model)
    analysis = _lock_analysis_for_pedigree(db, analysis_id, principal, "review")
    refuse_after_signature(db, analysis_id)
    get_analysis_variant(analysis,variant_id,db)
    rows=list(db.scalars(select(SegregationObservation).where(SegregationObservation.analysis_id==analysis_id,SegregationObservation.variant_id==variant_id)))
    members={m.id:m for m in db.scalars(select(PedigreeMember).where(PedigreeMember.case_id==analysis.case_id))}
    _validate_observation_members(rows, members)
    obs=[FamilyObservation(member_id=members[r.pedigree_member_id].member_identifier,sex=members[r.pedigree_member_id].sex,affected_status=r.phenotype_status or members[r.pedigree_member_id].affected_status,genotype=r.genotype,zygosity=r.zygosity) for r in rows if r.pedigree_member_id in members]
    fp=fingerprint(obs); results=[]; audit_changes=[]
    for model in models:
        result=assess_model(model,obs)
        row=db.scalar(select(InheritanceAssessment).where(
            InheritanceAssessment.analysis_id==analysis_id,
            InheritanceAssessment.variant_id==variant_id,
            InheritanceAssessment.model==model,
            InheritanceAssessment.observation_fingerprint==fp,
        ))
        if row is None:
            row=InheritanceAssessment(id=uuid4(),analysis_id=analysis_id,variant_id=variant_id,model=model,status=result["status"],score=None,rationale=result["rationale"],observation_fingerprint=fp,reviewer_note=body.reviewer_note,created_by=str(principal.user_id))
            db.add(row)
            audit_changes.append({"operation":"CREATE","assessment_id":str(row.id),"after_state":{"model":model,"status":result["status"],"reviewer_note":body.reviewer_note,"observation_fingerprint":fp}})
        elif row.reviewer_note != body.reviewer_note:
            before_state={"model":row.model,"status":row.status,"reviewer_note":row.reviewer_note,"observation_fingerprint":row.observation_fingerprint}
            row.reviewer_note=body.reviewer_note
            audit_changes.append({"operation":"UPDATE","assessment_id":str(row.id),"before_state":before_state,"after_state":{"model":model,"status":row.status,"reviewer_note":row.reviewer_note,"observation_fingerprint":fp}})
        results.append({"id":str(row.id),**result,"fingerprint":fp,"reviewer_note":row.reviewer_note})
        # Store only a neutral pointer to the recorded observations. This is
        # not a calculated segregation or inheritance criterion.
        payload={"model":model,"status":result["status"],"observations_available":result["observations_available"],"observation_fingerprint":fp,"reviewer_note":body.reviewer_note,"interpretation":"REQUIRES_HUMAN_REVIEW"}
        evidence_fingerprint=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        stmt=select(Evidence).where(Evidence.analysis_id==analysis_id,Evidence.variant_id==variant_id,Evidence.evidence_type=="SEGREGATION",Evidence.evidence_fingerprint==evidence_fingerprint)
        if not db.scalar(stmt):
            db.add(Evidence(id=uuid4(),variant_id=variant_id,analysis_id=analysis_id,evidence_type="SEGREGATION",statement=f"Family observations recorded for {model.lower().replace("_", " ")} inheritance; disease-specific interpretation requires human review.",direction="CONTEXTUAL",source_name="SIRALOOM Pedigree Observation Workflow",source_version="M11_OBSERVATIONS_ONLY",source_record_id=None,observation_ids=[str(r.id) for r in rows],payload=payload,created_by_type="SYSTEM",created_by_id="inheritance",evidence_fingerprint=evidence_fingerprint))
    if audit_changes:
        AuditService(db).record(event_type="INHERITANCE_ASSESSMENT_RECORDED",case_id=analysis.case_id,analysis_id=analysis_id,actor_type="HUMAN",actor_id=str(principal.user_id),subject_type="VARIANT_INHERITANCE",subject_id=str(variant_id),operation="UPSERT",after_state={"changes":audit_changes,"observation_fingerprint":fp},reason=body.reviewer_note)
    db.commit(); return {"analysis_id":str(analysis_id),"variant_id":str(variant_id),"observation_fingerprint":fp,"results":results,"important_note":"No automated inheritance compatibility conclusion or ACMG/ClinGen criterion is generated. Review disease-specific mechanism, penetrance, phase, pedigree and required family evidence."}



@router.get("/analyses/{analysis_id}/family-genotypes")
def family_genotypes_state(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """What the last reading of the relatives' genotypes gave."""
    from backend.app.domain.family_genotypes import family_import_state

    analysis = get_accessible_analysis(analysis_id, db, principal)
    from backend.app.application.case_followups import family_results_pending
    from backend.app.application.triage import parentage_doubtful

    return {"analysis_id": str(analysis.id), **family_import_state(db, analysis.id), "pending": family_results_pending(db, analysis.id),
            "parentage_doubtful": parentage_doubtful(db, analysis.id)}


@router.post("/analyses/{analysis_id}/family-genotypes", status_code=202)
def request_family_genotypes(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Record every pedigree member's genotype from the joint-called VCF for all of the proband's variants.

    Relatives are matched through their specimens' VCF sample names. Genotypes a reviewer entered
    by hand are kept; re-running replaces only previously imported VCF genotypes.
    """
    from backend.app.auth.authorization import get_accessible_analysis

    analysis = get_accessible_analysis(analysis_id, db, principal, "write")
    require_role(principal, CASE_WRITE_ROLES)
    refuse_after_signature(db, analysis_id)
    from backend.app.infrastructure.queue.celery_app import import_family_genotypes_task

    try:
        import_family_genotypes_task.delay(str(analysis.id), str(principal.user_id))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Family genotype import could not be queued") from exc
    return {"analysis_id": str(analysis.id), "status": "QUEUED"}


@router.get("/analyses/{analysis_id}/variants/{variant_id}/lab-history")
def variant_lab_history(analysis_id: UUID, variant_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """The laboratory's earlier signed classifications of this variant and the number of other cases carrying it."""
    from backend.app.auth.authorization import get_accessible_analysis
    from backend.app.domain.lab_history import lab_history

    analysis = get_accessible_analysis(analysis_id, db, principal)
    return {"analysis_id": str(analysis.id), "variant_id": str(variant_id),
            **lab_history(db, analysis.id, [variant_id]).get(str(variant_id), {"lab_case_count": 0, "lab_prior_classifications": []})}
