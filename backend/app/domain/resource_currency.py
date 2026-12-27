"""Tell the laboratory when an active resource is older than its publisher's release cycle.

Analyses are always pinned to the exact qualified resource version they ran with, so a newer
upstream release never changes a completed analysis. Laboratories still need to know when their
active version falls behind the publisher; this monitor raises a notification (once per resource
and cycle) so the bioinformatician registers the new release through the normal
register -> stage -> qualify -> approve -> activate path, which then raises reanalysis candidates.

Release cycles are the publishers' stated or observed practice; gnomAD and reference assemblies
have no fixed cycle and are not monitored here (their new releases arrive through discovery).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select

RELEASE_CYCLES: dict[str, tuple[int, str]] = {
    "NCBI CLINVAR": (31, "ClinVar publishes a full VCV XML release monthly."),
    "CLINVAR": (31, "ClinVar publishes a full VCV XML release monthly."),
    "OMIM": (31, "OMIM is updated continuously; laboratories usually refresh genemap2.txt monthly."),
    "HGMD": (92, "HGMD Professional releases quarterly."),
    "VEP": (183, "Ensembl releases two to three times a year; the cache must match the VEP release."),
    "CLINGEN": (31, "ClinGen CSpec specifications are revised continuously."),
    "CLINGEN GENE-DISEASE VALIDITY": (31, "ClinGen gene-disease curations are published continuously."),
    "CLINGEN VARIANT PATHOGENICITY": (31, "ClinGen expert-panel assertions are published continuously."),
    "HPO": (62, "The Human Phenotype Ontology releases roughly every one to two months."),
    "CLINGEN_DOSAGE": (31, "ClinGen updates the dosage curation lists daily."),
    "HPOA": (62, "HPO annotations follow the ontology releases."),
}
NOTIFY_ROLES = frozenset({"organization_admin", "lab_director", "bioinformatician"})


def stale_resources(db, *, now: datetime | None = None) -> list[tuple]:
    from backend.app.infrastructure.db.models import Resource

    now = now or datetime.now(timezone.utc)
    out = []
    for resource in db.scalars(select(Resource).where(Resource.status == "ACTIVE")).all():
        cycle = RELEASE_CYCLES.get(str(resource.provider or "").strip().upper())
        activated = resource.created_at  # registration of this release version
        if cycle is None or activated is None or resource.organization_id is None:
            continue
        if activated.tzinfo is None:
            activated = activated.replace(tzinfo=timezone.utc)
        age = (now - activated).days
        if age > cycle[0]:
            out.append((resource, age, cycle))
    return out


def notify_stale_resources(db, *, now: datetime | None = None) -> int:
    """One notification per stale resource version and release cycle, to the resource stewards."""
    from backend.app.infrastructure.db.models import Notification, OrganizationMembership, User

    now = now or datetime.now(timezone.utc)
    sent = 0
    for resource, age, (days, note) in stale_resources(db, now=now):
        cycle_index = age // days
        key = f"{resource.id}:{resource.version}:{cycle_index}"
        already = db.scalar(select(Notification.id).where(
            Notification.organization_id == resource.organization_id,
            Notification.notification_type == "RESOURCE_UPDATE_DUE",
            Notification.metadata_json["currency_key"].as_string() == key,
        ).limit(1))
        if already:
            continue
        members = db.execute(select(OrganizationMembership, User).join(User, User.id == OrganizationMembership.user_id)
                             .where(OrganizationMembership.organization_id == resource.organization_id,
                                    OrganizationMembership.status == "ACTIVE",
                                    OrganizationMembership.role.in_(NOTIFY_ROLES))).all()
        for _membership, user in members:
            db.add(Notification(
                id=uuid4(), organization_id=resource.organization_id, user_id=user.id,
                notification_type="RESOURCE_UPDATE_DUE",
                title=f"{resource.name} {resource.version}: a newer release is likely available",
                body=(f"The active version was activated {age} days ago. {note} Register the new release "
                      "and qualify it; completed analyses stay on the version they used, and activation "
                      "raises reanalysis candidates."),
                metadata_json={"currency_key": key, "resource_id": str(resource.id), "age_days": age,
                               "release_cycle_days": days},
            ))
            sent += 1
    db.commit()
    return sent
