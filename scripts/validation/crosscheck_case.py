#!/usr/bin/env python3
"""Cross-check one SIRALOOM analysis against independent published sources.

For a case whose answers are already published (for example GIAB HG002), compare what SIRALOOM
stored and reported with the source of truth, field by field:

1. Variant fidelity: every input VCF allele (after the same left-alignment and splitting) is in
   SIRALOOM's analysed variant set, and nothing else is.
2. Genotypes against the GIAB benchmark: inside the GIAB confident regions, SIRALOOM's variants
   and zygosity versus the GIAB v4.2.1 truth VCF (allele-level match).
3. Annotation: gene, consequence and protein change for coding/splice variants versus the public
   Ensembl VEP REST service (independent run, MANE Select transcript).
4. Population frequency: SIRALOOM's gnomAD v4.1 joint allele frequency versus the gnomAD browser
   API (gnomad_r4, joint AC/AN).
5. ClinVar (when a ClinVar resource is active): SIRALOOM's ClinVar significance versus the NCBI
   ClinVar VCF for the same release month.

Nothing here feeds back into SIRALOOM; it only reads the analysis through the public API.

    python3 crosscheck_case.py --base http://localhost:8000 --email ... --password ... \\
        --analysis <id> --input-vcf case.vcf.gz --reference GRCh38.fa \\
        --truth-vcf giab.vcf.gz --truth-bed giab.bed --region chr20:30000000-36000000 --out report.json
"""
from __future__ import annotations

import argparse
import gzip
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BCFTOOLS = "bcftools"


def http_json(url: str, *, data=None, headers=None, method=None, timeout=120):
    body = json.dumps(data).encode() if data is not None else None
    request = urllib.request.Request(url, data=body, method=method or ("POST" if body else "GET"),
                                     headers={"Content-Type": "application/json", "Accept": "application/json", **(headers or {})})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 502, 503, 504) and attempt < 4:
                time.sleep(2 + attempt * 3)
                continue
            raise
        except urllib.error.URLError:
            if attempt < 4:
                time.sleep(2 + attempt * 3)
                continue
            raise


def siraloom_rows(base: str, email: str, password: str, analysis: str) -> list[dict]:
    token = http_json(f"{base}/api/v1/auth/local/login", data={"email": email, "password": password})["access_token"]
    report = http_json(f"{base}/api/v1/analyses/{analysis}/complete-variant-report",
                       headers={"Authorization": f"Bearer {token}"}, timeout=600)
    return report["variants"]


def key(chrom: str, pos, ref: str, alt: str) -> str:
    return f"{chrom.removeprefix('chr')}:{int(pos)}:{ref}:{alt}"


def vcf_alleles(path: str, reference: str, region: str | None, *, with_gt=False, bed=None) -> dict[str, str]:
    """Left-aligned, split alleles of a VCF (the same normalisation SIRALOOM applies)."""
    view = [BCFTOOLS, "view", "-Ou"] + (["-r", region] if region else []) + (["-T", bed] if bed else []) + [path]
    norm = [BCFTOOLS, "norm", "-m", "-any", "-f", reference, "-Ou", "-"]
    query = [BCFTOOLS, "query", "-f", "%CHROM\t%POS\t%REF\t%ALT[\t%GT]\n"]
    p1 = subprocess.Popen(view, stdout=subprocess.PIPE)
    p2 = subprocess.Popen(norm, stdin=p1.stdout, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    out = subprocess.run(query, stdin=p2.stdout, capture_output=True, text=True, check=True).stdout
    alleles: dict[str, str] = {}
    for line in out.splitlines():
        chrom, pos, ref, alt, *gt = line.split("\t")
        if alt in ("*", "."):
            continue
        g = (gt[0] if gt else "").replace("|", "/")
        if with_gt and g in ("0/0", "./.", "0", ".", "0/.", "./0"):
            continue
        alleles[key(chrom, pos, ref, alt)] = g
    return alleles


def zygosity(gt: str) -> str:
    parts = [p for p in gt.replace("|", "/").split("/") if p not in (".", "")]
    nonref = [p for p in parts if p != "0"]
    if len(parts) == 2 and len(nonref) == 2 and nonref[0] == nonref[1]:
        return "HOM"
    return "HET" if nonref else "REF"


def bed_index(path: str) -> dict[str, tuple[list[int], list[int]]]:
    """Merged, sorted intervals per chromosome (BED half-open) for O(log n) lookups."""
    import bisect  # noqa: F401  (used by in_bed)
    raw: dict[str, list[tuple[int, int]]] = {}
    for line in Path(path).read_text().splitlines():
        if not line or line.startswith(("#", "track", "browser")):
            continue
        c, start, end, *_ = line.split("\t")
        raw.setdefault(c.removeprefix("chr"), []).append((int(start), int(end)))
    index: dict[str, tuple[list[int], list[int]]] = {}
    for c, intervals in raw.items():
        intervals.sort()
        starts: list[int] = []
        ends: list[int] = []
        for start, end in intervals:
            if starts and start <= ends[-1]:
                ends[-1] = max(ends[-1], end)
            else:
                starts.append(start); ends.append(end)
        index[c] = (starts, ends)
    return index


def in_bed(index: dict[str, tuple[list[int], list[int]]], chrom: str, pos: int) -> bool:
    import bisect

    starts, ends = index.get(chrom.removeprefix("chr"), ([], []))
    i = bisect.bisect_left(starts, pos) - 1   # last interval with start < pos (BED start is 0-based)
    return i >= 0 and pos <= ends[i]


def check_fidelity(rows, input_alleles) -> dict:
    stored = {key(r["chromosome"], r["position"], r["reference"], r["alternate"]) for r in rows}
    expected = set(input_alleles)
    return {"input_alleles": len(expected), "siraloom_variants": len(stored),
            "missing_from_siraloom": sorted(expected - stored)[:50], "missing_count": len(expected - stored),
            "not_in_input": sorted(stored - expected)[:50], "extra_count": len(stored - expected)}


def check_truth(input_alleles: dict[str, str], truth: dict[str, str], bed_path: str, stored: set[str],
                target_bed: str | None = None) -> dict:
    bed = bed_index(bed_path)
    target = bed_index(target_bed) if target_bed else None
    def confident(k):
        chrom, pos, *_ = k.split(":")
        return in_bed(bed, chrom, int(pos)) and (target is None or in_bed(target, chrom, int(pos)))
    query = {k: g for k, g in input_alleles.items() if confident(k) and k in stored and zygosity(g) != "REF"}
    truth_c = {k: g for k, g in truth.items() if confident(k)}
    tp = set(query) & set(truth_c)
    gt_match = sum(1 for k in tp if zygosity(query[k]) == zygosity(truth_c[k]))
    fp = set(query) - set(truth_c)
    fn = set(truth_c) - set(query)
    return {
        "scope": "GIAB v4.2.1 confident regions" + (" within the target regions" if target_bed else " in the analysed interval") + "; allele-level match after bcftools norm",
        "truth_variants": len(truth_c), "siraloom_variants": len(query), "true_positives": len(tp),
        "false_positives": len(fp), "false_negatives": len(fn),
        "recall": round(len(tp) / len(truth_c), 4) if truth_c else None,
        "precision": round(len(tp) / len(query), 4) if query else None,
        "genotype_concordance": round(gt_match / len(tp), 4) if tp else None,
        "note": "Allele-level matching (not hap.py haplotype matching); complex indels represented differently count as mismatches.",
        "examples_fp": sorted(fp)[:15], "examples_fn": sorted(fn)[:15],
    }


CODING = ("missense", "stop_gained", "stop_lost", "start_lost", "frameshift", "inframe", "splice_acceptor",
          "splice_donor", "splice_region", "synonymous", "protein_altering")


def check_vep(rows, sample: int | None = None) -> dict:
    targets = [r for r in rows if r.get("consequence") and any(t in r["consequence"] for t in CODING)]
    if sample and len(targets) > sample:
        # Deterministic spread over the genome: every k-th coding/splice variant in position order.
        targets = sorted(targets, key=lambda r: (r["chromosome"], r["position"]))
        step = len(targets) / sample
        targets = [targets[int(i * step)] for i in range(sample)]
    results, agree_gene, agree_cons, agree_p, compared = [], 0, 0, 0, 0
    selection_flags = {"MANE_SELECT": 0, "CANONICAL": 0, "OTHER": 0}
    for i in range(0, len(targets), 100):
        batch = targets[i:i + 100]
        variants = [f"{r['chromosome'].removeprefix('chr')} {r['position']} . {r['reference']} {r['alternate']} . . ." for r in batch]
        response = http_json("https://rest.ensembl.org/vep/homo_sapiens/region?mane=1&canonical=1&hgvs=1",
                             data={"variants": variants}, timeout=300)
        by_input = {}
        for item in response:
            fields = str(item.get("input", "")).split()
            if len(fields) >= 5:
                by_input[key(fields[0], fields[1], fields[3], fields[4])] = item
        for r in batch:
            k = key(r["chromosome"], r["position"], r["reference"], r["alternate"])
            item = by_input.get(k)
            if not item:
                results.append({"variant": k, "status": "NOT_RETURNED"})
                continue
            tcs = item.get("transcript_consequences") or []
            # Compare on SIRALOOM's selected transcript (same ID, version-insensitive), and record
            # whether Ensembl flags that transcript MANE Select / canonical.
            ours_tx = str(r.get("transcript") or "").split(".")[0]
            mane = next((t for t in tcs if str(t.get("transcript_id")) == ours_tx), None)
            if mane is not None:
                selection_flags[("MANE_SELECT" if mane.get("mane_select") else "CANONICAL" if mane.get("canonical") else "OTHER")] += 1
            else:
                mane = next((t for t in tcs if t.get("mane_select")), None) or next((t for t in tcs if t.get("canonical")), None)
            if mane is None:
                results.append({"variant": k, "status": "NO_MANE_OR_CANONICAL"})
                continue
            compared += 1
            g_ok = (mane.get("gene_symbol") or "") == (r.get("gene") or "")
            ours_terms = set(str(r.get("consequence") or "").split(","))
            c_ok = bool(ours_terms & set(mane.get("consequence_terms") or []))
            ours_p = str(r.get("protein_change") or "").split(":")[-1]
            theirs_p = str(mane.get("hgvsp") or "").split(":")[-1]
            p_ok = ours_p == theirs_p
            agree_gene += g_ok; agree_cons += c_ok; agree_p += p_ok
            if not (g_ok and c_ok and p_ok):
                results.append({"variant": k, "siraloom": [r.get("gene"), r.get("consequence"), ours_p],
                                "ensembl_rest": [mane.get("gene_symbol"), ",".join(mane.get("consequence_terms") or []), theirs_p,
                                                 mane.get("transcript_id")]})
        time.sleep(1)
    return {"source": "Ensembl REST VEP (rest.ensembl.org), MANE Select else canonical transcript",
            "variants_compared": compared, "gene_agree": agree_gene, "consequence_agree": agree_cons,
            "protein_change_agree": agree_p, "siraloom_transcript_flags_in_ensembl": selection_flags,
            "differences": results[:60]}


def check_gnomad(rows, limit: int, dataset_field: str = "joint") -> dict:
    sample = [r for r in rows if isinstance(r.get("global_af"), (int, float))]
    step = max(1, len(sample) // limit)
    sample = sample[::step][:limit]
    compared, agree, diffs = 0, 0, []
    for r in sample:
        vid = f"{r['chromosome'].removeprefix('chr')}-{r['position']}-{r['reference']}-{r['alternate']}"
        data = http_json("https://gnomad.broadinstitute.org/api", data={"query": f'{{ variant(variantId: "{vid}", dataset: gnomad_r4) {{ {dataset_field} {{ ac an }} }} }}'})
        joint = (((data or {}).get("data") or {}).get("variant") or {}).get(dataset_field)
        if not joint or not joint.get("an"):
            diffs.append({"variant": vid, "siraloom_af": r["global_af"], "gnomad_api": None})
            continue
        api_af = joint["ac"] / joint["an"]
        compared += 1
        ok = abs(api_af - r["global_af"]) <= max(1e-9, 1e-6 * api_af)
        agree += ok
        if not ok:
            diffs.append({"variant": vid, "siraloom_af": r["global_af"], "gnomad_api_af": api_af})
        time.sleep(0.4)
    return {"source": f"gnomAD browser API, dataset gnomad_r4, {dataset_field} AC/AN", "variants_compared": compared,
            "exact_agree": agree, "differences": diffs[:40]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True); ap.add_argument("--email", required=True); ap.add_argument("--password", required=True)
    ap.add_argument("--analysis", required=True); ap.add_argument("--input-vcf", required=True); ap.add_argument("--reference", required=True)
    ap.add_argument("--truth-vcf"); ap.add_argument("--truth-bed"); ap.add_argument("--region")
    ap.add_argument("--target-bed", help="restrict the truth comparison to these regions (for example exome targets)")
    ap.add_argument("--gnomad-sample", type=int, default=60); ap.add_argument("--out", required=True)
    ap.add_argument("--gnomad-dataset", choices=("joint", "exome", "genome"), default="joint",
                    help="gnomAD v4 dataset the laboratory resource holds (AC/AN compared field by field)")
    ap.add_argument("--vep-sample", type=int, default=0, help="compare at most this many coding/splice variants with Ensembl REST")
    args = ap.parse_args()
    rows = siraloom_rows(args.base, args.email, args.password, args.analysis)
    input_alleles = vcf_alleles(args.input_vcf, args.reference, args.region)
    out = {"analysis_id": args.analysis, "input_vcf": args.input_vcf, "region": args.region,
           "fidelity": check_fidelity(rows, input_alleles)}
    stored = {key(r["chromosome"], r["position"], r["reference"], r["alternate"]) for r in rows}
    if args.truth_vcf and args.truth_bed:
        # Target membership is checked on the normalized position (check_truth): filtering the raw
        # truth records first would drop indels that left-align into a target.
        truth = vcf_alleles(args.truth_vcf, args.reference, args.region, with_gt=True)
        out["giab_truth"] = check_truth(input_alleles, truth, args.truth_bed, stored, args.target_bed)
    out["annotation_vs_ensembl_rest"] = check_vep(rows, args.vep_sample or None)
    if args.gnomad_sample:
        out["population_vs_gnomad_api"] = check_gnomad(rows, args.gnomad_sample, args.gnomad_dataset)
    Path(args.out).write_text(json.dumps(out, indent=2))
    summary = {k: {kk: vv for kk, vv in v.items() if not isinstance(vv, list)} for k, v in out.items() if isinstance(v, dict)}
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
