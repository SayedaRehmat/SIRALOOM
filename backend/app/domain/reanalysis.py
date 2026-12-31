from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from backend.app.auth.authorization import case_read_recipient_user_ids
from backend.app.domain.evidence import evidence_fingerprint
from backend.app.domain.case_panels import interpretation_panel
from backend.app.domain.release_changes import is_comparable
from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.models import (
    ACMGAssessment,
    Analysis,
    AnalysisResourceSnapshot,
    Annotation,
    Case,
    Evidence,
    InheritanceAssessment,
    Notification,
    PopulationObservation,
    ReanalysisCandidate,
    ReanalysisChangeEvent,
    Resource,
    SegregationObservation,
)

CHANGE_STEP = {
    "ANNOTATION_UPDATE": "annotate",
    "POPULATION_UPDATE": "population",
    "EVIDENCE_UPDATE": "build_evidence",
    "ACMG_RULE_UPDATE": "acmg_assessment",
    "PHENOTYPE_UPDATE": "build_evidence",
    "BIOINFORMATICS_UPDATE": "annotate",
    "REFERENCE_UPDATE": "normalize",
    "PERIODIC": "build_evidence",
    "MANUAL": "normalize",
    "CLINICAL_CONTEXT_UPDATE": "build_evidence",
    "PEDIGREE_UPDATE": "build_evidence",
    "LAB_CLASS_UPDATE": "acmg_assessment",
}

STEP_ORDER = {
    "validate_input": 1,
    "normalize": 2,
    "annotate": 3,
    "population": 4,
    "build_evidence": 5,
    "acmg_assessment": 6,
    "review": 7,
    "reportability": 8,
    "report": 9,
    "export_provenance": 10,
}


def _now():
    return datetime.now(timezone.utc)


def affected_step_for_trigger(trigger_type: str) -> str:
    try:
        return CHANGE_STEP[trigger_type]
    except KeyError:
        raise ValueError(f"Unsupported reanalysis trigger: {trigger_type}")


def _effective_reanalysis_start_step(
    db: Session, parent: Analysis, earliest_affected_step: str, *, profile_bound: bool
) -> tuple[str, str | None]:
    """Avoid reusing evidence-derived outputs when their consumed inputs are unknown.

    Analyses created before clinical-input or pedigree snapshots cannot safely
    reuse evidence or any downstream result. Recompute from evidence while
    retaining eligible validation, normalization, annotation and population
    outputs.
    """
    if profile_bound:
        return "normalize", None
    if parent.archive and STEP_ORDER[earliest_affected_step] > STEP_ORDER["annotate"]:
        # Most annotation and population rows of an archived analysis were removed; they are made again.
        return "annotate", "PARENT_ARCHIVED"
    if STEP_ORDER[earliest_affected_step] <= STEP_ORDER["build_evidence"]:
        return earliest_affected_step, None

    from backend.app.domain.clinical_input_snapshot import (
        saved_case_clinical_input_snapshot,
    )

    try:
        snapshot = saved_case_clinical_input_snapshot(db, parent.id)
    except ValueError:
        snapshot = None
    if snapshot is None:
        return "build_evidence", "PARENT_CLINICAL_INPUT_SNAPSHOT_MISSING_OR_INVALID"

    segregation_rows = db.scalars(
        select(SegregationObservation).where(
            SegregationObservation.analysis_id == parent.id
        )
    ).all()
    has_invalid_pedigree_snapshot = False
    for row in segregation_rows:
        pedigree_snapshot = (row.metadata_json or {}).get("pedigree_context_snapshot")
        if (
            not isinstance(pedigree_snapshot, dict)
            or pedigree_snapshot.get("schema_version") != 1
        ):
            has_invalid_pedigree_snapshot = True
            break
    if has_invalid_pedigree_snapshot:
        return "build_evidence", "PARENT_PEDIGREE_CONTEXT_SNAPSHOT_MISSING_OR_INVALID"
    return earliest_affected_step, None


CASE_INPUT_OF_TRIGGER = {"PHENOTYPE_UPDATE": "PHENOTYPES", "CLINICAL_CONTEXT_UPDATE": "REFERRAL", "PEDIGREE_UPDATE": "FAMILY"}


def read_anyway(db: Session, run: Analysis, waiting: ReanalysisCandidate) -> bool:
    """A finding recorded while the run was still before its evidence step was read by it. The same comparison as the note on the case."""
    from backend.app.domain.clinical_input_snapshot import clinical_changes_since, saved_case_clinical_input_snapshot

    kind = CASE_INPUT_OF_TRIGGER.get(waiting.trigger_type)
    if kind is None:
        return False
    try:
        if saved_case_clinical_input_snapshot(db, run.id) is None:
            return False
    except ValueError:
        return False
    return kind not in clinical_changes_since(db, run)


def applies_too(child: Analysis, waiting: ReanalysisCandidate, *, read: bool = False) -> bool:
    """Whether a reanalysis applies this waiting change as well: made later, and run from the changed step or before it."""
    started_at = STEP_ORDER.get(str(((child.configuration or {}).get("reanalysis") or {}).get("execution_start_step")), 99)
    return (read or waiting.created_at <= child.created_at) and started_at <= STEP_ORDER.get(waiting.earliest_affected_step, 0)


def fresh_run_applies(run: Analysis, waiting: ReanalysisCandidate, concerned: Analysis | None, *, read: bool = False) -> bool:
    """Whether an analysis started anew from the file ("Start analysis") applies this waiting change: same file and
    sample, made after the change. It runs every step with the case and the reference data as they are at its start."""
    if concerned is None or run.parent_analysis_id is not None or run.id == concerned.id or run.case_id != concerned.case_id:
        return False
    same = lambda key: (run.configuration or {}).get(key) == (concerned.configuration or {}).get(key)  # noqa: E731
    return same("input_artifact_id") and same("vcf_sample_name") and concerned.created_at < run.created_at and (read or waiting.created_at <= run.created_at)


def carry_waiting_changes(db: Session, newest: Analysis) -> None:
    """What still waits belongs to the newest finished analysis. It stayed on the one before, which already had its reanalysis:
    "Start reanalysis" then only gave that one back, and nothing was started."""
    waiting = db.scalars(select(ReanalysisCandidate).where(
        ReanalysisCandidate.case_id == newest.case_id, ReanalysisCandidate.parent_analysis_id != newest.id,
        ReanalysisCandidate.child_analysis_id.is_(None), ReanalysisCandidate.status == "PENDING")).all()
    same = lambda a, b, key: (a.configuration or {}).get(key) == (b.configuration or {}).get(key)  # noqa: E731
    for row in waiting:
        before = db.get(Analysis, row.parent_analysis_id)
        if before is None or before.created_at >= newest.created_at or not same(before, newest, "input_artifact_id") or not same(before, newest, "vcf_sample_name"):
            continue
        twice = row.change_event_id is not None and db.scalar(select(ReanalysisCandidate.id).where(
            ReanalysisCandidate.parent_analysis_id == newest.id, ReanalysisCandidate.change_event_id == row.change_event_id).limit(1))
        if twice:
            row.status, row.acted_at = "NOT_NEEDED", _now()
        else:
            row.parent_analysis_id = newest.id
            db.execute(update(Notification).where(Notification.candidate_id == row.id).values(analysis_id=newest.id))
        db.flush()


def mark_reanalysis_completed(db: Session, analysis: Analysis) -> bool:
    done = _close_applied_changes(db, analysis)
    if str(analysis.status) == "SUCCEEDED":
        carry_waiting_changes(db, analysis)
    return done


def _close_applied_changes(db: Session, analysis: Analysis) -> bool:
    """Close a linked candidate when its child reaches successful completion.

    A queue recovery path can return a candidate to PENDING while retaining its
    child analysis. If that child is nevertheless delivered and completes, the
    linked child is authoritative and the candidate must be reconciled too.
    """
    candidates = list(db.scalars(
        select(ReanalysisCandidate).where(
            ReanalysisCandidate.child_analysis_id == analysis.id,
            ReanalysisCandidate.status.in_(("PENDING", "STARTED")),
        )
    ))
    if analysis.parent_analysis_id is not None:
        # Every change that was already waiting for the same analysis was applied by this run too, when the run
        # started at or before the step the change affects.
        for waiting in db.scalars(select(ReanalysisCandidate).where(
                ReanalysisCandidate.parent_analysis_id == analysis.parent_analysis_id,
                ReanalysisCandidate.child_analysis_id.is_(None), ReanalysisCandidate.status == "PENDING")):
            if applies_too(analysis, waiting, read=read_anyway(db, analysis, waiting)):
                waiting.child_analysis_id = analysis.id
                candidates.append(waiting)
    else:
        # The link to a child is kept for reanalyses only; the audit entry below names the run.
        candidates += [waiting for waiting in db.scalars(select(ReanalysisCandidate).where(
            ReanalysisCandidate.case_id == analysis.case_id, ReanalysisCandidate.child_analysis_id.is_(None),
            ReanalysisCandidate.status == "PENDING")) if fresh_run_applies(
                analysis, waiting, db.get(Analysis, waiting.parent_analysis_id), read=read_anyway(db, analysis, waiting))]
    if not candidates:
        return False
    for candidate in candidates:
        previous_status = candidate.status
        candidate.status = "COMPLETED"
        candidate.acted_at = candidate.acted_at or _now()
        db.add(candidate)
        AuditService(db).record(
            event_type="REANALYSIS_COMPLETED",
            case_id=analysis.case_id,
            analysis_id=analysis.id,
            actor_type="SYSTEM",
            actor_id="reanalysis",
            subject_type="REANALYSIS_CANDIDATE",
            subject_id=str(candidate.id),
            operation="COMPLETE_REANALYSIS",
            payload={
                "candidate_id": str(candidate.id),
                "parent_analysis_id": str(candidate.parent_analysis_id),
                "child_analysis_id": str(analysis.id),
                "previous_status": previous_status,
            },
        )
    return True


def snapshot_analysis_resources(db: Session, analysis: Analysis, *, commit: bool = True) -> int:
    """Persist the exact external resource identities observed by a completed analysis."""
    case = db.get(Case, analysis.case_id)
    if case is None:
        raise ValueError("Analysis resource provenance references a missing case")

    def resolve_resource(resource_id, *, source: str) -> Resource | None:
        if resource_id is None:
            return None
        resource = db.get(Resource, resource_id)
        if resource is None:
            raise ValueError(f"{source} references a missing resource")
        if resource.organization_id not in {None, case.organization_id}:
            raise ValueError(f"{source} references a resource outside the analysis organization")
        return resource

    existing_rows = db.scalars(
        select(AnalysisResourceSnapshot).where(
            AnalysisResourceSnapshot.analysis_id == analysis.id
        )
    ).all()
    if existing_rows:
        for snapshot in existing_rows:
            resolve_resource(
                snapshot.resource_id,
                source="Existing analysis resource snapshot",
            )
        return len(existing_rows)

    count = 0

    def already_snapshotted(seen, *, key, identity, source: str) -> bool:
        previous_identity = seen.get(key)
        if previous_identity is None:
            seen[key] = identity
            return False
        if previous_identity != identity:
            raise ValueError(
                f"{source} rows resolve to conflicting resources for the same snapshot identity"
            )
        return True

    reference_resource_id = (analysis.configuration or {}).get("reference_resource_id")
    if reference_resource_id:
        try:
            parsed_reference_resource_id = UUID(str(reference_resource_id))
        except (TypeError, ValueError) as exc:
            raise ValueError("Analysis reference resource ID is invalid") from exc
        resource = resolve_resource(
            parsed_reference_resource_id,
            source="Analysis reference configuration",
        )
        if resource:
            db.add(AnalysisResourceSnapshot(
                id=uuid4(), analysis_id=analysis.id, resource_id=resource.id,
                resource_kind="REFERENCE", resource_name=resource.name,
                provider=resource.provider, version=resource.version,
                checksum=resource.checksum, genome_build=resource.genome_build,
                metadata_json={"resource_type": resource.resource_type},
            ))
            count += 1

    resource_ids = db.scalars(
        select(PopulationObservation.resource_id)
        .where(PopulationObservation.analysis_id == analysis.id)
        .distinct()
    ).all()
    for rid in resource_ids:
        resource = resolve_resource(rid, source="Population observation")
        if resource:
            db.add(AnalysisResourceSnapshot(
                id=uuid4(), analysis_id=analysis.id, resource_id=resource.id,
                resource_kind="POPULATION", resource_name=resource.name,
                provider=resource.provider, version=resource.version,
                checksum=resource.checksum, genome_build=resource.genome_build,
                metadata_json={"resource_type": resource.resource_type},
            ))
            count += 1

    # The distinct sources only: a genome has five million annotations from the same few.
    annotations = db.execute(
        select(Annotation.resource_id, Annotation.resource_name, Annotation.provider_name,
               Annotation.provider_version, Annotation.resource_version)
        .where(Annotation.analysis_id == analysis.id).distinct()
    ).all()
    seen = {}
    for row in annotations:
        registered_resource = resolve_resource(
            row.resource_id,
            source="Annotation",
        )
        resource_name = registered_resource.name if registered_resource else (row.resource_name or row.provider_name)
        provider = registered_resource.provider if registered_resource else row.provider_name
        version = row.resource_version or (registered_resource.version if registered_resource else None) or row.provider_version
        checksum = registered_resource.checksum if registered_resource else None
        key = ("ANNOTATION", resource_name, version, checksum)
        identity = (registered_resource.id if registered_resource else None, provider)
        if already_snapshotted(seen, key=key, identity=identity, source="Annotation"):
            continue
        db.add(AnalysisResourceSnapshot(
            id=uuid4(), analysis_id=analysis.id,
            resource_id=registered_resource.id if registered_resource else None,
            resource_kind="ANNOTATION",
            resource_name=resource_name,
            provider=provider,
            version=version,
            checksum=checksum,
            genome_build=analysis.reference_build,
            metadata_json={
                "provider_version": row.provider_version,
                "observed_resource_version": row.resource_version,
                "registered_resource_version": registered_resource.version if registered_resource else None,
            },
        ))
        count += 1

    evidence = db.scalars(select(Evidence).where(Evidence.analysis_id == analysis.id)).all()
    seen = {}
    for row in evidence:
        if not row.source_name:
            continue
        registered_resource = resolve_resource(
            row.resource_id,
            source="Evidence",
        )
        resource_name = registered_resource.name if registered_resource else row.source_name
        provider = registered_resource.provider if registered_resource else None
        version = row.source_version or (registered_resource.version if registered_resource else None)
        checksum = registered_resource.checksum if registered_resource else None
        key = ("EVIDENCE", resource_name, version, checksum)
        identity = (registered_resource.id if registered_resource else None, provider)
        if already_snapshotted(seen, key=key, identity=identity, source="Evidence"):
            continue
        db.add(AnalysisResourceSnapshot(
            id=uuid4(), analysis_id=analysis.id,
            resource_id=registered_resource.id if registered_resource else None,
            resource_kind="EVIDENCE",
            resource_name=resource_name,
            provider=provider,
            version=version,
            checksum=checksum,
            genome_build=analysis.reference_build,
            metadata_json={
                "source_version": row.source_version,
                "registered_resource_version": registered_resource.version if registered_resource else None,
            },
        ))
        count += 1

    assessments = db.scalars(select(ACMGAssessment).where(ACMGAssessment.analysis_id == analysis.id)).all()
    seen = set()
    for row in assessments:
        if not row.specification_id:
            continue
        key = ("ACMG_RULE", row.specification_id, row.specification_version)
        if key in seen:
            continue
        seen.add(key)
        specification_version = row.specification_version or row.framework_version
        registered_resource = db.scalar(
            select(Resource).where(
                Resource.name == row.specification_id,
                Resource.version == specification_version,
                Resource.provider == row.specification_provider,
                or_(
                    Resource.organization_id.is_(None),
                    Resource.organization_id == case.organization_id,
                ),
            ).limit(1)
        )
        db.add(AnalysisResourceSnapshot(
            id=uuid4(), analysis_id=analysis.id,
            resource_id=registered_resource.id if registered_resource else None,
            resource_kind="ACMG_RULE",
            resource_name=registered_resource.name if registered_resource else row.specification_id,
            provider=registered_resource.provider if registered_resource else row.specification_provider,
            version=specification_version,
            checksum=registered_resource.checksum if registered_resource else None,
            genome_build=analysis.reference_build,
            metadata_json={
                "framework_name": row.framework_name,
                "framework_version": row.framework_version,
                "registered_resource_version": registered_resource.version if registered_resource else None,
            },
        ))
        count += 1

    if commit:
        db.commit()
    return count


def _change_fingerprint(*, organization_id: UUID, trigger_type: str, resource_kind: str, resource_name: str, new_version: str | None, new_checksum: str | None) -> str:
    material = "\x1f".join([str(organization_id), trigger_type, resource_kind, resource_name, new_version or "", new_checksum or ""])
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def create_change_event(db: Session, *, organization_id: UUID, trigger_type: str, resource_kind: str, resource_name: str, new_version: str | None, new_checksum: str | None, previous_version: str | None = None, previous_checksum: str | None = None, resource_id: UUID | None = None) -> ReanalysisChangeEvent:
    fingerprint = _change_fingerprint(organization_id=organization_id, trigger_type=trigger_type, resource_kind=resource_kind, resource_name=resource_name, new_version=new_version, new_checksum=new_checksum)
    existing = db.scalar(select(ReanalysisChangeEvent).where(ReanalysisChangeEvent.change_fingerprint == fingerprint))
    if existing:
        return existing
    event = ReanalysisChangeEvent(id=uuid4(), change_fingerprint=fingerprint, organization_id=organization_id, resource_id=resource_id, trigger_type=trigger_type, resource_kind=resource_kind, resource_name=resource_name, previous_version=previous_version, new_version=new_version, previous_checksum=previous_checksum, new_checksum=new_checksum, metadata_json={})
    try:
        with db.begin_nested():
            db.add(event)
            db.flush()
    except IntegrityError:
        existing = db.scalar(select(ReanalysisChangeEvent).where(ReanalysisChangeEvent.change_fingerprint == fingerprint))
        if existing is None:
            raise
        return existing
    return event


def _content(contract: dict | None, checksum: str | None) -> tuple:
    """What a release contains: its file and every score or table file read with it, wherever they are stored."""
    found: set[str] = set()

    def collect(value) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if isinstance(item, str) and (key.endswith("sha256")) and key != "cache_manifest_sha256":
                    found.add(item.lower())
                elif key == "files_sha256" and isinstance(item, dict):
                    found.update(str(v).lower() for v in item.values())
                else:
                    collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)

    collect((contract or {}).get("toolchain"))
    return str(checksum or "").lower(), tuple(sorted(found - {str(checksum or "").lower()}))


def _superseded_analysis_ids(db: Session, organization_id: UUID) -> set[UUID]:
    """Analyses that a finished reanalysis has replaced: only the newest one of a case is worth repeating."""
    child, parent = aliased(Analysis), aliased(Analysis)
    replaced = set(db.scalars(select(parent.id).join(child, child.parent_analysis_id == parent.id).join(Case, Case.id == parent.case_id)
                              .where(Case.organization_id == organization_id, child.status == "SUCCEEDED")))
    # Started anew from the same file and sample, without a link to the one before: that one is replaced as well.
    seen = set()
    for row in db.execute(select(Analysis.id, Analysis.case_id, Analysis.configuration["input_artifact_id"].as_string(),
                                 Analysis.configuration["vcf_sample_name"].as_string()).join(Case, Case.id == Analysis.case_id).where(
            Case.organization_id == organization_id, Analysis.status == "SUCCEEDED").order_by(Analysis.created_at.desc())):
        if row[2] is None:
            continue
        if tuple(row[1:]) in seen:
            replaced.add(row[0])
        seen.add(tuple(row[1:]))
    return replaced


@dataclass(frozen=True)
class _Affected:
    analysis_id: UUID
    version: str | None
    checksum: str | None
    added: bool = False


def _affected_by_release(db: Session, organization_id: UUID, resource: Resource, trigger_type: str) -> tuple[list[_Affected], set[UUID]]:
    """Finished analyses whose recorded resource plan used another release of this source, or did not have the source.

    The plan names the exact registered releases of a run, so a source is recognized by its publisher and not by the
    name the laboratory gave it. Returns the affected analyses and every analysis that has such a record.
    """
    planned: set[UUID] = set()
    affected: list[_Affected] = []
    new_content = _content((resource.metadata_json or {}).get("execution"), resource.checksum)
    rows = db.execute(select(Analysis.id, Analysis.configuration, Analysis.reference_build).join(Case, Case.id == Analysis.case_id).where(
        Case.organization_id == organization_id, Analysis.status == "SUCCEEDED"))
    for analysis_id, configuration, build in rows:
        selected = ((configuration or {}).get("resource_plan") or {}).get("selected")
        if not selected:
            continue
        planned.add(analysis_id)
        if resource.genome_build and build and resource.genome_build != build:
            continue
        used = [i for i in selected if str(i.get("provider") or "").casefold() == str(resource.provider or "").casefold()]
        if any(str(i.get("resource_id")) == str(resource.id) for i in used):
            continue
        if used:
            old = used[0]
            contract = (old.get("execution") or {}).get("execution_contract")
            if _content(contract, old.get("checksum")) != new_content:
                affected.append(_Affected(analysis_id, old.get("version"), old.get("checksum")))
        elif trigger_type in {"EVIDENCE_UPDATE", "POPULATION_UPDATE"}:
            affected.append(_Affected(analysis_id, None, None, added=True))
    return affected, planned


def detect_change(db: Session, *, organization_id: UUID, trigger_type: str, resource_kind: str, resource_name: str, new_version: str | None, new_checksum: str | None, resource_id: UUID | None = None, commit: bool = True) -> list[ReanalysisCandidate]:
    changed_resource = None
    affected: list[_Affected] = []
    planned: set[UUID] = set()
    # The registry says ANNOTATION_ENGINE where a snapshot says ANNOTATION: both are the same kind of change.
    kinds = {resource_kind, *(k for k, trigger in RESOURCE_TRIGGER_TYPE.items() if resource_id is not None and trigger == trigger_type)}
    if resource_id is not None:
        changed_resource = db.get(Resource, resource_id)
        if changed_resource is None or changed_resource.organization_id not in {None, organization_id}:
            return []
        if (changed_resource.metadata_json or {}).get("selection_mode") == "PER_GENE_VALIDATED_SPECIFICATIONS":
            return []  # the rule sets are compared one by one (acmg/rule_change.py); this file only lists them
        affected, planned = _affected_by_release(db, organization_id, changed_resource, trigger_type)
    statement = (
        select(AnalysisResourceSnapshot)
        .join(Analysis, Analysis.id == AnalysisResourceSnapshot.analysis_id)
        .join(Case, Case.id == Analysis.case_id)
        .where(
            Case.organization_id == organization_id,
            Analysis.status == "SUCCEEDED",
            AnalysisResourceSnapshot.resource_kind.in_(kinds),
            AnalysisResourceSnapshot.resource_name == resource_name,
        )
    )
    if changed_resource is not None:
        snapshot_resource = aliased(Resource)
        same_owner = (snapshot_resource.organization_id.is_(None) if changed_resource.organization_id is None
                      else snapshot_resource.organization_id == organization_id)
        statement = statement.outerjoin(
            snapshot_resource, snapshot_resource.id == AnalysisResourceSnapshot.resource_id
        ).where(or_(
            and_(same_owner, snapshot_resource.provider == changed_resource.provider),
            and_(AnalysisResourceSnapshot.resource_id.is_(None), AnalysisResourceSnapshot.provider == changed_resource.provider),
        ))
    affected += [_Affected(row.analysis_id, row.version, row.checksum) for row in db.scalars(statement)
                 if row.analysis_id not in planned and (row.version, row.checksum) != (new_version, new_checksum)]
    superseded = _superseded_analysis_ids(db, organization_id) if affected else set()
    candidates: list[ReanalysisCandidate] = []
    notification_recipients: dict[UUID, set[UUID]] = {}
    for snapshot in affected:
        if snapshot.analysis_id in superseded:
            continue
        event = create_change_event(db, organization_id=organization_id, trigger_type=trigger_type, resource_kind=resource_kind, resource_name=resource_name, new_version=new_version, new_checksum=new_checksum, previous_version=snapshot.version, previous_checksum=snapshot.checksum, resource_id=resource_id)
        parent = db.get(Analysis, snapshot.analysis_id)
        if not parent:
            continue
        candidate = db.scalar(select(ReanalysisCandidate).where(ReanalysisCandidate.parent_analysis_id == parent.id, ReanalysisCandidate.change_event_id == event.id))
        if candidate:
            continue
        candidate = ReanalysisCandidate(id=uuid4(), organization_id=organization_id, case_id=parent.case_id, parent_analysis_id=parent.id, change_event_id=event.id, trigger_type=trigger_type, earliest_affected_step=affected_step_for_trigger(trigger_type), reason=(
            f"{resource_name} {new_version or ''} was not installed when this case was analyzed." if snapshot.added else
            f"The laboratory changed numbers of {resource_name} {new_version} after this case was analyzed." if new_version and snapshot.version == new_version else
            f"This case was analyzed with {resource_name} {snapshot.version or '(no version)'}; {new_version or 'another release'} is in use now."), status="PENDING")
        created_candidate = False
        try:
            with db.begin_nested():
                db.add(candidate)
                db.flush()
            created_candidate = True
        except IntegrityError:
            candidate = db.scalar(select(ReanalysisCandidate).where(ReanalysisCandidate.parent_analysis_id == parent.id, ReanalysisCandidate.change_event_id == event.id))
            if candidate is None:
                raise
        if created_candidate and is_comparable(changed_resource):
            candidates.append(candidate)     # announced after the comparison (release_changes.compare_waiting), and only when something changed
        elif created_candidate:
            if parent.case_id not in notification_recipients:
                notification_recipients[parent.case_id] = case_read_recipient_user_ids(
                    db,
                    case_id=parent.case_id,
                    organization_id=organization_id,
                )
            users = notification_recipients[parent.case_id]
            for user_id in users:
                db.add(Notification(id=uuid4(), organization_id=organization_id, user_id=user_id, notification_type="REANALYSIS_CANDIDATE", status="UNREAD", title="Case reanalysis may be required", body=candidate.reason, case_id=parent.case_id, analysis_id=parent.id, candidate_id=candidate.id, metadata_json={"trigger_type": trigger_type, "resource_kind": resource_kind, "resource_name": resource_name, "previous_version": snapshot.version, "new_version": new_version, "earliest_affected_step": candidate.earliest_affected_step}))
            candidates.append(candidate)
    if commit:
        db.commit()
    return candidates


def _copy_table(db: Session, model, parent_id: UUID, child_id: UUID, remember: set[str] = frozenset()) -> dict[str, str]:
    """Copy one result table of an analysis in bounded chunks; returns {old id: new id} for ``remember``.

    A genome has millions of rows: they are never held together, and the JSON columns are not decoded.
    """
    from sqlalchemy import JSON, Text, cast

    from backend.app.infrastructure.db.bulk import JsonText, bulk_insert

    columns = [c for c in model.__table__.columns if c.name not in {"analysis_id", "created_at"}]
    json_names = {c.name for c in columns if isinstance(c.type, JSON)}
    remembered: dict[str, str] = {}
    query = select(*[(cast(c, Text) if c.name in json_names else c).label(c.name) for c in columns]).where(
        model.__table__.c.analysis_id == parent_id).execution_options(yield_per=2000)
    for found in db.execute(query).mappings().partitions():
        created, rows = datetime.now(timezone.utc), []
        for source in found:
            row = {name: JsonText(value) if name in json_names and value is not None else value
                   for name, value in source.items()}
            row.update(id=uuid4(), analysis_id=child_id)
            if "created_at" in model.__table__.columns:
                row["created_at"] = created
            if str(source["id"]) in remember:
                remembered[str(source["id"])] = str(row["id"])
            rows.append(row)
        bulk_insert(db, model, rows)
    return remembered


def _copy_rows(db: Session, parent_id: UUID, child_id: UUID, earliest: str) -> None:
    start = STEP_ORDER[earliest]
    population_observation_ids: dict[str, str] = {}
    segregation_observation_ids: dict[str, str] = {}
    evidence_ids: dict[str, str] = {}
    if start > STEP_ORDER["annotate"]:
        _copy_table(db, Annotation, parent_id, child_id)
    if start > STEP_ORDER["population"]:
        # Only observations an evidence record names need their new id remembered.
        named = {str(i) for ids in db.scalars(select(Evidence.observation_ids).where(
            Evidence.analysis_id == parent_id)) for i in (ids or [])}
        population_observation_ids = _copy_table(db, PopulationObservation, parent_id, child_id, remember=named)
    if start > STEP_ORDER["build_evidence"]:
        from backend.app.acmg.source_assertions import persist_clingen_source_assertions

        for row in db.scalars(
            select(SegregationObservation).where(
                SegregationObservation.analysis_id == parent_id
            )
        ).all():
            metadata = dict(row.metadata_json or {})
            pedigree_snapshot = metadata.get("pedigree_context_snapshot")
            if (
                not isinstance(pedigree_snapshot, dict)
                or pedigree_snapshot.get("schema_version") != 1
            ):
                raise ValueError(
                    "Cannot reuse segregation observations without a valid pedigree context snapshot"
                )
            copied = SegregationObservation(
                id=uuid4(), analysis_id=child_id, variant_id=row.variant_id,
                pedigree_member_id=row.pedigree_member_id, genotype=row.genotype,
                zygosity=row.zygosity, phase=row.phase,
                allele_observed=row.allele_observed,
                phenotype_status=row.phenotype_status, source=row.source,
                notes=row.notes, metadata_json=metadata,
                created_at=row.created_at,
            )
            segregation_observation_ids[str(row.id)] = str(copied.id)
            db.add(copied)

        for row in db.scalars(
            select(InheritanceAssessment).where(
                InheritanceAssessment.analysis_id == parent_id
            )
        ).all():
            db.add(InheritanceAssessment(
                id=uuid4(), analysis_id=child_id, variant_id=row.variant_id,
                model=row.model, status=row.status, score=row.score,
                rationale=row.rationale,
                observation_fingerprint=row.observation_fingerprint,
                reviewer_note=row.reviewer_note, created_by=row.created_by,
                created_at=row.created_at,
            ))

        for row in db.scalars(select(Evidence).where(Evidence.analysis_id == parent_id)).all():
            observation_ids = []
            for observation_id in row.observation_ids or []:
                observation_id = str(observation_id)
                copied_id = population_observation_ids.get(observation_id)
                if copied_id is None:
                    copied_id = segregation_observation_ids.get(observation_id)
                if copied_id is None:
                    raise ValueError(
                        "Reused evidence references an observation outside its parent analysis"
                    )
                observation_ids.append(copied_id)
            try:
                fingerprint_observation_ids = tuple(UUID(value) for value in observation_ids)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    "Reused evidence contains an invalid observation identifier"
                ) from exc
            copied = Evidence(
                id=uuid4(), variant_id=row.variant_id, analysis_id=child_id,
                evidence_type=row.evidence_type, statement=row.statement,
                direction=row.direction, source_name=row.source_name,
                source_version=row.source_version, resource_id=row.resource_id,
                source_record_id=row.source_record_id,
                request_fingerprint=row.request_fingerprint,
                response_sha256=row.response_sha256,
                request_metadata=dict(row.request_metadata or {}),
                observed_at=row.observed_at, observation_ids=observation_ids,
                payload=row.payload, created_by_type=row.created_by_type,
                created_by_id=row.created_by_id,
                evidence_fingerprint=evidence_fingerprint(
                    variant_id=row.variant_id,
                    analysis_id=child_id,
                    evidence_type=row.evidence_type,
                    statement=row.statement,
                    direction=row.direction,
                    source_name=row.source_name,
                    source_version=row.source_version,
                    observation_ids=fingerprint_observation_ids,
                    payload=row.payload,
                    resource_id=row.resource_id,
                    source_record_id=row.source_record_id,
                    request_fingerprint=row.request_fingerprint,
                    response_sha256=row.response_sha256,
                ),
            )
            evidence_ids[str(row.id)] = str(copied.id)
            db.add(copied)
            persist_clingen_source_assertions(db, evidence=copied)
    if start > STEP_ORDER["acmg_assessment"]:
        for row in db.scalars(select(ACMGAssessment).where(ACMGAssessment.analysis_id == parent_id)).all():
            automated_assessment = dict(row.automated_assessment or {})
            source_evidence_ids = automated_assessment.get("evidence_ids")
            if source_evidence_ids is not None:
                if not isinstance(source_evidence_ids, list):
                    raise ValueError(
                        "Reused ACMG assessment evidence_ids must be a list"
                    )
                try:
                    automated_assessment["evidence_ids"] = [
                        evidence_ids[str(evidence_id)]
                        for evidence_id in source_evidence_ids
                    ]
                except KeyError as exc:
                    raise ValueError(
                        "Reused ACMG assessment references evidence outside its parent analysis"
                    ) from exc
            db.add(ACMGAssessment(id=uuid4(), variant_id=row.variant_id, analysis_id=child_id, framework_name=row.framework_name, framework_version=row.framework_version, specification_provider=row.specification_provider, specification_id=row.specification_id, specification_version=row.specification_version, criterion=row.criterion, automated_assessment=automated_assessment, reviewed_assessment=None, final_assessment=None, state="DRAFT", review_version=0))
    db.flush()


def _given_up(db: Session, child: Analysis, change_event_id: UUID | None) -> bool:
    """A canceled reanalysis, or one that failed with older data than the change now asked for, must not block the next one."""
    if str(child.status) == "CANCELLED":
        return True
    return str(child.status) == "FAILED" and change_event_id is not None and db.scalar(select(ReanalysisCandidate.id).where(
        ReanalysisCandidate.child_analysis_id == child.id, ReanalysisCandidate.change_event_id == change_event_id)) is None


def create_reanalysis(db: Session, *, parent: Analysis, trigger_type: str, requested_by: UUID, reason: str, change_event_id: UUID | None = None, affected_step: str | None = None) -> tuple[Analysis, ReanalysisCandidate | None]:
    if parent.status != "SUCCEEDED":
        raise ValueError("Only a successfully completed analysis can be reanalyzed.")
    earliest = affected_step or affected_step_for_trigger(trigger_type)
    profile_bound = bool((parent.configuration or {}).get("resource_profile_id"))
    execution_start_step, forced_replay_reason = _effective_reanalysis_start_step(
        db, parent, earliest, profile_bound=profile_bound
    )
    duplicate = db.scalar(select(Analysis).where(Analysis.case_id == parent.case_id, Analysis.parent_analysis_id == parent.id)
                          .order_by(Analysis.analysis_version.desc()).limit(1))
    if duplicate is not None and _given_up(db, duplicate, change_event_id):
        duplicate = None
    # A canceled analysis keeps its number, so the next one is counted from the newest analysis of the case.
    next_version = 1 + max(parent.analysis_version or 1, db.scalar(select(func.max(Analysis.analysis_version)).where(
        Analysis.case_id == parent.case_id)) or 0)
    if duplicate:
        candidate = db.scalar(select(ReanalysisCandidate).where(ReanalysisCandidate.child_analysis_id == duplicate.id)) if change_event_id else None
        return duplicate, candidate
    case = db.get(Case, parent.case_id)
    child_configuration = dict(parent.configuration or {})
    child_configuration.pop("capacity_preflight", None)      # the free space of that day; it was shown as if measured now
    if STEP_ORDER[execution_start_step] <= STEP_ORDER["build_evidence"]:      # the variants to interpret are chosen again
        child_configuration["interpretation_panel"] = interpretation_panel(db, parent.case_id)
    child_configuration["reanalysis"] = {
        "parent_analysis_id": str(parent.id),
        "trigger_type": trigger_type,
        "reason": reason,
        "earliest_affected_step": earliest,
        "execution_start_step": execution_start_step,
        "reuse_through_step": _previous_step(execution_start_step),
        "resource_plan_policy": "FULL_REPLAY_FROM_NORMALIZATION" if profile_bound else "INCREMENTAL_REUSE",
        **({"forced_replay_reason": forced_replay_reason} if forced_replay_reason else {}),
    }
    child = Analysis(id=uuid4(), case_id=parent.case_id, parent_analysis_id=parent.id, assay_id=parent.assay_id, analysis_type=parent.analysis_type, workflow_id=parent.workflow_id, workflow_version=parent.workflow_version, status="CREATED", queue_task_id=None, reference_build=parent.reference_build, configuration=child_configuration, started_at=None, completed_at=None, created_by=requested_by, analysis_version=next_version, toolchain_profile_id=parent.toolchain_profile_id, toolchain_bcftools_version=parent.toolchain_bcftools_version, toolchain_htslib_version=parent.toolchain_htslib_version, toolchain_queue=parent.toolchain_queue, toolchain_snapshot=dict(parent.toolchain_snapshot or {}))
    try:
        with db.begin_nested():
            db.add(child)
            db.flush()
            _copy_rows(db, parent.id, child.id, execution_start_step)
            candidate = None
            if change_event_id:
                candidate = db.scalar(select(ReanalysisCandidate).where(ReanalysisCandidate.parent_analysis_id == parent.id, ReanalysisCandidate.change_event_id == change_event_id))
                if candidate:
                    candidate.child_analysis_id = child.id
                    candidate.status = "STARTED"
                    candidate.acted_at = _now()
            from backend.app.application.entitlements import consume_analysis_quota
            consume_analysis_quota(db, case.organization_id, commit=False)
            AuditService(db).record(event_type="REANALYSIS_REQUESTED", case_id=parent.case_id, analysis_id=child.id, actor_type="USER", actor_id=str(requested_by), subject_type="ANALYSIS", subject_id=str(child.id), operation="CREATE_REANALYSIS", before_state={"parent_analysis_id": str(parent.id), "parent_status": str(parent.status), "parent_analysis_version": parent.analysis_version}, after_state={"child_analysis_id": str(child.id), "child_status": str(child.status), "child_analysis_version": child.analysis_version, "trigger_type": trigger_type, "earliest_affected_step": earliest, "execution_start_step": execution_start_step, "forced_replay_reason": forced_replay_reason}, reason=reason, workflow={"workflow_id": child.workflow_id, "workflow_version": child.workflow_version, "reuse_through_step": _previous_step(execution_start_step)}, payload={"parent_analysis_id": str(parent.id), "child_analysis_id": str(child.id), "analysis_version": child.analysis_version, "trigger_type": trigger_type, "change_event_id": str(change_event_id) if change_event_id else None})
    except IntegrityError:
        duplicate = db.scalar(select(Analysis).where(Analysis.case_id == parent.case_id, Analysis.parent_analysis_id == parent.id, Analysis.analysis_version == next_version))
        if duplicate is None:
            raise
        candidate = db.scalar(select(ReanalysisCandidate).where(ReanalysisCandidate.parent_analysis_id == parent.id, ReanalysisCandidate.change_event_id == change_event_id)) if change_event_id else None
        return duplicate, candidate
    db.commit()
    return child, candidate


def _previous_step(step: str) -> str | None:
    order = STEP_ORDER[step]
    previous = [name for name, value in STEP_ORDER.items() if value < order]
    return max(previous, key=lambda name: STEP_ORDER[name], default=None)


# Every registered resource type maps to the earliest workflow step its update affects. The
# registry's own type names (ANNOTATION_ENGINE, ACMG_RULE_SPECIFICATION, GENE_DISEASE, ...) were
# missing, so a new VEP release, ClinGen specification, OMIM or HGMD release, or reference
# package never raised a reanalysis candidate.
RESOURCE_TRIGGER_TYPE = {
    "REFERENCE": "REFERENCE_UPDATE", "REFERENCE_PACKAGE": "REFERENCE_UPDATE",
    "POPULATION": "POPULATION_UPDATE", "POPULATION_SECONDARY": "POPULATION_UPDATE",
    "ANNOTATION": "ANNOTATION_UPDATE", "ANNOTATION_ENGINE": "ANNOTATION_UPDATE", "ANNOTATION_CACHE": "ANNOTATION_UPDATE",
    "COMPUTATIONAL_PREDICTOR": "ANNOTATION_UPDATE", "SPLICING_PREDICTOR": "ANNOTATION_UPDATE",
    "EVIDENCE": "EVIDENCE_UPDATE", "CLINICAL_DATABASE": "EVIDENCE_UPDATE", "GENE_DISEASE": "EVIDENCE_UPDATE",
    "LITERATURE_VARIANT_DATABASE": "EVIDENCE_UPDATE", "INTERNAL_LAB_EVIDENCE": "EVIDENCE_UPDATE",
    "FUNCTIONAL_EVIDENCE": "EVIDENCE_UPDATE", "DOSAGE_SENSITIVITY": "EVIDENCE_UPDATE",
    "PHENOTYPE_ONTOLOGY": "PHENOTYPE_UPDATE", "DISEASE_PHENOTYPE_ASSOCIATION": "PHENOTYPE_UPDATE",
    "ACMG_RULE": "ACMG_RULE_UPDATE", "ACMG_RULE_SPECIFICATION": "ACMG_RULE_UPDATE",
}


def scan_active_resources_for_reanalysis(
    db: Session, *, organization_id: UUID | None = None
) -> int:
    """Create candidates for active resource changes.

    The daily system scan is global. A scan requested by a laboratory resource
    activation is scoped to that organization, including shared resources used
    by its analyses, so a tenant action cannot create another lab's candidates.
    """
    requested_organization_id = organization_id
    resource_query = select(Resource).where(Resource.status == "ACTIVE")
    if requested_organization_id is not None:
        resource_query = resource_query.where(
            or_(
                Resource.organization_id.is_(None),
                Resource.organization_id == requested_organization_id,
            )
        )
    resources = db.scalars(
        resource_query.order_by(Resource.name, Resource.version)
    ).all()
    total_candidates = 0
    for resource in resources:
        trigger_type = RESOURCE_TRIGGER_TYPE.get(str(resource.resource_type).upper())
        if trigger_type is None:
            continue
        if resource.organization_id is not None:
            organization_ids = [resource.organization_id]
        elif requested_organization_id is not None:
            organization_ids = [requested_organization_id]
        else:
            organization_ids = db.scalars(
                select(Case.organization_id).join(Analysis, Analysis.case_id == Case.id)
                .where(Analysis.status == "SUCCEEDED").distinct().order_by(Case.organization_id)
            ).all()
        for candidate_organization_id in organization_ids:
            candidates = detect_change(db, organization_id=candidate_organization_id, trigger_type=trigger_type, resource_kind=str(resource.resource_type).upper(), resource_name=resource.name, new_version=resource.version, new_checksum=resource.checksum, resource_id=resource.id)
            total_candidates += len(candidates)
    return total_candidates


def compare_new_releases(db: Session, *, seconds: float = 1500.0) -> bool:
    """Say for every waiting case whether the new release changes something for its patient. False: more is left to do."""
    import time

    from backend.app.domain.release_changes import compare_waiting

    until = time.monotonic() + seconds
    waiting = select(ReanalysisChangeEvent.resource_id).join(ReanalysisCandidate, ReanalysisCandidate.change_event_id == ReanalysisChangeEvent.id).where(
        ReanalysisCandidate.status == "PENDING", ReanalysisCandidate.changed_variants.is_(None), ReanalysisCandidate.changes.is_(None))
    for resource in db.scalars(select(Resource).where(Resource.status == "ACTIVE", Resource.id.in_(waiting)).order_by(Resource.name, Resource.version)).all():
        if is_comparable(resource) and not compare_waiting(db, resource, until=until):
            return False
    return True
