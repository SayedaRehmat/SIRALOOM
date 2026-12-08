# Real-data runs on the AWS validation laboratory (2026-12-06)

Installed SIRALOOM (customer bundle, `siraloomctl`, Docker Compose) on an m7i-flex.large (2 vCPU,
8 GB) with VEP 116, gnomAD v4.1 joint (laboratory subset of validation loci), ClinGen CSpec. Every
failure below was found by running real files the way a laboratory would, fixed at its root in this
branch, released, upgraded in place and re-run.

## Inputs

| Run | Data | Records |
|---|---|---|
| R3 trio | GIAB v4.2.1 HG002 (son), HG003 (father), HG004 (mother), GRCh38, chr20, intersection of the three benchmark regions, merged `--missing-to-ref` | 106,359 |
| R1 DRAGEN | HG002 35x DRAGEN 4.2.4 hard-filtered VCF (Zenodo 8350256, MD5-checked), chr20 / whole genome | 110,397 / 4,933,952 |
| R1 GATK | HG002 GATK 4.2.5.0 HaplotypeCaller (Zenodo 10428664), chr20 | 128,200 |
| R1 DeepVariant | HG002 DeepVariant 1.5.0 (Zenodo 10428664), chr20 (incl. RefCall, `./.`, `0/0`) | 204,492 |

## Results

**Trio (R3)** — analysis REQUIRES_REVIEW (no VCEP specification applies to most chr20 genes; correct).

| Check | SIRALOOM | Independent |
|---|---|---|
| Mendelian-inconsistent sites | 41 (106,318 consistent; rate 0.000385) | bcftools +mendelian2: 41 |
| Family genotypes imported | 236,670 (78,890 variants × 3 samples), 36 s | — |
| Triage (ANY) | 212 variants: 58 paternal, 41 maternal, 113 ambiguous | — |
| Triage (AR) | 120 variants | — |
| Sex check | INSUFFICIENT_DATA for all three (chr20 only: no X sites) | expected |

Step times (rc20/rc21): validate 12 s, normalize 192 s, annotate 550 s, population 175 s, evidence
205 s, ACMG ≈15 min for 282 batches after resuming. Before the fixes the same case ran ~3 h without
finishing annotation.

**Real caller output (R1)** — every caller now reaches REQUIRES_REVIEW (no failed step):

| Caller | Wall time | validate | normalize | annotate | population | evidence |
|---|---|---|---|---|---|---|
| GATK 4.2.5.0 | 2,257 s | 13 s | 192 s | 713 s | 290 s | 439 s |
| DeepVariant 1.5.0 | 2,196 s | 10 s | 191 s | 713 s | 278 s | 428 s |
| DRAGEN 4.2.4 (after lab-director caller review) | 2,136 s | 15 s | 187 s | 705 s | 256 s | 400 s |

**DRAGEN whole-genome intake** — VALID, 5,026,282 records, 930 s.

## Failures found and fixed (root cause → fix)

| # | Found on | Failure | Root cause | Fix |
|---|---|---|---|---|
| 1 | trio | ran ~3 h, never finished annotation | VEP restarted every 250 variants; one tabix process and two commits per variant for gnomAD | one VEP run per 2,000-variant partition; one `tabix -R` pass and one commit per chunk |
| 2 | trio | ACMG ≈5 h projected | ClinGen registry (105 specs) re-read for every variant; OFFSET pagination | selection cached per gene; ordered id list; batched population reads |
| 3 | upgrade | pre-upgrade backup failed (`file changed as we read it`) | backup taken while the worker wrote | writers paused for a consistent copy |
| 4 | trio | sample identity QC crashed, silently | wrong attribute for the input VCF; uploaded VCFs have no index | read from configuration; indexed working copy; failure surfaced as `last_error` |
| 5 | trio | triage HTTP 500 | 78,890 ids in one IN list > PostgreSQL 65,535 parameters | chunked id reads (≤10,000 per statement) |
| 6 | DRAGEN | every DRAGEN file rejected at intake | FORMAT/GP is Phred-scaled in DRAGEN (declared in its header) | header-declared Phred GP accepted, recorded as a deviation; DRAGEN release read from `##DRAGENCommandLine` |
| 7 | DRAGEN | analysis refused, no way to proceed | caller-deviation review had no recording mechanism | lab-director caller semantic review (accept/reject, SOP, audited) |
| 8 | GATK, DeepVariant | blocked at normalization (`hs38d1`) | header-only decoy/alt contigs treated as fatal | disclosed; a record on such a contig still fails; lengths of resolvable contigs still checked |
| 10 | all | API killed by the kernel (6.7 GB) building report/triage rows; lab saw HTTP 502 | every annotation (full VEP payload) and evidence row loaded as ORM objects | payloads streamed 50 at a time and reduced to displayed fields; column-only reads |
| 11 | DRAGEN | case view could not tell that a file needed caller review | artifact list omitted `workflow_eligibility` | exposed; case page shows "Caller review required" with director accept |
| 9 | — | a running analysis could not be stopped | `CANCEL_REQUESTED` never implemented | `POST /analyses/{id}/cancel`, stops at the next safe point |

## Known limitation of these runs

The laboratory's gnomAD resource is a subset of the truth-set loci, so most chr20 variants show
"population observations missing". These runs test robustness on real caller output, not
population evidence; a complete chr20 gnomAD exomes resource with the v4.1 all-sites allele-number
table is the next run.
