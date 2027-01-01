"""All released ClinGen expert-panel rule sets in one step: from the ClinGen registry, or from a copy for servers without internet.

A rule set is imported as it was published and is not used until the laboratory director approves it. A version that
is already present is never changed. A newer version keeps the laboratory's settings wherever ClinGen's text is the same.
"""
from __future__ import annotations

import gzip
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import select

from backend.app.acmg.clingen_registry import ClinGenSpecificationSnapshot, _version_from_entity, current_state, rules_of_each_gene, snapshot_sequence_variant_interpretation
from backend.app.adapters.clingen.cspec import CSpecClient, CSpecClientError

SCHEMA = "siraloom.clingen-expert-panels.v1"
DELIVERED = Path(__file__).parent / "data" / "clingen-expert-panels.json.gz"
FILE_PATTERN = "clingen-expert-panels*.json.gz"
_TYPE = "SequenceVariantInterpretation"


def _usable(entity: Any) -> bool:
    """Released, not replaced by rule sets of single genes, and with a version."""
    replaced = str(entity.content.get("legacyReplaced")).lower() == "true"
    return (current_state(entity.content) or "").casefold() == "released" and not replaced and bool(_version_from_entity(entity))


def _again(read, *args, **kwargs):
    """The registry sometimes answers with an error; two more tries before it counts."""
    for attempt in range(3):
        try:
            return read(*args, **kwargs)
        except CSpecClientError:
            if attempt == 2:
                raise
            time.sleep(1 + attempt)
    raise AssertionError("unreachable")


def _latest_released(client: CSpecClient, specification_id: str) -> Any | None:
    entity = _again(client.get_entity, _TYPE, specification_id, detail="high")
    state = current_state(entity.content)
    if _usable(entity):
        return entity
    # No state: the general ACMG/AMP 2015 guideline, which is not a rule set of a panel.
    if state in {None, "CSpec Deleted"} or str(entity.content.get("legacyReplaced")).lower() == "true":
        return None
    # The newest version may be a draft; an earlier one can still be the released rule set.
    try:
        listed = client._get(f"/{_TYPE}/id/{specification_id}/version", params={"pg": 1, "pgSize": 50, "detail": "low"}).get("data") or []
    except CSpecClientError:
        return None  # the registry answers "error 500" for a draft that never had a published version
    versions = [str(item.get("@id") or "").rsplit("/", 1)[-1] for item in listed if isinstance(item, dict)]
    for version in [v for v in versions if v and v != _version_from_entity(entity)]:
        earlier = _again(client.get_sequence_variant_interpretation_version, specification_id, version, detail="high")
        if _usable(earlier):
            return earlier
    return None


def fetch(client: CSpecClient | None = None) -> dict[str, Any]:
    """Read every released rule set from the registry. About half a minute."""
    client = client or CSpecClient()
    ids: list[str] = []
    page = 1
    while True:
        batch = client.list_entities(_TYPE, page=page, page_size=250, detail="low")
        ids += [e.ent_id for e in batch]
        if len(batch) < 250:
            break
        page += 1
    unread: list[str] = []

    def one(specification_id: str):
        try:
            return _latest_released(client, specification_id)
        except CSpecClientError:
            unread.append(specification_id)
            return None

    with ThreadPoolExecutor(6) as pool:
        entities = [e for e in pool.map(one, sorted(set(ids))) if e is not None]
    if not entities:
        raise CSpecClientError("The ClinGen registry returned no released rule set")
    return {"schema": SCHEMA, "retrieved_at": datetime.now(UTC).isoformat(timespec="seconds"), "retrieved_from": client.base_url, "not_read": sorted(unread),
            "entities": [e.raw for e in entities]}


def write(document: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(document, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    with path.open("wb") as out, gzip.GzipFile(filename="", fileobj=out, mode="wb", mtime=0, compresslevel=9) as handle:
        handle.write(data)


def read(path: Path) -> dict[str, Any]:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        document = json.load(handle)
    if document.get("schema") != SCHEMA or not isinstance(document.get("entities"), list):
        raise ValueError(f"{path.name} is not a copy of the ClinGen expert-panel rules")
    return document


def newest_copy(folders: list[Path]) -> Path:
    """The delivered copy, or a newer one that the laboratory put in its references folder."""
    found = [DELIVERED]
    for folder in folders:
        if folder.is_dir():
            found += [*folder.glob(FILE_PATTERN), *folder.glob(f"*/{FILE_PATTERN}")]
    best, date = DELIVERED, ""
    for path in found:
        try:
            retrieved = str(read(path)["retrieved_at"])
        except (OSError, ValueError, KeyError):
            continue
        if retrieved > date:
            best, date = path, retrieved
    return best


def snapshots(document: dict[str, Any]) -> list[ClinGenSpecificationSnapshot]:
    out = []
    for raw in (part for entity in document["entities"] for part in rules_of_each_gene(entity)):
        snapshot = snapshot_sequence_variant_interpretation(CSpecClient._parse_entity(raw, fallback_type=_TYPE))
        if snapshot.gene_scope and snapshot.criteria:
            out.append(snapshot)
    return out


def import_all(db, document: dict[str, Any], *, actor: str, origin: str) -> dict[str, int]:
    from backend.app.api.v1.clingen import carry_over_configuration
    from backend.app.infrastructure.audit.service import AuditService
    from backend.app.infrastructure.db.models import ClinGenSpecification

    added = present = completed = 0
    for entity in document["entities"]:
        if len(rules_of_each_gene(entity)) > 1:       # kept by an older SIRALOOM as one rule set with the limits of one gene
            for old in db.scalars(select(ClinGenSpecification).where(ClinGenSpecification.specification_id == str(entity.get("entId")),
                                                                     ClinGenSpecification.validation_status != "SUPERSEDED")):
                old.validated_for_automation, old.validation_status = False, "SUPERSEDED"
                completed += 1
    for snapshot in snapshots(document):
        rows = list(db.scalars(select(ClinGenSpecification).where(ClinGenSpecification.specification_id == snapshot.specification_id)
                               .order_by(ClinGenSpecification.retrieved_at.desc())))
        same = next((r for r in rows if r.version == snapshot.version), None)
        if same is not None:
            present += 1
            stored = snapshot_sequence_variant_interpretation(CSpecClient._parse_entity(same.raw_payload, fallback_type=_TYPE))
            criteria = carry_over_configuration(stored.criteria, same.criteria)
            if criteria != same.criteria:
                # The same publication, read more completely by this SIRALOOM version: the director approves it again.
                same.criteria, same.validated_for_automation, same.validation_status = criteria, False, "UNVALIDATED"
                completed += 1
            continue
        db.add(ClinGenSpecification(
            id=uuid4(), specification_id=snapshot.specification_id, version=snapshot.version, provider=snapshot.provider,
            framework=snapshot.framework, source_iri=snapshot.source_iri, modified_at=snapshot.modified_at,
            gene_scope=list(snapshot.gene_scope), disease_scope=list(snapshot.disease_scope),
            criteria=carry_over_configuration(snapshot.criteria, rows[0].criteria if rows else None), raw_payload=snapshot.raw_entity,
            retrieved_at=datetime.fromisoformat(document["retrieved_at"]), request_metadata={
                "origin": origin, "retrieved_from": document.get("retrieved_from"), "title": (snapshot.raw_entity.get("entContent") or {}).get("title")},
            validated_for_automation=False, validation_status="UNVALIDATED"))
        added += 1
    if added or completed:
        AuditService(db).record(
            event_type="CLINGEN_SPECIFICATIONS_IMPORTED", case_id=None, analysis_id=None, actor_type="HUMAN", actor_id=actor,
            subject_type="CLINGEN_SPECIFICATION", subject_id="expert-panels", operation="IMPORT",
            after_state={"added": added, "already_present": present, "completed": completed, "retrieved_at": document["retrieved_at"], "origin": origin},
            reason="Imported the released ClinGen expert-panel rule sets")
    db.commit()
    return {"added": added, "already_present": present, "completed": completed}
