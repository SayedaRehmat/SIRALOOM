# Whole-system failure analysis

This document goes through every step of a laboratory's workflow in SIRALOOM, from receiving the order to
re-analysing a case, and through the platform those steps run on. For each step it asks in what ways things can
go wrong. It names those ways from what a laboratory delivers and runs, not only from failures seen so far. For
each one it states:

- what SIRALOOM does;
- what proves it;
- what is still open.

It complements two other documents:

- `FAILURE_MODES.md`: failures that have happened, each with its test.
- `HAZARD_ANALYSIS.md`: the risk register.

Reviewed 17 December 2026 (release 1.0.0-rc58).

## 1. The rules every step follows

| Rule | What it means | Why |
|---|---|---|
| **Never silently wrong** | Every record and every variant is either interpreted or set aside. A set-aside item is listed with its reason, disclosed in the report, and sent for review. Missing evidence is "unknown", never "absent". | A wrong report is worse than no report. |
| **Never lose work** | Every step writes checkpoints. After any interruption (crash, restart, upgrade, power loss), the analysis continues from its last checkpoint and gives the same result as an uninterrupted run. | Genomes take hours, and servers restart. |
| **Refuse only with a named reason and the fix** | A refusal carries a code, the cause in plain words, and what to do. It never shows a bare error trace. | The laboratory must be able to act without calling us. |
| **Bounded tolerance** | A fault confined to one item (one record, one source line) is set aside, up to `max(5, 0.1%)` of the items. Above that the fault is systematic (wrong file, wrong tool, wrong build) and the input is refused, with examples. | One bad line must not cost the patient's analysis. A broken file must not pass as a good one. |
| **Fail in minutes, not hours** | Problems that concern the whole file are checked before the long steps start. | N10 and N21 surfaced 3 hours into a genome. |

"Forms" of failure used below:

| Form | Meaning |
|---|---|
| **Content** | The data is wrong or unusual: an invalid value, an unexpected record kind, a wrong build. |
| **Shape** | The container is wrong: compression, encoding, order, naming, size. |
| **Dependency** | A tool, resource, licence or service is missing or changed. |
| **Tool** | A tool crashes, hangs, returns wrong output, or reports a different version. |
| **Infrastructure** | A process, the database, the queue, the disk, memory, the network, power or the clock fails. |
| **Scale** | Time or memory grows faster than the input. |
| **Concurrency** | Two workers or two users act on the same thing. |
| **People** | A wrong input or a wrong action. |

Status: **CONTROLLED** means a control exists and a test or laboratory run proves it. **PARTIAL** means a control
exists but is not yet proven at full scale. **OPEN** means there is no adequate control yet.

## 2. Step by step

### 2.1 Order intake (LIMS, HL7 v2, FHIR)

| Form | What can happen | What SIRALOOM does | Evidence | Status |
|---|---|---|---|---|
| Content | Malformed message, missing patient ID, unknown test code | Refused with a named reason; nothing is half-created | `tests/conformance/test_intake_fuzz.py` (generated messages), `test_hl7v2.py` | CONTROLLED |
| Infrastructure | Result delivery to the LIMS fails | Retried with back-off (8 attempts); the System page shows a warning and a Retry button | `test_integration_service.py` (R15) | CONTROLLED |
| Concurrency | The same order is sent twice | Idempotent case creation | `test_case_create_idempotency.py` | CONTROLLED |

### 2.2 Case, specimen and pedigree set-up

| Form | What can happen | What SIRALOOM does | Evidence | Status |
|---|---|---|---|---|
| People | Wrong sex or wrong relationships entered | Sex and trio checks against the genotypes, reported as QC for review | `test_sample_identity_qc.py`, `test_m10_pedigree_inheritance.py`; trio genome on the laboratory (Mendelian errors = bcftools) | CONTROLLED |
| People | Same specimen registered twice; same file used for two patients | 409 for the specimen; warning that names the other cases for the file (a family VCF may be shared on purpose) | `test_specimen_duplicate.py`, A9 | CONTROLLED |
| People | File from the wrong patient | Sample name bound to the specimen; genotype fingerprint compared with every other case in the laboratory | A6, `test_specimen_identity_conflict.py` | CONTROLLED |

### 2.3 Upload and transfer

| Form | What can happen | What SIRALOOM does | Evidence | Status |
|---|---|---|---|---|
| Shape | **Plain gzip** instead of bgzip (common from LIMS and from `gzip`) | **New:** re-compressed to BGZF at intake. The uncompressed content is checked identical by SHA-256; the delivered checksum is kept. *Before today every such upload was refused.* | `test_vcf_compression.py`; release gate `edge` check | CONTROLLED |
| Shape | bzip2, xz, zip, zstd | Refused: "upload uncompressed, gzip or bgzip" | `test_vcf_compression.py` | CONTROLLED |
| Shape | Truncated or damaged gzip | Refused at intake (`VCF_GZIP_CORRUPT`, "upload again from the laboratory's copy"); nothing is stored | `test_vcf_compression.py` | CONTROLLED |
| Infrastructure | Connection drops during a large upload | Resumable chunked upload, or import straight from laboratory storage | `test_large_intake.py` | CONTROLLED |
| Infrastructure | Disk too small for the file | Refused before the transfer (507), with the free space | `test_storage_capacity.py`, `test_upload_capacity_policy.py` | CONTROLLED |
| Concurrency | Same file sent twice (retry) | Idempotent upload key | `test_artifact_upload_idempotency*.py` | CONTROLLED |

### 2.4 VCF reading and validation

| Form | What can happen | What SIRALOOM does | Evidence | Status |
|---|---|---|---|---|
| Content | **One record breaks the specification.** Probed: IUPAC base in REF or ALT, text QUAL, empty FILTER, garbage or out-of-range genotype, wrong AD count, text in a numeric field, missing or extra columns, unparseable POS, space in ID, symbolic allele without END, breakend without SVTYPE, empty ALT | **New, the record sieve:** the record is set aside. Its exact text, checksum, position in the delivered file, code and reason are listed. The rest of the file is analysed, the report states it, and review is required. *Before today each of these refused the whole file.* | `test_record_sieve.py` (32 probe kinds); local real-data run; release gate `unreadable` check | CONTROLLED |
| Content | Many such records | Refused: `VCF_TOO_MANY_UNREADABLE_RECORDS`, with the codes and examples (a systematic problem the laboratory must fix) | `test_record_sieve.py` | CONTROLLED |
| Shape | A byte that is not UTF-8 in a record | **New:** that record is set aside. *Before, an unnamed `UnicodeDecodeError` crashed validation.* In the header it is refused, named. | `test_record_sieve.py` | CONTROLLED |
| Shape | Records out of position order | **New:** a sorted working copy is analysed and this is disclosed. *Before, the file was refused.* | `test_ingestion.py`, `test_record_sieve.py` | CONTROLLED |
| Shape | No header, unsupported format version, duplicated header lines, header not UTF-8 | Refused with the reason; these concern the whole file | `test_vcf_validation.py` | CONTROLLED |
| Content | Caller fields that differ from the specification (DRAGEN, GATK, DeepVariant, GLnexus) | Laboratory caller policy; violations in fields SIRALOOM never reads are counted and disclosed | `test_caller_semantic_review.py`, N9 | CONTROLLED |
| Content | gVCF, SV, CNV, repeats, mitochondrial calls, spanning deletions | Routed to their own lists and named in the report, never silently dropped | `test_unsupported_vcf_worker_routing.py` | CONTROLLED |
| Content | Joint VCF with hundreds of samples | The sample to analyse must be chosen | A10 | CONTROLLED (not tested at 500 samples) |

### 2.5 Chromosome names and genome build

| Form | What can happen | What SIRALOOM does | Evidence | Status |
|---|---|---|---|---|
| Shape | **`1` instead of `chr1`**, `MT` instead of `chrM`, `Chr1`, RefSeq `NC_000001.11`, GenBank `CM000663.2` | **New:** renamed to the reference's names on a working copy. This is applied only when provably the same sequence: one target per name, the accession version belongs to the build, the declared length is equal, and every REF base is still checked. The mapping is recorded in the step and the audit trail. *Before, the file was refused.* | `test_contig_harmonization.py`; local real data: Ensembl-named file gives results identical to the UCSC-named file; release gate | CONTROLLED |
| Content | GRCh37 file against GRCh38 (or hg19 `chrM` against rCRS) | Refused: "different genome build, not a different name" | `test_contig_harmonization.py`, A3 | CONTROLLED |
| Content | A file that uses both `1` and `chr1` | Refused (`CONTIG_NAMING_MIXED`): records would merge | `test_contig_harmonization.py` | CONTROLLED |
| Content | HLA, decoy, alt and unplaced contigs | Listed and excluded; more than 20% is refused | N6, N7 | CONTROLLED |
| Content | REF disagrees with the reference at a few positions | **New:** those records are set aside within the bound. A wrong build disagrees almost everywhere and is refused. | `test_record_sieve.py`, `test_unsupported_vcf_worker_routing.py` | CONTROLLED |

### 2.6 Normalisation and the whole-file check

| Form | What can happen | What SIRALOOM does | Evidence | Status |
|---|---|---|---|---|
| Content | Two records that normalise to one variant, anywhere in the file | **New:** the whole file is tallied in the pass that builds the manifest. Distinct variants, duplicates with examples, position order, allele validity and very long alleles are counted. Annotation is reconciled against the exact distinct count. (N21 failed the DRAGEN genome after 3 hours.) | `test_whole_file_check.py`; `test_edge_case_vcf_invariants.py` (generated files, 3 seeds × 2 namings, one pair across a partition boundary); local full analyses | CONTROLLED |
| Tool | bcftools crashes, or writes an output that does not sort | Named failure; the unsorted output is caught by the tally in minutes | `test_vcf_normalization_*` | CONTROLLED |
| Scale | Genome-sized input | Streamed; constant memory | laboratory genomes (DRAGEN, GATK) | CONTROLLED |

### 2.7 Annotation (VEP)

| Form | What can happen | What SIRALOOM does | Evidence | Status |
|---|---|---|---|---|
| Tool | VEP rejects or skips individual records | Bounded quarantine with VEP's reason; disclosed in the report | Rule 2, N7 | CONTROLLED |
| Tool | A systematic VEP problem | A quick trial on a sample from every chromosome stops the run in minutes | Rule 3 | CONTROLLED |
| Tool | VEP hangs | Timeout per run, scaled to the record count; the process group is killed; the partition is retried | C3 | CONTROLLED |
| Dependency | Cache and runtime versions do not match | Compatibility catalogue; the worker refuses a different profile | R13, `test_compatibility_*` | CONTROLLED |
| Dependency | A **new VEP release** not in the catalogue | The laboratory installs the matching VEP program with its cache. A matched pair is judged by known answers (HBB, CFTR, HFE and GNAS consequence, gene and protein change) and goes to the director; a cache whose release differs from the program is refused. SIRALOOM ships workers for VEP 112–116. | `test_release_probe.py`; run on the local VEP 116 (chr20 cache: GNAS only). Not yet run with a release newer than 116. | PARTIAL |
| Infrastructure | Worker killed mid-batch | Partition checkpoint; the run resumes | chaos tests; laboratory genome resumes | CONTROLLED |

### 2.8 Population frequency (gnomAD)

| Form | What can happen | What SIRALOOM does | Evidence | Status |
|---|---|---|---|---|
| Content | One unreadable source record | Set aside; that frequency is "unknown"; frequency criteria are left to the reviewer; bounded | `test_source_fuzz.py`, `test_gnomad.py` | CONTROLLED |
| Dependency | **A new gnomAD release** (field names changed, new layout) | **New:** qualification reads it through the analysis adapter. The consumed INFO fields must be present, and four known variants (MTHFR, HFE C282Y, APOE, CFTR F508del) are checked. A layout that cannot be read blocks activation with the reason; an implausible frequency goes to the director. The release name no longer decides. | `test_release_probe.py`, `test_resource_qualification.py` | CONTROLLED |
| Content | Variant outside the release's regions | "Not covered", never "absent" | `test_gnomad.py` | CONTROLLED |

### 2.9 Evidence (ClinVar, ClinGen, predictors, literature)

| Form | What can happen | What SIRALOOM does | Evidence | Status |
|---|---|---|---|---|
| Dependency | **Next month's ClinVar** with a changed XML layout | **New:** after building the index, qualification blocks a release whose classifications come out empty (the N3 failure) or whose known pathogenic variants are missing. A changed known classification goes to the director. | `test_release_probe.py` | CONTROLLED |
| Infrastructure | ClinGen or another external API is down | Bounded retry, then shown as a gap for review (never "absent") | C9 | CONTROLLED |
| Infrastructure | **No internet at all** (hospital network) | Analyses use local releases only. The release gate blocks the containers' internet access and runs an analysis. | release gate `offline` check (queued on the laboratory) | PARTIAL (proof pending) |
| Dependency | A licence expires (OMIM, HGMD, SpliceAI) | Readiness warns 30 days ahead; an expired licence blocks new starts | B5 | CONTROLLED |

### 2.9a Every other data source: new releases are judged by what they contain

The release name does not decide for any source. At qualification, each new release is read through the code
path analyses use and checked against known answers:

- **Unreadable layout:** activation is blocked, with the reason.
- **Changed known answer:** listed for the director, who approves with the evidence in front of them.

| Source | What is read | Known answers | Blocks when | Evidence |
|---|---|---|---|---|
| gnomAD | INFO fields through the frequency adapter | MTHFR c.665C>T, HFE C282Y, APOE rs429358, CFTR F508del frequencies | Consumed fields missing; records unreadable | `test_release_probe.py` |
| ClinVar | Freshly built index | CFTR F508del, HBB p.Glu7Val, HFE C282Y = Pathogenic | Classifications empty (N3); known variants absent | `test_release_probe.py` |
| SpliceAI, REVEL, AlphaMissense, CADD (VEP plugin score files) | The column or INFO field the plugin reads, on records in the CFTR region | Values on the documented scale (0–1; CADD PHRED 0–99) | Column renamed (every variant would silently get no score); values on another scale | `test_release_probe.py::test_predictor_score_file_of_any_release`, `test_spliceai_vcf_layout` |
| OMIM genemap2 | Phenotype parser | CFTR → 219700, FBN1 → 154700, HBB → 603903 | No known gene found (layout change) | `test_release_probe.py::test_omim_known_answers` |
| HGMD Professional | INFO mapping through the adapter | CFTR F508del = DM | Adapter cannot read the release | `test_release_probe.py::test_hgmd_known_answer_and_unreadable_layout` |
| HPO ontology | OBO parser | Root HP:0000118, Seizure, exocrine pancreatic insufficiency | Unparseable; root missing; under 1,000 terms | `test_release_probe.py::test_hpo_ontology_release` |
| HPO annotations (HPOA) | HPOA parser | Cystic fibrosis and Marfan syndrome annotated | Unparseable; no annotations | `test_release_probe.py::test_hpo_annotations_release` |
| ClinGen gene–disease validity | CSV adapter | MYH7–HCM, FBN1–Marfan, CFTR–CF are Definitive | Classifications empty; known genes absent | `test_release_probe.py::test_clingen_gene_validity_release` |
| ClinGen variant pathogenicity (ERepo export) | Export reader | Rows have classifications | No rows; classification column unreadable (renamed) | `test_release_probe.py::test_clingen_erepo_export_layout` |
| Exomiser data (a pairing not in the catalogue) | Exomiser itself, run on a homozygous CFTR F508del with cystic-fibrosis phenotypes | CFTR ranks in the top 3 | Run fails, or CFTR is not in the top 3; otherwise the director approves | `release_probe.probe_exomiser_known_answer` (runs on the laboratory) |
| VEP (a runtime and cache pair not in the catalogue) | VEP itself, through SIRALOOM's reader | HBB p.Glu7Val, CFTR p.Phe508del, HFE p.Cys282Tyr, GNAS p.Arg201His | Program and cache releases differ; output unreadable; an answer differs | `test_release_probe.py` |
| ClinGen CSpec, ClinGen ERepo API, PubMed, PanelApp (live services) | Called during an analysis | — | A failed or unreadable response is a named gap for review, never "absent" | C9 | 

**A predictor that quietly returns no scores on one installation** is now caught during every analysis (N29):

1. **At the start**, five known missense variants are annotated before the patient's file: HBB p.Glu7Val,
   CFTR p.Gly551Asp, HFE p.Cys282Tyr, GNAS p.Arg201His and one chr20 variant. A configured predictor that
   scores none of them is reported at once.
2. **Over the whole analysis**, each predictor's coverage of the variants it should score is measured. On the
   validation data, REVEL scored 90% of missense variants and AlphaMissense 96%. Under 50% counts as a failure.

Either failure is recorded in the analysis, written to the audit trail and stated in the report. Every unscored
variant already has PP3/BP4 left to the reviewer, never treated as benign. Checked on real data: a predictor
that was configured but not installed (CADD) was flagged, with 0 of 60,448 variants scored.

### 2.9b Laboratory settings

| Form | What can happen | What SIRALOOM does | Evidence | Status |
|---|---|---|---|---|
| People | ACMG settings name a predictor that is not installed; frequency criteria without gnomAD; BA1, BS1 and PM2 cut-offs in the wrong order; an order code mapped to a missing profile or panel; four-eyes sign-out with fewer than two signers | Reported on screen when the setting is saved and on the System page. A predictor the laboratory did not install is not mentioned. | `test_settings_consistency.py`; run on the local database | CONTROLLED |
| People | A cut-off or ClinGen rule changes after a case was finished | On approval, each finished case that used the rule gets a reanalysis candidate and a notification; a person decides. Approving an unchanged rule flags nothing. | `test_rule_change_reanalysis.py` | CONTROLLED |
| People | A gene-list policy (PVS1, PP2, BP1, BS2, PM1) changes after a case was finished | The next analysis uses it; finished cases that it can change are listed in the reanalysis inbox | `acmg/rule_change.py` and its tests | CONTROLLED |
| Dependency | PanelApp is offline, or its document changes layout | Used only when a panel is imported; the panel is then stored, so analyses never depend on it. Offline: import the exported file. A document in another layout, or without a green gene, is refused with the reason. | `test_gene_panels.py`, `test_rule_change_reanalysis.py` | CONTROLLED |
| Dependency | PubMed is offline, rate-limited or answers unexpectedly | Used only when a reviewer searches; the search shows a named error and the analysis is unaffected | `test_pubmed_literature_provider.py` | CONTROLLED |

### 2.10 ACMG classification

| Form | What can happen | What SIRALOOM does | Evidence | Status |
|---|---|---|---|---|
| Content | A frequency rule says Benign for a known founder pathogenic variant | ClinGen SVI BA1 exception list | N19 | CONTROLLED |
| Content | Automatic criteria contradict an expert panel or a two-star ClinVar P/LP | Conflict guard: benign-side criteria are held back | N20, E2 | CONTROLLED |
| Content | A VCEP has no configured cut-off | The general specification is used, marked for review; 60 VCEPs need an expert's decision | E3 | PARTIAL (needs a medical expert) |
| Scale | ACMG step slow on a large database | Per-variant loading, evidence index | N18 | CONTROLLED |

### 2.11 Phenotype prioritisation (Exomiser, HPO)

| Form | What can happen | What SIRALOOM does | Evidence | Status |
|---|---|---|---|---|
| Tool | Exomiser crashes or times out | The error is caught; prioritisation is marked failed with its reason; the variant analysis is unaffected | `phenotype_prioritisation.py`, N5 | CONTROLLED |
| Dependency | Data directory not readable, or the release is missing | Readiness check | N15, R5 | CONTROLLED |
| Content | Obsolete or unknown HPO terms, free-text notes | Validated against the HPO release; notes go through the term finder | `test_intake_fuzz.py`, `test_note_phenotypes*` | CONTROLLED |

### 2.12 Review, report, sign-out and delivery

| Form | What can happen | What SIRALOOM does | Evidence | Status |
|---|---|---|---|---|
| Content | Wrong or missing HGVS | Blocks report and sign-out | N1, N2, M5 | CONTROLLED |
| Content | Report omits a reportable variant | Reportability fails closed | S4 | CONTROLLED |
| Content | Set-aside records could be mistaken for absent variants | **New:** the report states how many records could not be read and were not assessed | `reporting/service._excluded_record_disclosure` | CONTROLLED |
| Concurrency | Two people sign the same report | Analysis lock; the second is refused | S1 | CONTROLLED |
| Infrastructure | Crash between sign-out and the PDF or FHIR write | Compensation and replay give the same report | S2 | CONTROLLED |
| People | Signed without review; same person as analyst | Review gate; independence policy | F1, S3 | CONTROLLED |
| Infrastructure | Sign-out slow while a batch keeps every worker busy | 1.1 s idle, 1.2 s with 12 busy programs on 4 processors (25 Dec) | W1 | CONTROLLED |

### 2.13 Reanalysis

| Form | What can happen | What SIRALOOM does | Evidence | Status |
|---|---|---|---|---|
| Dependency | Resources changed silently between runs | The resource snapshot is pinned and compared; the report states what changed | S6 | CONTROLLED |
| People | A reanalysis overwrites the original | A new versioned report; the original is kept | S7 | CONTROLLED |

### 2.14 Platform

| Form | What can happen | What SIRALOOM does | Evidence | Status |
|---|---|---|---|---|
| Infrastructure | Worker killed, database restarted, queue restarted, or power lost mid-step | Resume with identical results | chaos tests on 6 steps × 5 faults (local); release gate `chaos` (laboratory, queued) | CONTROLLED (local), laboratory proof pending |
| Infrastructure | Database and queue restarted **during a whole genome** | Release gate `genome_chaos`: database restarted during annotation and ACMG, queue during population; the result must equal the undisturbed genome | queued on the laboratory | PARTIAL (proof pending) |
| Infrastructure | **Small server** (16 GB for the worker) | Memory housekeeping and streaming (N13, N17) | release gate `genome_chaos --worker-memory 16g` (queued) | PARTIAL (proof pending) |
| Scale | **50 cases at once** | Fixed worker slots; queued work waits and does not fail | release gate `load` with 50 exome-sized cases (queued); 36 at once already run | PARTIAL (proof pending) |
| Infrastructure | Disk fills during a run | Capacity check before the start; a full disk mid-run pauses the analysis as `STORAGE_FULL` (work kept, Resume) | D4 | CONTROLLED |
| Infrastructure | **Slow network storage** | Not tested. Everything is streamed and every tool has timeouts scaled to input size, but no run has been made on throttled storage. | none | **OPEN** |
| Infrastructure | Server clock jumps (NTP correction) | Leases use database time | — | **OPEN** (not tested) |
| Dependency | Upgrade while analyses run | Upgrade, then the running analyses resume | rc54–rc58 upgrades on the laboratory with genomes running | CONTROLLED |
| Infrastructure | Backup no longer fits as data grows | D9 | D9 | PARTIAL |
| Infrastructure | API unreachable for hours (502s seen 15–16 Dec) | Analyses continue in workers; not seen again, cause not proven | D7 | PARTIAL |

## 3. How this list stays complete

1. **The release gate** (`scripts/validation/release_gate.py`) runs before every release on a laboratory-sized
   installation. Its checks:
   - generated edge-case files in both naming styles, delivered as plain gzip;
   - a real file with broken records;
   - the three callers' chr20 files;
   - fault injection: worker kill, database restart and queue restart at four steps;
   - 50 cases at once;
   - an offline run;
   - a whole genome with restarts on a 16 GB worker.

   The release ships only if every check passes.
2. **Generated files** (`scripts/validation/generate_edge_case_vcf.py`, `tests/conformance/*`) put the awkward
   cases into every test run instead of waiting for a laboratory to meet them.
3. **Every failure on a real run** gets a `FAILURE_MODES.md` row and a test. It is then checked against this
   table. A failure that fits no row means the table missed a form, and the table is extended.
4. **At each laboratory**, installation qualification runs the same gate on the laboratory's own server, with
   files from the laboratory's own caller, before the first patient (CAP and ISO 15189 require on-site
   verification anyway).

## 4. Open items, in order

1. **Slow storage:** a throttled-I/O run of an exome and a genome, with timeouts confirmed.
2. **D7, API 502s:** reproduce under the 50-case load with API logs at debug level.
3. **W1:** sign-out priority over batch work (separate queue).
4. **Clock jumps:** a lease test with a shifted clock.
5. **60 VCEP cut-offs:** need a medical expert; not software.
