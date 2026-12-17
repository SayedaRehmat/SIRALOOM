#!/usr/bin/env python3
"""Run the public benchmark cases through SIRALOOM's API, as the laboratory staff would.

Two modes:

  diagnosis  One case per Phenopacket Store patient: case, specimen, the patient's HPO terms, the spiked exome
             VCF, analysis (laboratory profile), then phenotype prioritisation. Several cases run in parallel.
  erepo      One case holding every ClinGen Evidence Repository variant (candidate scope: all variants), so
             SIRALOOM proposes ACMG criteria for each; scored against the expert panels afterwards.

State is kept in OUT/state.json, so an interrupted run resumes where it stopped.

usage: run_benchmark.py diagnosis --manifest DIR/manifest.jsonl --vcf-dir DIR --out OUT [--parallel 4] [--limit N]
       run_benchmark.py erepo --vcf erepo.vcf.gz --out OUT
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "validation"))
from lab_onboarding import Api  # noqa: E402

SOP = "SOP-BI-003 v1 (validated DRAGEN pipeline)"
TERMINAL = {"COMPLETED", "SUCCEEDED", "FAILED", "BLOCKED", "CANCELLED", "REQUIRES_REVIEW", "RESOURCE_FAILURE"}
LOCK = threading.Lock()


class Run:
    def __init__(self, base: str, out: Path):
        self.out = out
        out.mkdir(parents=True, exist_ok=True)
        self.state_path = out / "state.json"
        self.state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {}
        self.api = Api(base, None)
        self.login()

    def login(self):
        for role in ("director", "bioinformatician"):
            self.api.login(role)

    def save(self):
        with LOCK:
            self.state_path.write_text(json.dumps(self.state, indent=1))

    def call(self, method, path, body=None, role="bioinformatician", ok=(200, 201, 202)):
        for attempt in range(6):
            try:
                return self.api.call(method, path, body, as_role=role, ok=ok)
            except (OSError, TimeoutError) as exc:  # connection reset / refused while the API restarts
                if attempt < 5:
                    time.sleep(30)
                    continue
                raise SystemExit(f"{method} {path} -> {exc}") from exc
            except SystemExit as exc:
                text = str(exc)
                if "HTTP 401" in text:
                    with LOCK:
                        self.login()
                    continue
                if " -> HTTP 50" in text and attempt < 5:
                    time.sleep(20)
                    continue
                raise

    def upload(self, case_id: str, specimen_id: str, vcf: Path) -> str:
        import urllib.request

        boundary = uuid.uuid4().hex
        body = b"".join([
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"genome_build\"\r\n\r\nGRCh38\r\n".encode(),
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"specimen_id\"\r\n\r\n{specimen_id}\r\n".encode(),
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{vcf.name}\"\r\n"
            "Content-Type: application/octet-stream\r\n\r\n".encode(), vcf.read_bytes(), f"\r\n--{boundary}--\r\n".encode()])
        request = urllib.request.Request(f"{self.api.base}/cases/{case_id}/artifacts", data=body, method="POST", headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Authorization": f"Bearer {self.api.state['tokens']['bioinformatician']}"})
        with urllib.request.urlopen(request, context=self.api.ctx, timeout=900) as response:
            return json.loads(response.read())["artifact_id"]

    def wait(self, fn, timeout, interval=20):
        deadline = time.time() + timeout
        while time.time() < deadline:
            value = fn()
            if value is not None:
                return value
            time.sleep(interval)
        raise TimeoutError("timed out")

    def run_case(self, key: str, *, vcf: Path, sample: str, hpo: list[str], configuration: dict,
                 prioritise: bool, profile: str = "WES_GRCh38_STANDARD", lab_path: str | None = None) -> dict:
        st = self.state.setdefault(key, {})
        t0 = time.time()
        if "case_id" not in st:
            case = self.call("POST", "/cases", {"case_identifier": f"BENCH-{key[:52]}-{uuid.uuid4().hex[:6]}", "language": "en",
                                                "clinical_context": {"note": "Public benchmark case (SIRALOOM)"}})
            st["case_id"] = case["case_id"]
            specimen = self.call("POST", f"/cases/{st['case_id']}/specimens", {
                "specimen_identifier": f"{key[:40]}-S1", "specimen_type": "blood", "vcf_sample_name": sample})
            st["specimen_id"] = specimen["specimen_id"]
            self.save()
        if hpo and not st.get("hpo_recorded"):
            for term in hpo:
                self.call("POST", f"/cases/{st['case_id']}/phenotypes",
                          {"hpo_id": term, "phenotype_status": "PRESENT", "source": "PUBLISHED_CASE_REPORT"},
                          ok=(200, 201, 409))
            st["hpo_recorded"] = True
            self.save()
        if "artifact_id" not in st:
            if lab_path:
                # Large files: imported in place from the laboratory's storage, as a lab does with a genome.
                st["artifact_id"] = self.call("POST", f"/cases/{st['case_id']}/artifacts/import", {
                    "path": lab_path, "specimen_id": st["specimen_id"], "genome_build": "GRCh38"})["artifact_id"]
            else:
                st["artifact_id"] = self.upload(st["case_id"], st["specimen_id"], vcf)
            self.save()

        def validated():
            rows = self.call("GET", f"/cases/{st['case_id']}/artifacts")
            row = next((a for a in rows if a["artifact_id"] == st["artifact_id"]), {})
            if row.get("validation_status") in {"INVALID", "FAILED"}:
                raise RuntimeError(f"VCF validation failed: {json.dumps(row)[:800]}")
            return row if row.get("validation_status") == "VALID" else None
        row = self.wait(validated, 3 * 3600)
        eligibility = row.get("workflow_eligibility") or (row.get("metadata") or {}).get("workflow_eligibility")
        if eligibility == "REVIEW_REQUIRED" and not st.get("caller_review"):
            self.call("POST", f"/artifacts/{st['artifact_id']}/caller-semantic-review", {
                "decision": "ACCEPT", "sop_reference": SOP,
                "reason": "Caller pipeline validated by the laboratory; the documented field deviation is accepted."},
                role="director")
            st["caller_review"] = True
        if "analysis_id" not in st:
            created = self.call("POST", f"/cases/{st['case_id']}/analyses", {
                "input_artifact_id": st["artifact_id"], "resource_profile_id": profile,
                "configuration": configuration})
            st["analysis_id"] = created.get("analysis_id") or created.get("id")
            self.save()
            self.call("POST", f"/analyses/{st['analysis_id']}/start", {})

        def finished():
            a = self.call("GET", f"/analyses/{st['analysis_id']}")
            return a if str(a.get("status")) in TERMINAL else None
        analysis = self.wait(finished, 12 * 3600, 30)
        if str(analysis.get("status")) in {"BLOCKED", "FAILED", "RESOURCE_FAILURE"} and st.get("resumed", 0) < 2:
            # The laboratory fixes the cause (e.g. a resource) and presses Resume, which restarts from the failed step.
            st["resumed"] = st.get("resumed", 0) + 1
            st.setdefault("resume_reasons", []).append(
                [(s.get("step_id"), s.get("status"), s.get("error_code")) for s in analysis.get("steps") or []
                 if s.get("status") not in {"PENDING", "SUCCEEDED"}])
            self.save()
            self.call("POST", f"/analyses/{st['analysis_id']}/start", {})
            time.sleep(30)
            analysis = self.wait(finished, 12 * 3600, 30)
        st["analysis_status"] = analysis.get("status")
        st["analysis_seconds"] = round(time.time() - t0)
        self.save()
        if prioritise and st["analysis_status"] in {"REQUIRES_REVIEW", "COMPLETED", "SUCCEEDED"} and "prioritisation" not in st:
            for _ in range(240):  # the Exomiser resource may still be in setup; a 409 names the missing resource
                started = self.call("POST", f"/analyses/{st['analysis_id']}/phenotype-prioritisation", {},
                                    ok=(200, 201, 202, 409))
                if not (isinstance(started, dict) and started.get("detail")):
                    break
                time.sleep(60)

            def ranked():
                r = self.call("GET", f"/analyses/{st['analysis_id']}/phenotype-prioritisation", ok=(200, 404))
                latest = (r or {}).get("run") or {}
                return latest if str(latest.get("status") or "") in {"SUCCEEDED", "FAILED", "COMPLETED"} else None
            result = self.wait(ranked, 2 * 3600, 20)
            st["prioritisation"] = {"status": result.get("status"), "error": result.get("error"),
                                    "provenance": result.get("provenance"),
                                    "top": (result.get("results") or [])[:200]}
            self.save()
        return st


def diagnosis(args):
    run = Run(args.base, args.out)
    cases = [json.loads(line) for line in args.manifest.read_text().splitlines() if line.strip()]
    cases = [c for c in cases if c.get("spike_status") == "OK"][: args.limit or None]
    config = {"clingen_disease_context": "ASSUME_SPECIFICATION_SCOPE_WHEN_CASE_HAS_NONE"}

    def one(case):
        key = case["case_id"]
        try:
            run.run_case(key, vcf=args.vcf_dir / case["vcf"], sample=args.sample, hpo=case["hpo"],
                         configuration=config, prioritise=True)
            print(time.strftime("%H:%M:%S"), "done", key, run.state[key].get("analysis_status"), flush=True)
        except Exception as exc:  # recorded; the benchmark continues with the next patient
            run.state.setdefault(key, {})["error"] = str(exc)[:1000]
            run.save()
            print(time.strftime("%H:%M:%S"), "error", key, str(exc)[:200], flush=True)
    with ThreadPoolExecutor(max_workers=args.parallel) as pool:
        list(pool.map(one, cases))


def fullscale(args):
    """Full-size laboratory cases: a whole genome and a whole exome, each with phenotype ranking, timed."""
    run = Run(args.base, args.out)
    config = {"clingen_disease_context": "ASSUME_SPECIFICATION_SCOPE_WHEN_CASE_HAS_NONE"}
    hpo = ["HP:0001250", "HP:0001263", "HP:0001252"]  # seizures, developmental delay, hypotonia
    jobs = [(f"GENOME-{args.label or args.genome_sample}", args.genome, "WGS_GRCh38_STANDARD", args.genome_sample),
            (f"EXOME-{args.sample}", args.exome, "WES_GRCh38_STANDARD", args.sample)]

    def one(job):
        key, vcf, profile, sample = job
        if not vcf:
            return
        try:
            st = run.run_case(key, vcf=Path(vcf), sample=sample, hpo=hpo, configuration=config, prioritise=True,
                              profile=profile, lab_path=vcf if vcf.startswith("/data/lab-storage/") else None)
            print(time.strftime("%H:%M:%S"), "done", key, st.get("analysis_status"), st.get("analysis_seconds"), flush=True)
        except Exception as exc:
            run.state.setdefault(key, {})["error"] = str(exc)[:1000]
            run.save()
            print(time.strftime("%H:%M:%S"), "error", key, str(exc)[:300], flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(one, jobs))


def erepo(args):
    run = Run(args.base, args.out)
    config = {"clingen_disease_context": "ASSUME_SPECIFICATION_SCOPE_WHEN_CASE_HAS_NONE",
              "candidate_scope": {"mode": "ALL_VARIANTS"}}
    st = run.run_case("CLINGEN-EREPO", vcf=args.vcf, sample="EREPO", hpo=[], configuration=config, prioritise=False)
    print(json.dumps(st)[:2000])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="https://localhost")
    sub = parser.add_subparsers(dest="mode", required=True)
    d = sub.add_parser("diagnosis")
    d.add_argument("--manifest", type=Path, required=True)
    d.add_argument("--vcf-dir", type=Path, required=True)
    d.add_argument("--out", type=Path, required=True)
    d.add_argument("--sample", default="PrecisionFDA_v2_HG002_hg38")
    d.add_argument("--parallel", type=int, default=4)
    d.add_argument("--limit", type=int, default=0)
    f = sub.add_parser("fullscale")
    f.add_argument("--genome", help="genome VCF (a /data/lab-storage/ path is imported in place)")
    f.add_argument("--genome-sample", default="HG002")
    f.add_argument("--label", default="", help="case label, e.g. the caller (DRAGEN, GATK, DEEPVARIANT)")
    f.add_argument("--exome")
    f.add_argument("--sample", default="PrecisionFDA_v2_HG002_hg38")
    f.add_argument("--out", type=Path, required=True)
    e = sub.add_parser("erepo")
    e.add_argument("--vcf", type=Path, required=True)
    e.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    {"diagnosis": diagnosis, "fullscale": fullscale, "erepo": erepo}[args.mode](args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
