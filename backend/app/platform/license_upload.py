"""A license file from the Settings page. The signature decides, not the person who brings it."""
from __future__ import annotations

import json
import os
import tempfile

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.app.auth.principal import Principal
from backend.app.config import settings
from backend.app.infrastructure.audit.service import AuditService
from backend.app.platform import license as platform_license
from backend.app.platform.license import LicenseState, current_license_state, evaluate_license, uploaded_license_file
from backend.app.platform.license_online import CANCELED_TEXT, check_online
from backend.app.platform.license_place import REMOVED_TEXT, machine_code, moved_text, same_machine, was_removed

NO_LICENSE_FILE = "This is not a SIRALOOM license file. Choose the file license.json that your supplier sent."


def _refuse(text: str) -> None:
    raise HTTPException(status_code=422, detail=text)


def install_license(db: Session, document: dict, principal: Principal) -> LicenseState:
    if not isinstance(document.get("payload"), dict) or not isinstance(document.get("signature"), str) or len(json.dumps(document)) > 20_000:
        _refuse(NO_LICENSE_FILE)
    document = {"payload": document["payload"], "signature": document["signature"]}
    before = current_license_state()
    state = evaluate_license(document, public_key=platform_license.SEALED_KEY or settings.license_public_key,
                             installation_id=settings.installation_id, enforcement=before.enforcement)
    if state.status == "EXPIRED":
        _refuse("This license is not valid today: it has ended, or it has not begun yet. Ask your SIRALOOM supplier for a new one.")
    if state.status != "VALID":
        _refuse(CANCELED_TEXT if "canceled" in state.detail else
                f"This license was not made for this installation. Send your SIRALOOM supplier the installation ID: {settings.installation_id}."
                if "identity" in state.detail else "This license file is damaged or was not signed by SIRALOOM. Ask your supplier to send it again.")
    if was_removed(db, state.license_id):
        _refuse(REMOVED_TEXT)
    if not state.machine:
        _refuse(moved_text(db, state, 0))
    if not same_machine(state.machine, machine_code(db)):
        _refuse(f"This license was made for another server. Send your SIRALOOM supplier the machine code of this server: "
                f"{machine_code(db) or 'not known; your IT department runs: siraloomctl restart'}.")
    contact = check_online(db, state, always=True)
    if contact is not None and contact.canceled_at:
        _refuse(CANCELED_TEXT)
    file = uploaded_license_file()
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(dir=file.parent, prefix=".license-")
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(document, out, indent=2)
        os.chmod(name, 0o644)
        os.replace(name, file)
    except OSError as exc:
        raise HTTPException(status_code=507, detail="The license could not be saved: the disk of the server is full or cannot be written.") from exc
    now = current_license_state()
    if now.license_id != state.license_id:
        _refuse("A newer license is already in use. Nothing was changed.")
    AuditService(db).record(
        event_type="LICENSE_INSTALLED", case_id=None, analysis_id=None, actor_type="HUMAN", actor_id=str(principal.user_id),
        subject_type="LICENSE", subject_id=str(state.license_id), operation="INSTALL_LICENSE",
        before_state={"license_id": before.license_id, "valid_until": before.valid_until},
        after_state={"licensee": state.licensee, "valid_until": state.valid_until, "max_users": state.max_users, "max_analyses": state.max_analyses})
    db.commit()
    return now
