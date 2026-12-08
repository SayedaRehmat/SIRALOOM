#!/usr/bin/env python3
"""Run the germline truth set through an installed SIRALOOM exactly as a laboratory would.

Steps (each idempotent through the onboarding state file):

  clingen   import the current Released ClinGen CSpec specification for every truth-set gene
            (self-hosted governance: organization administrator imports, lab director approves
            the structurally valid ones for automation), write the registry snapshot and
            register it as the profile's ACMG_RULE_SPECIFICATION resource (per-gene selection)
  analyse   create a case, accession the specimen with its VCF sample mapping, upload the
            truth VCF, create and start a WES_GRCh38_STANDARD analysis and wait for it
  export    save the complete variant report and triage output for scoring

    python3 run_truth_set.py --base https://localhost clingen --truth truth.tsv --out /root/specs
    python3 run_truth_set.py --base https://localhost analyse --vcf validation.vcf.gz
    python3 run_truth_set.py --base https://localhost export --out /root/results
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab_onboarding import Api, resource, wait_for  # noqa: E402

CSPEC = "https://cspec.clinicalgenome.org/cspec"


def truth_genes(path: Path) -> list[str]:
    genes = set()
    for row in csv.DictReader(path.open(), delimiter="\t"):
        for item in str(row.get("gene") or "").split("|"):
            symbol = item.split(":", 1)[0].strip()
            if symbol:
                genes.add(symbol)
    return sorted(genes)


def clingen(api: Api, truth: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    genes = truth_genes(truth)
    imported, missing, failed = {}, [], {}
    for gene in genes:
        result = api.call("POST", "/clingen/specifications/import", {"gene_id": gene}, as_role="admin", ok=tuple(range(200, 600)))
        if isinstance(result, dict) and result.get("id"):
            imported[result["id"]] = {**result, "requested_gene": gene}
        elif isinstance(result, dict) and "No current Released" in json.dumps(result):
            missing.append(gene)
        else:
            failed[gene] = json.dumps(result)[:300]
    approved, not_approved = [], {}
    for spec_id, spec in imported.items():
        decision = api.call("POST", f"/clingen/specifications/{spec_id}/validate", {
            "reason": "Structural review of the imported ClinGen CSpec snapshot for the SIRALOOM validation programme",
            "validation_reference": f"{CSPEC}/SequenceVariantInterpretation/id/{spec['specification_id']}/version/{spec['version']}",
        }, as_role="director", ok=tuple(range(200, 600)))
        if isinstance(decision, dict) and decision.get("validated_for_automation"):
            approved.append(spec_id)
        else:
            not_approved[spec["specification_id"]] = json.dumps(decision)[:300]
    snapshot = {
        "schema": "siraloom.clingen-cspec-registry-snapshot.v1",
        "retrieved_from": CSPEC,
        "specifications": sorted(
            ({k: v for k, v in s.items() if k in {"specification_id", "version", "gene_scope", "disease_scope", "criteria"}}
             for s in imported.values()), key=lambda s: (s["specification_id"], s["version"])),
    }
    path = out / "clingen-cspec-registry-snapshot.json"
    path.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    summary = {"truth_genes": len(genes), "specifications_imported": len(imported),
               "approved_for_automation": len(approved), "genes_without_released_spec": len(missing),
               "import_failures": failed, "not_approved": not_approved, "snapshot_sha256": digest}
    (out / "clingen-import-summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps({k: v for k, v in summary.items() if k not in {"import_failures", "not_approved"}}))
    if failed:
        print("import failures (first 5):", json.dumps(dict(list(failed.items())[:5])))
    org = api.state["organization_id"]
    location = f"/data/siraloom/resource-cache/{org}/CLINGEN/{digest[:12]}/clingen-cspec-registry-snapshot.json"
    spec = {"key": "clingen", "register": {
        "name": "ClinGen CSpec registry snapshot (per-gene)", "provider": "CLINGEN",
        "resource_type": "ACMG_RULE_SPECIFICATION", "version": digest[:12], "genome_build": "GRCh38",
        "access_method": "LOCAL", "checksum": digest, "location": location, "status": "CANDIDATE",
        "metadata": {
            "selection_mode": "PER_GENE_VALIDATED_SPECIFICATIONS",
            "source_contract": {
                "publisher": "ClinGen", "canonical_source_url": "https://cspec.clinicalgenome.org/",
                "artifact_url": CSPEC + "/", "release_identity": digest[:12], "access_mode": "LOCAL_ONLY",
                "license_status": "NOT_REQUIRED", "checksum_status": "LABORATORY_DERIVED",
                "authority_evidence_url": "https://cspec.clinicalgenome.org/",
                "derivation": {
                    "parent_release": "ClinGen CSpec Released SequenceVariantInterpretation specifications",
                    "parent_artifacts": [
                        {"url": f"{CSPEC}/SequenceVariantInterpretation/id/{s['specification_id']}/version/{s['version']}"}
                        for s in snapshot["specifications"]] or [{"url": CSPEC + "/"}],
                    "method": "SIRALOOM /clingen/specifications/import per truth-set gene; registry snapshot export",
                    "tools": {"siraloom": "run_truth_set.py"}, "derived_sha256": digest,
                    "scope": f"{len(genes)} truth-set genes"}},
            "execution": {"provider_id": "CLINGEN", "provider_version": digest[:12], "access_method": "LOCAL",
                          "location": location, "dataset": "ClinGen CSpec registry snapshot"}}},
        "staging": {"source_uri": f"/data/references/validation/clingen/{path.name}", "expected_sha256": digest}}
    (out / "clingen.json").write_text(json.dumps(spec))


def analyse(api: Api, vcf: Path, sample: str, profile: str, disease_context: str = "REQUIRE_CASE_DISEASE",
            run_key: str = "truth_run", configuration: dict | None = None, validate_only: bool = False,
            accept_caller_deviation_sop: str | None = None) -> None:
    state = api.state.setdefault(run_key, {})
    if "case_id" not in state:
        case = api.call("POST", "/cases", {"case_identifier": f"{run_key.upper()}-{uuid.uuid4().hex[:8].upper()}", "language": "en",
                                            "clinical_context": {"note": "Germline truth-set validation run"}}, as_role="bioinformatician")
        state["case_id"] = case.get("case_id") or case.get("id")
        specimen = api.call("POST", f"/cases/{state['case_id']}/specimens", {
            "specimen_identifier": f"{run_key.upper()}-SPEC-1", "specimen_type": "blood", "vcf_sample_name": sample}, as_role="bioinformatician")
        state["specimen_id"] = specimen["specimen_id"]
        api.save()
    if "artifact_id" not in state:
        boundary = uuid.uuid4().hex
        body = b"".join([
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"genome_build\"\r\n\r\nGRCh38\r\n".encode(),
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"specimen_id\"\r\n\r\n{state['specimen_id']}\r\n".encode(),
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{vcf.name}\"\r\nContent-Type: application/octet-stream\r\n\r\n".encode(),
            vcf.read_bytes(), f"\r\n--{boundary}--\r\n".encode()])
        request = urllib.request.Request(f"{api.base}/cases/{state['case_id']}/artifacts", data=body, method="POST", headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Authorization": f"Bearer {api.state['tokens']['bioinformatician']}"})
        with urllib.request.urlopen(request, context=api.ctx, timeout=600) as response:
            state["artifact_id"] = json.loads(response.read())["artifact_id"]
        api.save()

    def validated():
        rows = api.call("GET", f"/cases/{state['case_id']}/artifacts", as_role="bioinformatician")
        row = next((a for a in rows if a["artifact_id"] == state["artifact_id"]), {})
        if row.get("validation_status") in {"INVALID", "FAILED"}:
            raise SystemExit(f"VCF validation failed: {json.dumps(row)[:1500]}")
        return row if row.get("validation_status") == "VALID" else None
    started = time.time()
    print("vcf", json.dumps(wait_for(api, validated, timeout=4 * 3600, interval=30, label="VCF validation"))[:600])
    print(f"vcf validation wall time: {int(time.time() - started)}s")
    if validate_only:
        return
    row = next(a for a in api.call("GET", f"/cases/{state['case_id']}/artifacts", as_role="bioinformatician")
               if a["artifact_id"] == state["artifact_id"])
    eligibility = row.get("workflow_eligibility") or (row.get("metadata") or {}).get("workflow_eligibility")
    if eligibility == "REVIEW_REQUIRED":
        if not accept_caller_deviation_sop:
            raise SystemExit("caller semantic review required; rerun with --accept-caller-deviation <SOP id>")
        # The laboratory director records the decision under the laboratory's validated-pipeline SOP.
        review = api.call("POST", f"/artifacts/{state['artifact_id']}/caller-semantic-review", {
            "decision": "ACCEPT", "sop_reference": accept_caller_deviation_sop,
            "reason": "Caller pipeline validated by the laboratory; the documented field deviation is accepted."},
            as_role="director")
        print("caller semantic review", json.dumps(review)[:600])
    if "analysis_id" not in state:
        created = api.call("POST", f"/cases/{state['case_id']}/analyses", {
            "input_artifact_id": state["artifact_id"], "resource_profile_id": profile,
            # The truth set names no disease per variant; this is the laboratory policy the run uses.
            "configuration": {"clingen_disease_context": disease_context, **(configuration or {})}}, as_role="bioinformatician")
        state["analysis_id"] = created.get("analysis_id") or created.get("id")
        api.save()
        print("analysis", json.dumps(created)[:800])
        started = api.call("POST", f"/analyses/{state['analysis_id']}/start", {}, as_role="bioinformatician", ok=tuple(range(200, 600)))
        print("start", json.dumps(started)[:1500])

    def finished():
        a = api.call("GET", f"/analyses/{state['analysis_id']}", as_role="bioinformatician")
        status = str(a.get("status") or "")
        if status in {"COMPLETED", "SUCCEEDED", "FAILED", "BLOCKED", "CANCELLED", "REQUIRES_REVIEW"}:
            return a
        print(time.strftime("%H:%M:%S"), status, a.get("current_step"), flush=True)
        return None
    result = wait_for(api, finished, timeout=6 * 3600, interval=60, label="analysis")
    print("analysis finished", json.dumps(result)[:3000])


def export(api: Api, out: Path, run_key: str = "truth_run") -> None:
    out.mkdir(parents=True, exist_ok=True)
    analysis = api.state[run_key]["analysis_id"]
    report = api.call("GET", f"/analyses/{analysis}/complete-variant-report.json", as_role="bioinformatician")
    (out / "complete-variant-report.json").write_text(json.dumps(report))
    for model in ("ANY", "AUTOSOMAL_DOMINANT", "AUTOSOMAL_RECESSIVE"):
        triage = api.call("GET", f"/analyses/{analysis}/triage?inheritance_model={model}", as_role="bioinformatician",
                          ok=tuple(range(200, 600)))
        (out / f"triage-{model}.json").write_text(json.dumps(triage))
    rows = report.get("variants", report) if isinstance(report, dict) else report
    print("exported", len(rows) if isinstance(rows, list) else "?", "report rows to", out)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="https://localhost")
    parser.add_argument("--ca")
    parser.add_argument("--run-key", default="truth_run", help="state key, so several real-data cases can run side by side")
    sub = parser.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("clingen"); c.add_argument("--truth", type=Path, required=True); c.add_argument("--out", type=Path, required=True)
    a = sub.add_parser("analyse"); a.add_argument("--vcf", type=Path, required=True)
    a.add_argument("--sample", default="VALIDATION"); a.add_argument("--profile", default="WES_GRCh38_STANDARD")
    a.add_argument("--validate-only", action="store_true", help="upload and validate the VCF without starting an analysis")
    a.add_argument("--accept-caller-deviation", metavar="SOP", help="as lab director, accept a documented caller deviation")
    a.add_argument("--disease-context", default="REQUIRE_CASE_DISEASE",
                   choices=["REQUIRE_CASE_DISEASE", "ASSUME_SPECIFICATION_SCOPE_WHEN_CASE_HAS_NONE"])
    e = sub.add_parser("export"); e.add_argument("--out", type=Path, required=True)
    sub.add_parser("register-clingen").add_argument("spec", type=Path)
    args = parser.parse_args()
    api = Api(args.base, args.ca)
    for role in ("admin", "director", "bioinformatician"):
        api.login(role)
    if args.cmd == "clingen":
        clingen(api, args.truth, args.out)
    elif args.cmd == "register-clingen":
        resource(api, str(args.spec))
    elif args.cmd == "analyse":
        analyse(api, args.vcf, args.sample, args.profile, args.disease_context, args.run_key,
                validate_only=args.validate_only, accept_caller_deviation_sop=args.accept_caller_deviation)
    else:
        export(api, args.out, args.run_key)
    return 0


if __name__ == "__main__":
    sys.exit(main())
