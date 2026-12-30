# Hazard analysis: what can go wrong, beyond the failures already seen

`FAILURE_MODES.md` records failures that happened, each with a test so they cannot return. This document works
the other way round: it goes stage by stage and asks what could go wrong there, including things nobody has
seen yet, and states the control and its evidence. **OPEN** means no adequate control exists today.
(Method: FMEA, as used for ISO 14971 risk management. Reviewed 16 December 2026.)

Status: CONTROLLED (control + test) · PARTIAL (control exists, not proven at scale) · OPEN (no control yet).

## A. Input files

| # | What could happen | Control | Status |
|---|---|---|---|
| A1 | File from an unseen caller/version with odd records | Rules 1–4: primary-assembly allow-list, bounded quarantine, quick trial, generated odd files (1,500 files, no crash), real caller corpus (15 files) | CONTROLLED |
| A2 | Header declares fields wrongly (real: GLnexus RNC, 1000G SOURCE) | Fields SIRALOOM reads are strict; other fields' violations counted and disclosed | CONTROLLED |
| A3 | Wrong genome build (GRCh37 file, GRCh38 reference) | Refused at upload with a named reason and what to do; corpus includes two GRCh37 files | CONTROLLED |
| A4 | GRCh38 file with "1" naming against a "chr1" reference | Refused with instructions; no automatic renaming yet | PARTIAL |
| A5 | Truncated or corrupted upload | BGZF/gzip stream checks, sha256 at intake, record reconciliation | CONTROLLED |
| A6 | File from the wrong patient | Sample-name binding; sex check; trio Mendelian check; genotype fingerprint compared with every other case of the lab (same person across technologies 0.99, unrelated 0.62–0.69). A lab-supplied independent fingerprint (separate SNP assay) is not yet accepted | PARTIAL |
| A7 | Reported sex differs from genetic sex | Sex-chromosome ploidy policy (`SEX_CHROMOSOME_PLOIDY_POLICY.md`); not shown as a QC flag for every case | PARTIAL |
| A8 | Contaminated or mixed sample (allele balance skewed genome-wide) | Allele-balance screen with the identity checks (clean HG002: 3.6% / 1.0%; warning above 10% / 5%). **Measured on 297 clean public genomes (DRAGEN): 6.54% / 5.91%, so the first limits warned about 87% of them (`SNV_FAMILIES_2026-12-28.md`); both limits are now 12%, above every clean genome measured (N331), and a laboratory can set its own with the request.** A screen: low-level contamination (<10%) needs the lab's read-level estimate | PARTIAL |
| A9 | Same file uploaded twice for different cases | Warning at upload naming the other cases (a family VCF may be shared legitimately) | CONTROLLED |
| A10 | Multi-sample file with no sample chosen | Sample selection required for multi-sample input | CONTROLLED |

| A11 | Other files a lab sends (HL7 v2 and FHIR orders, coverage files, HPO/HPOA/OMIM releases, clinical notes) are malformed | Generated odd inputs for every parser (200 each): accepted or refused by name. Found and fixed: FHIR bundles of the wrong shape and damaged coverage files caused internal errors | CONTROLLED |

## B. Reference data and resources

| # | What could happen | Control | Status |
|---|---|---|---|
| B1 | Resource file corrupted or replaced on disk | sha256 at staging and at use; readiness check | CONTROLLED |
| B2 | Annotation cache does not match the runtime | Compatibility catalogue; VEP 112, 114, 115 checked against 116 on real data. VEP 113 is not tested: its worker image failed to build | PARTIAL |
| B3 | Database update changes past classifications | Analysis freezes its resource plan; a new version raises reanalysis candidates | CONTROLLED |
| B4 | Derived index from an old format | Rebuild with lock, readiness shows it (N4) | CONTROLLED |
| B5 | Licence expiry for a licensed source | Readiness warns 30 days ahead; an expired licence of a source in use fails readiness and blocks new starts | CONTROLLED |
| B6 | gnomAD genomes absent outside exons | Only exomes are active; the genome-frequency limitation is stated in the report. Region build unfinished | PARTIAL |

## C. Tools

| # | What could happen | Control | Status |
|---|---|---|---|
| C1 | A tool silently drops records | Record reconciliation at every hand-over; VEP omissions must carry VEP's reason, bounded | CONTROLLED |
| C2 | Tool version drift between runs | Toolchain profile locked per analysis; worker refuses a mismatch | CONTROLLED |
| C3 | A tool hangs | Per-run timeout from record count; process group killed | CONTROLLED |
| C4 | A systematic tool problem found hours in | Quick trial before the full run (rule 3) | CONTROLLED |

## D. Infrastructure and load

| # | What could happen | Control | Status |
|---|---|---|---|
| D1 | Worker killed mid-step | Checkpoints and resume; chaos test at 4 steps recovered identically | CONTROLLED |
| D2 | Several analyses at once | Queue with fixed slots; queued work waits, never fails. Being proven on the lab now (1 genome alone, then 5 files at once) | PARTIAL |
| D3 | A step's cost grows with the square of the variant count (real: N8) | Keyset paging; per-step timings recorded. No automatic check that new code scales | PARTIAL |
| D4 | Disk fills during an analysis | Capacity preflight before start; out-of-space mid-run pauses the analysis (STORAGE_FULL, completed work kept, Resume) | CONTROLLED (unit-tested; not yet forced on the lab) |
| D5 | Worker runs out of memory on a large genome | Streaming design; memory limit reached on purpose during a family genome (5 GB, 24 Dec): the step was repeated and the result was identical | CONTROLLED |
| D6 | Database or Redis restarts mid-run | Restarted at each of 6 steps (chaos test) and during a family genome (24 Dec): goes on by itself, result identical | CONTROLLED |
| D7 | Web/API unreachable while analyses run (seen: 502s for hours on 15–16 Dec) | Analyses run in workers and continue. One cause was fixed earlier (API used too much memory). Not seen again in the runs of 22–24 Dec, but the cause of that night was not proven; `/metrics` and `doctor` now report it | PARTIAL |
| D8 | All workers busy, readiness check misreads it | Busy mode (R16) | CONTROLLED |
| D9 | Upgrade stopped because the pre-upgrade backup no longer fits as data grows (seen twice: staged resources on 5 Dec, 201 GiB of patient data on 16 Dec) | Incremental backups (only new files take space), database dump always taken before an upgrade, separate backup storage with a warning when it is the data disk | CONTROLLED (tested with simulated storage; next lab upgrade will confirm) |
| D10 | Database growth per whole genome fills the disk within a few genomes (seen 16 Dec: 600 GB full) | About 45 GB per genome, counted before each start; finished cases are archived by hand or automatically (`ARCHIVE_AFTER_DAYS`, N37, N114) | CONTROLLED |

## E. Interpretation

| # | What could happen | Control | Status |
|---|---|---|---|
| E1 | Wrong or missing HGVS on a reported variant | HGVS check blocks report and sign-out (M5) | CONTROLLED |
| E2 | Automatic criteria contradict an expert panel | Expert-panel conflict guard | CONTROLLED |
| E3 | Criterion cut-offs not set for a VCEP | Cut-off pack, director approval | PARTIAL (60 VCEPs without a configured cut-off) |
| E4 | Opposite-direction calls in benchmark | 7 found and fixed; benchmark rerun pending | PARTIAL |
| E5 | Variants set aside (non-primary, quarantined) mistaken for absence | Named in the report's limitations | CONTROLLED |

## F. People and process

| # | What could happen | Control | Status |
|---|---|---|---|
| F1 | Automatic proposal signed without review | Review gate, role-based sign-out, audit trail | CONTROLLED |
| F2 | Report changed after sign-out | Signed PDF hash; versions; amendment path | CONTROLLED |
| F3 | A queued analysis waits unnoticed | Work dashboard shows stages; no alert for long waits | PARTIAL |

## G. Security and privacy

See `SECURITY_PRIVACY_EVIDENCE.md`.

## What is done with this list

1. Every OPEN item becomes work, in this order:
   - A6, wrong patient (genotype fingerprint);
   - A8, contamination (allele-balance check);
   - D4–D6, disk, memory, database: chaos tests on the lab;
   - D7, the 502s seen overnight;
   - A9, the same file reused across cases;
   - B5, licence expiry.
2. Each failure on a real run gets a FAILURE_MODES row and a test, and is checked against this table: a failure
   that fits no row means the table missed a category, and the table is extended.
3. The table is reviewed at each release and whenever a new caller, resource or deployment type is added.
