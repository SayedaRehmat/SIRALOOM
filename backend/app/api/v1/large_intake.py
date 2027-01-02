"""Large VCF intake: resumable chunked uploads and import from laboratory storage.

A whole-genome or gVCF file is several to tens of gigabytes. A single browser request is
fragile at that size (proxy body limits, a dropped connection restarts from zero), and in
most laboratories the file already sits on the laboratory's own storage, written there by
the sequencer's secondary-analysis pipeline. Two routes therefore deliver bytes to the same
ingestion path as an ordinary upload (``artifacts.ingest_artifact``):

* resumable upload sessions: the browser sends fixed-size chunks; after an interruption it
  asks for the received offset and continues from there;
* import from laboratory storage: a file under a deployment-configured root
  (``LAB_IMPORT_ROOTS``) is read in place. Paths outside the roots, symlink escapes and
  non-VCF files are refused.

Sessions live on worker scratch storage (no database state) and expire after 48 hours.
"""
from __future__ import annotations

import fcntl
import json
import os
import shutil
import time
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Form, Header, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers

from backend.app.auth.authorization import CASE_WRITE_ROLES, require_case_permission, require_role
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.config import settings
from backend.app.domain.ingestion import classify_filename
from backend.app.infrastructure.db.models import Case
from backend.app.infrastructure.db.session import get_db

router = APIRouter(tags=["artifacts"])

SESSION_TTL_SECONDS = 48 * 3600
_MEDIA_TYPES = {"VCF": "application/gzip", "TBI": "application/octet-stream", "CSI": "application/octet-stream"}


def _sessions_root() -> Path:
    root = Path(settings.worker_scratch_root).expanduser() / "upload-sessions"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _session_dir(session_id: UUID) -> Path:
    return _sessions_root() / str(session_id)


def _read_meta(session_id: UUID) -> dict:
    meta_path = _session_dir(session_id) / "meta.json"
    if not meta_path.is_file():
        raise HTTPException(status_code=404, detail="Upload session not found or expired")
    return json.loads(meta_path.read_text())


def _owned_session(session_id: UUID, principal: Principal) -> dict:
    meta = _read_meta(session_id)
    if meta["user_id"] != str(principal.user_id) or meta["organization_id"] != str(principal.organization_id):
        raise HTTPException(status_code=404, detail="Upload session not found or expired")
    if time.time() - meta["created_at"] > SESSION_TTL_SECONDS:
        shutil.rmtree(_session_dir(session_id), ignore_errors=True)
        raise HTTPException(status_code=404, detail="Upload session not found or expired")
    return meta


def _received(session_id: UUID) -> int:
    part = _session_dir(session_id) / "data.part"
    return part.stat().st_size if part.exists() else 0


def _writable_case(db: Session, principal: Principal, case_id: UUID) -> Case:
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    require_case_permission(case, principal, db, "write")
    require_role(principal, CASE_WRITE_ROLES)
    return case


def purge_expired_sessions(now: float | None = None) -> int:
    now = time.time() if now is None else now
    # What an upload left behind when the server was stopped in the middle of it.
    for left_over in Path(settings.worker_scratch_root).expanduser().glob("siraloom-ingest-*"):
        if now - left_over.stat().st_mtime > SESSION_TTL_SECONDS:
            shutil.rmtree(left_over, ignore_errors=True)
    removed = 0
    for directory in _sessions_root().iterdir():
        meta_path = directory / "meta.json"
        try:
            created = json.loads(meta_path.read_text())["created_at"] if meta_path.is_file() else directory.stat().st_mtime
        except (OSError, ValueError, KeyError):
            created = directory.stat().st_mtime
        if now - created > SESSION_TTL_SECONDS:
            shutil.rmtree(directory, ignore_errors=True)
            removed += 1
    return removed


class UploadSessionRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    size_bytes: int = Field(gt=0)


@router.post("/cases/{case_id}/upload-sessions", status_code=201)
def create_upload_session(
    case_id: UUID,
    payload: UploadSessionRequest,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    _writable_case(db, principal, case_id)
    from backend.app.api.v1.artifacts import _safe_filename

    if classify_filename(_safe_filename(payload.filename)) == "UNSUPPORTED":
        raise HTTPException(status_code=400, detail="Unsupported input. Use .vcf, .vcf.gz, .vcf.bgz, .tbi, or .csi.")
    if payload.size_bytes > settings.max_large_artifact_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds the configured maximum of {settings.max_large_artifact_bytes} bytes")
    free = shutil.disk_usage(_sessions_root()).free
    if payload.size_bytes * 2 > free:
        # The staged chunks and the stored artifact both need space before the session is removed.
        raise HTTPException(status_code=507, detail={
            "code": "UPLOAD_STAGING_CAPACITY",
            "message": f"Not enough scratch storage: {payload.size_bytes * 2} bytes needed, {free} available.",
        })
    purge_expired_sessions()
    session_id = uuid4()
    directory = _session_dir(session_id)
    directory.mkdir(parents=True)
    meta = {
        "session_id": str(session_id), "case_id": str(case_id), "filename": payload.filename,
        "size_bytes": payload.size_bytes, "user_id": str(principal.user_id),
        "organization_id": str(principal.organization_id), "created_at": time.time(),
    }
    (directory / "meta.json").write_text(json.dumps(meta))
    (directory / "data.part").touch()
    return {"session_id": str(session_id), "offset": 0, "size_bytes": payload.size_bytes,
            "chunk_bytes": settings.upload_chunk_bytes}


@router.get("/upload-sessions/{session_id}")
def get_upload_session(session_id: UUID, principal: Principal = Depends(get_current_principal)):
    meta = _owned_session(session_id, principal)
    return {"session_id": str(session_id), "offset": _received(session_id), "size_bytes": meta["size_bytes"],
            "chunk_bytes": settings.upload_chunk_bytes}


def _to_disk(handle) -> None:
    handle.flush()
    os.fsync(handle.fileno())


@router.put("/upload-sessions/{session_id}")
async def upload_chunk(
    session_id: UUID,
    offset: int,
    request: Request,
    principal: Principal = Depends(get_current_principal),
):
    meta = _owned_session(session_id, principal)
    received = _received(session_id)
    if offset != received:
        # The client resumes from the server's offset; a mismatched chunk is never appended.
        raise HTTPException(status_code=409, detail={"code": "UPLOAD_OFFSET_MISMATCH", "offset": received})
    limit = min(settings.upload_chunk_bytes, meta["size_bytes"] - received)
    written = 0
    # The piece is received in a file of its own and added in one step. Two requests for the same place (a retry while the
    # first one still runs) would otherwise write into each other, and the file would have the right size but wrong lines.
    piece = _session_dir(session_id) / f"piece-{uuid4()}"
    try:
        with piece.open("wb") as out:
            async for chunk in request.stream():
                written += len(chunk)
                if written > limit:
                    raise HTTPException(status_code=413, detail="Chunk exceeds the session's remaining size or the chunk limit")
                await run_in_threadpool(out.write, chunk)
        added, held = await run_in_threadpool(_add_piece, _session_dir(session_id) / "data.part", piece, received)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Upload session not found or expired") from exc
    finally:
        piece.unlink(missing_ok=True)
    if not added:
        raise HTTPException(status_code=409, detail={"code": "UPLOAD_OFFSET_MISMATCH", "offset": held})
    return {"session_id": str(session_id), "offset": held, "size_bytes": meta["size_bytes"]}


def _add_piece(part: Path, piece: Path, expected: int) -> tuple[bool, int]:
    """Adds a piece when the file still ends where the piece begins. Returns whether it was added, and the size."""
    with part.open("r+b") as out, piece.open("rb") as source:
        fcntl.flock(out, fcntl.LOCK_EX)
        free = out.seek(0, os.SEEK_END) == expected
        if free:
            shutil.copyfileobj(source, out, 8 * 1024 * 1024)
            _to_disk(out)
        return free, out.tell()


def _upload_file_for(path: Path, filename: str) -> UploadFile:
    kind = classify_filename(filename)
    return UploadFile(
        file=path.open("rb"), filename=filename, size=path.stat().st_size,
        headers=Headers({"content-type": _MEDIA_TYPES.get(kind, "application/octet-stream")}),
    )


@router.post("/upload-sessions/{session_id}/complete", status_code=201)
def complete_upload_session(
    session_id: UUID,
    response: Response,
    specimen_id: UUID | None = Form(default=None),
    genome_build: str | None = Form(default=None),
    paired_artifact_id: UUID | None = Form(default=None),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    from backend.app.api.v1.artifacts import ingest_artifact

    meta = _owned_session(session_id, principal)
    received = _received(session_id)
    if received != meta["size_bytes"]:
        raise HTTPException(status_code=409, detail={
            "code": "UPLOAD_INCOMPLETE", "offset": received, "size_bytes": meta["size_bytes"],
        })
    part = _session_dir(session_id) / "data.part"
    result = ingest_artifact(
        case_id=UUID(meta["case_id"]), response=response, file=_upload_file_for(part, meta["filename"]),
        specimen_id=specimen_id, genome_build=genome_build, paired_artifact_id=paired_artifact_id,
        idempotency_key=idempotency_key, db=db, principal=principal,
        default_max_bytes=settings.max_large_artifact_bytes,
    )
    shutil.rmtree(_session_dir(session_id), ignore_errors=True)
    return result


@router.delete("/upload-sessions/{session_id}", status_code=204)
def cancel_upload_session(session_id: UUID, principal: Principal = Depends(get_current_principal)):
    _owned_session(session_id, principal)
    shutil.rmtree(_session_dir(session_id), ignore_errors=True)
    return Response(status_code=204)


def import_roots() -> list[Path]:
    roots = []
    for raw in (settings.lab_import_roots or "").split(","):
        raw = raw.strip()
        if raw and os.path.isabs(raw):
            roots.append(Path(raw).resolve())
    return roots


def resolve_import_path(raw_path: str) -> tuple[Path, Path]:
    """Resolve a requested path to a real file inside a configured root (symlinks resolved)."""
    roots = import_roots()
    if not roots:
        raise HTTPException(status_code=404, detail="Import from laboratory storage is not configured (LAB_IMPORT_ROOTS)")
    if not raw_path or "\x00" in raw_path:
        raise HTTPException(status_code=400, detail="A path is required")
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        raise HTTPException(status_code=400, detail="Give the absolute path shown in the laboratory storage browser")
    real = candidate.resolve()
    for root in roots:
        if real == root or root in real.parents:
            return root, real
    raise HTTPException(status_code=403, detail="The path is outside the configured laboratory storage")


@router.get("/lab-storage")
def browse_lab_storage(path: str | None = None, principal: Principal = Depends(get_current_principal)):
    """List folders and VCF/index files under the configured laboratory storage roots."""
    require_role(principal, CASE_WRITE_ROLES)
    if not path:
        return {"roots": [str(r) for r in import_roots()], "path": None, "entries": []}
    _, directory = resolve_import_path(path)
    if not directory.is_dir():
        raise HTTPException(status_code=400, detail="Not a folder")
    entries = []
    try:
        children = sorted(directory.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail="The server cannot read this folder") from exc
    for child in children[:2000]:
        if child.name.startswith("."):
            continue
        try:
            if child.is_dir():
                entries.append({"name": child.name, "path": str(child), "type": "directory"})
            elif child.is_file() and classify_filename(child.name) != "UNSUPPORTED":
                stat = child.stat()
                entries.append({"name": child.name, "path": str(child), "type": "file",
                                "size_bytes": stat.st_size, "modified_at": stat.st_mtime})
        except OSError:
            continue
    return {"roots": [str(r) for r in import_roots()], "path": str(directory), "entries": entries}


class LabImportRequest(BaseModel):
    path: str = Field(min_length=1)
    specimen_id: UUID | None = None
    genome_build: str | None = None
    paired_artifact_id: UUID | None = None


@router.post("/cases/{case_id}/artifacts/import", status_code=201)
def import_from_lab_storage(
    case_id: UUID,
    payload: LabImportRequest,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    from backend.app.api.v1.artifacts import _safe_filename, ingest_artifact

    _writable_case(db, principal, case_id)
    _, real = resolve_import_path(payload.path)
    if not real.is_file():
        raise HTTPException(status_code=404, detail="File not found in laboratory storage")
    if classify_filename(_safe_filename(real.name)) == "UNSUPPORTED":
        raise HTTPException(status_code=400, detail="Unsupported input. Use .vcf, .vcf.gz, .vcf.bgz, .tbi, or .csi.")
    return ingest_artifact(
        case_id=case_id, response=response, file=_upload_file_for(real, real.name),
        specimen_id=payload.specimen_id, genome_build=payload.genome_build,
        paired_artifact_id=payload.paired_artifact_id, idempotency_key=idempotency_key,
        db=db, principal=principal, default_max_bytes=settings.max_large_artifact_bytes,
    )
