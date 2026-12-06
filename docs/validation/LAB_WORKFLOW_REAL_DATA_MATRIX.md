# Germline SNV/indel: how labs work, the data they use, and where SIRALOOM stands

This matrix answers three questions for each workflow step:

1. What does a clinical laboratory actually do?
2. Which data does it handle (type, format, typical size, versions)?
3. How does SIRALOOM perform on that real data?

It is the working plan for real-data validation. Status words are used strictly:

- **Real-data validated:** run end-to-end on a SIRALOOM installation with real public data, with results recorded.
- **Fixture-tested:** unit/integration tests only.
- **Missing:** not built.

## Sources the workflow follows

- **Bioinformatics pipeline validation:** AMP/CAP/AMIA recommendations (Roy et al., *J Mol Diagn* 2018).
- **Constitutional NGS technical standard:** ACMG (2021 revision).
- **Variant interpretation:** ACMG/AMP (Richards et al., 2015), ClinGen SVI recommendations and ClinGen VCEP specifications (CSpec).
- **Nomenclature:** HGVS, on MANE Select transcripts.
- **Reanalysis:** ACMG points to consider (2019).

## Step-by-step matrix

### 1. Test request and consent

- **Lab practice:** clinician orders a panel, exome or genome with an indication; consent covers secondary findings.
- **Data used:**
  - LIS/LIMS order;
  - indication text;
  - ICD-10 code;
  - consent flags.
- **SIRALOOM today:** case, clinical context and secondary-finding consent exist.
- **Gaps found:**
  - no LIS/LIMS interface (HL7 v2 / FHIR Genomics) — **missing**;
  - indication is free text, not linked to MONDO/OMIM disease identifiers.
- **Real test data:** synthetic order (no patient data).
- **Status:** fixture-tested.

### 2. Specimen accession

- **Lab practice:** specimen ID, type and collection; the VCF sample name is mapped to the specimen.
- **Data used:** specimen record; VCF sample name.
- **SIRALOOM today:** explicit VCF sample mapping is enforced.
- **Real test data:** truth-set run.
- **Status:** **real-data validated** (single sample).

### 3. Sequencing and variant calling (secondary analysis)

- **Lab practice:**
  - DRAGEN, GATK HaplotypeCaller or DeepVariant;
  - output: VCF/gVCF, per sample or joint-called family.
- **Data used:**
  - **WES:** 30k–100k variants, 5–30 MB bgzip;
  - **WGS:** 4–5M variants, 150 MB–1 GB bgzip;
  - VCFv4.1–4.4;
  - FILTER values: PASS, LowQual, DRAGEN hard filters, VQSR tranches, DeepVariant RefCall.
- **SIRALOOM today:** out of scope; imports caller VCFs.
- **Gap:** an optional nf-core module (documented, not built).
- **Real test data:** HG002 DRAGEN 4.x / GATK / DeepVariant whole-genome VCFs (Zenodo 8350256, 10428664).
- **Status:** VCF stage only (chr20, 2026-11-21).

### 4. VCF intake and validation

- **Lab practice:** check format, reference build, contig names, sample, multi-allelics and symbolic records.
- **Real-world inputs that break software:**
  - "chr"/no-"chr" naming;
  - GRCh37 VCF uploaded as GRCh38;
  - plain gzip instead of bgzip;
  - `*` alleles;
  - `<NON_REF>`;
  - symbolic SV alleles;
  - half-calls (`./1`);
  - haploid chrX/Y;
  - phased GT/PS;
  - decoy/alt/HLA contigs;
  - unsorted files;
  - duplicate records.
- **SIRALOOM today:** strict validation; record routing; build checks.
- **Real test data:** HG002 caller VCFs (whole genome); the truth-set VCF.
- **Status:**
  - routing/normalization: real-data validated (chr20);
  - **full pipeline on real caller VCFs: next run**.

### 5. Normalization

- **Lab practice:** left-align, trim and split multi-allelics against the same reference (`bcftools norm -m-any --check-ref`).
- **Data used:** GRCh38 analysis set FASTA (~3 GB) plus .fai.
- **SIRALOOM today:** bcftools 1.25 with a locked environment.
- **Real test data:** truth set and HG002 chr20.
- **Status:** **real-data validated**.

### 6. Annotation

- **Lab practice:**
  - VEP or Illumina Connected Annotations / Nirvana;
  - MANE Select, then canonical;
  - HGVS c./p. reported on the **NM_** MANE transcript.
- **Data used:**
  - VEP cache (~25 GB indexed for GRCh38);
  - FASTA for HGVS;
  - MANE release.
- **SIRALOOM today:** VEP 116 offline; MANE/canonical selection; ties broken by VEP pick; NM_ HGVS now reported.
- **Gaps found:**
  - **fixed:** report showed no HGVS; NM_ form missing;
  - **fixed (throughput):** VEP was started once per 250 variants (~425 starts for a 106k-variant chr20 trio,
    which ran for hours). Labs run VEP over the whole case (Ensembl's own buffer is 5,000). Now one VEP run per
    workflow partition (default 2,000 variants, `vep_max_batch` up to 5,000), timeout scaled to batch size;
  - **open:** HGVS cross-check (VariantValidator/Mutalyzer) — missing;
  - **open:** gene choice at overlapping loci should follow the case's panel/indication.
- **Real test data:** truth set (1,250).
- **Status:** **real-data validated** (100% consequence, 96.7% gene).

### 7. In-silico predictors

- **Lab practice:**
  - one pre-specified calibrated missense tool (REVEL, BayesDel, AlphaMissense) with Pejaver 2022 thresholds;
  - SpliceAI for splicing (Walker 2023).
- **Data used:**
  - REVEL (~6 GB);
  - AlphaMissense (~1 GB);
  - SpliceAI precomputed (~30 GB per variant type);
  - CADD (~80 GB);
  - dbNSFP (~35 GB).
- **SIRALOOM today:** governed VEP plugins (SpliceAI, REVEL, AlphaMissense, CADD); PP3/BP4 need calibration provenance.
- **Gap:** lab must supply licensed files.
- **Real test data:** none (licence).
- **Status:** fixture-tested.

### 8. Population frequency

- **Lab practice:**
  - gnomAD v4.1 FAF95 (grpmax), global and ancestry frequencies;
  - **ignore sites failing gnomAD QC**;
  - check coverage before treating absence as rarity;
  - regional databases (e.g. GME).
- **Data used:**
  - gnomAD v4.1 joint sites (~0.5–1 TB, or a laboratory subset);
  - coverage tables;
  - regional allele counts.
- **SIRALOOM today:** local gnomAD tabix with FAF95/grpmax; missing ≠ zero.
- **Gaps found:**
  - **fixed:** gnomAD-filtered sites (AC0, AS_VQSR, InbreedingCoeff) were used;
  - **fixed (throughput):** one `tabix` process and two database commits per variant; now one `tabix -R` pass
    and one commit per chunk (results identical to single-region queries, tested against real tabix);
  - **fixed:** coverage check for absent variants. gnomAD v4.1 publishes the allele number at every called site
    (`allele_number_all_sites.tsv.bgz`; `scripts/resources/derive_gnomad_allele_number_sites.sh`). An absent
    variant at a called site is AC 0 of AN N, so PM2 is evaluated against its minimum AN; an uncalled site is
    NOT_COVERED and never evidence of rarity. Allowed only with the complete VCF of the same dataset;
  - **open:** regional database pack.
- **Real test data:** truth set with a gnomAD subset.
- **Status:** real-data validated on a subset; **full chr20 gnomAD next**.

### 9. Clinical databases

- **Lab practice:**
  - ClinVar weekly VCF, using review stars;
  - ClinGen Evidence Repository;
  - HGMD (licensed);
  - LOVD;
  - the lab's own prior classifications.
- **Data used:**
  - ClinVar GRCh38 VCF (~150 MB, weekly);
  - HGMD Professional (licensed).
- **SIRALOOM today:** ClinVar release provider; ClinGen adapters.
- **Gaps found:**
  - **lab's internal variant knowledge base** (prior classifications and allele counts across cases) — missing as a first-class feature;
  - HGMD connector — missing.
- **Real test data:** ClinVar (truth-set builder).
- **Status:** fixture-tested.

### 10. Gene–disease knowledge

- **Lab practice:**
  - ClinGen gene–disease validity and dosage;
  - GenCC;
  - PanelApp;
  - OMIM (licensed);
  - Orphanet;
  - MONDO.
- **Data used:** ClinGen/GenCC downloads (MB); PanelApp API/JSON.
- **SIRALOOM today:** PanelApp panels; ClinGen adapters.
- **Gap:** GenCC/MONDO pack.
- **Real test data:** PanelApp (earlier).
- **Status:** fixture-tested.

### 11. ACMG/AMP classification

- **Lab practice:**
  - Richards 2015 or points system;
  - ClinGen SVI;
  - VCEP CSpec rules for the gene/disease;
  - automated proposals that a scientist confirms.
- **Data used:** CSpec registry (JSON); lab SOP thresholds.
- **SIRALOOM today:**
  - CSpec import;
  - cited threshold entry;
  - BA1/BS1/PM2/PP3/BP4 evaluators;
  - BA1 stand-alone.
- **Gaps:**
  - PVS1 decision tree;
  - ClinGen BA1 exception list;
  - PS3/PM1/PP1 evaluators;
  - remaining VCEPs.
- **Real test data:** truth set (1,250).
- **Status:** **real-data validated** (30 proposals, 0 critical discordances).

### 12. Phenotype prioritisation

- **Lab practice:** HPO terms are entered; Exomiser ranks candidates.
- **Data used:**
  - hp.json (~50 MB);
  - phenotype.hpoa;
  - Exomiser data (~40 GB hg38 plus phenotype).
- **SIRALOOM today:** HPO intake; governed Exomiser run.
- **Real test data:** Exomiser spike-in benchmark (planned).
- **Status:** fixture-tested.

### 13. Family: pedigree, inheritance, segregation, identity

- **Lab practice:**
  - PED file;
  - joint-called trio VCF;
  - sex and relatedness checks (peddy/somalier, bcftools);
  - de novo, compound heterozygous and X-linked analysis;
  - PS2/PM6, PM3 and PP1/BS4 tables.
- **Data used:** trio VCF (WES 100k+ × 3 samples); PED.
- **SIRALOOM today:**
  - pedigree;
  - parent-of-origin;
  - compound heterozygous phasing;
  - +guess-ploidy / +mendelian2 QC;
  - SVI point calculators.
- **Gaps found:**
  - **fixed:** homozygous and hemizygous calls (as the VCF extractor names them) were dropped from recessive triage;
  - **open:** relatedness (kinship) estimate — missing.
- **Real test data:** GIAB HG002/HG003/HG004 trio (planned).
- **Status:** fixture-tested.

### 13b. Running analyses

- **Lab practice:** a run started on the wrong sample or configuration is stopped, with the reason recorded.
- **Gap found and fixed:** `CANCEL_REQUESTED` existed but nothing set or honoured it. Now
  `POST /analyses/{id}/cancel` (reason required, audited); the worker stops at the next step/partition/batch
  boundary, keeps completed steps, and marks the rest CANCELLED. Step start, end and duration are shown.

### 14. Review, report and sign-out

- **Lab practice:**
  - two-person review;
  - report with HGVS (NM_), zygosity, classification, evidence, methods, limitations, **coverage gaps** and resource versions;
  - authorised signatory;
  - immutable report version;
  - Sanger confirmation policy.
- **Data used:** report PDF/HTML; per-gene coverage (mosdepth/HsMetrics).
- **SIRALOOM today:** review queue; second reviewer; report versions; confirmation records; coverage import API.
- **Gaps found:**
  - **fixed:** HGVS missing from the report;
  - **open:** report delivery to LIS (HL7/FHIR) — missing.
- **Real test data:** lab e2e sign-out runbook (planned).
- **Status:** fixture-tested.

### 15. Reanalysis

- **Lab practice:** periodic re-classification after ClinVar/gnomAD/VEP/CSpec changes; recontact policy.
- **Data used:** old and new resource releases.
- **SIRALOOM today:** change-aware reanalysis contract; reanalysis inbox.
- **Real test data:** ClinVar release A → release B (planned).
- **Status:** fixture-tested.

## Real-data runs planned (in order)

| Run | Data | Steps exercised |
|---|---|---|
| R1 | HG002 chr20 from DRAGEN, GATK and DeepVariant (real caller VCFs, ~100k records each) | 2, 4–6, 8, 11, 13 (single), 14 (report) |
| R2 | gnomAD v4.1 joint chr20 sites, registered and qualified as a lab would | 8 (full, not a subset) |
| R3 | GIAB HG002/HG003/HG004 v4.2.1 chr20, merged trio + PED | 13: sex, Mendelian errors, de novo, compound heterozygous, X-linked |
| R4 | Exomiser spike-in: known ClinVar pathogenic variants spiked into an HG002 background with the disease's HPO profile | 12 |
| R5 | One case to a signed report by two reviewers, then reanalysis after a ClinVar release change | 14, 15 |
| R6 | WGS-scale throughput: full HG002 DRAGEN VCF (~4.8M records) | 4–8 at scale |

**Acceptance criteria are declared before each run, in the run manifest.** They are:

- **Completion:** every record processed or explicitly routed, with no crash.
- **Ordering and accuracy:** expected counts per step (e.g. Mendelian error rate in GIAB high-confidence regions, rank of the spiked causal variant).
- **Timing:** recorded, not judged.
