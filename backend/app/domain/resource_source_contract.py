"""Governance contract for externally sourced scientific resources.

Discovery providers must identify the authoritative publisher, the exact
artifact endpoint, release identity, access mode, and licensing/terms status.
This contract does not grant permission and does not claim that a URL is
authentic merely because it is syntactically valid; provider-specific evidence
must be reviewed and qualified before activation.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse


class ResourceSourceContractError(ValueError):
    pass


_ALLOWED_ACCESS = frozenset({"PUBLIC", "AUTHENTICATED", "LICENSE_REQUIRED", "LOCAL_ONLY"})
_ALLOWED_LICENSE = frozenset({"VERIFIED", "NOT_REQUIRED", "REVIEW_REQUIRED", "RESTRICTED", "UNKNOWN"})
_ALLOWED_CHECKSUM = frozenset({
    "PUBLISHED_AND_VERIFIED", "TRANSPORT_DIGEST_ONLY", "NOT_PUBLISHED", "UNKNOWN",
    # A laboratory subset of a published release (e.g. gnomAD restricted to its capture
    # regions). Its bytes cannot carry a publisher checksum, so the contract must record
    # how it was derived and the laboratory-computed SHA-256 of the derived artifact.
    "LABORATORY_DERIVED",
})


@dataclass(frozen=True)
class ResourceSourceContract:
    publisher: str
    canonical_source_url: str
    artifact_url: str
    release_identity: str
    access_mode: str
    license_status: str
    license_url: str | None
    terms_url: str | None
    checksum_status: str
    authority_evidence_url: str
    derivation: dict | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "publisher": self.publisher,
            "canonical_source_url": self.canonical_source_url,
            "artifact_url": self.artifact_url,
            "release_identity": self.release_identity,
            "access_mode": self.access_mode,
            "license_status": self.license_status,
            "license_url": self.license_url,
            "terms_url": self.terms_url,
            "checksum_status": self.checksum_status,
            "authority_evidence_url": self.authority_evidence_url,
            **({"derivation": self.derivation} if self.derivation else {}),
        }


def _require_https_url(value: str, field: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ResourceSourceContractError(f"{field} must be an absolute HTTPS URL")
    return value


def validate_derivation(value: object) -> dict:
    """Provenance of a laboratory-derived subset of a published release."""
    if not isinstance(value, dict):
        raise ResourceSourceContractError("LABORATORY_DERIVED resources require a derivation record")
    parents = value.get("parent_artifacts")
    if not isinstance(parents, list) or not parents:
        raise ResourceSourceContractError("derivation.parent_artifacts must list the published source artifacts")
    for parent in parents:
        if not isinstance(parent, dict) or not str(parent.get("url") or "").strip():
            raise ResourceSourceContractError("each derivation parent artifact needs a url")
        _require_https_url(str(parent["url"]), "derivation.parent_artifacts.url")
    for field in ("parent_release", "method", "derived_sha256"):
        if not str(value.get(field) or "").strip():
            raise ResourceSourceContractError(f"derivation.{field} is required")
    digest = str(value["derived_sha256"]).lower()
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise ResourceSourceContractError("derivation.derived_sha256 must be a SHA-256 hex digest")
    tools = value.get("tools") or {}
    if not isinstance(tools, dict):
        raise ResourceSourceContractError("derivation.tools must map tool names to versions")
    return {"parent_release": str(value["parent_release"]).strip(), "parent_artifacts": parents,
            "method": str(value["method"]).strip(), "tools": tools, "derived_sha256": digest,
            "scope": str(value.get("scope") or "").strip() or None}


def validate_source_contract(value: dict[str, object]) -> ResourceSourceContract:
    if not isinstance(value, dict):
        raise ResourceSourceContractError("source_contract must be an object")

    required = (
        "publisher", "canonical_source_url", "artifact_url", "release_identity",
        "access_mode", "license_status", "checksum_status", "authority_evidence_url",
    )
    missing = [key for key in required if not str(value.get(key) or "").strip()]
    if missing:
        raise ResourceSourceContractError(
            "source_contract missing required fields: " + ", ".join(missing)
        )

    access_mode = str(value["access_mode"]).upper()
    license_status = str(value["license_status"]).upper()
    checksum_status = str(value["checksum_status"]).upper()
    if access_mode not in _ALLOWED_ACCESS:
        raise ResourceSourceContractError(f"unsupported access_mode {access_mode!r}")
    if license_status not in _ALLOWED_LICENSE:
        raise ResourceSourceContractError(f"unsupported license_status {license_status!r}")
    if checksum_status not in _ALLOWED_CHECKSUM:
        raise ResourceSourceContractError(f"unsupported checksum_status {checksum_status!r}")

    contract = ResourceSourceContract(
        publisher=str(value["publisher"]).strip(),
        canonical_source_url=_require_https_url(str(value["canonical_source_url"]), "canonical_source_url"),
        artifact_url=_require_https_url(str(value["artifact_url"]), "artifact_url"),
        release_identity=str(value["release_identity"]).strip(),
        access_mode=access_mode,
        license_status=license_status,
        license_url=_require_https_url(str(value["license_url"]), "license_url") if value.get("license_url") else None,
        terms_url=_require_https_url(str(value["terms_url"]), "terms_url") if value.get("terms_url") else None,
        checksum_status=checksum_status,
        authority_evidence_url=_require_https_url(
            str(value["authority_evidence_url"]), "authority_evidence_url"
        ),
    )

    if checksum_status == "LABORATORY_DERIVED":
        contract = ResourceSourceContract(**{**contract.__dict__, "derivation": validate_derivation(value.get("derivation"))})
    elif value.get("derivation"):
        raise ResourceSourceContractError("derivation is only valid with checksum_status LABORATORY_DERIVED")
    if contract.license_status == "VERIFIED" and not (contract.license_url or contract.terms_url):
        raise ResourceSourceContractError(
            "verified license status requires a license_url or terms_url"
        )
    if contract.access_mode == "LICENSE_REQUIRED" and contract.license_status != "VERIFIED":
        raise ResourceSourceContractError(
            "LICENSE_REQUIRED resources require a verified license before qualification"
        )
    return contract


@dataclass(frozen=True)
class ResourceExecutionContract:
    """Exact runtime binding required to execute a governed resource."""

    provider_id: str
    provider_version: str
    access_method: str
    endpoint: str | None
    location: str | None
    dataset: str | None
    execution_scope: str = "UNSPECIFIED"
    toolchain: dict[str, object] | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "provider_id": self.provider_id,
            "provider_version": self.provider_version,
            "access_method": self.access_method,
            "endpoint": self.endpoint,
            "location": self.location,
            "dataset": self.dataset,
            "execution_scope": self.execution_scope,
            "toolchain": self.toolchain,
        }


def validate_execution_contract(
    value: dict[str, object],
    *,
    resource_provider: str,
    resource_access_method: str,
    resource_location: str | None,
    resource_organization_id: object | None = None,
) -> ResourceExecutionContract:
    """Validate the runtime binding against immutable registry identity."""
    if not isinstance(value, dict):
        raise ResourceSourceContractError("execution contract must be an object")
    required = ("provider_id", "provider_version", "access_method")
    missing = [key for key in required if not str(value.get(key) or "").strip()]
    if missing:
        raise ResourceSourceContractError(
            "execution contract missing required fields: " + ", ".join(missing)
        )
    provider_id = str(value["provider_id"]).strip()
    provider_version = str(value["provider_version"]).strip()
    access_method = str(value["access_method"]).strip().upper()
    registered_access_method = str(resource_access_method or "").strip().upper()
    if provider_id != resource_provider:
        raise ResourceSourceContractError(
            f"execution provider_id {provider_id!r} does not match registered provider {resource_provider!r}"
        )
    if access_method != registered_access_method:
        raise ResourceSourceContractError(
            f"execution access_method {access_method!r} does not match registered access_method {registered_access_method!r}"
        )

    endpoint = str(value.get("endpoint") or "").strip() or None
    location = str(value.get("location") or "").strip() or None
    dataset = str(value.get("dataset") or "").strip() or None

    declared_scope = str(value.get("execution_scope") or "").strip().upper() or None
    expected_scope = "ORGANIZATION_MANAGED" if resource_organization_id is not None else "SIRALOOM_MANAGED"
    if declared_scope is not None and declared_scope not in {"SIRALOOM_MANAGED", "ORGANIZATION_MANAGED"}:
        raise ResourceSourceContractError(f"unsupported execution_scope {declared_scope!r}")
    if declared_scope is not None and declared_scope != expected_scope:
        raise ResourceSourceContractError(
            f"execution scope {declared_scope!r} does not match resource ownership scope {expected_scope!r}"
        )

    raw_toolchain = value.get("toolchain")
    if raw_toolchain is not None and not isinstance(raw_toolchain, dict):
        raise ResourceSourceContractError("execution toolchain must be an object")
    toolchain = dict(raw_toolchain) if isinstance(raw_toolchain, dict) else None

    if access_method in {"HTTPS", "HTTP", "GRAPHQL", "API"}:
        if not endpoint:
            raise ResourceSourceContractError(
                f"execution access_method {access_method!r} requires endpoint"
            )
        parsed = urlparse(endpoint)
        if parsed.scheme not in {"https", "http"} or not parsed.netloc:
            raise ResourceSourceContractError(
                "execution endpoint must be an absolute HTTP(S) URL"
            )
    elif access_method in {"LOCAL", "FILE", "LOCAL_ONLY"}:
        if not location:
            raise ResourceSourceContractError(
                f"execution access_method {access_method!r} requires location"
            )
        if resource_location and location != str(resource_location):
            raise ResourceSourceContractError(
                "execution location does not match registered resource location"
            )
    elif not endpoint and not location:
        raise ResourceSourceContractError(
            f"execution access_method {access_method!r} requires endpoint or location"
        )

    return ResourceExecutionContract(
        provider_id=provider_id,
        provider_version=provider_version,
        access_method=access_method,
        endpoint=endpoint,
        location=location,
        dataset=dataset,
        execution_scope=expected_scope,
        toolchain=toolchain,
    )
