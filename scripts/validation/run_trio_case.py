#!/usr/bin/env python3
"""R3: a trio case run the way a laboratory runs one, on GIAB HG002 (son), HG003 (father), HG004 (mother).

Lab steps exercised:
  1. one case; one specimen per family member, each mapped to its VCF sample name;
  2. pedigree: proband (affected) and both parents (unaffected), parent-child relationships;
  3. the joint trio VCF uploaded against the proband's specimen; analysis run;
  4. sample identity QC (bcftools +mendelian2 trio consistency) requested;
  5. family genotypes imported from the joint VCF;
  6. parental origin, de novo candidates and recessive triage read back.

    python3 run_trio_case.py --vcf trio.chr20.vcf.gz --out /root/trio-results
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab_onboarding import Api, wait_for  # noqa: E402

FAMILY = [  # sample, member id, relation, sex, affected, proband
    ("HG002", "PROBAND-HG002", None, "MALE", "AFFECTED", True),
    ("HG003", "FATHER-HG003", "FATHER", "MALE", "UNAFFECTED", False),
    ("HG004", "MOTHER-HG004", "MOTHER", "FEMALE", "UNAFFECTED", False),
]


def upload(api: Api, case_id: str, specimen_id: str, vcf: Path) -> str:
    boundary = uuid.uuid4().hex
    body = b"".join([
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"genome_build\"\r\n\r\nGRCh38\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"specimen_id\"\r\n\r\n{specimen_id}\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{vcf.name}\"\r\nContent-Type: application/octet-stream\r\n\r\n".encode(),
        vcf.read_bytes(), f"\r\n--{boundary}--\r\n".encode()])
    request = urllib.request.Request(f"{api.base}/cases/{case_id}/artifacts", data=body, method="POST", headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Authorization": f"Bearer {api.state['tokens']['bioinformatician']}"})
    with urllib.request.urlopen(request, context=api.ctx, timeout=600) as response:
        return json.loads(response.read())["artifact_id"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="https://localhost")
    parser.add_argument("--vcf", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--run-key", default="trio_run", help="state key; a new key starts a new case")
    args = parser.parse_args()
    api = Api(args.base, None)
    for role in ("admin", "director", "bioinformatician"):
        api.login(role)
    as_bio = {"as_role": "bioinformatician"}
    state = api.state.setdefault(args.run_key, {})

    if "case_id" not in state:
        case = api.call("POST", "/cases", {"case_identifier": f"TRIO-{uuid.uuid4().hex[:8].upper()}", "language": "en",
                                            "clinical_context": {"note": "GIAB Ashkenazi trio validation"}}, **as_bio)
        state["case_id"] = case.get("case_id") or case.get("id")
        members = {}
        for sample, member_id, relation, sex, affected, proband in FAMILY:
            specimen = api.call("POST", f"/cases/{state['case_id']}/specimens", {
                "specimen_identifier": f"SPEC-{sample}", "specimen_type": "blood", "vcf_sample_name": sample}, **as_bio)
            member = api.call("POST", f"/cases/{state['case_id']}/pedigree/members", {
                "member_identifier": member_id, "relationship_to_proband": relation, "sex": sex,
                "affected_status": affected, "is_proband": proband, "sampled": True,
                "specimen_id": specimen["specimen_id"]}, **as_bio)
            members[sample] = {"specimen_id": specimen["specimen_id"], "member_id": member.get("id") or member.get("member_id")}
        for parent in ("HG003", "HG004"):
            api.call("POST", f"/cases/{state['case_id']}/pedigree/relationships", {
                "parent_member_id": members[parent]["member_id"], "child_member_id": members["HG002"]["member_id"]}, **as_bio)
        state["members"] = members
        api.save()

    if "artifact_id" not in state:
        state["artifact_id"] = upload(api, state["case_id"], state["members"]["HG002"]["specimen_id"], args.vcf)
        api.save()

    def validated():
        rows = api.call("GET", f"/cases/{state['case_id']}/artifacts", **as_bio)
        row = next((a for a in rows if a["artifact_id"] == state["artifact_id"]), {})
        if row.get("validation_status") in {"INVALID", "FAILED"}:
            raise SystemExit(f"VCF validation failed: {json.dumps(row)[:1500]}")
        return row if row.get("validation_status") == "VALID" else None
    wait_for(api, validated, timeout=3600, label="VCF validation")

    if "analysis_id" not in state:
        created = api.call("POST", f"/cases/{state['case_id']}/analyses", {
            "input_artifact_id": state["artifact_id"], "resource_profile_id": "WES_GRCh38_STANDARD"}, **as_bio)
        state["analysis_id"] = created.get("analysis_id") or created.get("id")
        api.save()
        print("start", json.dumps(api.call("POST", f"/analyses/{state['analysis_id']}/start", {}, ok=tuple(range(200, 600)), **as_bio))[:400])
    aid = state["analysis_id"]

    def finished():
        a = api.call("GET", f"/analyses/{aid}", **as_bio)
        return a if str(a.get("status")) in {"COMPLETED", "SUCCEEDED", "FAILED", "BLOCKED", "CANCELLED", "REQUIRES_REVIEW"} else None
    analysis = wait_for(api, finished, timeout=8 * 3600, interval=60, label="analysis")
    print("FINAL", analysis.get("status"))
    for s in analysis.get("steps") or []:
        print("STEP", s.get("step_id"), s.get("status"), f"{s.get('duration_seconds')}s", s.get("error_code"), str(s.get("error_message") or "")[:300])

    print("identity QC", json.dumps(api.call("POST", f"/analyses/{aid}/quality/sample-identity", {}, ok=tuple(range(200, 600)), **as_bio)))
    print("family genotypes", json.dumps(api.call("POST", f"/analyses/{aid}/family-genotypes", {}, ok=tuple(range(200, 600)), **as_bio)))
    time.sleep(30)
    identity = wait_for(api, lambda: (lambda q: q if q.get("trio_check") or q.get("last_error") else None)(
        api.call("GET", f"/analyses/{aid}/quality/sample-identity", **as_bio)), timeout=3600, label="identity QC")

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "sample-identity.json").write_text(json.dumps(identity, indent=2))
    for model in ("ANY", "AUTOSOMAL_RECESSIVE", "AUTOSOMAL_DOMINANT"):
        triage = api.call("GET", f"/analyses/{aid}/triage?inheritance_model={model}", ok=tuple(range(200, 600)), **as_bio)
        (args.out / f"triage-{model}.json").write_text(json.dumps(triage))
        rows = triage.get("variants") or [] if isinstance(triage, dict) else []
        origins: dict[str, int] = {}
        for v in rows:
            origins[str(v.get("parental_origin"))] = origins.get(str(v.get("parental_origin")), 0) + 1
        print("triage", model, "variants", len(rows), "parental origin", json.dumps(origins))
    print("trio check", json.dumps(identity.get("trio_check"))[:800])
    print("sex check", json.dumps(identity.get("sex_check"))[:800])
    return 0


if __name__ == "__main__":
    sys.exit(main())
