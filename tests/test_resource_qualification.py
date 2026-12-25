import json
import shutil
from gzip import open as gzip_open
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.app.domain.resource_qualification import qualify_resource
from backend.app.infrastructure.db.models import Resource, ResourceStaging


def _resource(tmp_path: Path, *, checksum: str | None, license_status: str = "NOT_REQUIRED", checksum_status: str = "PUBLISHED_AND_VERIFIED"):
    artifact = tmp_path / "ClinVarVCVRelease_2026-09.xml.gz"
    with gzip_open(artifact, "wb") as handle:
        handle.write(b"<Release><ClinVarVariationRelease/></Release>")
    return Resource(
        name="ClinVar", provider="NCBI ClinVar", resource_type="EVIDENCE",
        version="2026-09", genome_build=None, access_method="HTTPS",
        license_text=None, checksum=checksum, location=str(artifact),
        population_definition=None, metadata_json={"source_contract": {
            "publisher": "NCBI ClinVar",
            "canonical_source_url": "https://www.ncbi.nlm.nih.gov/clinvar/",
            "artifact_url": "https://ftp.ncbi.nlm.nih.gov/pub/clinvar/xml/ClinVarVCVRelease_2026-09.xml.gz",
            "release_identity": "2026-09", "access_mode": "PUBLIC",
            "license_status": license_status, "checksum_status": checksum_status,
            "authority_evidence_url": "https://www.ncbi.nlm.nih.gov/clinvar/docs/maintenance_use/",
        }, "execution": {
            "provider_id": "NCBI ClinVar",
            "provider_version": "release-xml-v1",
            "access_method": "HTTPS",
            "endpoint": "https://ftp.ncbi.nlm.nih.gov/pub/clinvar/xml/ClinVarVCVRelease_2026-09.xml.gz",
            "dataset": "ClinVar VCV XML",
        }},
    )


def _staging(resource: Resource, *, status: str = "STAGED") -> ResourceStaging:
    artifact_path = Path(str(resource.location))
    artifact_bytes = artifact_path.read_bytes() if artifact_path.is_file() else b""
    return ResourceStaging(
        id=uuid4(),
        resource_id=resource.id,
        resource_version=resource.version,
        staging_key=f"test:{resource.version}",
        source_uri="test-source",
        destination_uri=str(resource.location),
        storage_backend="LOCAL_FILESYSTEM",
        status=status,
        expected_sha256=resource.checksum,
        observed_sha256=sha256(artifact_bytes).hexdigest() if artifact_bytes else None,
        expected_size_bytes=artifact_path.stat().st_size if artifact_path.is_file() else None,
        observed_size_bytes=artifact_path.stat().st_size if artifact_path.is_file() else None,
        metadata_json={},
    )


def test_qualification_computes_integrity_and_structure(tmp_path):
    result = qualify_resource((resource := _resource(tmp_path, checksum=None, checksum_status="NOT_PUBLISHED")), staging=_staging(resource))
    assert result.passed is False
    assert "AUTHORITATIVE_CHECKSUM_UNVERIFIED" in result.blockers
    assert result.checks["artifact_validation"] == "GZIP_XML_WELL_FORMED"
    assert result.checks["xml_element_count"] == 2


def test_published_checksum_mismatch_is_blocking(tmp_path):
    result = qualify_resource((resource := _resource(tmp_path, checksum="0" * 64)), staging=_staging(resource))
    assert result.passed is False
    assert "CHECKSUM_MISMATCH" in result.blockers


def test_license_review_is_blocking(tmp_path):
    result = qualify_resource((resource := _resource(tmp_path, checksum=None, license_status="REVIEW_REQUIRED", checksum_status="NOT_PUBLISHED")), staging=_staging(resource))
    assert result.passed is False
    assert "LICENSE_REVIEW_REQUIRED" in result.blockers


def test_missing_staging_is_actionable(tmp_path):
    resource = _resource(tmp_path, checksum="1" * 64)
    resource.location = "/var/lib/siraloom/staged/missing.xml.gz"
    result = qualify_resource(resource)
    assert result.passed is False
    assert "STAGING_RECORD_REQUIRED" in result.blockers
    assert result.checks["qualification_outcome"] == "BLOCKED"

def test_qualification_requires_execution_contract(tmp_path):
    resource = _resource(tmp_path, checksum=None, checksum_status="NOT_PUBLISHED")
    resource.metadata_json.pop("execution")
    result = qualify_resource(resource, staging=_staging(resource))
    assert result.passed is False
    assert "EXECUTION_CONTRACT_INVALID" in result.blockers


def test_qualification_records_execution_contract(tmp_path):
    result = qualify_resource(_resource(tmp_path, checksum=None, checksum_status="NOT_PUBLISHED"))
    assert result.checks["execution_contract"]["provider_id"] == "NCBI ClinVar"


def test_clinvar_qualification_validates_beyond_first_megabyte(tmp_path):
    artifact = tmp_path / "ClinVarVCVRelease_2026-09.xml.gz"
    payload = b"<Release><ClinVarVariationRelease>" + (b"x" * (1024 * 1024 + 128)) + b"</broken>"
    with gzip_open(artifact, "wb") as handle:
        handle.write(payload)

    resource = _resource(tmp_path, checksum=None, checksum_status="NOT_PUBLISHED")
    artifact = Path(resource.location)
    with gzip_open(artifact, "wb") as handle:
        handle.write(payload)

    result = qualify_resource(resource, staging=_staging(resource))

    assert result.passed is False
    assert result.checks["artifact_validation"].startswith("INVALID:")
    assert "ARTIFACT_STRUCTURE_NOT_VALIDATED" in result.blockers


def _reference_resource(tmp_path: Path, *, toolchain):
    fasta = tmp_path / "GRCh38.fa"
    fasta.write_text(">1\nCAAAAAC\n", encoding="utf-8")
    return Resource(
        name="GRCh38 reference",
        provider="ReferenceProvider",
        resource_type="REFERENCE_PACKAGE",
        version="GRCh38-v1",
        genome_build="GRCh38",
        access_method="LOCAL",
        license_text=None,
        checksum=None,
        location=str(fasta),
        population_definition=None,
        organization_id=None,
        metadata_json={
            "source_contract": {
                "publisher": "Reference Authority",
                "canonical_source_url": "https://example.org/reference",
                "artifact_url": "https://example.org/reference/GRCh38.fa",
                "release_identity": "GRCh38-v1",
                "access_mode": "PUBLIC",
                "license_status": "NOT_REQUIRED",
                "checksum_status": "NOT_PUBLISHED",
                "authority_evidence_url": "https://example.org/reference/docs",
            },
            "execution": {
                "provider_id": "ReferenceProvider",
                "provider_version": "reference-v1",
                "access_method": "LOCAL",
                "location": str(fasta),
                "toolchain": toolchain,
            },
        },
    )


def test_reference_qualification_requires_governed_bcftools_version(tmp_path):
    result = qualify_resource((resource := _reference_resource(tmp_path, toolchain=None)), staging=_staging(resource))
    assert result.passed is False
    assert "BCFTOOLS_TOOLCHAIN_NOT_DECLARED" in result.blockers


def test_reference_qualification_records_governed_bcftools_version(tmp_path):
    resource = _reference_resource(tmp_path, toolchain={"bcftools": {"version": "1.19"}})
    result = qualify_resource(resource, staging=_staging(resource))
    assert result.checks["bcftools_tool"] == "bcftools"
    assert result.checks["bcftools_version"] == "1.19"
    assert result.checks["bcftools_execution"] == "DECLARED_NOT_EXECUTED"



def test_qualification_blocks_missing_observed_staging_evidence(tmp_path):
    resource = _resource(tmp_path, checksum=None)
    actual = sha256(Path(resource.location).read_bytes()).hexdigest()
    resource.checksum = actual
    staging = _staging(resource)
    staging.observed_sha256 = None
    staging.observed_size_bytes = None

    result = qualify_resource(resource, staging=staging)

    assert result.passed is False
    assert "STAGING_OBSERVED_CHECKSUM_MISSING" in result.blockers
    assert "STAGING_OBSERVED_SIZE_MISSING" in result.blockers


def test_qualification_blocks_mismatched_observed_staging_checksum(tmp_path):
    resource = _resource(tmp_path, checksum=None)
    resource.checksum = sha256(Path(resource.location).read_bytes()).hexdigest()
    staging = _staging(resource)
    staging.observed_sha256 = "0" * 64

    result = qualify_resource(resource, staging=staging)

    assert result.passed is False
    assert "STAGING_OBSERVED_CHECKSUM_MISMATCH" in result.blockers


def test_qualification_blocks_mismatched_observed_staging_size(tmp_path):
    resource = _resource(tmp_path, checksum=None)
    resource.checksum = sha256(Path(resource.location).read_bytes()).hexdigest()
    staging = _staging(resource)
    staging.observed_size_bytes += 1

    result = qualify_resource(resource, staging=staging)

    assert result.passed is False
    assert "STAGING_OBSERVED_SIZE_MISMATCH" in result.blockers


def test_qualification_blocks_mismatched_expected_staging_size(tmp_path):
    resource = _resource(tmp_path, checksum=None)
    resource.checksum = sha256(Path(resource.location).read_bytes()).hexdigest()
    staging = _staging(resource)
    staging.expected_size_bytes += 1

    result = qualify_resource(resource, staging=staging)

    assert result.passed is False
    assert "STAGING_EXPECTED_SIZE_MISMATCH" in result.blockers


def test_qualification_blocks_unverified_staging(tmp_path):
    resource = _resource(tmp_path, checksum="1" * 64)
    result = qualify_resource(resource, staging=_staging(resource, status="INTEGRITY_FAILED"))
    assert result.passed is False
    assert "STAGING_NOT_VERIFIED" in result.blockers


def test_qualification_blocks_staging_identity_mismatch(tmp_path):
    resource = _resource(tmp_path, checksum="1" * 64)
    staging = _staging(resource)
    staging.resource_version = "different-version"
    result = qualify_resource(resource, staging=staging)
    assert result.passed is False
    assert "STAGING_RESOURCE_IDENTITY_MISMATCH" in result.blockers


def _vep_resource(tmp_path: Path):
    binary = tmp_path / "vep"
    binary.write_text("fixture binary", encoding="utf-8")
    cache_archive = tmp_path / "vep-cache-115.tar.gz"
    cache_archive.write_bytes(b"fixture cache archive")
    cache_dir = tmp_path / "installed-vep-cache"
    cache_dir.mkdir()
    cache_file = cache_dir / "fixture.dat"
    cache_file.write_bytes(b"qualified fixture cache bytes")
    cache_sha256 = sha256(cache_archive.read_bytes()).hexdigest()
    manifest = tmp_path / "vep-cache-manifest.json"
    manifest.write_text(json.dumps({
        "schema": "siraloom.vep-cache-manifest.v1",
        "cache_version": "115",
        "species": "homo_sapiens",
        "assembly": "GRCh38",
        "source_artifact_sha256": cache_sha256,
        "files": [{
            "path": "fixture.dat",
            "sha256": sha256(cache_file.read_bytes()).hexdigest(),
            "size_bytes": cache_file.stat().st_size,
        }],
    }, sort_keys=True), encoding="utf-8")
    resource = Resource(
        name="VEP 115 GRCh38",
        provider="VEP",
        resource_type="ANNOTATION",
        version="115",
        genome_build="GRCh38",
        access_method="LOCAL",
        license_text=None,
        checksum=cache_sha256,
        location=str(cache_archive),
        population_definition=None,
        organization_id=None,
        metadata_json={
            "source_contract": {
                "publisher": "Ensembl",
                "canonical_source_url": "https://www.ensembl.org/info/docs/tools/vep/",
                "artifact_url": "https://ftp.ensembl.org/pub/release-115/variation/vep-cache/",
                "release_identity": "115",
                "access_mode": "LOCAL_ONLY",
                "license_status": "NOT_REQUIRED",
                "checksum_status": "PUBLISHED_AND_VERIFIED",
                "authority_evidence_url": "https://www.ensembl.org/info/docs/tools/vep/script/vep_cache.html",
            },
            "execution": {
                "provider_id": "VEP",
                "provider_version": "115",
                "access_method": "LOCAL",
                "location": str(cache_archive),
                "dataset": "Ensembl VEP cache",
                "toolchain": {
                    "vep_binary": str(binary),
                    "cache_dir": str(cache_dir),
                    "cache_version": "115",
                    "assembly": "GRCh38",
                    "cache_manifest": str(manifest),
                    "cache_manifest_sha256": sha256(manifest.read_bytes()).hexdigest(),
                    "cache_artifact_sha256": cache_sha256,
                    "vep_binary_sha256": sha256(binary.read_bytes()).hexdigest(),
                },
            },
        },
    )
    return resource, binary


def test_vep_qualification_executes_version_and_offline_cache_preflight(monkeypatch, tmp_path):
    resource, _binary = _vep_resource(tmp_path)
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        if command[-1] == "--version":
            return SimpleNamespace(returncode=0, stdout="ensembl-vep 115.2", stderr="")
        return SimpleNamespace(
            returncode=0,
            stdout="Cache version 115; species homo_sapiens; assembly GRCh38",
            stderr="",
        )

    monkeypatch.setattr("backend.app.adapters.annotation.vep.subprocess.run", fake_run)

    result = qualify_resource(resource, staging=_staging(resource))

    assert result.passed is True
    assert result.checks["vep_runtime"]["status"] == "VERIFIED"
    assert result.checks["vep_runtime"]["assembly"] == "GRCh38"
    assert result.checks["vep_runtime"]["cache_artifact_sha256"] == resource.checksum
    assert len(calls) == 2
    assert "--offline" in calls[1]
    assert "--show_cache_info" in calls[1]


def test_vep_qualification_blocks_binary_release_mismatch(monkeypatch, tmp_path):
    resource, _binary = _vep_resource(tmp_path)
    monkeypatch.setattr(
        "backend.app.adapters.annotation.vep.subprocess.run",
        lambda *_args, **_kwargs: SimpleNamespace(
            returncode=0, stdout="ensembl-vep 114.9", stderr=""
        ),
    )

    result = qualify_resource(resource, staging=_staging(resource))

    assert result.passed is False
    assert "VEP_RUNTIME_PREFLIGHT_FAILED" in result.blockers
    assert result.checks["vep_runtime"]["status"] == "BLOCKED"


def test_vep_qualification_blocks_manifest_artifact_digest_mismatch(monkeypatch, tmp_path):
    resource, _binary = _vep_resource(tmp_path)
    execution = resource.metadata_json["execution"]
    execution["toolchain"]["cache_artifact_sha256"] = "0" * 64
    monkeypatch.setattr(
        "backend.app.adapters.annotation.vep.subprocess.run",
        lambda command, **_kwargs: SimpleNamespace(
            returncode=0,
            stdout="ensembl-vep 115.2" if command[-1] == "--version" else "cache info",
            stderr="",
        ),
    )

    result = qualify_resource(resource, staging=_staging(resource))

    assert result.passed is False
    assert "VEP_CACHE_ARTIFACT_DIGEST_MISMATCH" in result.blockers
    assert "VEP_RUNTIME_PREFLIGHT_FAILED" in result.blockers


def test_vep_qualification_requires_staged_resource_artifact(tmp_path):
    resource, _binary = _vep_resource(tmp_path)
    result = qualify_resource(resource)

    assert result.passed is False
    assert "VEP_RESOURCE_ARTIFACT_NOT_STAGED" in result.blockers
    assert result.checks["vep_runtime"]["status"] == "NOT_RUN"


GNOMAD_FIXTURE_VCF = (
    "##fileformat=VCFv4.2\n"
    + "".join(f'##INFO=<ID={k}_joint,Number=A,Type=Float,Description="x">\n' for k in ("AC", "AN", "AF", "nhomalt"))
    + "##contig=<ID=chr1,length=248956422>\n"
    + "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
    + "chr1\t11796321\t.\tG\tA\t.\tPASS\tAC_joint=300000;AN_joint=1000000;AF_joint=0.3;nhomalt_joint=0\n"
)


def _tabix_index(resource) -> Path:
    """A real index next to the fixture (the release probe reads the file through tabix)."""
    import subprocess

    if not shutil.which("tabix"):
        pytest.skip("tabix not installed")
    subprocess.run(["tabix", "-f", "-p", "vcf", str(resource.location)], check=True)
    return Path(str(resource.location) + ".tbi")


def _gnomad_resource(tmp_path: Path):
    from backend.app.domain.vcf_compression import BGZFWriter

    artifact = tmp_path / "gnomad.joint.v4.1.vcf.gz"
    with BGZFWriter(artifact) as writer:
        writer.write(GNOMAD_FIXTURE_VCF.encode())
    checksum = sha256(artifact.read_bytes()).hexdigest()
    return Resource(
        id=uuid4(), name="gnomAD v4.1 joint", provider="gnomad-local-tabix", resource_type="POPULATION",
        version="4.1", genome_build="GRCh38", access_method="LOCAL", license_text=None,
        checksum=checksum, location=str(artifact), population_definition=None, organization_id=None,
        metadata_json={"source_contract": {
            "publisher": "Broad Institute gnomAD",
            "canonical_source_url": "https://gnomad.broadinstitute.org/",
            "artifact_url": "https://gnomad-public-us-east-1.s3.amazonaws.com/release/4.1/vcf/joint/",
            "release_identity": "4.1", "access_mode": "LOCAL_ONLY",
            "license_status": "NOT_REQUIRED", "checksum_status": "PUBLISHED_AND_VERIFIED",
            "authority_evidence_url": "https://gnomad.broadinstitute.org/downloads",
        }, "execution": {
            "provider_id": "gnomad-local-tabix", "provider_version": "vcf-tabix",
            "access_method": "LOCAL", "location": str(artifact), "dataset": "gnomAD v4.1 joint",
            "toolchain": {"field_suffix": "_joint"},
        }},
    )


def test_local_gnomad_qualification_requires_tabix_index(tmp_path):
    resource = _gnomad_resource(tmp_path)
    result = qualify_resource(resource, staging=_staging(resource))
    assert result.passed is False
    assert "TABIX_INDEX_MISSING" in result.blockers


def test_local_gnomad_qualification_accepts_index_staged_with_artifact(tmp_path):
    resource = _gnomad_resource(tmp_path)
    index = _tabix_index(resource)
    staging = _staging(resource)
    staging.metadata_json = {"index_files": [{"suffix": ".tbi", "path": str(index), "sha256": sha256(index.read_bytes()).hexdigest()}]}
    result = qualify_resource(resource, staging=staging)
    assert result.checks["release_probe"]["status"] in {"PASS", "REVIEW"}
    assert "TABIX_INDEX_MISSING" not in result.blockers
    assert "TABIX_INDEX_NOT_STAGED_WITH_ARTIFACT" not in result.blockers
    assert result.checks["tabix_index"][0]["matches_staging_record"] is True
    assert result.passed is True, result.blockers


def test_local_gnomad_qualification_detects_index_replaced_after_staging(tmp_path):
    resource = _gnomad_resource(tmp_path)
    index = Path(str(resource.location) + ".tbi")
    index.write_bytes(b"substituted-index")
    staging = _staging(resource)
    staging.metadata_json = {"index_files": [{"suffix": ".tbi", "path": str(index), "sha256": sha256(b"tabix-index").hexdigest()}]}
    result = qualify_resource(resource, staging=staging)
    assert "TABIX_INDEX_NOT_STAGED_WITH_ARTIFACT" in result.blockers


def _derived(resource, digest):
    contract = resource.metadata_json["source_contract"]
    contract["checksum_status"] = "LABORATORY_DERIVED"
    contract["derivation"] = {
        "parent_release": "gnomAD v4.1 joint",
        "parent_artifacts": [{"url": "https://gnomad-public-us-east-1.s3.amazonaws.com/release/4.1/vcf/joint/gnomad.joint.v4.1.sites.chr1.vcf.bgz"}],
        "method": "bcftools view -R capture.bed | bcftools annotate -x ^INFO/AF_joint,...",
        "tools": {"bcftools": "1.25"},
        "derived_sha256": digest,
        "scope": "laboratory capture regions",
    }
    return resource


def test_laboratory_derived_subset_qualifies_with_matching_derivation(tmp_path):
    resource = _gnomad_resource(tmp_path)
    _derived(resource, resource.checksum)
    index = _tabix_index(resource)
    staging = _staging(resource)
    staging.metadata_json = {"index_files": [{"suffix": ".tbi", "path": str(index), "sha256": sha256(index.read_bytes()).hexdigest()}]}
    result = qualify_resource(resource, staging=staging)
    assert result.passed is True, result.blockers
    assert result.checks["laboratory_derivation"]["staged_bytes_match_derivation"] is True


def test_laboratory_derived_subset_blocks_when_bytes_differ_from_derivation(tmp_path):
    resource = _gnomad_resource(tmp_path)
    _derived(resource, "a" * 64)
    result = qualify_resource(resource, staging=_staging(resource))
    assert "DERIVED_ARTIFACT_DIGEST_MISMATCH" in result.blockers


def test_laboratory_derived_requires_derivation_record(tmp_path):
    resource = _gnomad_resource(tmp_path)
    resource.metadata_json["source_contract"]["checksum_status"] = "LABORATORY_DERIVED"
    result = qualify_resource(resource, staging=_staging(resource))
    assert result.passed is False
    assert "SOURCE_CONTRACT_INVALID" in result.blockers


def test_clinvar_qualification_builds_the_derived_index_used_by_analyses(tmp_path, monkeypatch):
    """Live lab: the first exome analysis spent hours building the ClinVar index in its evidence
    step. Qualification now builds it, and the analysis-time provider reuses it."""
    from backend.app.adapters.evidence.clinvar import clinvar_index_path
    from backend.app.config import settings
    from tests.test_clinvar_adapter import _write_fixture

    monkeypatch.setattr(settings, "resource_cache_root", str(tmp_path / "cache"))
    monkeypatch.setattr(settings, "clinvar_index_at_qualification", True)
    resource = _resource(tmp_path, checksum=None, checksum_status="NOT_PUBLISHED")
    (tmp_path / "release").mkdir()
    xml = _write_fixture(tmp_path / "release")
    resource.id = uuid4()
    resource.genome_build = "GRCh38"
    resource.location = str(xml)
    result = qualify_resource(resource, staging=_staging(resource))
    assert result.checks["artifact_validation"] == "GZIP_XML_WELL_FORMED"
    index = result.checks["derived_indexes"]["GRCh38"]
    assert index["records"] > 0 and index["reused_existing_index"] is False
    path = clinvar_index_path(settings.resource_cache_root, resource.id, resource.version, "GRCh38")
    assert Path(index["index_path"]) == path and path.is_file()

    again = qualify_resource(resource, staging=_staging(resource))
    assert again.checks["derived_indexes"]["GRCh38"]["reused_existing_index"] is True
    assert again.checks["derived_indexes"]["GRCh38"]["index_sha256"] == index["index_sha256"]


def test_build_agnostic_clinvar_release_is_indexed_for_both_builds(tmp_path, monkeypatch):
    from backend.app.config import settings
    from tests.test_clinvar_adapter import _write_fixture

    monkeypatch.setattr(settings, "resource_cache_root", str(tmp_path / "cache"))
    monkeypatch.setattr(settings, "clinvar_index_at_qualification", True)
    resource = _resource(tmp_path, checksum=None, checksum_status="NOT_PUBLISHED")
    (tmp_path / "release").mkdir()
    resource.id = uuid4()
    resource.location = str(_write_fixture(tmp_path / "release"))
    assert resource.genome_build is None
    result = qualify_resource(resource, staging=_staging(resource))
    assert set(result.checks["derived_indexes"]) == {"GRCh38", "GRCh37"}
    assert result.checks["derived_indexes"]["GRCh38"]["records"] > 0
