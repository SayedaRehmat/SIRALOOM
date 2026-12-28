"""A patient in a test installation: patient_probe.py create|check|rules|forget BASE FILE (public test data only)."""
import hashlib
import json
import ssl
import sys
import time
import urllib.error
import urllib.request

action, base, path = sys.argv[1:4]
PASSWORD = "Upgrade-Test-Passw0rd!"
EMAIL = "director@upgrade.invalid"
VCF = ("##fileformat=VCFv4.2\n##contig=<ID=chr20,length=64444167>\n##FILTER=<ID=PASS,Description=\"All filters passed\">\n"
       "##FORMAT=<ID=GT,Number=1,Type=String,Description=\"g\">\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tP1\n"
       "chr20\t1000000\t.\tA\tG\t60\tPASS\t.\tGT\t0/1\n")
insecure = ssl._create_unverified_context()      # the installation's own certificate authority, on this computer only


def call(method, where, body=None, token=None, raw=False, headers=None, data=None):
    request = urllib.request.Request(base + "/api/v1" + where, method=method, data=data if data is not None else json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", **(headers or {}), **({"Authorization": f"Bearer {token}"} if token else {})})
    for attempt in range(20):
        try:
            with urllib.request.urlopen(request, context=insecure, timeout=60) as answer:
                content = answer.read()
                return content if raw else json.loads(content or b"null")
        except urllib.error.HTTPError as error:
            if error.code not in (502, 503) or attempt == 19:
                raise SystemExit(f"{method} {where}: {error.code} {error.read()[:400]!r}") from error
        except OSError:
            if attempt == 19:
                raise
        time.sleep(3)


def seen(token, case):
    detail = call("GET", f"/cases/{case}", token=token)
    files = call("GET", f"/cases/{case}/artifacts", token=token)
    vcf = next(f for f in files if f["artifact_type"] == "VCF")
    content = call("GET", f"/artifacts/{vcf['artifact_id']}/download", token=token, raw=True)
    return {"identifier": detail["case_identifier"], "context": detail["clinical_context"], "specimens": [s["specimen_identifier"] for s in detail["specimens"]],
            "file": vcf["sha256"], "file_really": hashlib.sha256(content).hexdigest(), "file_status": vcf["validation_status"],
            "members": [m["member_identifier"] for m in call("GET", f"/cases/{case}/pedigree", token=token)["members"]]}


if action == "create":
    call("POST", "/auth/local/bootstrap", {"organization_name": "Upgrade Laboratory", "email": EMAIL, "password": PASSWORD, "display_name": "Dana Director",
                                           "accepted_terms": call("GET", "/platform").get("terms_version")})
    t = call("POST", "/auth/local/login", {"email": EMAIL, "password": PASSWORD})["access_token"]
    case = call("POST", "/cases", {"case_identifier": "UP-1", "language": "en", "clinical_context": {"patient": {"full_name": "Test Patient", "date_of_birth": "2001-02-03"}}}, t)["case_id"]
    specimen = call("POST", f"/cases/{case}/specimens", {"specimen_identifier": "UP-S1", "specimen_type": "blood", "vcf_sample_name": "P1"}, t)["specimen_id"]
    call("POST", f"/cases/{case}/pedigree/members", {"member_identifier": "UP-M1", "relationship_to_proband": "PROBAND", "sex": "FEMALE", "affected_status": "AFFECTED",
                                                     "is_proband": True, "sampled": True, "specimen_id": specimen}, t)
    line = "siraloomboundary"
    fields = "".join(f'--{line}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in (("specimen_id", specimen), ("genome_build", "GRCh38")))
    data = (fields + f'--{line}\r\nContent-Disposition: form-data; name="file"; filename="p1.vcf"\r\nContent-Type: text/plain\r\n\r\n{VCF}\r\n--{line}--\r\n').encode()
    call("POST", f"/cases/{case}/artifacts", token=t, data=data, headers={"Content-Type": f"multipart/form-data; boundary={line}"})
    for _ in range(60):
        now = seen(t, case)
        if now["file_status"] not in ("PENDING", "VALIDATING"):
            break
        time.sleep(3)
    assert now["file_status"] == "VALID" and now["file"] == now["file_really"], now
    json.dump({"case": case, "seen": now}, open(path, "w"))
    print("PASS  a patient with a file is in the installation")
else:
    saved = json.load(open(path))
    t = call("POST", "/auth/local/login", {"email": EMAIL, "password": PASSWORD})["access_token"]
    if action == "rules":      # as the director does it on the page ACMG specifications, with the folders of the real package
        note = {"reason": "Package test: rules accepted", "sop_reference": "SOP-T", "validation_reference": "SOP-T"}
        call("POST", "/clingen/general-rules/approve", {"pm2_max_allele_frequency": 0.0001, "pm2_minimum_allele_number": 2000, **note}, t)
        call("POST", "/clingen/expert-panels/import", {"source": "COPY"}, t)
        call("POST", "/clingen/expert-panels/approve", note, t)
        for _ in range(60):
            state = call("GET", "/clingen/expert-panels", token=t)
            if state["in_use"] >= 100:
                break
            time.sleep(5)
        assert state["in_use"] >= 100, (state, [x for x in call("GET", "/data-sources", token=t)["sources"] if x["key"] == "clingen_rules"])
        print("PASS  the approved ClinGen rules are used by new analyses:", state["in_use"])
    elif action == "forget":
        call("POST", "/cases", {"case_identifier": "AFTER-BACKUP", "language": "en", "clinical_context": {}}, t)
    else:
        now = seen(t, saved["case"])
        assert now == saved["seen"], (now, saved["seen"])
        names = [c["case_identifier"] for c in call("GET", "/cases", token=t)]
        assert names == ["UP-1"], names
        print("PASS  the patient is complete and unchanged")
