#!/usr/bin/env python3
"""Fault-injection test of the variant workflow: crash or disrupt the platform at every step and verify that the
analysis recovers by itself and produces exactly the same results as an undisturbed run.

For each (step, fault) scenario a new case is accessioned with the same VCF and analysed; when the chosen step is
RUNNING the fault is injected, the platform is restored the way an operator (or the host's service manager) would,
and the run is followed to its end. The result fingerprint (step outcomes, annotations, population observations,
evidence and every ACMG criterion state and strength per variant) must equal the baseline's.

Faults:
  worker_kill      SIGKILL every worker process (crash, out-of-memory kill)
  worker_restart   SIGTERM the worker (deployment restart), then start it again
  db_restart       restart PostgreSQL while the step runs
  broker_restart   restart Redis (the queue broker) while the step runs
  power_loss       kill API, worker, scheduler and database at once, then start everything again

The platform itself detects an abandoned execution (no worker holds the analysis lock and no progress for
ANALYSIS_EXECUTION_STALE_MINUTES) and requeues it from the scheduled recovery task; this harness only restarts the
processes, as a host would, and never touches the analysis.

usage: chaos_workflow.py --vcf CASE.vcf.gz --sample NAME [--steps ...] [--faults ...] --out REPORT.json
Local installation only (uses the process names and services of the development stack).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
import uuid
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab_onboarding import Api  # noqa: E402

STEPS = ["validate_input", "normalize", "annotate", "population", "build_evidence", "acmg_assessment"]
FAULTS = ["worker_kill", "worker_restart", "db_restart", "broker_restart", "power_loss"]
TERMINAL = {"COMPLETED", "SUCCEEDED", "FAILED", "BLOCKED", "CANCELLED", "REQUIRES_REVIEW", "RESOURCE_FAILURE"}
SOP = "SOP-BI-003 v1 (validated DRAGEN pipeline)"
E2E = Path(os.environ.get("SIRALOOM_E2E_DIR", "/tmp/claude-0/s/870667787306/scratchpad/e2e"))
REPO = Path(__file__).resolve().parents[2]
# "compose": an installed laboratory (docker compose in COMPOSE_DIR); faults are container kills/restarts.
MODE = os.environ.get("CHAOS_MODE", "local")
COMPOSE = f"docker compose --project-directory {os.environ.get('COMPOSE_DIR', '/opt/customer/siraloom')}"
API_BASE = os.environ.get("CHAOS_API", "http://localhost:8000")


def sh(cmd: str, check: bool = False) -> str:
    return subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, check=check).stdout


def psql(sql: str) -> str:
    for _ in range(30):
        if os.environ.get("CHAOS_PSQL"):   # Kubernetes, Apptainer: a command that reads SQL and prints bare rows
            proc = subprocess.run(["bash", "-c", os.environ["CHAOS_PSQL"]], input=sql, capture_output=True, text=True)
        elif MODE == "compose":
            proc = subprocess.run(["bash", "-c", f"{COMPOSE} exec -T postgres sh -c 'psql -U \"$POSTGRES_USER\" -d \"$POSTGRES_DB\" -Atq'"],
                                  input=sql, capture_output=True, text=True)
        else:
            url = os.environ["DATABASE_URL"].replace("+psycopg", "")
            proc = subprocess.run(["psql", url, "-Atqc", sql], capture_output=True, text=True)
        if proc.returncode == 0:
            return proc.stdout.strip()
        time.sleep(2)
    raise RuntimeError(proc.stderr)


def venv(tool: str) -> str:
    return str(REPO / ".venv/bin" / tool)


def spawn(args: list[str], log: Path) -> None:
    """Start a long-running service detached from this harness (own session, no shared pipes).

    A shell ``cmd &`` launched through a captured pipe keeps the pipe open for the service's lifetime, and the
    harness would wait on it forever.
    """
    with open(log, "ab") as out:
        subprocess.Popen(args, cwd=REPO, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                         start_new_session=True)


def start_worker():
    spawn([venv("celery"), "-A", "backend.app.infrastructure.queue.celery_app.celery_app", "worker",
           "-Q", "celery,bioinformatics.bcftools.1_25,bioinformatics.bcftools.1_25.files", "-c", "2", "--loglevel=INFO"], E2E / "worker-chaos.log")


def start_beat():
    spawn([venv("celery"), "-A", "backend.app.infrastructure.queue.celery_app.celery_app", "beat",
           "--schedule", str(E2E / "beat-schedule")], E2E / "beat-chaos.log")


def start_api():
    spawn([venv("uvicorn"), "backend.app.main:app", "--port", "8000"], E2E / "api-chaos.log")
    for _ in range(60):
        if sh("curl -sf localhost:8000/api/v1/health"):
            return
        time.sleep(1)


def services_up():
    sh("pg_ctlcluster 16 main status >/dev/null 2>&1 || pg_ctlcluster 16 main start")
    sh("redis-cli ping >/dev/null 2>&1 || redis-server --daemonize yes >/dev/null")


def inject_compose(fault: str) -> None:
    if fault == "worker_kill":
        sh(f"{COMPOSE} kill -s KILL worker; sleep 3; {COMPOSE} up -d worker")
    elif fault == "worker_restart":
        sh(f"{COMPOSE} restart worker")
    elif fault == "db_restart":
        sh(f"{COMPOSE} restart postgres")
    elif fault == "broker_restart":
        sh(f"{COMPOSE} restart redis")
    elif fault == "power_loss":
        sh(f"{COMPOSE} kill -s KILL; sleep 5; {COMPOSE} up -d")
        for _ in range(120):
            if sh(f"curl -skf {API_BASE}/api/v1/health"):
                break
            time.sleep(2)
    else:
        raise ValueError(fault)


def inject(fault: str) -> None:
    if MODE == "compose":
        return inject_compose(fault)
    if fault == "worker_kill":
        sh("pkill -9 -f 'celery_app.celery_app worker'; pkill -9 -x bcftools; pkill -9 -f '/vep '")
        time.sleep(3)
        start_worker()
    elif fault == "worker_restart":
        sh("pkill -TERM -f 'celery_app.celery_app worker'")
        for _ in range(120):  # warm shutdown waits for the running task's current operation
            if not sh("pgrep -f 'celery_app.celery_app worker'"):
                break
            time.sleep(1)
        sh("pkill -9 -f 'celery_app.celery_app worker'")
        start_worker()
    elif fault == "db_restart":
        sh("pg_ctlcluster 16 main restart -m fast")
    elif fault == "broker_restart":
        sh("redis-cli shutdown nosave >/dev/null 2>&1; sleep 3; redis-server --daemonize yes >/dev/null")
    elif fault == "power_loss":
        sh("pkill -9 -f 'celery_app.celery_app'; pkill -9 -f 'uvicorn backend.app.main'; pkill -9 -x bcftools; "
           "pkill -9 -f '/vep '; pg_ctlcluster 16 main stop -m immediate; redis-cli shutdown nosave >/dev/null 2>&1")
        time.sleep(5)
        services_up()
        start_api()
        start_worker()
        start_beat()
    else:
        raise ValueError(fault)


def trigger_recovery() -> None:
    """Run the platform's own scheduled recovery task now instead of waiting for its 5-minute schedule."""
    if os.environ.get("CHAOS_RECOVERY"):
        sh(os.environ["CHAOS_RECOVERY"])
        return
    if MODE == "compose":
        sh(f"{COMPOSE} exec -T worker celery -A backend.app.infrastructure.queue.celery_app.celery_app call "
           "siraloom.recover_abandoned_analysis_executions")
        return
    sh(f"cd {REPO} && {venv('celery')} -A backend.app.infrastructure.queue.celery_app.celery_app call "
       "siraloom.recover_abandoned_analysis_executions")


class Harness:
    def __init__(self, vcf: Path, sample: str):
        self.vcf, self.sample = vcf, sample
        self.api = Api(API_BASE, None)
        self.relogin()

    def relogin(self):
        for _ in range(30):
            try:
                for role in ("director", "bioinformatician"):
                    self.api.login(role)
                return
            except (SystemExit, OSError):
                time.sleep(3)

    def call(self, method, path, body=None, role="bioinformatician", ok=(200, 201, 202)):
        for attempt in range(40):
            try:
                return self.api.call(method, path, body, as_role=role, ok=ok)
            except SystemExit as exc:
                if "HTTP 401" in str(exc):
                    self.relogin()
                    continue
                if " -> HTTP 50" in str(exc):
                    time.sleep(5)
                    continue
                raise
            except OSError:
                time.sleep(5)
        raise RuntimeError(f"{method} {path} kept failing")

    def accession(self, label: str) -> tuple[str, str]:
        case = self.call("POST", "/cases", {"case_identifier": f"CHAOS-{label}-{uuid.uuid4().hex[:6]}", "language": "en",
                                            "clinical_context": {"note": "Fault-injection test"}})
        specimen = self.call("POST", f"/cases/{case['case_id']}/specimens", {
            "specimen_identifier": f"{label}-S1", "specimen_type": "blood", "vcf_sample_name": self.sample})
        boundary = uuid.uuid4().hex
        body = b"".join([
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"genome_build\"\r\n\r\nGRCh38\r\n".encode(),
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"specimen_id\"\r\n\r\n{specimen['specimen_id']}\r\n".encode(),
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{self.vcf.name}\"\r\n"
            "Content-Type: application/octet-stream\r\n\r\n".encode(), self.vcf.read_bytes(), f"\r\n--{boundary}--\r\n".encode()])
        request = urllib.request.Request(f"{self.api.base}/cases/{case['case_id']}/artifacts", data=body, method="POST",
                                         headers={"Content-Type": f"multipart/form-data; boundary={boundary}",
                                                  "Authorization": f"Bearer {self.api.state['tokens']['bioinformatician']}"})
        with urllib.request.urlopen(request, context=self.api.ctx, timeout=600) as response:
            artifact = json.loads(response.read())["artifact_id"]
        for _ in range(600):
            rows = self.call("GET", f"/cases/{case['case_id']}/artifacts")
            row = next((a for a in rows if a["artifact_id"] == artifact), {})
            if row.get("validation_status") == "VALID":
                break
            if row.get("validation_status") in {"INVALID", "FAILED"}:
                raise RuntimeError(json.dumps(row)[:500])
            time.sleep(2)
        if (row.get("workflow_eligibility") or (row.get("metadata") or {}).get("workflow_eligibility")) == "REVIEW_REQUIRED":
            self.call("POST", f"/artifacts/{artifact}/caller-semantic-review", {
                "decision": "ACCEPT", "sop_reference": SOP,
                "reason": "Caller pipeline validated by the laboratory; the documented field deviation is accepted."},
                role="director")
        created = self.call("POST", f"/cases/{case['case_id']}/analyses", {
            "input_artifact_id": artifact, "resource_profile_id": "WES_GRCh38_STANDARD",
            "configuration": {"clingen_disease_context": "ASSUME_SPECIFICATION_SCOPE_WHEN_CASE_HAS_NONE"}})
        return case["case_id"], created.get("analysis_id") or created["id"]

    def step_status(self, analysis: str, step: str) -> str:
        return psql(f"select status from workflow_steps where analysis_id='{analysis}' and step_id='{step}'")

    def wait_terminal(self, analysis: str, timeout: int, stale_minutes: int) -> str:
        deadline, last_progress, recovered_at = time.time() + timeout, time.time(), 0.0
        last_seen = None
        while time.time() < deadline:
            status = psql(f"select status from analyses where id='{analysis}'")
            steps = psql(f"select string_agg(step_id||':'||status||':'||attempt, ',' order by created_at) "
                         f"from workflow_steps where analysis_id='{analysis}'")
            if status in TERMINAL:
                return status
            if steps != last_seen:
                last_seen, last_progress = steps, time.time()
            idle = time.time() - last_progress
            if idle > stale_minutes * 60 + 15 and time.time() - recovered_at > 60:
                trigger_recovery()
                recovered_at = time.time()
            time.sleep(5)
        return "TIMEOUT"

    def run(self, label: str, step: str | None, fault: str | None, stale_minutes: int) -> dict:
        t0 = time.time()
        case_id, analysis = self.accession(label)
        self.call("POST", f"/analyses/{analysis}/start", {})
        injected = None
        if step and fault:
            for _ in range(3600):
                status = self.step_status(analysis, step)
                if status == "RUNNING":
                    # validate_input finishes in about a second on an exome: inject at once or the fault misses it
                    time.sleep({"validate_input": 0, "normalize": 1.5}.get(step, 4))
                    if self.step_status(analysis, step) == "RUNNING":
                        injected = time.strftime("%H:%M:%S")
                        inject(fault)
                    break
                if status in {"SUCCEEDED", "FAILED", "REQUIRES_REVIEW"} or \
                        psql(f"select status from analyses where id='{analysis}'") in TERMINAL:
                    break
                time.sleep(0.3)
        final = self.wait_terminal(analysis, 3600, stale_minutes)
        return {"label": label, "step": step, "fault": fault, "injected_at": injected, "analysis_id": analysis,
                "case_id": case_id, "final_status": final, "seconds": round(time.time() - t0),
                "fingerprint": fingerprint(analysis), "attempts": psql(
                    f"select string_agg(step_id||':'||attempt, ',' order by created_at) from workflow_steps "
                    f"where analysis_id='{analysis}'"),
                "recovery_events": psql(f"select count(*) from audit_events where analysis_id='{analysis}' "
                                        "and event_type ilike '%RECOVER%'")}


def fingerprint(analysis: str) -> dict:
    a = f"'{analysis}'"
    parts = {
        "steps": psql(f"select string_agg(step_id||'='||status, ',' order by step_id) from workflow_steps where analysis_id={a}"),
        "annotations": psql(f"select count(*)||'/'||count(distinct variant_id) from annotations where analysis_id={a}"),
        "population": psql(f"select count(*)||'/'||count(distinct (variant_id, resource_id, population_code)) "
                           f"from population_observations where analysis_id={a}"),
        "evidence": psql(f"select string_agg(t||':'||n, ',' order by t) from (select evidence_type t, count(*) n "
                         f"from evidence where analysis_id={a} group by 1) x"),
        "acmg": hashlib.sha256(psql(
            f"select string_agg(v.canonical_key||'|'||s.criterion||'|'||s.state||'|'||coalesce(s.automated_assessment->>'strength',''), "
            f"chr(10) order by v.canonical_key, s.criterion) from acmg_assessments s join variants v on v.id=s.variant_id "
            f"where s.analysis_id={a}").encode()).hexdigest()[:16],
        "acmg_rows": psql(f"select count(*)||'/'||count(distinct (variant_id, criterion)) from acmg_assessments where analysis_id={a}"),
    }
    return parts


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--vcf", type=Path, required=True)
    parser.add_argument("--sample", required=True)
    parser.add_argument("--steps", nargs="*", default=STEPS)
    parser.add_argument("--faults", nargs="*", default=FAULTS)
    parser.add_argument("--stale-minutes", type=int, default=int(os.environ.get("ANALYSIS_EXECUTION_STALE_MINUTES", "15")))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    harness = Harness(args.vcf, args.sample)
    report = json.loads(args.out.read_text()) if args.out.exists() else {"runs": []}
    done = {(r["step"], r["fault"]) for r in report["runs"]}
    if (None, None) not in done:
        baseline = harness.run("baseline", None, None, args.stale_minutes)
        report["runs"].append(baseline)
        args.out.write_text(json.dumps(report, indent=1))
        print("baseline", json.dumps(baseline), flush=True)
    base = next(r for r in report["runs"] if r["step"] is None)["fingerprint"]
    for fault in args.faults:
        for step in args.steps:
            if (step, fault) in done:
                continue  # a run whose fault missed its step (injected_at null) is removed from the report to repeat it
            result = harness.run(f"{step[:8]}-{fault[:8]}", step, fault, args.stale_minutes)
            result["identical_to_baseline"] = result["fingerprint"] == base
            result["differences"] = {k: [base.get(k), v] for k, v in result["fingerprint"].items() if base.get(k) != v}
            report["runs"].append(result)
            args.out.write_text(json.dumps(report, indent=1))
            print(json.dumps({k: result[k] for k in ("step", "fault", "injected_at", "final_status", "seconds",
                                                     "identical_to_baseline", "attempts")}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
