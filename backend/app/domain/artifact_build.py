"""At intake: a VCF made with GRCh37 becomes a GRCh38 file; the original and the records set aside are kept."""
from __future__ import annotations

from pathlib import Path
from uuid import UUID, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.domain.build_conversion import CHROMOSOMES, ConversionRefused, convert_vcf
from backend.app.domain.reference import FastaReference, ReferenceError
from backend.app.infrastructure.db.models import Artifact, Case, Resource

ORIGINAL = "VCF_ORIGINAL_BUILD"
SET_ASIDE = "VCF_NOT_CONVERTED"


def active_reference(db: Session, organization_id: UUID, build: str) -> Resource | None:
    return db.scalars(select(Resource).where(
        Resource.organization_id == organization_id, Resource.provider == "SIRALOOM_REFERENCE", Resource.status == "ACTIVE",
        Resource.genome_build == build).order_by(Resource.created_at.desc())).first()


def _names(filename: str) -> tuple[str, str]:
    stem = filename
    for ending in (".gz", ".bgz", ".vcf"):
        stem = stem[: -len(ending)] if stem.lower().endswith(ending) else stem
    return f"{stem}.GRCh38.vcf.gz", f"{stem}.not-moved.vcf.gz"


def move_to_grch38(db: Session, case: Case, artifact: Artifact, path: Path, scratch: Path) -> tuple[Path, dict] | None:
    """The moved file and what to record about it; None when this laboratory works with GRCh37 itself."""
    if active_reference(db, case.organization_id, "GRCh37") is not None:
        return None
    resource = active_reference(db, case.organization_id, "GRCh38")
    fasta = str(((resource.metadata_json or {}) if resource else {}).get("fasta_path") or "")
    if not fasta or not Path(fasta).is_file():
        raise ConversionRefused("A GRCh37 file is moved to GRCh38 first, and that needs the GRCh38 reference genome. Install it under Reference data, then upload the file again.")
    moved_name, aside_name = _names(artifact.filename)
    folder = scratch / "conversion"
    folder.mkdir()
    moved, aside = folder / moved_name, folder / aside_name
    try:
        with FastaReference(fasta) as reference:
            names = {c: reference.resolve_contig(c) for c in CHROMOSOMES}
            lengths = {c: reference.contig_length(n) for c, n in names.items()}
            counts = convert_vcf(path, moved, aside, bcftools=settings.bcftools_executable, names=names, lengths=lengths, scratch=folder,
                                 sequence=lambda c: reference.fetch(names[c], 0, lengths[c]))
    except ReferenceError as exc:
        raise ConversionRefused(f"The GRCh38 reference genome could not be read: {exc}") from exc
    return moved, {**counts, "reference_resource_id": str(resource.id), "original_filename": artifact.filename,
                   "original_sha256": artifact.sha256, "set_aside_file": aside.name}


def keep_both(db: Session, store, artifact: Artifact, moved: Path, record: dict) -> dict:
    """The artifact now holds the moved file; the original and the records set aside get artifacts of their own."""
    original = Artifact(
        id=uuid5(artifact.id, "original"), case_id=artifact.case_id, artifact_type=ORIGINAL, filename=artifact.filename, media_type=artifact.media_type,
        size_bytes=artifact.size_bytes, sha256=artifact.sha256, storage_uri=artifact.storage_uri, genome_build=artifact.genome_build,
        specimen_id=artifact.specimen_id, validation_status="VALID", metadata_json={"moved_to_artifact_id": str(artifact.id)})
    db.add(original)
    aside = store.put_file(db=db, case_id=artifact.case_id, analysis_id=None, source_path=moved.parent / record["set_aside_file"],
                           filename=record["set_aside_file"], artifact_type=SET_ASIDE, media_type="application/gzip", genome_build="GRCh37",
                           specimen_id=artifact.specimen_id, validation_status="VALID", artifact_id=uuid5(artifact.id, "set-aside"))
    stored = store.put_file(db=db, case_id=artifact.case_id, analysis_id=None, source_path=moved, filename=moved.name, artifact_type="VCF_MOVING",
                            media_type="application/gzip", genome_build="GRCh38", artifact_id=uuid5(artifact.id, "moved"))
    artifact.filename, artifact.storage_uri = stored.filename, stored.storage_uri
    artifact.sha256, artifact.size_bytes, artifact.genome_build, artifact.media_type = stored.sha256, stored.size_bytes, "GRCh38", stored.media_type
    db.delete(stored)
    db.flush()
    return {**{k: v for k, v in record.items() if k != "set_aside_file"}, "original_artifact_id": str(original.id), "set_aside_artifact_id": str(aside.id)}
