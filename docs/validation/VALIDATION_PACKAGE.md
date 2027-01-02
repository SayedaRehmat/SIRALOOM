# SIRALOOM germline SNV/indel interpretation — validation package

For the laboratory director preparing SIRALOOM for clinical use under CAP (MOL/GEN checklists), CLIA
(42 CFR 493.1253 establishment of performance specifications) and ISO 15189:2022 (§7.3 examination
processes, §7.11 laboratory information management). SIRALOOM supplies the evidence below; the laboratory
performs its own verification on its own samples and pipeline and keeps the records.

## 1. Intended use and scope

* Input: VCF from the laboratory's validated germline caller (DRAGEN, GATK, DeepVariant…), exome or genome,
  singleton or family; GRCh38. GRCh37 files are moved to GRCh38 at upload; what cannot be moved is listed
  (`GRCH37_CONVERSION.md`).
* In scope: SNVs and small indels — normalization, annotation, population frequency, ACMG/AMP criterion
  proposals under ClinGen expert-panel or general (SVI) rules, phenotype-driven ranking, review, sign-out,
  report, reanalysis.
* Out of scope in this release: CNV/SV, repeat expansions, mitochondrial heteroplasmy, somatic, sequencing and
  variant calling. Such records are routed out and listed, never silently dropped.
* SIRALOOM proposes; the qualified reviewer decides. Every automated criterion is reviewable and every change
  is audited.

## 2. Evidence supplied

| Area | What was measured | Evidence |
|---|---|---|
| Software verification | About 6,400 automated tests on every change (backend), web application tests, type checks; each package is installed by automatic tests with Docker, Apptainer and Kubernetes | CI on the release branch; `pytest` output |
| Failure behavior | Every known failure with its detection and test; fault injection (worker kill/restart, database restart, broker restart, power loss) at each workflow step with result identical to an undisturbed run | `FAILURE_MODES.md`; chaos report `chaos-report.json` |
| Readiness | Daily and pre-analysis check of every dependency; analysis refused while not ready | `FAILURE_MODES.md` §1; System readiness page |
| Variant representation | VCF standards conformance, normalization, reference build checks, known answers | `VCF_STANDARDS_TRACEABILITY_2026-11-01.md`, `REFERENCE_BUILD_KNOWN_ANSWERS.md`, `VCF_QUALIFICATION_MATRIX` tests |
| Caller compatibility | Real DRAGEN, GATK and DeepVariant VCFs (GIAB HG002) | `GERMLINE_CALLER_VCF_COMPATIBILITY.md`, `REAL_DATA_RUNS_2026-12-06.md` |
| Family analysis | GIAB trio HG002/HG003/HG004: pedigree, Mendelian consistency, sex and identity checks | `LAB_WORKFLOW_REAL_DATA_MATRIX.md` |
| Classification concordance | ClinGen Evidence Repository (13,233 expert-classified variants) run through the laboratory installation; per-criterion precision against the expert panels' applied criteria | §3 below |
| Diagnostic ranking | Phenopacket Store published cases spiked into a real exome: rank of the causal gene | §4 below |
| Nomenclature | HGVS produced for every coding variant and checked against the call before report and sign-out | `test_hgvs_check.py` |
| Security and privacy | Access control, tenant isolation, audit chain, integrity, dependency audit | `SECURITY_PRIVACY_EVIDENCE.md` |

## 3. ACMG criterion concordance (ClinGen Evidence Repository)

Truth: the criteria ClinGen expert panels applied to 13,233 variants (GRCh38, matched by ClinGen Allele
Registry ID). SIRALOOM ran the automated criteria with the laboratory's approved ClinGen specifications.

Precision where SIRALOOM proposed a criterion (validation laboratory, release rc38):

| Criterion | Precision |
|---|---|
| PVS1 | 1.00 |
| PM4 | 1.00 |
| BA1 | 0.979 |
| PM2 | 0.91 |
| BP4 | 0.837 |
| PS1 | 0.833 |
| BS1 | 0.785 |
| PP3 | 0.732 |
| PM5 | 0.563 |

Automated-only classification versus the expert class (rc38): 4,439 identical; 7 in the opposite direction.

**Re-run on 16 December 2026 (rc48, same 13,233 variants, validation laboratory):** 4,437 identical; **1** in the
opposite direction (was 7). Per-criterion precision unchanged within ±0.02 (PVS1 1.00, PM4 1.00, BA1 0.979,
PM2 0.914, BP4 0.857, PS1 0.833, BS1 0.793, PP3 0.748, PM5 0.557). The 7 rc38 cases:

* 5 × BS1 on recessive pathogenic variants (GAA c.-32-13T>G, HBB c.92+5G>C, HBB c.93-21G>A, HBA2 c.*92A>G,
  HBA2 c.*94A>G) — expert-panel conflict guard (criteria against a ClinVar expert-panel classification go to
  review). Four were resolved in rc48. HBA2 c.*94A>G still received BS1 there; explained and fixed later, see section 4a.
* 2 × BP4 on exon-edge variants (DNAH5 c.1730G>C, NF1 c.6820G>T) — splice-region guard and SpliceAI rules
  (resolved).

**Correction (17 December): what SIRALOOM actually classifies.** The "automated class" and "opposite direction"
figures above are computed by the benchmark script, which adds up the criteria SIRALOOM proposed on the
Tavtigian point scale. SIRALOOM itself does not do that: its classification engine (ACMG/AMP 2015 rules) sends
every variant with conflicting pathogenic and benign evidence, or without a complete rule, to human review
with no class. Checked on the validation laboratory for the same 13,233 variants: SIRALOOM proposed a class
for 299 variants, all Benign; 289 are in the truth set — 258 expert Benign, 30 Likely benign, 1 Uncertain
significance, **0 Pathogenic or Likely pathogenic**. Every other variant went to the reviewer. The
point-sum figures stay in this report as a measure of how the proposed criteria would add up, not as
SIRALOOM's output.

What the numbers mean for a laboratory: automation alone reached the expert class for a third of variants,
mostly benign and uncertain ones; most expert Pathogenic classifications rest on case-level evidence (PS3
functional studies, PM3 in trans, PP1 segregation, PS4 case counts) that no software has without the
laboratory's data, so SIRALOOM leaves those criteria to the reviewer (shown as "requires review", e.g. PVS1
in 2,713 variants). The safety figure is the opposite-direction count: 1 in 13,233.

Sensitivity at rc38 was limited because most expert-panel specifications publish their frequency cut-offs as
free text: the cut-off pack (drafted values with their sentence, approved by the director) addresses this. The
benchmark is repeated after the director approves the pack; the repeat result replaces this table.

Known limitation of the comparison: the expert-panel guard uses ClinVar expert-panel classifications, which
overlap the truth set; its effect is reported separately and not counted as independent evidence.

### 3a. Suggestions that a person decides on

`scripts/benchmark/gene_suggestions.py` runs the program's own code for the box *What your data say* on the ClinGen Evidence
Repository (export of 29 December 2026, 6,550 amino acid changes) with ClinVar's summary file of the same day.

| Criterion | Suggested | Used by the panel | Used, where the panel wrote about the criterion | Share of the panel's uses that is found |
|---|---|---|---|---|
| PM1 | 622 | 60% | 88% | 32% |
| PP2 | 810 | 66% | 92% | 87% |
| BP1 (not suggested any more) | 747 | 7% | 24% | 100% |

PVS1, lowest strength of the path: panels used PVS1 with at least that strength for 598 of 638 splice site variants (94%) and for
56 of 62 start codon variants (90%).

Limits: the numbers for PM1 and PP2 were chosen with the same data, so a new set can give lower values. ClinVar holds the panels'
own classes, which helps PP2. Panels differ: many exclude PP2 or PM1 for their gene, and that counts as "not used" here. BS2, PS4,
PM2 and the suggestions from the family cannot be measured this way; they need the laboratory's own cases.

## 4. Diagnostic ranking (Phenopacket Store)

**Since 1 January 2027 the list is Exomiser's own order (FAILURE_MODES N418). The figures for SIRALOOM's list below were measured with
the earlier list and are no longer valid for it.**

100 published cases (783 genes available; cases chosen at random among those with a causal SNV/indel on
GRCh38) spiked into the GIAB HG002 DRAGEN exome with their HPO terms. Measured: rank of the causal gene in
Exomiser and in SIRALOOM's most-likely-diagnosis list.

**15 December run: no valid result.** 86 of 100 analyses stopped at annotation (a second VEP resource had been
activated next to the first, and SIRALOOM correctly refused to choose between them — FAILURE_MODES N16), and
Exomiser failed in the remaining cases because its data files were readable only by root (N15; the readiness
check now reports this).

**16–17 December re-run (rc50), partial — stopped after 36 cases to free the server for the whole-genome run:**

| Measure | Result (32 completed analyses) |
|---|---|
| Causal gene ranked 1st | 16 (50%) |
| In the top 3 / top 5 / top 10 | 20 (63%) / 21 (66%) / 22 (69%) |
| In the top 20 | 25 (78%) |
| Not in the top 200 | 0 |
| Causal variant with a benign-side criterion proposed | 2 (CYLC1: BP4 moderate with PM2; EIF4A2: BP4 supporting) — SIRALOOM gave neither a class: both went to review as conflicting evidence. ("Likely benign" in the score file is the benchmark script's point sum, not SIRALOOM's output.) |
| Median analysis time per exome | 37 min (ACMG assessment about 25 min of it) |

Not completed: 2 cases canceled during a release change, 2 canceled when the run was stopped. Most of the
causal genes ranked below 10 (APOLD1, BORCS5, CACHD1, CFAP57, CYLC1, DMAP1, EIF4A2, FBXO22) were described
recently, which suggests that the phenotype data has not yet linked them to the disease. To be confirmed
against the Exomiser data release. The two benign-side proposals are missense variants where a missense predictor
(REVEL) alone gave BP4. SIRALOOM did not classify them (conflicting evidence goes to review), but the
reviewer sees a benign-side computational criterion on a causal variant; predictor-based BP4 is shown with
its score and predictor so the reviewer can weigh it.
The remaining 64 cases are to be run on a laboratory server.

**22-23 December (rc61):** the ranking of the same 32 patients, two disease variants that were missing from
the list and their correction, and the repeated GATK whole genome (0 of 3,934,837 variants lost, 2 h 29 min) are in
`LAB_RUN_2026-12-17.md`, sections 8 and 9. This replaces the open GATK item of section 4b.

## 4a. State on 25 December 2026

What was open after the run of 15–16 December (section 4b) and what became of it:

| Item | Now |
|---|---|
| GATK genome stopped at annotation | Fixed (N7). Complete GATK genome run and compared with the published answers: `LAB_RUN_2026-12-17.md`, sections 6 and 8 |
| Genome evidence step took hours | 252 seconds, with the same 6,268 candidates (`FINAL_CHECK.md`, section 6) |
| Whole-genome family did not finish | Finished in 3 hours 7 minutes, with five faults made on purpose; 3,717,216 of 3,717,216 genotypes equal the published ones |
| Several genomes block the queue | Fair order, urgent cases first (N36), processors shared by the running analyses (N30) |
| VEP 113 image | Built and part of the version catalog |
| gnomAD genomes | Not repeated. The complete gnomAD exomes release is used |
| HBA2 c.*94A>G received BS1 | Cause: ClinVar's class for it comes from several laboratories that agree (two stars), not from the expert panel. The guard now also holds for those (`test_expert_panel_conflict.py`) |

Open: the pages were not reachable for some hours in the night of 15–16 December (D7). It was not seen again in the later
runs; the cause was not proven. No laboratory has validated SIRALOOM with its own patients yet.

## 4b. Validation-laboratory run, 15–16 December 2026 (rc44)

Recorded as found, including what did not finish.

**VEP releases, one at a time** (build the release's worker image, download its GRCh38 cache, annotate the
same 5,000 real HG002 chr20 variants, compare with VEP 116, delete cache and image):

| VEP | Catalog pairing | Annotated | Same consequence as 116 | Same c. (of 2,643 with c.) |
|---|---|---|---|---|
| 112 | accepted | 5,000 | 4,464 (89.3%) | 2,038 (77.1%) |
| 113 | not tested: worker image build failed (dependency lock step) | – | – | – |
| 114 | accepted | 5,000 | 4,965 (99.3%) | 2,618 (99.1%) |
| 115 | accepted | 5,000 | 4,972 (99.4%) | 2,638 (99.8%) |

Differences against 116 follow Ensembl gene-model changes (112: regions 116 annotates as intronic were
intergenic; 114/115: SIRPB1/SIRPD models).

**Whole genomes, three callers (HG002):**

- DRAGEN: the first run stopped at normalization on contig `HLA-DRB1*03:01:01:01` (fixed in rc44, FAILURE_MODES N6).
  The rc44 re-run was queued behind the other genomes and had not started when the server was stopped.
- GATK: validation, normalization passed; annotation failed after 3 h: "VEP result set does not match the
  requested batch; missing=1066". Open defect.
- DeepVariant: validation, normalization, annotation, population passed; evidence building still running after
  4.5 h when the server was stopped.
- Whole-genome trio (HG002/HG003/HG004): normalization, annotation, population passed; evidence building still
  running when the server was stopped.

**gnomAD v4.1 genomes (exons ±50 bp):** chr1–chr7 sliced from the public bucket (about 2 h per chromosome by
remote reads); remaining chromosomes not done. Too slow this way; to be redone from downloaded files.

**Open items from this run (state today: section 4a):** GATK annotation batch mismatch; genome evidence-building time; running three
genomes and a trio at once on one 16-CPU server queued the DRAGEN re-run for 12 h; VEP 113 image build.

## 5. What the laboratory does (its own verification)

1. Install, run `siraloomctl doctor`, open System readiness: all rows pass.
2. Register and qualify its resources (reference, VEP cache and plugins, gnomAD, ClinVar, licensed sources).
3. Approve the ClinGen specifications it uses; review and approve the expert-panel cut-off pack.
4. Run its own known samples (GIAB plus previously reported patients) through the full workflow; compare
   classifications and reports with its previous results; document discrepancies and decisions.
5. Run the fault-injection script once on its installation (`scripts/validation/chaos_workflow.py`).
6. Record the accepted performance, the SOP references, and the approval in its quality system.

Repeat 4 for every release and whenever a resource version changes (SIRALOOM raises reanalysis candidates
and records every version in each report).
