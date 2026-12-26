"""Encrypted connections to other computers of the hospital: hospital system, identity provider, mail server.

Hospitals often run their own certificate authority. Its certificate, in TRUSTED_CA_FILE, is trusted in addition to the public ones."""
from __future__ import annotations

import ssl
from pathlib import Path

from backend.app.config import settings


def outgoing_tls(extra_ca_file: str | None = None) -> ssl.SSLContext:
    context = ssl.create_default_context()
    if settings.trusted_ca_file and Path(settings.trusted_ca_file).is_file():
        context.load_verify_locations(settings.trusted_ca_file)
    if extra_ca_file:
        context.load_verify_locations(extra_ca_file)
    return context


def certificate_problem(exc: BaseException) -> str | None:
    """A sentence for the hospital's IT team when the other computer's certificate is not accepted, otherwise None."""
    cause = exc if isinstance(exc, ssl.SSLError) else getattr(exc, "reason", exc)   # urllib wraps it; a direct line does not
    if not isinstance(cause, ssl.SSLCertVerificationError):
        return None
    return (f"The certificate of the receiving server is not trusted ({cause.verify_message}). If your hospital has its own certificate "
            "authority, put its certificate in the file trusted-ca.pem in the folder license of the data directory and restart SIRALOOM.")
