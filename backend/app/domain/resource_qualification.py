"""Server-side qualification of staged scientific resources.

Qualification is separate from organization adoption. The API must use this
module rather than accepting a caller-supplied ``checks.passed`` value.
"""
from __future__ import annotations

import gzip
import hashlib
import sqlite3
import xml.etree.ElementTree as ET
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend.app.config import settings
from backend.app.domain.local_uri import local_path_from_uri
from backend.app.domain.reference_package import ReferencePackageError, validate_reference_package
from backend.app.domain.reference_provenance import (
    PublisherChecksumError,
    verify_publisher_checksum_evidence,
)
from backend.app.domain.reference_toolchain_qualification import (
    execute_bcftools_reference_check,
)
from backend.app.domain.resource_source_contract import (
    ResourceSourceContractError,
    validate_execution_contract,
    validate_source_contract,
)
from backend.app.infrastructure.db.models import Resource, ResourceStaging


@dataclass(frozen=True)
class QualificationResult:
    qualification_version: str
    passed: bool
    checks: dict[str, Any]

    @property
    def blockers(self) -> list[str]:
        return list(self.checks.get("activation_blockers") or [])


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _local_path(resource: Resource) -> Path | None:
    location = str(resource.location or "")
    path = local_path_from_uri(location)
    if path is None:
        return None
    return path if path.is_absolute() else None


def _well_formed(path: Path, checks: dict[str, Any]) -> None:
    try:
        element_count, root_tag = 0, None
        with gzip.open(path, "rb") as handle:
            for event, element in ET.iterparse(handle, events=("start", "end")):
                if event == "start" and root_tag is None:
                    root_tag = str(element.tag)
                elif event == "end":
                    element_count += 1
                    element.clear()
        if root_tag is None or element_count == 0:
            raise ValueError("gzip payload contained no XML elements")
        checks["artifact_validation"] = "GZIP_XML_WELL_FORMED"
        checks["xml_root_tag"] = root_tag
        checks["xml_element_count"] = element_count
    except (OSError, EOFError, ET.ParseError, ValueError) as exc:
        checks["artifact_validation"] = f"INVALID: {exc}"


def _builds_in_use(resource: Resource) -> list[str]:
    """GRCh37 files are moved to GRCh38 first; only a laboratory with its own GRCh37 genome needs that index too."""
    from sqlalchemy.orm import object_session

    from backend.app.domain.artifact_build import active_reference

    db = object_session(resource)
    if db is not None and active_reference(db, resource.organization_id, "GRCh37") is None:
        return ["GRCh38"]
    return ["GRCh38", "GRCh37"]


def _qualify_clinvar(resource: Resource, path: Path | None, checks: dict[str, Any]) -> None:
    expected_name = f"ClinVarVCVRelease_{resource.version}.xml.gz"
    artifact_url = str(checks["source_contract"].get("artifact_url") or "")
    checks["provider"] = "ClinVarReleaseProvider"
    checks["release_filename"] = expected_name
    checks["artifact_filename_match"] = artifact_url.endswith(expected_name)
    if path is None:
        checks["artifact_validation"] = "STAGING_REQUIRED"
        return
    if not path.is_file() or path.stat().st_size <= 0:
        checks["artifact_validation"] = "MISSING_OR_EMPTY"
        return
    if not settings.clinvar_index_at_qualification:
        _well_formed(path, checks)
        return
    # Build the derived query index now, so the first analysis using this release does not spend its evidence step
    # parsing it. Building reads the whole release as XML, so it is also the proof that the file is well formed
    # (not XSD validation, not a check of the content).
    from backend.app.adapters.evidence.clinvar import ClinVarProviderError, build_release_index

    indexes: dict[str, Any] = {}
    try:
        for build in [resource.genome_build] if resource.genome_build else _builds_in_use(resource):
            indexes[build] = build_release_index(xml_path=path, resource_id=resource.id, resource_version=resource.version,
                                                 genome_build=build, index_root=settings.resource_cache_root)
        elements = next((i["xml_elements"] for i in indexes.values() if i.get("xml_elements")), None)
        if elements is None:   # built before the count was kept
            _well_formed(path, checks)
        else:
            checks["artifact_validation"] = "GZIP_XML_WELL_FORMED"
            checks["xml_element_count"] = elements
    except (ClinVarProviderError, OSError, sqlite3.Error) as exc:
        broken = isinstance(exc.__cause__, (ET.ParseError, EOFError, gzip.BadGzipFile, zlib.error))
        checks["artifact_validation"] = f"INVALID: {exc.__cause__}" if broken else f"INDEX_BUILD_FAILED: {exc}"
    checks["derived_indexes"] = indexes
    # Read the new release the way analyses will and check known answers (release_probe): a
    # layout the parser cannot read blocks activation; a changed known answer goes to the director.
    from backend.app.domain.release_probe import probe_clinvar_index

    probes = {}
    for build, index in indexes.items():
        try:
            probes[build] = probe_clinvar_index(index["index_path"], build)
        except (OSError, sqlite3.Error, KeyError) as exc:
            probes[build] = {"status": "BLOCKED", "blockers": ["CLINVAR_RELEASE_PROBE_FAILED"], "error": str(exc)[:300]}
    if probes:
        checks["release_probe"] = probes
        blocked = sorted({b for probe in probes.values() for b in probe.get("blockers", [])})
        if blocked:
            checks["artifact_validation"] = "RELEASE_PROBE_BLOCKED: " + ", ".join(blocked)


def _qualify_reference_toolchain(resource: Resource, execution: Any, blockers: list[str], checks: dict[str, Any]) -> None:
    """Require the exact normalization toolchain for governed reference execution."""
    toolchain = dict(execution.toolchain or {})
    bcftools = toolchain.get("bcftools")
    if not isinstance(bcftools, dict):
        blockers.append("BCFTOOLS_TOOLCHAIN_NOT_DECLARED")
        return
    version = str(bcftools.get("version") or "").strip()
    if not version:
        blockers.append("BCFTOOLS_VERSION_NOT_DECLARED")
        return
    checks["bcftools_version"] = version
    checks["bcftools_tool"] = "bcftools"
    checks["bcftools_execution"] = "DECLARED_NOT_EXECUTED"


def _execute_reference_bcftools(
    execution: Any,
    package_identity: dict[str, Any],
    blockers: list[str],
    checks: dict[str, Any],
) -> None:
    """Run BCFtools against the exact FASTA whose package identity was verified."""
    toolchain = dict(execution.toolchain or {})
    bcftools = toolchain.get("bcftools")
    expected_version = str(bcftools.get("version") or "").strip() if isinstance(bcftools, dict) else ""
    evidence = execute_bcftools_reference_check(
        package_identity["fasta_path"],
        package_identity["contigs"],
        expected_fasta_sha256=str(package_identity["fasta_sha256"]),
        expected_bcftools_version=expected_version,
        bcftools_executable=settings.bcftools_executable,
    )
    checks["bcftools_execution"] = evidence
    if evidence.get("status") != "VERIFIED":
        blockers.append("BCFTOOLS_REFERENCE_EXECUTION_FAILED")


def _qualify_vep_runtime(execution: Any, blockers: list[str], checks: dict[str, Any]) -> None:
    """Require the governed VEP executable and cache to be usable offline.

    This is a technical preflight only. Scientific accuracy still requires an
    independently specified known-answer fixture and laboratory qualification.
    """
    from backend.app.adapters.annotation.vep import VEPProvider, VEPProviderError

    try:
        provider = VEPProvider.from_execution_contract(execution)
        build = str((execution.toolchain or {}).get("assembly") or "")
        checks["vep_runtime"] = provider.verify_local_runtime(build)
        checks["vep_plugins"] = provider.verify_plugins()
        from backend.app.domain.compatibility import CompatibilityError, check_vep_pairing

        try:
            entry = check_vep_pairing(
                runtime_version=str(checks["vep_runtime"].get("vep_version") or ""),
                cache_version=str((execution.toolchain or {}).get("cache_version") or ""),
                assembly=build,
            )
            checks["compatibility"] = {"status": "COMPATIBLE", "catalog_entry": entry["package_version"]}
        except CompatibilityError as exc:
            checks["compatibility"] = {"status": "NOT_IN_CATALOGUE", "error": str(exc)}
            runtime_release = str(checks["vep_runtime"].get("vep_version") or "").split(".")[0]
            cache_release = str((execution.toolchain or {}).get("cache_version") or "").split(".")[0]
            if not runtime_release or runtime_release != cache_release:
                # Ensembl caches are read only by the VEP release of the same number.
                blockers.append("TOOL_DATA_INCOMPATIBLE")
                checks["compatibility"]["status"] = "INCOMPATIBLE"
            else:
                # A newer (or older) matched runtime and cache SIRALOOM has not catalogued: judged by
                # known answers through SIRALOOM's own reader, then approved by the director.
                from backend.app.domain.release_probe import probe_vep_known_answers

                probe = probe_vep_known_answers(provider, "hg38" if build == "GRCh38" else "hg19")
                _record_probe(checks, blockers, "vep", probe)
                checks["compatibility"]["status"] = (
                    "INCOMPATIBLE" if probe["status"] == "BLOCKED" else "QUALIFIED_BY_KNOWN_ANSWERS")
                if probe["status"] == "BLOCKED":
                    blockers.append("TOOL_DATA_INCOMPATIBLE")
    except (VEPProviderError, OSError) as exc:
        blockers.append("VEP_RUNTIME_PREFLIGHT_FAILED")
        checks["vep_runtime"] = {
            "status": "BLOCKED",
            "error": str(exc)[:2000],
        }


def _probe_vep_plugin_files(execution: Any, blockers: list[str], checks: dict[str, Any]) -> None:
    """Every predictor score file a VEP plugin reads (SpliceAI, REVEL, AlphaMissense, CADD), any release."""
    from backend.app.adapters.annotation.vep import VEPProviderError, parse_vep_plugins
    from backend.app.domain.release_probe import probe_score_file

    try:
        _dir, plugins = parse_vep_plugins(dict(execution.toolchain or {}))
    except VEPProviderError:
        return  # reported by the runtime preflight
    for plugin in plugins:
        for key, file_path in plugin["files"].items():
            if Path(file_path).is_file():
                _record_probe(checks, blockers, f"{plugin['name']}:{key}", probe_score_file(plugin["name"], key, file_path))


def _qualify_tabix_index(path: Path | None, staging: ResourceStaging | None, blockers: list[str], checks: dict[str, Any]) -> None:
    """Region-queried resources need the index staged with them, unchanged since staging."""
    from backend.app.domain.resource_staging import index_sidecars

    if path is None or not path.is_file():
        return
    present = index_sidecars(path)
    recorded = {item.get("path"): item.get("sha256") for item in (staging.metadata_json or {}).get("index_files") or []} if staging else {}
    evidence = []
    for index in present:
        digest = _sha256(index)
        evidence.append({"path": str(index), "sha256": digest, "matches_staging_record": recorded.get(str(index)) == digest})
    checks["tabix_index"] = evidence
    if not present:
        blockers.append("TABIX_INDEX_MISSING")
    elif not any(item["matches_staging_record"] for item in evidence):
        blockers.append("TABIX_INDEX_NOT_STAGED_WITH_ARTIFACT")


LICENSED_PROVIDERS = frozenset({"OMIM", "HGMD"})


def _record_probe(checks: dict[str, Any], blockers: list[str], name: str, probe: dict[str, Any]) -> None:
    """Store a known-answer probe; its blockers block activation, its review items go to the director."""
    checks.setdefault("release_probes", {})[name] = probe
    blockers.extend(b for b in probe.get("blockers", []) if b not in blockers)
    if probe.get("review"):
        checks.setdefault("requires_director_review", []).extend(probe["review"])


def _qualify_omim(execution: Any, path: Path | None, blockers: list[str], checks: dict[str, Any]) -> None:
    """Parse the staged genemap2.txt in full: the layout must be OMIM's and phenotypes must parse."""
    from backend.app.adapters.evidence.omim import OMIMGeneMap2Provider, OMIMProviderError

    if path is None or not path.is_file():
        checks["omim_structure"] = {"status": "NOT_RUN", "reason": "artifact not staged"}
        return
    try:
        provider = OMIMGeneMap2Provider.from_execution_contract(execution)
        provider.path = path
        summary = provider.structure_summary()
    except (OMIMProviderError, OSError, UnicodeDecodeError) as exc:
        blockers.append("OMIM_STRUCTURE_INVALID")
        checks["omim_structure"] = {"status": "BLOCKED", "error": str(exc)[:2000]}
        return
    checks["omim_structure"] = {"status": "VERIFIED", **summary}
    if not summary["phenotype_relationships"]:
        blockers.append("OMIM_NO_PHENOTYPE_RELATIONSHIPS")
    from backend.app.domain.release_probe import probe_omim

    _record_probe(checks, blockers, "omim", probe_omim(provider))


def _qualify_exomiser(resource: Any, execution: Any, path: Path | None, blockers: list[str],
                      checks: dict[str, Any]) -> None:
    """Exomiser: the staged jar is the pinned one, Java 21+ runs it, and the data release is installed and paired.

    The data directory must hold ``<release>_<assembly>`` and ``<release>_phenotype`` and the CLI/data pairing
    must be in SIRALOOM's compatibility catalog (Exomiser data releases are tied to CLI versions).
    """
    import subprocess

    from backend.app.adapters.phenotype.exomiser import ASSEMBLY, ExomiserError, ExomiserRunner
    from backend.app.domain.compatibility import CompatibilityError, check_exomiser_pairing

    toolchain = dict(getattr(execution, "toolchain", None) or {})
    if path is None or not path.is_file():
        blockers.append("EXOMISER_JAR_NOT_STAGED")
        checks["exomiser"] = {"status": "NOT_RUN", "reason": "jar not staged"}
        return
    try:
        runner = ExomiserRunner(toolchain)
    except ExomiserError as exc:
        blockers.append("EXOMISER_CONTRACT_INVALID")
        checks["exomiser"] = {"status": "BLOCKED", "error": str(exc)}
        return
    result: dict[str, Any] = {"exomiser_version": runner.exomiser_version,
                              "genome_data_version": runner.genome_data_version,
                              "phenotype_data_version": runner.phenotype_data_version}
    if runner.jar_sha256 != str(resource.checksum or "").lower():
        blockers.append("EXOMISER_JAR_DIGEST_MISMATCH")
    assembly = str(toolchain.get("assembly") or resource.genome_build or "GRCh38")
    data = Path(runner.data_directory)
    for folder in (f"{runner.genome_data_version}_{ASSEMBLY.get(assembly, '?')}", f"{runner.phenotype_data_version}_phenotype"):
        if not (data / folder).is_dir():
            blockers.append("EXOMISER_DATA_RELEASE_MISSING")
            result.setdefault("missing", []).append(str(data / folder))
    try:
        result["pairing"] = check_exomiser_pairing(cli_version=runner.exomiser_version,
                                                   data_release=runner.genome_data_version, assembly=assembly)
    except CompatibilityError as exc:
        # Not in the catalogue: judged by a known-answer run instead of refused by version numbers.
        result["pairing_error"] = str(exc)
        import tempfile

        from backend.app.domain.release_probe import probe_exomiser_known_answer

        if any(b.startswith("EXOMISER_DATA_RELEASE_MISSING") for b in blockers):
            blockers.append("EXOMISER_CLI_DATA_PAIRING_UNSUPPORTED")
        else:
            with tempfile.TemporaryDirectory(prefix="siraloom-exomiser-probe-") as work:
                probe = probe_exomiser_known_answer(runner, assembly, work)
            _record_probe(checks, blockers, "exomiser", probe)
            if probe["status"] == "BLOCKED":
                blockers.append("EXOMISER_CLI_DATA_PAIRING_UNSUPPORTED")
    try:
        version = subprocess.run([runner.java, "-version"], capture_output=True, text=True, timeout=60)
        line = (version.stderr or version.stdout).splitlines()[0] if (version.stderr or version.stdout) else ""
        result["java"] = line
        import re

        major = re.search(r'version "(\d+)', line)
        if not major or int(major.group(1)) < 21:
            blockers.append("EXOMISER_JAVA_21_REQUIRED")
    except (OSError, subprocess.TimeoutExpired) as exc:
        blockers.append("EXOMISER_JAVA_NOT_RUNNABLE")
        result["java_error"] = str(exc)
    result["status"] = "VERIFIED" if not any(b.startswith("EXOMISER_") for b in blockers) else "BLOCKED"
    checks["exomiser"] = result


def _qualify_hgmd(execution: Any, path: Path | None, blockers: list[str], checks: dict[str, Any]) -> None:
    """The VCF header must declare the INFO fields the execution contract maps."""
    from backend.app.adapters.evidence.hgmd import HGMDProfessionalVCFProvider, HGMDProviderError

    if path is None or not path.is_file():
        checks["hgmd_structure"] = {"status": "NOT_RUN", "reason": "artifact not staged"}
        return
    try:
        provider = HGMDProfessionalVCFProvider.from_execution_contract(execution)
        provider.vcf_path = str(path)
        checks["hgmd_structure"] = {"status": "VERIFIED", **provider.verify_header()}
    except (HGMDProviderError, OSError, UnicodeDecodeError) as exc:
        blockers.append("HGMD_STRUCTURE_INVALID")
        checks["hgmd_structure"] = {"status": "BLOCKED", "error": str(exc)[:2000]}
        return
    from backend.app.domain.release_probe import probe_hgmd

    _record_probe(checks, blockers, "hgmd", probe_hgmd(provider))


def _qualify_gnomad_allele_number_sites(resource: Resource, execution: Any, blockers: list[str], checks: dict[str, Any]) -> None:
    """The all-sites allele-number table must be the one recorded in the derivation, indexed and readable."""
    toolchain = dict(execution.toolchain or {})
    table = str(toolchain.get("allele_number_sites") or "")
    if not table:
        checks["allele_number_sites"] = {"status": "NOT_CONFIGURED",
                                         "effect": "absent variants are reported as not found, without an allele number"}
        return
    path = Path(table)
    expected = str(((resource.metadata_json or {}).get("source_contract") or {}).get("derivation", {})
                   .get("allele_number_sites_sha256") or "").lower()
    evidence: dict[str, Any] = {"path": table, "expected_sha256": expected or None}
    if not path.is_file():
        blockers.append("ALLELE_NUMBER_SITES_MISSING")
        checks["allele_number_sites"] = {**evidence, "status": "BLOCKED"}
        return
    actual = _sha256(path)
    evidence["sha256"] = actual
    if not expected:
        blockers.append("ALLELE_NUMBER_SITES_CHECKSUM_NOT_RECORDED")
    elif actual != expected:
        blockers.append("ALLELE_NUMBER_SITES_CHECKSUM_MISMATCH")
    if not Path(f"{table}.tbi").is_file() and not Path(f"{table}.csi").is_file():
        blockers.append("ALLELE_NUMBER_SITES_INDEX_MISSING")
    checks["allele_number_sites"] = {**evidence, "status": "VERIFIED" if not any(
        b.startswith("ALLELE_NUMBER_SITES") for b in blockers) else "BLOCKED"}


def qualify_resource(
    resource: Resource,
    *,
    staging: ResourceStaging | None = None,
    qualification_version: str = "siraloom-resource-qualification-v1",
) -> QualificationResult:
    if not qualification_version.strip():
        raise ValueError("qualification_version is required")
    metadata = dict(resource.metadata_json or {})
    try:
        contract = validate_source_contract(dict(metadata.get("source_contract") or {}))
    except ResourceSourceContractError as exc:
        return QualificationResult(qualification_version, False, {
            "engine": "siraloom.resource_qualification.v1",
            "passed": False,
            "source_contract": "INVALID",
            "activation_blockers": ["SOURCE_CONTRACT_INVALID"],
            "errors": [str(exc)],
        })

    blockers: list[str] = []
    if staging is None:
        blockers.append("STAGING_RECORD_REQUIRED")
    elif staging.resource_id != resource.id or staging.resource_version != resource.version:
        blockers.append("STAGING_RESOURCE_IDENTITY_MISMATCH")
    elif staging.status != "STAGED":
        blockers.append("STAGING_NOT_VERIFIED")
    elif staging.destination_uri != resource.location:
        blockers.append("STAGING_LOCATION_MISMATCH")
    try:
        execution = validate_execution_contract(
            dict(metadata.get("execution") or {}),
            resource_provider=resource.provider,
            resource_access_method=resource.access_method,
            resource_location=resource.location,
            resource_organization_id=resource.organization_id,
        )
    except ResourceSourceContractError as exc:
        return QualificationResult(qualification_version, False, {
            "engine": "siraloom.resource_qualification.v1",
            "passed": False,
            "source_contract": contract.as_dict(),
            "execution_contract": "INVALID",
            "activation_blockers": ["EXECUTION_CONTRACT_INVALID"],
            "errors": [str(exc)],
        })

    checks: dict[str, Any] = {
        "engine": "siraloom.resource_qualification.v1",
        "source_contract": contract.as_dict(),
        "execution_contract": execution.as_dict(),
        "publisher_present": bool(contract.publisher),
        "release_identity_match": resource.version == contract.release_identity,
        "artifact_location_match": resource.location == contract.artifact_url or _local_path(resource) is not None,
        "staging": (
            "VERIFIED"
            if staging is not None and staging.status == "STAGED"
            else "NOT_PRESENT"
        ),
        "staging_record_id": str(staging.id) if staging is not None else None,
        "activation_blockers": blockers,
    }
    if resource.resource_type == "REFERENCE_PACKAGE":
        _qualify_reference_toolchain(resource, execution, blockers, checks)
        try:
            package_identity = validate_reference_package(
                resource,
                expected_genome_build=str(resource.genome_build or ""),
                allow_approved_qualified=True,
                allow_candidate_for_qualification=True,
            )
            checks["reference_package"] = {
                "status": "VERIFIED",
                "package_checksum": package_identity["package_checksum"],
                "assembly_accession": package_identity["assembly_accession"],
                "sequence_scope": package_identity["sequence_scope"],
                "contig_count": len(package_identity["contigs"]),
                "contigs_sha256": package_identity["contigs_sha256"],
                "fasta_sha256": package_identity["fasta_sha256"],
                "fai_sha256": package_identity["fai_sha256"],
                "gzi_sha256": package_identity["gzi_sha256"],
                "dictionary_sha256": package_identity.get("dictionary_sha256"),
                "sequence_collection_digest": package_identity.get("sequence_collection_digest"),
            }
            try:
                checks["publisher_checksum_evidence"] = verify_publisher_checksum_evidence(
                    metadata.get("source_contract") or {},
                    artifact_path=package_identity["fasta_path"],
                )
            except PublisherChecksumError as exc:
                blockers.append(exc.code)
                checks["publisher_checksum_evidence"] = {
                    "status": "BLOCKED",
                    "error_code": exc.code,
                    "error": str(exc)[:2000],
                }
            if checks.get("publisher_checksum_evidence", {}).get("status") == "VERIFIED":
                _execute_reference_bcftools(execution, package_identity, blockers, checks)
            else:
                checks["bcftools_execution"] = {
                    "status": "NOT_RUN_PUBLISHER_EVIDENCE_INVALID",
                    "reason": "publisher checksum evidence must pass before reference-backed normalization",
                }
                blockers.append("BCFTOOLS_REFERENCE_EXECUTION_NOT_RUN")
        except ReferencePackageError as exc:
            blockers.append("REFERENCE_PACKAGE_VALIDATION_FAILED")
            checks["reference_package"] = {
                "status": "BLOCKED",
                "error_code": exc.code,
                "error": str(exc)[:2000],
            }
    path = _local_path(resource)
    if (
        staging is not None
        and staging.status == "STAGED"
        and staging.destination_uri == resource.location
        and path is not None
        and path.is_file()
        and path.stat().st_size > 0
    ):
        actual = _sha256(path)
        checks["staging"] = "PRESENT"
        checks["staged_sha256"] = actual
        checks["staged_size_bytes"] = path.stat().st_size
        expected_artifact_sha256 = (
            str((resource.metadata_json or {}).get("fasta_sha256") or "").lower()
            if resource.resource_type == "REFERENCE_PACKAGE"
            else str(resource.checksum or "").lower()
        )
        checks["expected_artifact_sha256"] = expected_artifact_sha256 or None
        if expected_artifact_sha256:
            checks["checksum_match"] = actual == expected_artifact_sha256
            if not checks["checksum_match"]:
                blockers.append("CHECKSUM_MISMATCH")
        if staging.expected_sha256:
            checks["staging_expected_checksum_match"] = (
                actual == str(staging.expected_sha256).lower()
            )
            if not checks["staging_expected_checksum_match"]:
                blockers.append("STAGING_CHECKSUM_MISMATCH")
        elif contract.checksum_status == "PUBLISHED_AND_VERIFIED":
            blockers.append("PUBLISHED_CHECKSUM_MISSING")

        if staging.observed_sha256:
            checks["staging_observed_checksum_match"] = (
                actual == str(staging.observed_sha256).lower()
            )
            if not checks["staging_observed_checksum_match"]:
                blockers.append("STAGING_OBSERVED_CHECKSUM_MISMATCH")
        else:
            checks["staging_observed_checksum_match"] = False
            blockers.append("STAGING_OBSERVED_CHECKSUM_MISSING")

        if staging.observed_size_bytes is not None:
            checks["staging_observed_size_match"] = (
                path.stat().st_size == int(staging.observed_size_bytes)
            )
            if not checks["staging_observed_size_match"]:
                blockers.append("STAGING_OBSERVED_SIZE_MISMATCH")
        else:
            checks["staging_observed_size_match"] = False
            blockers.append("STAGING_OBSERVED_SIZE_MISSING")

        if staging.expected_size_bytes is not None:
            checks["staging_expected_size_match"] = (
                path.stat().st_size == int(staging.expected_size_bytes)
            )
            if not checks["staging_expected_size_match"]:
                blockers.append("STAGING_EXPECTED_SIZE_MISMATCH")
        elif resource.resource_type == "REFERENCE_PACKAGE":
            checks["staging_expected_size_match"] = False
            blockers.append("STAGING_EXPECTED_SIZE_MISSING")
    elif staging is None:
        blockers.append("STAGING_RECORD_REQUIRED")
    elif staging.status != "STAGED":
        blockers.append("STAGING_NOT_VERIFIED")
    elif path is not None:
        checks["staging"] = "MISSING"
        blockers.append("STAGED_ARTIFACT_MISSING")
    else:
        blockers.append("STAGING_REQUIRED")
    if contract.checksum_status in {"NOT_PUBLISHED", "UNKNOWN", "TRANSPORT_DIGEST_ONLY"}:
        blockers.append("AUTHORITATIVE_CHECKSUM_UNVERIFIED")
    if contract.checksum_status == "LABORATORY_DERIVED":
        derived = str((contract.derivation or {}).get("derived_sha256") or "").lower()
        staged = str(checks.get("staged_sha256") or "").lower()
        checks["laboratory_derivation"] = {
            **(contract.derivation or {}),
            "staged_bytes_match_derivation": bool(staged) and staged == derived,
            "review": "Laboratory-derived subset: the director approves the derivation record with the qualification.",
        }
        if not staged or staged != derived:
            blockers.append("DERIVED_ARTIFACT_DIGEST_MISMATCH")
        if derived != str(resource.checksum or "").lower():
            blockers.append("DERIVED_ARTIFACT_NOT_REGISTERED_CHECKSUM")
    if contract.license_status in {"REVIEW_REQUIRED", "UNKNOWN", "RESTRICTED"}:
        blockers.append("LICENSE_REVIEW_REQUIRED")
    if contract.access_mode == "LICENSE_REQUIRED" and contract.license_status != "VERIFIED":
        blockers.append("LICENSE_NOT_VERIFIED")
    if resource.provider in LICENSED_PROVIDERS and contract.license_status != "VERIFIED":
        # Licensed sources (OMIM, HGMD) need the laboratory's own verified licence on record.
        blockers.append("LICENSE_NOT_VERIFIED")
    if resource.provider == "OMIM":
        _qualify_omim(execution, path, blockers, checks)
    if resource.provider == "HGMD":
        _qualify_tabix_index(path, staging, blockers, checks)
        _qualify_hgmd(execution, path, blockers, checks)
    if resource.provider == "EXOMISER":
        _qualify_exomiser(resource, execution, path, blockers, checks)
    if resource.provider == "NCBI ClinVar":
        _qualify_clinvar(resource, path, checks)
    if resource.provider == "gnomad-local-tabix":
        _qualify_tabix_index(path, staging, blockers, checks)
        _qualify_gnomad_allele_number_sites(resource, execution, blockers, checks)
        if path is not None and path.is_file():
            # Any gnomAD release is accepted by what it contains: read through the analysis adapter,
            # consumed fields present, known frequencies plausible (release_probe).
            from backend.app.domain.release_probe import probe_gnomad

            probe = probe_gnomad(execution, str(resource.genome_build or "GRCh38"))
            from backend.app.domain.release_probe import _partial_file_notice

            files = (execution.toolchain or {}).get("chromosome_files") or {}
            _partial_file_notice(probe, "gnomAD", str(execution.location or resource.location), present=set(files) or None)
            checks["release_probe"] = probe
            blockers.extend(b for b in probe.get("blockers", []) if b not in blockers)
    if resource.provider == "INTERNAL_LAB_POPULATION":
        _qualify_tabix_index(path, staging, blockers, checks)
        if path is not None and path.is_file():
            from backend.app.domain.release_probe import probe_own_population

            _record_probe(checks, blockers, "own_population", probe_own_population(execution))
    if resource.provider == "VEP":
        if not path or not path.is_file() or not staging or staging.status != "STAGED":
            blockers.append("VEP_RESOURCE_ARTIFACT_NOT_STAGED")
            checks["vep_runtime"] = {"status": "NOT_RUN", "reason": "resource artifact is not staged"}
        else:
            toolchain = dict(execution.toolchain or {})
            registered_artifact_sha256 = str(resource.checksum or "").lower()
            if (
                not registered_artifact_sha256
                or str(toolchain.get("cache_artifact_sha256") or "").lower()
                != registered_artifact_sha256
            ):
                blockers.append("VEP_CACHE_ARTIFACT_DIGEST_MISMATCH")
            _qualify_vep_runtime(execution, blockers, checks)
            _probe_vep_plugin_files(execution, blockers, checks)
    if resource.provider in {"MANE", "CLINGEN_DOSAGE", "GNOMAD_SV"} and path is not None and path.is_file():
        from backend.app.cnv.probe import probe

        if resource.provider == "GNOMAD_SV":
            _qualify_tabix_index(path, staging, blockers, checks)
        _record_probe(checks, blockers, resource.provider.lower(), probe(resource.provider, execution))
    if resource.provider == "GNOMAD_MT" and path is not None and path.is_file():
        from backend.app.mito.probe import probe as probe_mitochondrial

        _record_probe(checks, blockers, "gnomad_mt", probe_mitochondrial(execution))
    if resource.provider in {"HPO", "HPOA"} and path is not None and path.is_file():
        from backend.app.domain.release_probe import probe_hpo_annotations, probe_hpo_ontology

        probe = probe_hpo_ontology(path) if resource.provider == "HPO" else probe_hpo_annotations(path)
        _record_probe(checks, blockers, resource.provider.lower(), probe)
    if resource.provider in {"ClinGen Gene-Disease Validity", "ClinGen Variant Pathogenicity"} and (
        path is not None and path.is_file()
    ):
        from backend.app.adapters.clingen.gene_disease_validity import (
            ClinGenGeneDiseaseValidityProvider,
        )
        from backend.app.adapters.clingen.variant_pathogenicity import (
            ClinGenVariantPathogenicityProvider,
        )
        from backend.app.domain.release_probe import (
            probe_clingen_gene_validity,
            probe_clingen_variant_pathogenicity,
        )

        if resource.provider == "ClinGen Gene-Disease Validity":
            probe = probe_clingen_gene_validity(ClinGenGeneDiseaseValidityProvider(resource_path=str(path)))
        else:
            probe = probe_clingen_variant_pathogenicity(ClinGenVariantPathogenicityProvider(resource_path=str(path)))
        _record_probe(checks, blockers, "clingen", probe)
    passed = all(bool(checks.get(name)) for name in ("publisher_present", "release_identity_match", "artifact_location_match")) and not blockers
    if resource.provider == "NCBI ClinVar" and checks.get("artifact_validation") != "GZIP_XML_WELL_FORMED":
        passed = False
        if "ARTIFACT_STRUCTURE_NOT_VALIDATED" not in blockers:
            blockers.append("ARTIFACT_STRUCTURE_NOT_VALIDATED")
    checks["passed"] = passed
    checks["qualification_outcome"] = "QUALIFIED" if passed else "BLOCKED"
    return QualificationResult(qualification_version, passed, checks)
