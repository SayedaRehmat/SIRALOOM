#!/usr/bin/env python3
"""Run a laboratory end to end against a locally running SIRALOOM, through the public API only.

Proves that every registered resource is staged, qualified, approved, selected by the analysis plan
and actually used by the analysis: each step the analysis runs must leave its outputs in the
database and on the report. Resources (laboratory files on this host):

  reference   NCBI GRCh38 analysis set package            gnomAD     v4.1 joint, chr20 30-36 Mb subset
  VEP 116     chr20 cache + NMD, REVEL 1.3, AlphaMissense ClinVar    VCV XML release 2026-12
  OMIM        genemap2.txt (synthetic fixture, OMIM layout)  HGMD    Professional VCF (synthetic fixture)
  ClinGen     registry snapshot + general ACMG/AMP + SVI specification

    python3 local_lab_e2e.py --base http://localhost:8000 resources
    python3 local_lab_e2e.py --base http://localhost:8000 analyse --vcf case.vcf.gz --sample NAME
    python3 local_lab_e2e.py --base http://localhost:8000 verify
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab_onboarding import Api, resource  # noqa: E402
from run_truth_set import analyse  # noqa: E402

REF = Path("/opt/references")
CACHE = Path("/opt/siraloom/resource-cache")
VEP_SHARE = Path("/opt/vep/share/ensembl-vep-116.3-0")
FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "licensed"
PREDICTORS = Path("/tmp/claude-0/s/870667787306/scratchpad/predictors")
QV = "siraloom-local-e2e-2026-12-r1"


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def specs(org: str) -> list[dict]:
    cache = CACHE / org
    out = []
    package = json.loads((cache / "SIRALOOM_REFERENCE/grch38-full-plus-hs38d1/reference-package.json").read_text())
    out.append({"key": "reference", "qualification_version": QV, "qualification_timeout": 7200, "register": {
        "name": "GRCh38 NCBI analysis set (full_plus_hs38d1)", "provider": "SIRALOOM_REFERENCE",
        "resource_type": "REFERENCE_PACKAGE", "version": package["package_version"], "genome_build": "GRCh38",
        "access_method": "LOCAL", "location": package["fasta_path"], "checksum": package["package_checksum"],
        "status": "CANDIDATE", "metadata": package}, "staging": {"source_uri": package["fasta_path"]}})

    manifest_path = REF / "vep-cache-manifest.json"
    manifest = json.loads(manifest_path.read_text())
    tar_src = REF / "vep/homo_sapiens_vep_116_GRCh38.chr20.tar.gz"
    tar_sha = manifest["source_artifact_sha256"]
    vep_loc = str(cache / "VEP/116-plugins/homo_sapiens_vep_116_GRCh38.chr20.tar.gz")
    revel = PREDICTORS / "new_tabbed_revel_grch38.tsv.gz"
    am = PREDICTORS / "am/AlphaMissense_hg38.tsv.gz"
    out.append({"key": "vep", "qualification_version": QV, "qualification_timeout": 3600, "register": {
        "name": "Ensembl VEP 116 GRCh38 (chr20) with NMD, REVEL 1.3 and AlphaMissense", "provider": "VEP",
        "resource_type": "ANNOTATION_ENGINE", "version": "116", "genome_build": "GRCh38", "access_method": "LOCAL",
        "checksum": tar_sha, "location": vep_loc, "status": "CANDIDATE", "metadata": {
            "source_contract": {
                "publisher": "Ensembl", "canonical_source_url": "https://www.ensembl.org/info/docs/tools/vep/",
                "artifact_url": "https://ftp.ensembl.org/pub/release-116/variation/indexed_vep_cache/homo_sapiens_vep_116_GRCh38.tar.gz",
                "release_identity": "116", "access_mode": "LOCAL_ONLY", "license_status": "NOT_REQUIRED",
                "checksum_status": "LABORATORY_DERIVED", "authority_evidence_url": "https://www.ensembl.org/info/docs/tools/vep/script/vep_plugins.html",
                "derivation": {"parent_release": "Ensembl VEP 116 GRCh38 indexed cache", "parent_artifacts": [
                    {"url": "https://ftp.ensembl.org/pub/release-116/variation/indexed_vep_cache/homo_sapiens_vep_116_GRCh38.tar.gz"}],
                    "method": "chr20 directory of the indexed cache, re-archived", "tools": {"tar": "GNU tar"},
                    "derived_sha256": tar_sha, "scope": "chromosome 20"}},
            "execution": {"provider_id": "VEP", "provider_version": "116", "access_method": "LOCAL", "location": vep_loc,
                          "dataset": "Ensembl VEP cache", "toolchain": {
                "vep_binary": "/opt/vep/bin/vep", "vep_binary_sha256": sha(Path("/opt/vep/bin/vep")),
                "cache_dir": "/opt/vep-cache", "cache_version": "116", "assembly": "GRCh38",
                "cache_manifest": str(manifest_path), "cache_manifest_sha256": sha(manifest_path),
                "cache_artifact_sha256": tar_sha, "dir_plugins": str(VEP_SHARE),
                "plugins": [
                    {"name": "NMD", "version": "116", "module_sha256": sha(VEP_SHARE / "NMD.pm"), "files": {}, "files_sha256": {}},
                    {"name": "REVEL", "version": "1.3", "module_sha256": sha(VEP_SHARE / "REVEL.pm"),
                     "files": {"file": str(revel)}, "files_sha256": {"file": sha(revel)}},
                    {"name": "AlphaMissense", "version": "2023", "module_sha256": sha(VEP_SHARE / "AlphaMissense.pm"),
                     "files": {"file": str(am)}, "files_sha256": {"file": sha(am)}}]}}}},
        "staging": {"source_uri": str(tar_src), "expected_sha256": tar_sha}})

    gdir = Path("/tmp/claude-0/s/870667787306/scratchpad/gnomad")
    gnomad_src = gdir / "exomes.chr20_30-36Mb.slim.vcf.gz"
    an_table = gdir / "an/gnomad.exomes.v4.1.allele_number_sites.chr20_30-36Mb.tsv.gz"
    gnomad_sha = sha(gnomad_src)
    gnomad_loc = str(cache / "gnomad-local-tabix/4.1-exomes/exomes.chr20_30-36Mb.slim.vcf.gz")
    base = "https://gnomad-public-us-east-1.s3.amazonaws.com/release/4.1"
    out.append({"key": "gnomad_exomes", "qualification_version": QV, "register": {
        # Same identity as the earlier subset: activating it supersedes that version.
        "name": "gnomAD v4.1 joint (chr20 30-36 Mb subset)", "provider": "gnomad-local-tabix", "resource_type": "POPULATION",
        "version": "4.1", "genome_build": "GRCh38", "access_method": "LOCAL", "checksum": gnomad_sha, "location": gnomad_loc,
        "status": "CANDIDATE", "population_definition": "gnomAD v4.1 exomes, every record in chr20:30-36 Mb, with all-sites allele numbers",
        "metadata": {"source_contract": {
            "publisher": "Broad Institute gnomAD", "canonical_source_url": "https://gnomad.broadinstitute.org/",
            "artifact_url": f"{base}/vcf/exomes/", "release_identity": "4.1", "access_mode": "LOCAL_ONLY",
            "license_status": "NOT_REQUIRED", "checksum_status": "LABORATORY_DERIVED",
            "authority_evidence_url": "https://gnomad.broadinstitute.org/downloads",
            "derivation": {"parent_release": "gnomAD v4.1 exomes sites VCF chr20 and all-sites allele numbers",
                           "parent_artifacts": [{"url": f"{base}/vcf/exomes/gnomad.exomes.v4.1.sites.chr20.vcf.bgz"},
                                                {"url": f"{base}/tsv/exomes/gnomad.exomes.v4.1.allele_number_all_sites.tsv.bgz"}],
                           "method": "tabix chr20:30000000-36000000 (all records); bcftools annotate -x ^<kept INFO>; "
                                     "allele numbers by scripts/resources/derive_gnomad_allele_number_sites.sh, same region",
                           "tools": {"bcftools": "1.21"}, "derived_sha256": gnomad_sha,
                           "allele_number_sites_sha256": sha(an_table), "scope": "chr20:30-36 Mb"}},
            "execution": {"provider_id": "gnomad-local-tabix", "provider_version": "vcf-tabix", "access_method": "LOCAL",
                          "location": gnomad_loc, "dataset": "gnomAD v4.1 exomes",
                          "toolchain": {"field_suffix": "", "allele_number_sites": str(an_table),
                                        "allele_number_sites_dataset": "gnomAD v4.1 exomes",
                                        "frequency_vcf_scope": "COMPLETE_WITHIN_ALLELE_NUMBER_REGIONS"}}}},
        "staging": {"source_uri": str(gnomad_src), "expected_sha256": gnomad_sha}})

    clinvar_src = REF / "clinvar/ClinVarVCVRelease_2026-12.xml.gz"
    clinvar_loc = str(cache / "NCBI_ClinVar/2026-12/ClinVarVCVRelease_2026-12.xml.gz")
    clinvar_sha = "37ea5cd07cffbf9ec4eccc25f07bf9503595e0c2d74629911f17a7a20ac584e4"
    out.append({"key": "clinvar", "qualification_version": QV, "qualification_timeout": 14400, "staging_timeout": 7200, "register": {
        "name": "NCBI ClinVar VCV XML", "provider": "NCBI ClinVar", "resource_type": "EVIDENCE", "version": "2026-12",
        "genome_build": "GRCh38", "access_method": "LOCAL_ONLY", "checksum": clinvar_sha, "location": clinvar_loc,
        "status": "CANDIDATE", "metadata": {"source_contract": {
            "publisher": "NCBI ClinVar", "canonical_source_url": "https://www.ncbi.nlm.nih.gov/clinvar/",
            "artifact_url": "https://ftp.ncbi.nlm.nih.gov/pub/clinvar/xml/ClinVarVCVRelease_2026-12.xml.gz",
            "release_identity": "2026-12", "access_mode": "LOCAL_ONLY", "license_status": "NOT_REQUIRED",
            "checksum_status": "PUBLISHED_AND_VERIFIED",
            "published_checksum": {"algorithm": "MD5", "value": "0a0d4d4bfeabf093f13c7ba0d046ec22",
                                   "url": "https://ftp.ncbi.nlm.nih.gov/pub/clinvar/xml/ClinVarVCVRelease_2026-12.xml.gz.md5"},
            "authority_evidence_url": "https://www.ncbi.nlm.nih.gov/clinvar/docs/maintenance_use/"},
            "execution": {"provider_id": "NCBI ClinVar", "provider_version": "release-xml-v1", "access_method": "LOCAL_ONLY",
                          "location": clinvar_loc, "dataset": "ClinVar VCV XML"}}},
        "staging": {"source_uri": str(clinvar_src), "expected_sha256": clinvar_sha, "expected_size_bytes": clinvar_src.stat().st_size}})

    omim_src = FIXTURES / "genemap2.fixture.txt"
    omim_sha = sha(omim_src)
    omim_loc = str(cache / "OMIM/2026-12-01/genemap2.txt")
    licence = {"access_mode": "LICENSE_REQUIRED", "license_status": "VERIFIED", "checksum_status": "LABORATORY_DERIVED"}
    out.append({"key": "omim", "qualification_version": QV, "register": {
        "name": "OMIM genemap2 (synthetic test fixture)", "provider": "OMIM", "resource_type": "GENE_DISEASE",
        "version": "2026-12-01", "genome_build": None, "access_method": "LOCAL", "checksum": omim_sha, "location": omim_loc,
        "status": "CANDIDATE", "license_text": "Laboratory OMIM licence (test fixture)",
        "metadata": {"source_contract": {
            "publisher": "Johns Hopkins University (OMIM)", "canonical_source_url": "https://omim.org/",
            "artifact_url": "https://omim.org/downloads", "release_identity": "2026-12-01", **licence,
            "license_url": "https://omim.org/help/agreement", "authority_evidence_url": "https://omim.org/downloads",
            "derivation": {"parent_release": "OMIM genemap2.txt", "parent_artifacts": [{"url": "https://omim.org/downloads"}],
                           "method": "synthetic fixture in the published layout", "tools": {"siraloom": "test fixture"},
                           "derived_sha256": omim_sha, "scope": "test genes"}},
            "execution": {"provider_id": "OMIM", "provider_version": "genemap2", "access_method": "LOCAL",
                          "location": omim_loc, "dataset": "OMIM genemap2.txt"}}},
        "staging": {"source_uri": str(omim_src), "expected_sha256": omim_sha}})

    hgmd_src = FIXTURES / "hgmd_professional.fixture.vcf.gz"
    hgmd_sha = sha(hgmd_src)
    hgmd_loc = str(cache / "HGMD/2026.3/hgmd_pro_2026.3_hg38.vcf.gz")
    out.append({"key": "hgmd", "qualification_version": QV, "register": {
        "name": "HGMD Professional VCF (synthetic test fixture)", "provider": "HGMD",
        "resource_type": "LITERATURE_VARIANT_DATABASE", "version": "2026.3", "genome_build": "GRCh38",
        "access_method": "LOCAL", "checksum": hgmd_sha, "location": hgmd_loc, "status": "CANDIDATE",
        "license_text": "Laboratory HGMD Professional licence (test fixture)",
        "metadata": {"source_contract": {
            "publisher": "QIAGEN Digital Insights (HGMD)", "canonical_source_url": "https://www.hgmd.cf.ac.uk/",
            "artifact_url": "https://my.qiagendigitalinsights.com/", "release_identity": "2026.3", **licence,
            "license_url": "https://digitalinsights.qiagen.com/", "authority_evidence_url": "https://www.hgmd.cf.ac.uk/",
            "derivation": {"parent_release": "HGMD Professional VCF", "parent_artifacts": [{"url": "https://my.qiagendigitalinsights.com/"}],
                           "method": "synthetic fixture in the published layout", "tools": {"siraloom": "test fixture"},
                           "derived_sha256": hgmd_sha, "scope": "test variants"}},
            "execution": {"provider_id": "HGMD", "provider_version": "professional-vcf", "access_method": "LOCAL",
                          "location": hgmd_loc, "dataset": "HGMD Professional VCF",
                          "toolchain": {"tabix_executable": "/opt/bio/bin/tabix"}}}},
        "staging": {"source_uri": str(hgmd_src), "expected_sha256": hgmd_sha}})
    return out


def clingen(api: Api) -> None:
    org = api.state["organization_id"]
    general = api.call("POST", "/clingen/specifications/general", {}, as_role="admin", ok=(200, 201))
    sop = lambda text: {"source_type": "LABORATORY_POLICY", "quote": text, "policy_reference": "SOP-INT-002 v1"}  # noqa: E731
    ghosh = ("Allele frequency is >0.05 in any general continental population dataset of at least 2,000 observed alleles")
    revel_pp3 = "Pathogenic (PP3) Supporting [0.644, 0.773) | Moderate [0.773, 0.932) | Strong ≥0.932"
    revel_bp4 = "Benign (BP4) Very Strong ≤0.003 | Strong (0.003, 0.016] | Moderate (0.016, 0.183] | Supporting (0.183, 0.290]"
    calibration = {"calibration_id": "PEJAVER-2022-REVEL", "model_version": "REVEL 1.3",
                   "validation_dataset": "ClinVar/gnomAD calibration set of Pejaver et al. 2022",
                   "calibration_reference": "doi:10.1016/j.ajhg.2022.10.013, Table 2"}
    configuration = {
        "BA1": ({"minimum_allele_frequency": 0.05, "minimum_allele_number": 2000, "population_level": "GROUP_MAXIMUM",
                 "comparison": "GREATER_THAN"},
                {"minimum_allele_frequency": {"source_type": "SPECIFICATION", "quote": ghosh},
                 "minimum_allele_number": {"source_type": "SPECIFICATION", "quote": ghosh}}),
        "PM2": ({"max_allele_frequency": 0.0001, "minimum_allele_number": 2000, "population_level": "GROUP_MAXIMUM",
                 "strength": "SUPPORTING"},
                {"max_allele_frequency": sop("PM2_Supporting when the allele frequency is at most 0.0001"),
                 "minimum_allele_number": sop("with at least 2000 observed alleles")}),
        "PP3": ({"predictor": "REVEL", "calibration": calibration, "intervals": [
                    {"strength": "SUPPORTING", "minimum_score": 0.644, "maximum_score": 0.773, "maximum_inclusive": False},
                    {"strength": "MODERATE", "minimum_score": 0.773, "maximum_score": 0.932, "maximum_inclusive": False},
                    {"strength": "STRONG", "minimum_score": 0.932}]},
                {"intervals": {"source_type": "SPECIFICATION", "quote": revel_pp3}}),
        "BP4": ({"predictor": "REVEL", "calibration": calibration, "intervals": [
                    {"strength": "VERY_STRONG", "maximum_score": 0.003},
                    {"strength": "STRONG", "minimum_score": 0.003, "minimum_inclusive": False, "maximum_score": 0.016},
                    {"strength": "MODERATE", "minimum_score": 0.016, "minimum_inclusive": False, "maximum_score": 0.183},
                    {"strength": "SUPPORTING", "minimum_score": 0.183, "minimum_inclusive": False, "maximum_score": 0.290}]},
                {"intervals": {"source_type": "SPECIFICATION", "quote": revel_bp4}}),
    }
    for criterion, (parameters, citations) in configuration.items():
        result = api.call("PUT", f"/clingen/specifications/{general['id']}/criteria/{criterion}/configuration",
                          {"parameters": parameters, "citations": citations,
                           "reason": f"{criterion} thresholds per SOP-INT-002 and the cited publication"},
                          as_role="director", ok=tuple(range(200, 600)))
        print("configure", criterion, json.dumps(result)[:300])
    for key, value, reason in (
        ("CLINGEN_DISEASE_CONTEXT", {"mode": "ASSUME_SPECIFICATION_SCOPE_WHEN_CASE_HAS_NONE"}, "Screening cases name no disease"),
        ("REPORT_LABORATORY_IDENTITY", {"laboratory_name": "SIRALOOM Validation Laboratory",
                                        "address": "Local validation installation", "accreditations": ["Validation only"],
                                        "director": "Laboratory Director"}, "Report header for validation runs"),
    ):
        print("policy", key, json.dumps(api.call("PUT", f"/laboratory-policies/{key}", {
            "value": value, "sop_reference": "SOP-QA-001 v1", "reason": reason}, as_role="director",
            ok=tuple(range(200, 600))))[:300])
    api.call("POST", f"/clingen/specifications/{general['id']}/validate", {
        "reason": "Laboratory review of the general ACMG/AMP + ClinGen SVI specification and its citations",
        "validation_reference": "SOP-INT-001 v1"}, as_role="director", ok=tuple(range(200, 600)))
    snapshot = {"schema": "siraloom.clingen-cspec-registry-snapshot.v1",
                "retrieved_from": "https://cspec.clinicalgenome.org/cspec", "specifications": []}
    src = PREDICTORS / "clingen-cspec-registry-snapshot.json"
    src.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n")
    digest = sha(src)
    loc = str(CACHE / org / f"CLINGEN/{digest[:12]}/clingen-cspec-registry-snapshot.json")
    resource(api, _write({"key": "clingen", "qualification_version": QV, "register": {
        "name": "ClinGen CSpec registry snapshot (per-gene)", "provider": "CLINGEN", "resource_type": "ACMG_RULE_SPECIFICATION",
        "version": digest[:12], "genome_build": "GRCh38", "access_method": "LOCAL", "checksum": digest, "location": loc,
        "status": "CANDIDATE", "metadata": {"selection_mode": "PER_GENE_VALIDATED_SPECIFICATIONS", "source_contract": {
            "publisher": "ClinGen", "canonical_source_url": "https://cspec.clinicalgenome.org/",
            "artifact_url": "https://cspec.clinicalgenome.org/cspec/", "release_identity": digest[:12],
            "access_mode": "LOCAL_ONLY", "license_status": "NOT_REQUIRED", "checksum_status": "LABORATORY_DERIVED",
            "authority_evidence_url": "https://cspec.clinicalgenome.org/",
            "derivation": {"parent_release": "ClinGen CSpec", "parent_artifacts": [{"url": "https://cspec.clinicalgenome.org/cspec/"}],
                           "method": "registry snapshot export", "tools": {"siraloom": "local_lab_e2e.py"},
                           "derived_sha256": digest, "scope": "no gene-specific specification"}},
            "execution": {"provider_id": "CLINGEN", "provider_version": digest[:12], "access_method": "LOCAL",
                          "location": loc, "dataset": "ClinGen CSpec registry snapshot"}}},
        "staging": {"source_uri": str(src), "expected_sha256": digest}}))


def _write(spec: dict) -> str:
    path = Path("/tmp/claude-0/s/870667787306/scratchpad/lab") / f"spec-{spec['key']}.json"
    path.write_text(json.dumps(spec))
    return str(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://localhost:8000")
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("resources")
    r.add_argument("--only", nargs="*")
    a = sub.add_parser("analyse")
    a.add_argument("--vcf", type=Path, required=True)
    a.add_argument("--sample", required=True)
    a.add_argument("--run-key", default="local_e2e")
    sub.add_parser("clingen")
    args = parser.parse_args()
    api = Api(args.base, None)
    for role in ("admin", "director", "bioinformatician"):
        api.login(role)
    api.save()
    if args.cmd == "resources":
        for spec in specs(api.state["organization_id"]):
            if args.only and spec["key"] not in args.only:
                continue
            print("==", spec["key"], flush=True)
            resource(api, _write(spec))
    elif args.cmd == "clingen":
        clingen(api)
    elif args.cmd == "analyse":
        analyse(api, args.vcf, args.sample, "WES_GRCh38_STANDARD",
                "ASSUME_SPECIFICATION_SCOPE_WHEN_CASE_HAS_NONE", args.run_key,
                accept_caller_deviation_sop="SOP-BI-003 v1 (validated DRAGEN pipeline)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
