# Live laboratory run on the AWS validation lab (8–9 December 2026)

This is a record of SIRALOOM operated through the browser as a laboratory would run it, by
separate staff accounts. Every step was taken in the web application, either
(https://siraloom.vercel.app, which proxies the API to the lab) or the lab URL itself
(https://13-55-191-57.sslip.io, used for VCF uploads above the 4.5 MB proxy limit).

| Role | Account | Did |
|---|---|---|
| Organization administrator | lab-admin@ | invited staff |
| Laboratory director | lab-director@ | review-independence policy, caller pipeline approval, resource approvals and activations, assay QC profiles, panel import, QC acceptance, case team assignment, cancellations, classification approval, report sign-out |
| Bioinformatician | bioinformatician@ | resource registration, staging, qualification, approval requests; analyses |
| Laboratory scientist | Dr. Hina Qureshi | accessioning: cases, specimens, VCF intake, patient and order details, clinical context, pedigree, panel selection |
| Variant scientist (Reviewer role) | Dr. Omar Haddad | invited by the administrator and given read and review access on the exome case by the director; classification proposals |

Server: AWS m7i-flex.large (2 vCPU, 8 GB RAM, 600 GB disk), Docker Compose installation.
Releases deployed during the run: 1.0.0-rc30 to rc36. Vercel production follows `main`.

## 1. Resources (register, stage, qualify, approve, activate)

| Resource | Source and integrity | Register | Stage | Qualify | Result |
|---|---|---|---|---|---|
| NCBI ClinVar VCV XML 2026-12 | NCBI FTP; MD5 `0a0d4d4b…` matches NCBI `.md5`; 6,092,987,831 bytes; SHA-256 `37ea5cd0…` | 13 s | 49 s | about 36 min (852,921,813 XML elements, well-formed) | Active |
| gnomAD v4.1 exomes, complete release (chr1–22, X, Y) | gnomAD public bucket; INFO fields kept with `bcftools annotate`; 5,029,704,097 bytes; SHA-256 `6cbe74b1…`; prepared on the server in 15,245 s | 13 s | 124 s | about 20 s | Active; superseded the laboratory subset |
| Ensembl VEP 116 cache, GRCh38 reference package, ClinGen CSpec snapshot | onboarding of 6 Dec | | | | Active |

Assay QC profiles defined by the director (acceptance criteria from VCF-level metrics, since
no BAM metrics come with these reference samples): exome v1.0 Ti/Tv 2.2–3.3 (fail),
het/hom 1.3–2.3 (warn), PASS variants at least 20,000 (fail); genome v1.0 Ti/Tv 1.9–2.2,
het/hom 1.3–2.3, PASS variants at least 3,500,000.

## 2. Cases

| Case | Data | Records |
|---|---|---|
| SRL-WES-2026-0001 | HG002 DRAGEN 4.2.4 (Zenodo 8350256, MD5 `388f58fa…`) restricted to Ensembl 116 CDS ±50 bp (61.5 Mb). This is an exome-equivalent subset of a genome call set; no public HG002 DRAGEN exome VCF exists. | 60,965 (60,881 PASS) |
| SRL-WGS-2026-0002 | HG002 DRAGEN 4.2.4 genome; 118 records on HLA allele contigs removed by SOP (see 4.3) | 4,933,834 |
| SRL-TRIO-2026-0002 | HG002/HG003/HG004 DRAGEN 4.2.4 genomes (MD5 `388f58fa…`, `30d37f8f…`, `0a2ae91a…`) merged with `bcftools merge`; 385 HLA-contig records removed | 6,720,890 |

All three cases were recorded with:

- patient identification (reference sample, Coriell ID as the record number);
- ordering clinician and requisition number;
- clinical context, completed with documented "not applicable" rationales for phenotype and family history;
- case team access set by the director.

The trio case also has a pedigree (proband affected for inheritance analysis only; father and mother unaffected and sampled).

## 3. Exome results

Panel: PanelApp Genomics England 933 "Additional findings health related – adults" v2.4,
13 green genes: APC, APOB, BRCA1, BRCA2, LDLR, MEN1, MLH1, MSH2, MSH6, MUTYH, PCSK9, RET, VHL.
The panel was imported by the director and selected by the scientist. It was fixed as the test
scope of the analysis when the analysis was created.

Analysis 4 (rc34), step times:

| Step | Time |
|---|---|
| Input validation | 9 s |
| Normalization | 4 min 4 s |
| Annotation (VEP 116, 61,455 variants) | 30 min 58 s |
| Population (gnomAD v4.1 exomes) | 7 min 21 s |
| Evidence | 6 min 36 s (3 candidates in scope) |
| ACMG assessment | requires review: no automated classification met the rules |

Technical QC was recorded by the bioinformatician and accepted by the director against
the exome profile (first on analysis 2; recorded again on analysis 4 after its draft report
showed "No technical QC assessment recorded", which is correct behaviour: QC belongs to an
analysis):

| Metric | Value | Range | Result |
|---|---|---|---|
| Ti/Tv | 2.46 | 2.2–3.3 | Pass |
| het/hom | 1.62 | 1.3–2.3 | Pass |
| PASS variants | 60,881 | at least 20,000 | Pass |

### 3.1 Variant review (independent review: proposer and approver differ)

The variant scientist (Reviewer role) proposed each classification with its evidence and
rationale; the director started review and approved. No automated classification applied
(no ClinGen specification with structured criteria for these genes), so all three are manual
decisions, recorded as such.

| Variant | Evidence | Proposed (variant scientist) | Approved (director) |
|---|---|---|---|
| BRCA2 c.5744C>T p.Thr1915Met | ClinVar VCV000041556.100: Benign, reviewed by expert panel; gnomAD v4.1 exomes AF 0.0274, FAF95 0.0322 | Benign (BA1) | Benign |
| APOB c.3337G>C p.Asp1113His | gnomAD AF 0.0085, FAF95 0.0096; no ClinVar record | Likely benign (BS1, −4 points, Tavtigian 2020) | Likely benign |
| MSH6 c.3557-4dup (chr2:47805601 A>AT) | real call (heterozygous in GIAB HG002 v4.2.1); gnomAD AF 0.268 but the gnomAD site failed QC | Likely benign (BS1 at reduced strength) | Likely benign |

Published comparison: ClinVar 2026-12 holds VCV000089418 for the MSH6 variant, Benign,
reviewed by expert panel (InSiGHT). SIRALOOM did not show it: the ClinVar index skipped
every insertion and duplication (fixed in #357, see section 4). The laboratory's Likely
benign is one step from the expert panel's Benign; it is not reportable either way. The
case is held for reanalysis with the rebuilt ClinVar index before sign-out.

Reportability (director): all three "Do not report" under the additional-findings policy
(only pathogenic and likely pathogenic variants are reported). The workflow then generated
draft report v1: "No variant in the laboratory's interpretation scope met the reporting
criteria", with the full resource table (VEP 116, gnomAD v4.1 exomes, ClinVar 2026-12,
ClinGen CSpec snapshot, GRCh38 reference package, bcftools 1.25) and test scope. The
director did not sign it out (QC missing on this analysis at generation; ClinVar defect).

Timings after analysis completion: review proposals 25–56 s each in the browser; ACMG
reassessment after approval about 1 min; reportability evaluation about 1 min; draft report
generation about 1 min after the last reportability decision.

## 4. Defects found and fixed during the run

Each fix has a regression test and went through CI and automated review before merge:

| PR | Defect found while operating the lab |
|---|---|
| #346 | Locally held releases (ClinVar on the lab's reference volume) could not be staged from the UI |
| #347 | A running qualification was reported as "failed"; FastAPI validation errors showed as a bare "HTTP 422"; family structure could only be entered after an analysis existed; the intake wizard accepted only one specimen (no trio); a 2-vCPU server ran one worker slot, so an hour-long ClinVar qualification held up all VCF validation |
| #348 | Activating a new release of an active resource failed with HTTP 500 (unique index hit because updates ran in primary-key order) |
| #349 | `siraloomctl` wrote a multi-address site setting unquoted, breaking every later command |
| #350, #351, #352 | The Resources form overwrote the adapter version with the dataset release, so gnomAD and ClinVar could not run. Preflight still reported READY, and the exome analysis continued without population frequencies (it was cancelled by the director). Preflight now checks each adapter's contract. Profiles never used ClinVar (EVIDENCE type). ClinVar raised false ClinGen limitations |
| #353 | ClinVar: the 44-minute query-index build ran inside the first analysis, and every variant query re-hashed the 6.1 GB release (about 26 s per variant). The index is now built at qualification and the release is hashed once |
| #354 | Without a panel, every rare coding variant of an exome had to be approved before a report. The interpretation scope now follows the case panel, fixed at analysis creation |
| #355 | The Variants tab downloaded the complete report: 256 s and 62.5 MB for the exome, timing out behind the hosted frontend. The table is now filtered and paged on the server |
| #356 | A manual classification could cite only consequence, gene, phenotype, literature or segregation evidence, not the gnomAD or ClinVar record behind a BA1/BS1 or expert-panel decision. A user without review access saw "Review becomes available after interpretation". An analysis whose worker restarted (broker message lost in a deployment) stayed RUNNING forever, and cancelling such an analysis stayed "Cancel requested": a scheduled recovery now finalizes the cancellation or resumes the analysis when the execution lock shows no worker owns it. On the lab after rc36 it finalized both stuck cancellations and requeued the genome analysis |
| #357 | ClinVar's index skipped insertions and duplications (and, it turned out, every record whose variant location carries only VCF-style attributes, which is nearly all of them; see 4.4). Sex check: DRAGEN writes male chrX genotypes as haploid, and guess-ploidy called HG002 female (746 haploid, 17 diploid non-PAR chrX calls); the caller's haploid calls are now used. A single-sample case showed "No recorded sex" although the patient record had one |

### 4.1 Known limitations observed (not yet fixed)

- **Resumed genome normalization failed:** after #356 requeued the genome analysis it ended
  FAILED with its normalization step still marked RUNNING. The worker log is needed to find
  the cause (AWS access had expired at the time of writing).
- **Capacity:** VEP annotation ran at about 34 variants/s on this 2-vCPU server, so a full
  genome (4.9 million variants) needs about 40 hours here. Laboratories running genomes should
  size the worker at 16 vCPU or more.
- **Triage tab:** it still builds rows for every variant, which is slow at exome scale.
- **Review and reportability notices:** after approving a classification or finalizing a
  reportability decision the page often showed no confirmation, although the action was saved.
- **QC assessment by a non-reviewer:** a bioinformatician who tries it gets "Case not found"
  (the action requires review permission) instead of a permission message.

### 4.2 Operator errors

- One analysis was started on the unfiltered trio file by a test script with no profile
  selected. The director cancelled it with that reason recorded.

### 4.3 Reference contigs

DRAGEN's hg38 reference contains HLA allele contigs that the laboratory's NCBI GRCh38
analysis set does not, so the genome analysis stopped with REFERENCE_CONTIG_MISMATCH, as
designed. The SOP for this run removed those records (118 in HG002; 385 in the trio file)
with `bcftools view` before intake, and new cases were accessioned. The alternative is to
register the caller's exact reference package.

### 4.4 ClinVar coverage before and after #357

A streaming count of the release's GRCh38 variant locations (`positionVCF` present) found
53 with `referenceAllele` and 4,627,280 with only the VCF-style attributes.

The ClinVar 2026-12 release was parsed with the index builder before and after the fix
(same 6,092,987,831-byte release, SHA-256 `37ea5cd0…`):

| Index builder | Records | Distinct GRCh38 variants | Build time (this sandbox) |
|---|---|---|---|
| before #357 | 168,535 | 19,912 | 27 min |
| after #357 | not yet measured: the rebuild had passed 78% of the release and 11.4 GB of index when the sandbox restarted; it will be measured at re-qualification on the lab | | |

Before the fix, a ClinVar record was indexed only when a location carried the
`referenceAllele`/`alternateAllele` attributes, which the current XML gives almost only in
submitter-provided locations. Every analysis run with this release before the fix therefore
missed ClinVar evidence for most variants. ClinVar evidence is shown to reviewers and does not
by itself classify, but the exomes analysed before rc37 must be reanalysed with the rebuilt
index before their reports are signed out.

## 5. Independent checks

| Check | Result |
|---|---|
| Ti/Tv, genome (bcftools stats, PASS) | 2.00; exome-region subset 2.45 |
| het/hom (PASS) | 1.62 |
| Exome variant fidelity (`scripts/validation/crosscheck_case.py`) | 61,455 of 61,455 input alleles (after `bcftools norm -m -any`) in SIRALOOM's variant set; 0 missing, 0 extra |
| Exome genotypes vs GIAB HG002 v4.2.1 (confident regions ∩ CDS ±50 bp; allele-level match) | 52,185 truth variants; 52,021 true positives, 44 false positives, 164 false negatives: recall 99.69%, precision 99.92%, genotype concordance 99.95%. This matches the published DRAGEN HG002 benchmark range (F1 above 99.5% for small variants); the caller's accuracy, not SIRALOOM's, sets these figures, and the check shows SIRALOOM did not lose or alter calls |
| Exome annotation vs Ensembl REST VEP (60 random coding/splice variants) | gene 60/60, consequence 60/60, protein change 60/60; SIRALOOM's transcript was MANE Select for 58 and Ensembl canonical for 2 |
| Exome population frequency vs gnomAD browser API (gnomad_r4 exome AC/AN, 60 variants) | 60/60 exact |
| Trio Mendelian errors (bcftools +mendelian2, PASS, merged single-sample VCFs) | 21,706 errors in 3,009,285 evaluable sites (0.72%); chrX 1,891 in 112,793. 3,665,397 sites lack a genotype in at least one member (no gVCF joint genotyping) |
