#!/usr/bin/env python3
"""Release gate: the checks every SIRALOOM release must pass on a laboratory-sized installation.

Layer 3 of the failure-prevention plan. What surfaced only on real genomes in December 2026 (N6-N21)
becomes a fixed, automatic step before a release is handed to a laboratory:

  edge        generated files full of awkward-but-legal records (both chromosome naming styles,
              plain-gzip compression): the analysis finishes and every count equals the generator's
              independent expectation (distinct variants, records that normalize to one variant).
  unreadable  a real VCF with broken records injected (text QUAL, IUPAC REF, garbage genotype, REF
              disagreeing with the reference) and two records swapped: the broken records are set
              aside with their reasons, the file is sorted, the rest is analysed.
  callers     real caller VCFs given with --case (DRAGEN, GATK, DeepVariant; exome or genome): each
              reaches a terminal state with no failed step; result fingerprints are recorded and,
              with --baseline, compared with the previous release. The time of each step per variant is
              recorded too; a step that became more than 1.5 times slower than in the baseline fails the gate.
  chaos       worker kill, database restart and queue restart while steps run
              (chaos_workflow.py): every disturbed run gives exactly the undisturbed result.
  load        --load N analyses started at once: all finish; none fails.
  offline     --offline: the containers lose internet access (iptables); an analysis still finishes.
  genome      --genome-chaos: a whole genome with the database restarted during annotation and ACMG
              and the queue restarted during population, optionally with --worker-memory (a small
              server); the result must equal the undisturbed baseline analysis of the same file.

    CHAOS_MODE=compose CHAOS_API=https://localhost python3 scripts/validation/release_gate.py \\
        --reference /path/GRCh38.fa --sample-vcf chr20.vcf.gz --sample HG002 \\
        --case dragen=/srv/x/dragen.vcf.gz:HG002 --load 50 --out /root/release-gate

Writes <out>/release-gate.json and <out>/release-gate.md; exit status 0 only if every check passed.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from chaos_workflow import TERMINAL, Harness, fingerprint, psql
from generate_edge_case_vcf import generate

GOOD_END = {"REQUIRES_REVIEW", "SUCCEEDED", "COMPLETED"}


def _step_meta(analysis: str, step: str, path: str) -> str:
    return psql(f"select metadata #>> '{{{path}}}' from workflow_steps where analysis_id='{analysis}' and step_id='{step}'")


def _failed_steps(analysis: str) -> str:
    return psql(f"select coalesce(string_agg(step_id||':'||status||':'||coalesce(error_code,''), ', '), '') "
                f"from workflow_steps where analysis_id='{analysis}' and status in ('FAILED','BLOCKED','RESOURCE_FAILURE')")


def run_one(vcf: Path, sample: str, label: str, timeout: int) -> dict:
    harness = Harness(vcf, sample)
    t0 = time.time()
    case_id, analysis = harness.accession(label)
    harness.call("POST", f"/analyses/{analysis}/start", {})
    final = harness.wait_terminal(analysis, timeout, 15)
    return {"label": label, "analysis_id": analysis, "case_id": case_id, "final_status": final,
            "seconds": round(time.time() - t0), "failed_steps": _failed_steps(analysis)}


def check_edge(reference: Path, out: Path, sample: str, timeout: int) -> list[dict]:
    results = []
    for naming, seed in (("ucsc", 17), ("ensembl", 23)):
        prefix = out / f"edge-{naming}-{seed}"
        expected = generate(reference, prefix, sample, naming=naming, seed=seed, filler=3000)
        run = run_one(prefix.with_suffix(".vcf.gz"), sample, f"edge-{naming}", timeout)
        analysis = run["analysis_id"]
        annotations = int(psql(f"select count(*) from annotations where analysis_id='{analysis}'") or 0)
        duplicates = int(_step_meta(analysis, "normalize", "whole_file_check,duplicate_records") or -1)
        recompressed = psql(
            "select metadata #>> '{ingestion,recompression,to}' from artifacts where id="
            f"(select (configuration->>'input_artifact_id')::uuid from analyses where id='{analysis}')")
        run.update({
            "check": "edge", "naming": naming, "seed": seed,
            "expected_distinct": expected["distinct_carried_variants"], "annotations": annotations,
            "expected_duplicates": expected["duplicate_records"], "duplicates": duplicates,
            "plain_gzip_recompressed": recompressed == "BGZF",
            "contigs_renamed": _step_meta(analysis, "normalize", "contig_harmonization,applied") == "true",
        })
        run["passed"] = (
            run["final_status"] in GOOD_END and not run["failed_steps"]
            and annotations == expected["distinct_carried_variants"]
            and duplicates == expected["duplicate_records"]
            and run["plain_gzip_recompressed"]
            and run["contigs_renamed"] == (naming == "ensembl")
        )
        results.append(run)
    return results


def _broken_copy(source: Path, destination: Path) -> dict:
    """Inject four broken records and swap two neighbours (the set-aside and sort paths)."""
    with gzip.open(source, "rt") as handle:
        lines = handle.read().splitlines()
    records = [i for i, line in enumerate(lines) if not line.startswith("#")]
    if len(records) < 2600:
        raise SystemExit("--sample-vcf needs at least 2,600 records for the unreadable-record check")

    def mutate(index: int, fn) -> None:
        fields = lines[records[index]].split("\t")
        fn(fields)
        lines[records[index]] = "\t".join(fields)

    mutate(100, lambda f: f.__setitem__(5, "abc"))
    mutate(500, lambda f: f.__setitem__(3, "R"))
    mutate(1200, lambda f: f.__setitem__(9, "a/b" + f[9][3:]))
    mutate(2000, lambda f: f.__setitem__(3, {"A": "C", "C": "G", "G": "T", "T": "A"}[f[3][0].upper()] + f[3][1:]))
    a, b = records[2500], records[2501]
    lines[a], lines[b] = lines[b], lines[a]
    with gzip.open(destination, "wt") as handle:
        handle.write("\n".join(lines) + "\n")
    return {"syntax_set_aside": 3, "reference_set_aside": 1, "sorted": True}


def check_unreadable(sample_vcf: Path, out: Path, sample: str, timeout: int) -> dict:
    broken = out / "unreadable-records.vcf.gz"
    expected = _broken_copy(sample_vcf, broken)
    run = run_one(broken, sample, "unreadable", timeout)
    analysis = run["analysis_id"]
    run.update({
        "check": "unreadable",
        "syntax_set_aside": int(_step_meta(analysis, "validate_input", "record_sieve,set_aside_count") or 0),
        "reference_set_aside": int(_step_meta(analysis, "normalize", "record_sieve_reference,set_aside_count") or 0),
        "sorted": _step_meta(analysis, "validate_input", "record_sieve,sorted") == "true",
        "expected": expected,
    })
    run["passed"] = (
        run["final_status"] in GOOD_END and not run["failed_steps"]
        and run["syntax_set_aside"] == expected["syntax_set_aside"]
        and run["reference_set_aside"] == expected["reference_set_aside"]
        and run["sorted"]
    )
    return run


SPEED_TOLERANCE = 1.5
SPEED_MIN_SECONDS = 30.0


def step_speed(analysis: str) -> dict:
    """Seconds of each step, and the number of variants they were spent on."""
    rows = psql("select string_agg(step_id||'='||round(extract(epoch from completed_at-started_at))::text, ',') "
                f"from workflow_steps where analysis_id='{analysis}' and completed_at is not null and started_at is not null")
    variants = psql(f"select count(distinct variant_id) from annotations where analysis_id='{analysis}'")
    return {"variants": int(variants or 0),
            "seconds": {name: float(value) for name, value in (part.split("=") for part in rows.split(",") if part)}}


def slower_steps(now: dict, before: dict | None) -> dict:
    """Steps that take more than SPEED_TOLERANCE times as long per variant as in the previous release."""
    if not before or not now.get("variants") or not before.get("variants"):
        return {}
    slower = {}
    for step, seconds in now["seconds"].items():
        old = before["seconds"].get(step)
        if old is None or seconds < SPEED_MIN_SECONDS:
            continue
        ratio = (seconds / now["variants"]) / (max(old, 1.0) / before["variants"])
        if ratio > SPEED_TOLERANCE:
            slower[step] = {"seconds": seconds, "before": old, "times_slower": round(ratio, 1)}
    return slower


def check_cases(cases: list[str], timeout: int, baseline: dict) -> list[dict]:
    results = []
    for spec in cases:
        label, _, rest = spec.partition("=")
        path, _, sample = rest.rpartition(":")
        run = run_one(Path(path), sample, label, timeout)
        run["check"] = "callers"
        run["fingerprint"] = fingerprint(run["analysis_id"])
        previous = (baseline.get("cases") or {}).get(label)
        run["differences_from_baseline"] = (
            {k: [previous.get(k), v] for k, v in run["fingerprint"].items() if previous.get(k) != v}
            if previous else None
        )
        run["speed"] = step_speed(run["analysis_id"])
        run["slower_steps"] = slower_steps(run["speed"], (baseline.get("speed") or {}).get(label))
        run["passed"] = run["final_status"] in GOOD_END and not run["failed_steps"] and not run["slower_steps"]
        results.append(run)
    return results


def check_chaos(sample_vcf: Path, sample: str, out: Path) -> dict:
    report = out / "chaos-report.json"
    proc = subprocess.run(
        [sys.executable, str(HERE / "chaos_workflow.py"), "--vcf", str(sample_vcf), "--sample", sample,
         "--steps", "normalize", "annotate", "population", "acmg_assessment",
         "--faults", "worker_kill", "db_restart", "broker_restart", "--out", str(report)],
        capture_output=True, text=True, check=False,
    )
    runs = json.loads(report.read_text())["runs"] if report.exists() else []
    disturbed = [r for r in runs if r.get("fault")]
    missed = [r for r in disturbed if not r.get("injected_at")]
    return {
        "check": "chaos", "scenarios": len(disturbed), "fault_missed_step": len(missed),
        "identical": sum(1 for r in disturbed if r.get("identical_to_baseline")),
        "not_identical": [{k: r.get(k) for k in ("step", "fault", "final_status", "differences")}
                          for r in disturbed if r.get("injected_at") and not r.get("identical_to_baseline")],
        "exit_code": proc.returncode, "stderr_tail": proc.stderr[-2000:],
        "passed": proc.returncode == 0 and bool(disturbed)
        and all(r.get("identical_to_baseline") for r in disturbed if r.get("injected_at")),
    }


def check_load(sample_vcf: Path, sample: str, count: int, timeout: int) -> dict:
    harness = Harness(sample_vcf, sample)
    analyses = [harness.accession(f"load-{i}")[1] for i in range(count)]
    t0 = time.time()
    for analysis in analyses:
        harness.call("POST", f"/analyses/{analysis}/start", {})

    def wait(analysis: str) -> str:
        return Harness.wait_terminal(harness, analysis, timeout, 15)

    with ThreadPoolExecutor(max_workers=min(count, 16)) as pool:
        finals = list(pool.map(wait, analyses))
    elapsed = round(time.time() - t0)
    by_status: dict[str, int] = {}
    for final in finals:
        by_status[final] = by_status.get(final, 0) + 1
    return {
        "check": "load", "analyses": count, "by_status": by_status, "seconds": elapsed,
        "analyses_per_hour": round(count * 3600 / max(elapsed, 1), 1),
        "failed_steps": [s for s in (_failed_steps(a) for a in analyses) if s],
        "passed": all(f in GOOD_END for f in finals) and not any(_failed_steps(a) for a in analyses),
    }


def _compose(args: str) -> str:
    project = os.environ.get("COMPOSE_DIR", "/opt/customer/siraloom")
    return subprocess.run(["bash", "-c", f"docker compose --project-directory {project} {args}"],
                          capture_output=True, text=True, check=False).stdout.strip()


def check_genome_chaos(spec: str, timeout: int, worker_memory: str | None) -> dict:
    """A whole genome with the database and the queue restarted mid-run, optionally on a small worker.

    ``spec`` is ``label=/path/genome.vcf.gz:SAMPLE:BASELINE_ANALYSIS_ID``; the result fingerprint must
    equal the undisturbed baseline analysis of the same file.
    """
    from chaos_workflow import inject

    label, _, rest = spec.partition("=")
    path, sample, baseline_id = rest.rsplit(":", 2)
    worker = _compose("ps -q worker")
    if worker_memory:
        # Smaller server: the worker gets this much memory (and no swap) for the whole run.
        subprocess.run(["docker", "update", "--memory", worker_memory, "--memory-swap", worker_memory, worker],
                       check=True, capture_output=True)
    harness = Harness(Path(path), sample)
    t0 = time.time()
    _case_id, analysis = harness.accession(label)
    harness.call("POST", f"/analyses/{analysis}/start", {})
    injected = []
    for step, fault in (("annotate", "db_restart"), ("population", "broker_restart"), ("acmg_assessment", "db_restart")):
        while time.time() - t0 < timeout:
            status = harness.step_status(analysis, step)
            if status == "RUNNING":
                time.sleep(60)
                inject(fault)
                injected.append({"step": step, "fault": fault, "at": time.strftime("%H:%M:%S")})
                break
            if status in {"SUCCEEDED", "REQUIRES_REVIEW", "FAILED", "BLOCKED"} or \
                    psql(f"select status from analyses where id='{analysis}'") in TERMINAL:
                break
            time.sleep(20)
    final = harness.wait_terminal(analysis, timeout, 15)
    result = {
        "check": "genome_chaos", "label": label, "analysis_id": analysis, "final_status": final,
        "seconds": round(time.time() - t0), "injected": injected, "worker_memory_limit": worker_memory,
        "oom_killed": _compose("ps -q worker") and subprocess.run(
            ["docker", "inspect", "-f", "{{.State.OOMKilled}}", _compose("ps -q worker")],
            capture_output=True, text=True, check=False).stdout.strip(),
        "failed_steps": _failed_steps(analysis),
    }
    current, baseline = fingerprint(analysis), fingerprint(baseline_id)
    result["differences_from_baseline"] = {k: [baseline.get(k), v] for k, v in current.items()
                                           if k != "steps" and baseline.get(k) != v}
    result["passed"] = (final in GOOD_END and not result["failed_steps"] and len(injected) == 3
                        and not result["differences_from_baseline"])
    if worker_memory:
        subprocess.run(["docker", "update", "--memory", "0", "--memory-swap", "-1", _compose("ps -q worker")],
                       capture_output=True, check=False)
    return result


def check_offline(vcf: Path, sample: str, timeout: int) -> dict:
    """No internet for the installation's containers (only private networks): the analysis still finishes."""
    network = os.environ.get("COMPOSE_NETWORK", "siraloom_default")
    subnet = subprocess.run(["docker", "network", "inspect", network, "-f", "{{range .IPAM.Config}}{{.Subnet}}{{end}}"],
                            capture_output=True, text=True, check=True).stdout.strip()
    rules = [["-s", subnet, "-j", "REJECT"]] + [
        ["-s", subnet, "-d", private, "-j", "RETURN"]
        for private in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")
    ]
    for rule in rules:  # inserted at the top, so the RETURN rules end up before the REJECT
        subprocess.run(["iptables", "-I", "DOCKER-USER", *rule], check=True)
    try:
        probe = subprocess.run(["docker", "exec", _compose("ps -q worker"), "python", "-c",
                                "import urllib.request;urllib.request.urlopen('https://www.ncbi.nlm.nih.gov',timeout=10)"],
                               capture_output=True, text=True, check=False)
        run = run_one(vcf, sample, "offline", timeout)
    finally:
        for rule in rules:
            subprocess.run(["iptables", "-D", "DOCKER-USER", *rule], check=False)
    run.update({"check": "offline", "internet_blocked": probe.returncode != 0})
    run["passed"] = run["internet_blocked"] and run["final_status"] in GOOD_END and not run["failed_steps"]
    return run


def _markdown(summary: dict) -> str:
    lines = [f"# Release gate {summary['release']}", "",
             (f"Started {summary['started']}, finished {summary['finished']}. "
              f"**{'PASSED' if summary['passed'] else 'FAILED'}**"), "",
             "| Check | Result | Detail |", "|---|---|---|"]
    for item in summary["results"]:
        detail = {k: v for k, v in item.items()
                  if k not in {"check", "passed", "fingerprint", "stderr_tail", "case_id"} and v not in (None, "", [])}
        lines.append(f"| {item['check']} {item.get('label', '')} | {'pass' if item['passed'] else '**FAIL**'} | "
                     f"`{json.dumps(detail)[:600]}` |")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--release", default=os.environ.get("SIRALOOM_VERSION", "unknown"))
    parser.add_argument("--reference", type=Path, required=True, help="GRCh38 FASTA (with .fai) for the generator")
    parser.add_argument("--sample-vcf", type=Path, required=True, help="real VCF, >= 2,600 records (e.g. chr20 slice)")
    parser.add_argument("--sample", required=True, help="sample name in --sample-vcf")
    parser.add_argument("--case", action="append", default=[], help="label=/path/file.vcf.gz:SAMPLE (repeatable)")
    parser.add_argument("--load", type=int, default=0, help="number of analyses started at once")
    parser.add_argument("--skip", nargs="*", default=[],
                        choices=["edge", "unreadable", "callers", "chaos", "load", "offline", "genome_chaos"])
    parser.add_argument("--genome-chaos", help="label=/path/genome.vcf.gz:SAMPLE:BASELINE_ANALYSIS_ID")
    parser.add_argument("--worker-memory", help="memory limit for the worker during --genome-chaos, e.g. 16g")
    parser.add_argument("--offline", action="store_true", help="also run one analysis with internet blocked (root)")
    parser.add_argument("--baseline", type=Path, help="release-gate.json of the previous release")
    parser.add_argument("--timeout", type=int, default=6 * 3600)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    baseline = json.loads(args.baseline.read_text()) if args.baseline and args.baseline.exists() else {}
    summary = {"release": args.release, "started": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
               "results": [], "cases": {}, "speed": {}}

    def save() -> None:
        summary["passed"] = bool(summary["results"]) and all(r["passed"] for r in summary["results"])
        summary["finished"] = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
        (args.out / "release-gate.json").write_text(json.dumps(summary, indent=1))
        (args.out / "release-gate.md").write_text(_markdown(summary))

    if "edge" not in args.skip:
        summary["results"] += check_edge(args.reference, args.out, args.sample, args.timeout)
        save()
    if "unreadable" not in args.skip:
        summary["results"].append(check_unreadable(args.sample_vcf, args.out, args.sample, args.timeout))
        save()
    if args.case and "callers" not in args.skip:
        for run in check_cases(args.case, args.timeout, baseline):
            summary["results"].append(run)
            summary["cases"][run["label"]] = run["fingerprint"]
            summary["speed"][run["label"]] = run["speed"]
            save()
    if "chaos" not in args.skip:
        summary["results"].append(check_chaos(args.sample_vcf, args.sample, args.out))
        save()
    if args.load and "load" not in args.skip:
        summary["results"].append(check_load(args.sample_vcf, args.sample, args.load, args.timeout))
        save()
    if args.offline and "offline" not in args.skip:
        summary["results"].append(check_offline(args.sample_vcf, args.sample, args.timeout))
        save()
    if args.genome_chaos and "genome_chaos" not in args.skip:
        summary["results"].append(check_genome_chaos(args.genome_chaos, args.timeout, args.worker_memory))
        save()
    save()
    print(_markdown(summary))
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
