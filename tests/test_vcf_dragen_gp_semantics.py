from __future__ import annotations

import hashlib

import pytest

from backend.app.domain import vcf_validation as validation


def _vcf(path, gp_value: str) -> None:
    path.write_text(
        "##fileformat=VCFv4.2\n"
        '##source=DRAGEN_SNV\n'
        '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">\n'
        '##FORMAT=<ID=GP,Number=G,Type=Float,Description="Genotype posterior probabilities">\n'
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tHG002\n"
        f"chr20\t100\t.\tA\tC\t50\tPASS\t.\tGT:GP\t0/1:{gp_value}\n",
        encoding="utf-8",
    )


def test_standard_gp_probability_values_pass(tmp_path):
    source = tmp_path / "standard.vcf"
    _vcf(source, "0.1,0.8,0.1")
    result = validation.validate_vcf_strict(source)
    assert result["records"] == 1
    assert result["caller_semantic_attestation"] is None
    assert result["caller_semantic_compatibility_review_required"] is False


def test_standard_gp_value_above_one_fails_without_attestation(tmp_path):
    source = tmp_path / "standard.vcf"
    _vcf(source, "0.1,3.1662e+00,0.1")
    with pytest.raises(validation.StrictVCFValidationError) as error:
        validation.validate_vcf_strict(source)
    assert error.value.code == "VCF_FIELD_TYPE_INVALID"
    assert "3.1662e+00" in str(error.value)


def test_verified_dragen_profile_accepts_phred_gp_but_requires_review(tmp_path, monkeypatch):
    source = tmp_path / "dragen.vcf"
    _vcf(source, "0.1,3.1662e+00,12.5")
    monkeypatch.setattr(
        validation,
        "_verify_dragen_42_gp_attestation",
        lambda _path, _attestation: {
            "status": "VERIFIED_PINNED_PUBLIC_DATASET_FIXTURE",
            "caller_profile_id": "dragen_snv_germline",
            "caller_release": "4.2",
            "field": "FORMAT/GP",
            "scale": "PHRED_SCALED_POSTERIOR_GENOTYPE_VALUES",
            "clinical_review_required": True,
        },
    )
    result = validation.validate_vcf_strict(source, caller_attestation={"fixture": "pinned"})
    assert result["records"] == 1
    assert result["caller_semantic_attestation"]["caller_release"] == "4.2"
    assert result["caller_semantic_compatibility_review_required"] is True
    assert result["caller_provenance"]["caller_semantic_compatibility_review_required"] is True
    assert result["caller_provenance"]["field_semantic_deviations"][-1]["field_id"] == "GP"


def test_phred_gp_still_rejects_negative_values(tmp_path, monkeypatch):
    source = tmp_path / "dragen.vcf"
    _vcf(source, "0.1,-3.0,12.5")
    monkeypatch.setattr(
        validation,
        "_verify_dragen_42_gp_attestation",
        lambda _path, _attestation: {"status": "VERIFIED_PINNED_PUBLIC_DATASET_FIXTURE"},
    )
    with pytest.raises(validation.StrictVCFValidationError) as error:
        validation.validate_vcf_strict(source, caller_attestation={"fixture": True})
    assert error.value.code == "VCF_FIELD_TYPE_INVALID"


def test_dragen_attestation_rejects_missing_source_binding(tmp_path):
    source = tmp_path / "dragen.vcf"
    _vcf(source, "0.1,3.1662e+00,12.5")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    attestation = {
        "schema_version": 1,
        "caller_profile_id": "dragen_snv_germline",
        "caller_release": "4.2",
        "source_record_url": "https://zenodo.org/records/8350256",
        "source_filename": "HG002_35x.hard-filtered.vcf.gz",
        "source_md5": "388f58faa52a8811fe19b06533d2c3d5",
        "semantic_deviation": "FORMAT/GP_PHRED_SCALE",
        "source_sha256": digest,
        "artifact_sha256": digest,
    }
    with pytest.raises(validation.StrictVCFValidationError) as error:
        validation._verify_dragen_42_gp_attestation(source, attestation)
    assert error.value.code == "VCF_CALLER_ATTESTATION_INVALID"


def _dragen_real_header_vcf(path, gp_value: str) -> None:
    """Header lines as written by DRAGEN 4.2.4 (PrecisionFDA v2 HG002, Zenodo record 8350256)."""
    path.write_text(
        "##fileformat=VCFv4.2\n"
        "##source=DRAGEN_SNV\n"
        '##DRAGENCommandLine=<ID=dragen,Version="SW: 07.031.676.4.2.4, HW: 07.031.676",Date="Sun Sep 17 20:09:08 PDT 2023",CommandLineOptions="--enable-variant-caller=true">\n'
        '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">\n'
        '##FORMAT=<ID=GP,Number=G,Type=Float,Description="Phred-scaled posterior probabilities for genotypes as defined in the VCF specification">\n'
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tHG002\n"
        f"chr20\t100\t.\tA\tC\t50\tPASS\t.\tGT:GP\t0/1:{gp_value}\n",
        encoding="utf-8",
    )


def test_real_dragen_file_declaring_phred_gp_is_accepted_and_flagged(tmp_path):
    """AWS R1 run: every real DRAGEN delivery was rejected ("GP value '15.419' does not conform")."""
    source = tmp_path / "dragen.vcf"
    _dragen_real_header_vcf(source, "3.1662e+00,1.5337e+01,3.1125e+00")
    result = validation.validate_vcf_strict(source)
    assert result["records"] == 1
    assert result["caller_semantic_compatibility_review_required"] is True
    deviation = result["caller_provenance"]["field_semantic_deviations"][-1]
    assert (deviation["field_id"], deviation["status"]) == ("GP", "HEADER_DECLARED_PHRED_SCALE")
    assert result["caller_provenance"]["caller_version"] == "4.2.4"


def test_negative_phred_gp_is_still_invalid(tmp_path):
    source = tmp_path / "dragen.vcf"
    _dragen_real_header_vcf(source, "3.1,-1.0,2.0")
    with pytest.raises(validation.StrictVCFValidationError):
        validation.validate_vcf_strict(source)


def _attestation_for(path, source_path) -> dict:
    return {
        "schema_version": 1,
        "caller_profile_id": "dragen_snv_germline",
        "caller_release": "4.2",
        "source_record_url": "https://zenodo.org/records/8350256",
        "source_filename": "HG002_35x.hard-filtered.vcf.gz",
        "source_md5": "388f58faa52a8811fe19b06533d2c3d5",
        "semantic_deviation": "FORMAT/GP_PHRED_SCALE",
        "source_sha256": hashlib.sha256(source_path.read_bytes()).hexdigest(),
        "artifact_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "source_artifact_path": str(source_path),
    }


def test_the_pinned_public_file_declares_a_patch_of_4_2_and_is_accepted(tmp_path, monkeypatch):
    """N334: the pinned PrecisionFDA HG002 delivery declares DRAGEN 4.2.4, and the check took only 4.2 and 4.2.0.

    Every run of the real-file job therefore ended with "GP semantic attestation conflicts with the VCF-declared caller
    release" on a file whose bytes the same attestation had just verified by MD5 and SHA-256.
    """
    source = tmp_path / "dragen.vcf"
    _dragen_real_header_vcf(source, "3.1662e+00,1.5337e+01,3.1125e+00")
    pinned = tmp_path / "HG002_35x.hard-filtered.vcf.gz"
    pinned.write_bytes(b"the pinned public bytes")
    attestation = _attestation_for(source, pinned)
    monkeypatch.setattr(validation.hashlib, "md5",
                        lambda *a, **k: type("D", (), {"update": lambda self, _b: None,
                                                       "hexdigest": lambda self: "388f58faa52a8811fe19b06533d2c3d5"})())
    verified = validation._verify_dragen_42_gp_attestation(source, attestation)
    assert verified["caller_release"] == "4.2"
    assert verified["status"] == "VERIFIED_PINNED_PUBLIC_DATASET_FIXTURE"


def test_a_release_outside_the_4_2_line_is_still_refused(tmp_path, monkeypatch):
    source = tmp_path / "dragen.vcf"
    _dragen_real_header_vcf(source, "3.1662e+00,1.5337e+01,3.1125e+00")
    source.write_text(source.read_text(encoding="utf-8").replace("07.031.676.4.2.4", "07.031.676.4.3.0"),
                      encoding="utf-8")
    pinned = tmp_path / "HG002_35x.hard-filtered.vcf.gz"
    pinned.write_bytes(b"the pinned public bytes")
    monkeypatch.setattr(validation.hashlib, "md5",
                        lambda *a, **k: type("D", (), {"update": lambda self, _b: None,
                                                       "hexdigest": lambda self: "388f58faa52a8811fe19b06533d2c3d5"})())
    with pytest.raises(validation.StrictVCFValidationError) as error:
        validation._verify_dragen_42_gp_attestation(source, _attestation_for(source, pinned))
    assert error.value.code == "VCF_CALLER_ATTESTATION_RELEASE_CONFLICT"
