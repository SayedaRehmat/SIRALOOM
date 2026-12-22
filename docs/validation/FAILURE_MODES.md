# SIRALOOM failure-mode catalogue (SNV/indel workflow)

Each row is one thing that can go wrong in a laboratory, what SIRALOOM does about it, what the user sees,
and the test that proves it. A row without a test is not finished. Tests are in `tests/` unless marked
**chaos** (fault injection against the running services: `scripts/validation/chaos_workflow.py`, report in
the validation package) or **lab** (run on the AWS laboratory installation).

The design rule: **a known problem must be found before a patient is queued, not part-way through.** That is
the job of the readiness check (System readiness page, daily task, and the gate in front of every analysis and
reanalysis start). Failures that cannot be known in advance (crash, power loss) must be survived: the analysis
resumes where it stopped and gives the same result as an undisturbed run.

## 1. Known before the analysis starts (readiness check)

| # | Failure | Detection | What SIRALOOM does | User sees | Test |
|---|---|---|---|---|---|
| R1 | No analysis worker running | worker ping | Start refused (409 `SYSTEM_NOT_READY`); daily notification | "No analysis worker is running … start the worker service" | `test_system_readiness.py::test_runtime_gate_blocks_missing_files_and_no_worker` |
| R2 | A required resource file was deleted or the volume not mounted | file existence of the plan's selected resources | Start and reanalysis refused; nothing changed | resource name, missing path, "restore the files…" | `test_system_readiness.py::test_missing_file_and_missing_index_are_reported`, `…::test_runtime_gate_blocks_missing_files_and_no_worker` |
| R3 | Index (.tbi/.csi) missing next to a region-queried file | sidecar check | as R2 | "index (.tbi/.csi) missing for …" | `test_system_readiness.py::test_missing_file_and_missing_index_are_reported` |
| R4 | VEP plugin data (REVEL, AlphaMissense) missing | every absolute path in the execution toolchain | as R2 | plugin file path | `test_system_readiness.py::test_toolchain_paths_are_checked_including_nested_plugins` |
| R5 | Exomiser data release folder missing | `<release>_hg38`, `<release>_phenotype` | as R2 (when Exomiser is required) / warning when optional | missing folder | `test_system_readiness.py::test_exomiser_data_release_folders` |
| R6 | Two active copies of one resource (resolver cannot choose) | profile resolution; activation guard | Activation refused unless the director supersedes the old copy | "could not choose …" with supersede confirmation | `test_resource_activation_conflict.py` |
| R7 | Required capability has no active resource | profile resolution | Analysis BLOCKED with named capability; System page FAIL | capability and fix | `test_analysis_resource_profiles.py`, `test_system_readiness.py::test_laboratory_readiness_report` |
| R8 | Database schema older than the release | `alembic_version` vs release head | System page FAIL | "Run the database upgrade" | `test_system_readiness.py` (schema check runs in every report) — found a real out-of-date local database during development |
| R9 | Storage missing, read-only or nearly full | `inspect_storage_root` | Upload and start refused when capacity is insufficient; warning under 20 GB | free space and path | `test_storage_capacity.py`, `test_upload_capacity_policy.py`, `test_system_readiness.py::test_laboratory_readiness_report` |
| R10 | Wrong bcftools/htslib build on the worker | version check; worker refuses a different profile | Task refused by the worker; System page FAIL | installed vs validated version | `test_toolchain_profiles.py`, `test_worker_dispatch_generation_fence.py` |
| R11 | Resource older than the publisher's release cycle | `stale_resources` | Warning; notification to stewards | "Register the newer release" | `test_resource_currency.py` |
| R12 | Resource file changed after qualification | SHA-256 at qualification and staging | Activation blocked; qualification fails | blocker code | `test_resource_qualification.py`, `test_resource_staging.py` |
| R13 | Tool and data versions that do not belong together (VEP cache vs VEP, Exomiser CLI vs data) | compatibility catalogue | Qualification blocked | "TOOL_DATA_INCOMPATIBLE" | `test_compatibility_catalog.py` |
| R14 | Licensed source without licence (OMIM, HGMD) | licence check at registration | Not activatable; evidence marked unavailable | licence requirement | `test_licensed_evidence_sources.py`, `test_license.py` |
| R15 | Failed LIMS result deliveries | outbound message status | Retries with back-off (8 attempts); System page warning | count and Retry button | `test_integration_service.py` |

## 2. Input problems (found at upload, before analysis)

| # | Failure | What SIRALOOM does | Test |
|---|---|---|---|
| I1 | Not a VCF / truncated / corrupt gzip | artifact INVALID with reason | `test_vcf_validation.py`, `test_artifact_validation.py` |
| I2 | Wrong genome build (GRCh37 file for a GRCh38 analysis) | rejected by contig/length check | `test_reference_build_known_answers.py`, `test_analysis_input_validation.py` |
| I3 | Sample name in VCF does not match the specimen | rejected | `test_analysis_input_validation.py`, `test_specimen_identity_conflict.py` |
| I4 | Same specimen registered twice | 409, no duplicate | `test_specimen_duplicate.py` |
| I5 | Same file uploaded twice / retry after a dropped connection | idempotent upload, resumable large upload | `test_artifact_upload_idempotency*.py`, `test_large_intake.py` |
| I6 | Caller fields that differ from the VCF standard (DRAGEN, GATK, DeepVariant) | laboratory caller policy or director's documented acceptance | `test_caller_semantic_review.py`, `test_vcf_caller_profiles.py`, `test_vcf_dragen_gp_semantics.py` |
| I7 | Unsupported record types (SV, CNV, repeat, mitochondrial) | routed out and listed, not silently dropped | `test_unsupported_vcf_worker_routing.py`, `test_normalization_artifact_idempotency.py` |
| I8 | Sex or family relationship does not match the genotypes | identity QC, review required | `test_sample_identity_qc.py`, `test_m10_pedigree_inheritance.py` |
| I9 | File larger than the configured limit | refused before transfer | `test_upload_capacity_policy.py` |

## 3. Crashes during an analysis (survived and resumed)

The chaos harness starts a real analysis, waits for the named step to be running, injects the fault, and
lets the platform's own recovery finish the run. Pass criterion: final state and the result fingerprint
(step outcomes, annotation count, population observations, evidence counts, ACMG hash) identical to an
undisturbed run of the same file.

| # | Fault | Steps covered | Mechanism | Test |
|---|---|---|---|---|
| C1 | Worker killed (`kill -9`) | validate_input, normalize, annotate, population, build_evidence, acmg_assessment | execution lease expires → recovery task requeues → step resumes from its last committed checkpoint | **chaos** `worker_kill` × 6; `test_worker_loss_recovery_matrix.py`, `test_execution_recovery.py` |
| C2 | Worker restarted (graceful) | same 6 | acks-late redelivery; idempotent stage artifacts | **chaos** `worker_restart` × 6; `test_actual_annotation_stage_redelivery.py`, `test_actual_population_stage_redelivery.py` |
| C3 | Database restarted | same 6 | step retried on connection loss; nothing half-written (transactions) | **chaos** `db_restart` × 6; `test_stage_infrastructure_retry_contract.py` |
| C4 | Queue broker restarted (Redis, no persistence) | same 6 | durable dispatch outbox republishes lost messages | **chaos** `broker_restart` × 6; `test_analysis_dispatch_outbox.py`, `test_queue_dispatch_recovery.py` |
| C5 | Power loss (everything killed at once) | same 6 | all of the above together | **chaos** `power_loss` × 6 |
| C6 | Disk filled by a large genome's intermediate files | normalize/annotate | per-analysis scratch, removed on resume | `test_analysis_scratch.py`; **lab** genome resume |
| C7 | Resumed run writes an artifact already written by the first attempt | any | idempotent artifacts bound to workflow provenance | `test_normalization_artifact_idempotency.py`, `test_vcf_normalization_post_commit_replay.py` |
| C8 | Two workers pick the same analysis | any | execution lock and generation fence | `test_worker_dispatch_generation_fence.py`, `test_celery_dispatch_fence_audit.py` |
| C9 | External evidence service down (GeneBe, ClinGen API) | population, evidence | bounded retry, then the gap is shown for review (never treated as "absent") | `test_genebe_retry.py`, `test_population_provider_retry.py`, `test_workflow_population_gap_review.py` |
| C10 | User cancels | any | cancel requested, worker stops at the next checkpoint | `test_analysis_cancel.py` |

## 4. Review, sign-out and reanalysis

| # | Failure | What SIRALOOM does | Test |
|---|---|---|---|
| S1 | Two people sign the same report | analysis lock; second is refused | `test_report_signout_analysis_lock.py` |
| S2 | Crash between sign-out and PDF/FHIR write | compensation and replay give the same report | `test_report_artifact_commit_compensation.py`, `test_report_artifact_replay_idempotency.py` |
| S3 | Reviewer is the same person as the analyst when the laboratory requires independence | refused | `test_review_independence_policy.py` |
| S4 | Report would omit a reportable variant | fail-closed reportability | `test_workflow_reportability_fail_closed.py` |
| S5 | Reanalysis while the system is not ready | refused before the child analysis is queued (same gate as R1–R5) | `test_system_readiness.py` (gate), `test_reanalysis_api_contract.py` |
| S6 | Reanalysis uses different resource versions silently | resource snapshot pinned and compared; report states what changed | `test_reanalysis_resource_snapshot_pins.py`, `test_reanalysis_reproducibility_manifest.py` |
| S7 | Reanalysis report replaces the original | new versioned report; original kept and linked | `test_reanalysis_completion.py`, `test_report_version_identity.py` |

## How to run

```bash
.venv/bin/python -m pytest -q tests
```

```bash
.venv/bin/python scripts/validation/chaos_workflow.py --vcf CASE.vcf.gz --sample SAMPLE --out chaos-report.json
```

The chaos report and the pytest output are part of the validation package.

## 5. Nomenclature (found during this work)

| # | Failure | What SIRALOOM does | Test |
|---|---|---|---|
| N1 | VEP registered without a reference FASTA wrote no HGVS at all (reports showed positions only) | the analysis's pinned reference package FASTA is passed to VEP | `test_hgvs_check.py::test_vep_without_its_own_fasta_uses_the_pinned_reference_package` |
| N2 | c. description contradicts the call (wrong strand, wrong alleles), unversioned transcript, transcript differs from the one reported, missense written as synonymous | report generation and sign-out refused with the named problem | `test_hgvs_check.py` |
| N3 | ClinVar submissions parsed with the aggregate record's layout (every submission's class empty) | parser follows the release layout; index rebuilt | `test_clinvar_adapter.py::test_submitted_records_use_the_real_release_layout` |
| N4 | Derived-index format change after an upgrade: the first analysis rebuilt the 12 GB ClinVar index inline, the old index stayed on disk (twice the space; the local disk filled), and two processes could build at once | old index removed before the rebuild; one build at a time (file lock, the waiter finds it built); rebuild starts when a worker starts; readiness shows "index being rebuilt" | `test_clinvar_adapter.py::test_rebuild_removes_the_outdated_index_first`, `…::test_a_waiting_builder_finds_the_index_built_and_does_not_rebuild`, `test_system_readiness.py::test_clinvar_index_from_older_release_is_reported` |
| N5 | Phenotype prioritisation crashed on every run ("'Analysis' object has no attribute 'input_artifact_id'") and the run stayed RUNNING, so the user waited for ever (found on the validation laboratory) | input VCF read from the analysis configuration; any unexpected error marks the run FAILED with the error; a run with no result after 2 hours is closed when a new run is requested | `test_exomiser_adapter.py::test_execute_run_reads_the_input_artifact_from_the_analysis_configuration`, `…::test_unexpected_error_marks_the_run_failed_instead_of_running_for_ever` |
| N6 | A DRAGEN whole genome stopped at normalize: a call on contig `HLA-DRB1*03:01:01:01`, which the GRCh38 analysis reference does not contain (found on the validation laboratory) | calls on HLA, decoy, unplaced/alt scaffolds and EBV that the reference lacks are written to an off-reference file and listed in the exclusion manifest (`CONTIG_NOT_IN_SELECTED_REFERENCE`); the analysis continues. A primary chromosome missing from the reference still stops the analysis | `test_vcf_validation.py::test_record_on_non_primary_contig_absent_from_reference_is_excluded_not_fatal`, `…::test_record_on_primary_chromosome_absent_from_reference_still_fails` |
| N7 | A GATK genome called on the full analysis set (alternate loci, chrUn, EBV in the reference) failed annotation after 3 h: VEP skips records on contigs it has no annotation for ("missing=1066" in one batch) | every record on a non-primary contig is listed and excluded at normalisation (`NON_PRIMARY_ASSEMBLY_CONTIG`), whether or not the reference contains it; the batch check still refuses any record VEP leaves out | `test_vcf_validation.py::test_record_on_non_primary_contig_in_the_reference_is_excluded_before_annotation` |
| N8 | Evidence building on a whole genome ran for 4.5 h and had not finished: each batch of 250 re-sorted and skipped every earlier annotation (OFFSET paging, no index), so the step grew with the square of the variant count | keyset paging over a new (analysis, created_at, id) index; measured on 1 million rows: 169 ms per batch at offset 900,000 with OFFSET, 0.5 ms with keyset | migration `0070_annotation_page_index`; full test suite |
| N9 | A DeepTrio/GLnexus trio VCF (FORMAT/RNC) and the 1000 Genomes panel (INFO/SOURCE) were refused for header cardinality errors in fields SIRALOOM never reads (found by the caller corpus) | violations in fields SIRALOOM does not read are counted and disclosed (`tolerated_field_issues`); fields it reads stay strict | `test_vcf_validation.py` (tolerated cases), `scripts/validation/caller_corpus.py` |
| N10 | The DRAGEN whole genome (rc46) failed annotation after 30 min: "VEP request contains duplicate normalized alleles" (overlapping records that normalize to the same allele in one batch) | each allele is annotated once per batch; the workflow already stores one annotation per canonical variant | `test_vep_provider.py::test_duplicate_alleles_in_one_batch_are_annotated_once` |
| N11 | The lab's 600 GB disk filled on 16 Dec while three whole genomes were stored (DRAGEN, DeepVariant, GATK) and the rc47 image was being built: every analysed variant becomes several database rows with JSON payloads and execution records (about 4.7 million variants per genome) | open: keep per-variant detail in files and only clinical candidates in the database; disk-full pause (D4) is in rc47; capacity preflight must count database growth per genome | measured on the lab; not yet controlled |
| N12 | Every analysis re-read the whole 3-Gbase reference twice in Python after verifying its checksum (FAI geometry and per-contig identity, the latter with a per-base Python loop): minutes per analysis, most of a genome's normalization time and of every small case's run time (found by profiling a local 10,000-variant run: normalize 23 min under the memory trace) | both scans are cached by the verified SHA-256 of the files (content addressed: an altered file is scanned afresh); the base check runs in C. 60,000-variant case: normalize 100 s → 15 s, validate 48 s → 3 s on the second analysis | `test_reference_identity_cache.py` |
| N13 | A worker's resident memory reached 25–31 GB on a whole genome (one worker killed by the kernel on the lab, 16 Dec). Measured with the new memory trace on 60,000 variants: resident 1.7 GB and growing while Python held 0.1–0.2 GB — glibc kept freed memory in per-thread arenas and a fragmented heap | arenas limited and freed memory returned to the OS every 20 s during an analysis: same run 0.5–1.0 GB, no growth. `SIRALOOM_MEMORY_TRACE=1` logs memory and the largest allocation sites for a laboratory to check its own runs | `test_memory_housekeeping.py`; lab genome run rc49 (memwatch) |
| N14 | Evidence building and ACMG assessment walked every annotation of the analysis in batches of 250 (about 19,000 batches for a genome) and rewrote the step's checkpoint JSON — which grows with every batch — twice per batch, although only clinical candidates (about 1 in 600 variants) are acted on: hours per genome and gigabytes of database churn | only the candidates' annotations are batched (their checkpoints carry their own key prefix, so a checkpoint from an older release is never mistaken for them); the scope scan reads only the normalized part of each payload. Results identical to the previous release on the same 60,000-variant case | `test_actual_population_stage_redelivery.py`; local fingerprint comparison |
| N15 | The 100-case diagnosis benchmark (15 Dec) produced no result: Exomiser failed in every case because its data directory was readable only by root and the worker runs as an unprivileged user ("Permission denied" on the transcript file) | data made readable on the lab; the readiness check (run on the worker, as the worker user) now reports any registered file or Exomiser data file it cannot read, before any analysis | `test_readiness_unreadable_files.py`; lab bench rerun (dx8) |
| N16 | In the same benchmark 86 of 100 analyses stopped at annotate as BLOCKED ("Multiple equally preferred qualified candidates exist for ANNOTATION_ENGINE") after a second VEP 116 resource had been activated next to the first | correct, safe behaviour (the analysis does not guess); the newer resource now supersedes the older. To do: when a laboratory activates a second resource for the same capability, the page asks which one is the default instead of letting analyses block | lab resource list |
| N17 | Resuming a whole genome after any interruption (worker restart, upgrade) took about 35 minutes and 18–40 GB before annotation continued: the workflow re-read the whole normalized file, rewrote every partition with its per-variant calls, and loaded every completed partition's annotation payloads to check them (found on the validation laboratory with the new stack dump, `kill -41`) | the partition manifest is counted with SQL and reused when complete; completed partitions are checked by variant id only. Local resume: 16 s; results identical to an uninterrupted run | local resume test with fingerprint comparison; lab genome rc55 |
| N18 | ACMG assessment took about 0.4 s per candidate on the laboratory (25 min per exome) against 0.02 s on a small database: each evidence lookup read every evidence row of the analysis (no (analysis, variant) index), and each criterion row was looked up separately | evidence index (migration 0071); one query per variant for its criterion rows | lab exome/chr20 timings |
| N19 | The nine ClinGen SVI BA1-exception variants (HFE p.Cys282Tyr, GJB2 p.Val37Ile, BTD p.Asp444His, …) would have been classified Benign by BA1 on frequency alone | the published list ships with SIRALOOM; BA1 and BS1 go to review for these variants, citing the source | `test_svi_ba1_exceptions.py` |
| N20 | A variant ClinVar classifies Pathogenic with several agreeing submitters (two stars) could be classified benign automatically from frequency plus a predictor; the conflict guard covered only expert-panel (three-star) records | benign-side criteria go to review for two-star Pathogenic/Likely pathogenic variants | `test_expert_panel_conflict.py` |
| N21 | The DRAGEN whole genome annotated all 2,504 partitions and then failed the final reconciliation ("expected 5,007,578 rows, found 5,007,540"): 38 records normalize to a variant already present, and an analysis keeps one annotation per variant | the check counts distinct variants (duplicates within a partition or across adjacent partitions are subtracted); the failed analysis resumes from its completed annotation | lab DRAGEN genome rc57 |
| N22 | Probing one bad record at a time (17 Dec) showed that 20 kinds of single-record fault refused the patient's whole file (IUPAC or garbage bases, text QUAL, empty FILTER, garbage or out-of-range genotypes, wrong AD count, column count, unparseable POS, REF disagreeing with the reference at one position) | The record sieve sets such records aside: each is listed with its text, checksum, delivered position, code and reason. The file is refused above max(5, 0.1%) of records or when nothing readable remains. The report states it. | `test_record_sieve.py`; release gate `unreadable` |
| N23 | A non-UTF-8 byte in one record crashed validation with an unnamed `UnicodeDecodeError` | The record is set aside (`VCF_ENCODING_INVALID`); in the header it is a named refusal | `test_record_sieve.py::test_bytes_that_are_not_utf8_in_one_record` |
| N24 | Every upload compressed with plain gzip (not bgzip) was refused (`VCF_BGZF_REQUIRED`); found by the edge-case generator | Re-compressed to BGZF at intake, with the uncompressed SHA-256 checked identical; bzip2, xz, zip and zstd are refused with instructions | `test_vcf_compression.py` |
| N25 | A GRCh38 file named `1`/`MT` (Ensembl, b37 style) against the `chr1` reference was refused | Provable renaming on a working copy (one target per name, build-specific accession versions, declared lengths equal, every REF re-checked); different builds and mixed naming are still refused | `test_contig_harmonization.py`; Ensembl-named file gives results identical to UCSC-named |
| N26 | Unsorted files were refused | A sorted working copy is analysed and this is disclosed | `test_ingestion.py::test_vcf_intake_sorts_records_out_of_position_order` |
| N27 | Whole-file properties (duplicates after normalisation, order, allele validity) were only discovered batch by batch, hours into a genome (N10, N21) | They are tallied in the manifest pass minutes after the start; annotation is reconciled against the exact distinct count | `test_whole_file_check.py`, `test_edge_case_vcf_invariants.py` |
| N28 | New gnomAD or ClinVar releases were judged by name (or not at all): a renamed field or a changed XML layout would only show as unreadable records during analyses (N3) | Known-answer probes at qualification read the release through the analysis adapter; an unreadable layout blocks activation, and a changed known answer goes to the director | `test_release_probe.py` |
| N29 | A predictor (REVEL, AlphaMissense, CADD, SpliceAI) whose files passed qualification could still return nothing on one installation (wrong plugin settings, a file replaced later); each variant's PP3/BP4 went to review as MISSING, but nothing said the predictor was down | Known-answer probe at the start of annotation (5 known missense variants) and whole-analysis coverage (< 50% of eligible variants scored = failing); recorded, audited and disclosed in the report | `test_predictor_coverage.py`; real data: REVEL 90%, AlphaMissense 96%, an unconfigured CADD flagged (0 of 60,448) |
| N30 | A large server was barely used: an analysis running alone got the processors divided by the maximum number of parallel analyses (2 of 16), so a genome took 11 h and cases behind it waited | The share follows the analyses running now, the processors, the memory and container limits (`cpu_budget`); annotation and frequency lookup run in helper processes; a helper killed by the system is replaced and its partition repeated once | `test_helper_pool_and_cpu_budget.py`; identical results on 60,448 variants; genome time on 16 processors still to be measured |
| N31 | Opening the review gate or signing out a genome read every annotation again inside the web request | The selection is kept on the analysis and reused while the deciding settings are unchanged | `test_candidate_scope.py` |
| N32 | Restore refused the backup of an installation that had no case files yet; a hospital certificate path broke `.env` | Empty file list accepted; path quoted and folder mounted | Real backup and restore into a new installation (Apptainer) |
| R16 | All worker slots busy with analyses: the readiness task waited in the queue and the gate would have refused every new analysis as "no worker" (found during the 100-case benchmark on the validation laboratory) | busy workers are reported as busy, data files are checked from the API, tools on the next free check; analyses queue normally | `test_system_readiness.py::test_busy_workers_do_not_block_and_data_files_are_still_checked` |
| W1 | Open (live walkthrough 2026-12-15): sign-out on the validation laboratory took about 60 s to answer while a 100-case batch kept every worker busy, and the page showed no progress meanwhile. Sign-out itself succeeded (signed PDF matches its recorded SHA-256; "Authorized signatory" printed). A second sign-out attempted while the post-sign-out steps were queued was correctly refused. | to do: show a "signing…" state and move the PDF/report steps of sign-out off the batch queue | live32_signout.cjs, signed.py on the validation laboratory |
