# Germline SNV / small-indel interpretation: the standard laboratory workflow

**Research snapshot:** 2026-12-04
**Purpose:** Define what a complete, trustworthy germline SNV/indel interpretation workflow looks like in a diagnostic laboratory. Name the established, already-validated tools, resources and published algorithms used at each step, and set out what SIRALOOM must use and prove.

**Governing rule for SIRALOOM:** do not invent science. Every step uses a published standard, an established tool, or a published, versioned resource. SIRALOOM's own code orchestrates these. It records provenance and runs the human review workflow. It does not replace any scientific method with a home-made one.

> Items marked **[verify]** were not confirmed from a primary source during this research. They must be checked against the publisher before commercial release. This applies especially to licence terms.

---

## 1. The workflow at a glance

A diagnostic germline test has three bioinformatics phases. Commercial platforms differ mainly in where they start:

| Phase | What happens | Where market leaders start |
|---|---|---|
| **Secondary analysis** | FASTQ → aligned reads (BAM/CRAM) → variant calls (VCF), with sample QC | VarSome Clinical (Sentieon BWA + DNAscope) and Illumina Emedgene (paired with DRAGEN) accept FASTQ |
| **Tertiary analysis** | VCF → normalisation → annotation → evidence → prioritisation → ACMG/AMP classification | QIAGEN QCI Interpret and most labs' interpretation tools start at VCF |
| **Clinical interpretation and reporting** | Human review, case-level conclusion, confirmation, sign-out, reanalysis | Every product: the human expert decides |

SIRALOOM today covers tertiary analysis and reporting. A competitive product needs either:
- (a) to accept VCFs from any validated upstream pipeline, as QCI does, plus
- (b) an optional, standard secondary-analysis module built from community-validated pipelines, not custom code. This matches VarSome and Emedgene.

```text
 PRE-ANALYTICAL        SECONDARY ANALYSIS                       TERTIARY ANALYSIS                              POST-ANALYTICAL
 order, consent,  ─►  FASTQ QC ─► align ─► dedup ─► BQSR ─►  normalise ─► annotate ─► population ─►           human review ─► case
 specimen,            call SNV/indel ─► filter ─► sample QC   in-silico ─► ClinVar/ClinGen/literature ─►      conclusion ─► confirm
 phenotype (HPO)      (coverage, contamination, sex, relat.)  phenotype prioritisation ─► ACMG/AMP + ClinGen   ─► sign-out ─► reanalysis
                                                              SVI/VCEP rules ─► candidate list
```

---

## 2. Standards and guidelines the workflow must follow

| Area | Standard / guideline | Role |
|---|---|---|
| Variant classification | **ACMG/AMP 2015** (Richards et al., *Genet Med* 2015): 28 criteria, 5-tier classification | The core clinical standard every product implements |
| Criterion refinements | **ClinGen Sequence Variant Interpretation (SVI) WG** recommendations:<br>• PVS1 decision tree (Abou Tayoun 2018)<br>• PS3/BS3 functional evidence (Brnich 2019)<br>• PM2 downgraded to Supporting<br>• PP5/BP6 not to be used (Biesecker 2018)<br>• calibrated PP3/BP4 thresholds (Pejaver 2022, extended in 2025 to AlphaMissense, ESM1b, VARITY)<br>• splicing (SpliceAI-based, Walker 2023)<br>• de novo PS2/PM6 points; PM3 in trans points; PP1/BS4 segregation (Jarvik & Browning) | Mandatory refinements; labs are expected to follow them |
| Gene-specific rules | **ClinGen VCEP CSpecs** (Criteria Specification Registry), e.g. *MYH7*, *PTEN*, *TP53*, *RASopathy*, *CDH1* | Where a VCEP specification exists, it overrides the generic rules |
| Points-based framework | Bayesian points (Tavtigian 2018 and 2020). ACMG/AMP/CAP/ClinGen **SVC v4** is in pilot; no final publication found | Implement the points arithmetic as published; follow v4 when released |
| Gene–disease validity | **ClinGen Gene–Disease Validity** framework (Definitive … Refuted) | Only interpret against validated gene–disease pairs |
| Dosage | ClinGen Dosage Sensitivity (HI/TS scores) | Supports PVS1 applicability (loss-of-function mechanism) |
| Nomenclature | **HGVS** nomenclature on **MANE Select** transcripts; ISCN not needed for SNV/indel | Reports must use HGVS c./p. on MANE Select (plus MANE Plus Clinical where relevant) |
| Secondary findings | **ACMG SF v3.3** (2025, 84 genes; adds *ABCD1*, *CYP27A1*, *PLN*) | Opt-in reporting list for exome/genome |
| Technical standards | ACMG technical standards for clinical NGS (Rehder et al. 2021) | Assay and analytical requirements |
| Pipeline validation | **AMP/CAP/AMIA**: 17 recommendations for validating NGS bioinformatics pipelines (Roy et al., *J Mol Diagn* 2018) | How a lab validates the pipeline; any component change needs supplemental validation |
| Quality / regulation | CLIA/CAP checklists (US), ISO 15189 (international), EU IVDR (in-house exemption Art. 5.5 or CE-IVD) | The laboratory's accreditation framework; the software must support it |
| Data formats | VCF 4.2/4.3 (GA4GH/hts-specs), BAM/CRAM, GA4GH Phenopackets (phenotype exchange) | Interoperability |

---

## 3. Step-by-step reference workflow with established tools

For each step: the purpose, the established tools and resources, the QC or decision output, and the commercial-licence status. Licence status is critical when selling software.

### Phase A: Pre-analytical (laboratory information, not bioinformatics)

| Step | Requirements | SIRALOOM status |
|---|---|---|
| A1 Order and consent | Ordering clinician, indication, test type (panel/exome/genome), consent including secondary findings opt-in | Partially implemented (case, clinical context, secondary-finding consent) |
| A2 Specimen accession | Specimen ID, type, collection, **explicit VCF sample-name mapping** | Implemented and enforced (proven on AWS 2026-12-04) |
| A3 Phenotype | Structured **HPO** terms, family history, pedigree | Implemented (HPO, pedigree) |

### Phase B: Secondary analysis (FASTQ → VCF) — optional module

Every tool below is an industry standard with published, peer-reviewed benchmarks. The recommended route is to run them through an existing community-validated pipeline (**nf-core/sarek** or **nf-core/raredisease**, Nextflow) rather than write any orchestration science.

| Step | Purpose | Established tools (licence) | Key outputs / QC |
|---|---|---|---|
| B1 Read QC | Base quality, adapters, duplication | FastQC (GPL), fastp (MIT), MultiQC (GPL) | Q30 %, adapter content |
| B2 Alignment | Map reads to the reference | **BWA-MEM2** (MIT) to **GRCh38 analysis set** (no-alt + decoys, e.g. the GATK/Broad hg38 bundle) | BAM/CRAM |
| B3 Duplicate marking | Remove PCR/optical duplicates | GATK MarkDuplicates / Picard (MIT), samtools markdup (MIT/Expat) | Duplication % |
| B4 Base quality recalibration | Correct systematic quality errors | GATK BaseRecalibrator / ApplyBQSR (BSD-3) with dbSNP and Mills/1000G known sites | Recalibrated BAM |
| B5 SNV/indel calling | Call germline variants | **GATK HaplotypeCaller** (BSD-3; GVCF mode for joint calling) or **DeepVariant** (BSD-3). Commercial equivalents: DRAGEN, Sentieon DNAscope. | VCF/GVCF |
| B6 Variant filtering | Remove artefacts | GATK VQSR (genomes) or hard filters; CNNScoreVariants; DeepVariant's built-in model | FILTER column |
| B7 Coverage | Per-target and per-gene sufficiency | mosdepth (MIT), Picard CollectHsMetrics | % targets ≥ 20×, mean depth, low-coverage gene list |
| B8 Sample identity and quality | Contamination, sex, relatedness, fingerprint | VerifyBamID2 (MIT), peddy/somalier (MIT), sex-check from X/Y coverage | FREEMIX < lab threshold; sex matches order; trio relatedness |
| B9 Analytical validation | Measure sensitivity and precision | **GIAB** truth sets (HG001–HG007, v4.2.1) in benchmark regions; **hap.py / RTG vcfeval** (GA4GH benchmarking) | SNV/indel recall and precision by stratification |

### Phase C: Tertiary analysis (VCF → classified candidate list)

| Step | Purpose | Established tools / resources | Licence for commercial use |
|---|---|---|---|
| C1 VCF validation | Structural and specification validity, sample identity, assembly check | **bcftools/htslib** (MIT/Expat) | Free |
| C2 Normalisation | Left-align, trim, split multi-allelics against the reference | `bcftools norm -f ref.fa -m -any --check-ref` | Free |
| C3 Consequence annotation | Transcript consequence, HGVS c./p., MANE Select, exon/intron | **Ensembl VEP** (Apache-2.0); cache **release 116, GRCh38.p14** (June 2026). Ensembl and RefSeq transcripts; MANE flags. | Free |
| C4 HGVS verification | Independently check reported nomenclature | **VariantValidator** (AGPL-3.0; self-hostable) or Mutalyzer | Free (AGPL obligations if modified and offered as a service) **[verify]** |
| C5 Population frequency | BA1/BS1/PM2 evidence; ancestry-specific frequency | **gnomAD v4.1** exomes + genomes (807,162 individuals), including filtering allele frequency (FAF95/popmax) and Middle Eastern (MID) group | Openly available, described as no restrictions **[verify terms]** |
| C6 Regional / local frequency | Founder variants common locally | Greater Middle East (GME) Variome, Qatar Genome / local laboratory database; in-house allele counts | Check each source **[verify]** |
| C7 Missense in-silico (PP3/BP4) | Calibrated computational evidence | ClinGen-calibrated tools: **REVEL**, **BayesDel**, MutPred2, VEST4, AlphaMissense, ESM1b, VARITY. Use **one pre-specified tool** with Pejaver 2022 thresholds. | REVEL: non-commercial only. AlphaMissense: CC BY-NC-SA, possibly relicensed CC BY 2024 **[verify]**. CADD: commercial licence needed. **BayesDel:** check licence **[verify]**. **ESM1b:** reported MIT and calibrated to Strong. Candidate commercial-safe default **[verify]**. |
| C8 Splicing in-silico | PP3/BP4 and BP7 for splice impact | **SpliceAI** (ClinGen SVI splicing recommendations, Walker 2023), Pangolin | SpliceAI: free for academic/non-profit; **commercial licence from Illumina**. Pangolin: GPL-3.0 **[verify]**. |
| C9 Conservation | Supporting context, BP7 | phyloP / phastCons (UCSC) via VEP | Free |
| C10 Variant databases | Prior assertions, PS1/PM5 | **ClinVar** (weekly VCF; review-status stars); ClinGen Evidence Repository (expert-panel classifications) | ClinVar: free, no restrictions. ClinGen ERepo: free. **HGMD Professional: commercial licence (QIAGEN).** |
| C11 Gene–disease knowledge | Is the gene validly associated with the phenotype; mode of inheritance | **ClinGen Gene–Disease Validity**, ClinGen Dosage, **Gene2Phenotype (G2P)**, **PanelApp** (Genomics England, Australia), **Orphanet**, **MONDO**, **HPO annotations** | Mostly free. **OMIM requires a licence for commercial use.** |
| C12 Phenotype prioritisation | Rank candidates by phenotype match | **Exomiser** (Monarch; HPO-based; benchmarked in 100,000 Genomes Project), LIRICAL | Exomiser: open source **[verify licence]**. HPO: free with attribution. |
| C13 Inheritance and segregation | Mode-of-inheritance filters; de novo; compound heterozygosity; PM3, PS2/PM6, PP1/BS4 | Trio genotypes from the VCF; GATK/genmod inheritance models; ClinGen points tables | Free |
| C14 Literature | Functional (PS3/BS3) and case evidence | PubMed / LitVar2 (NCBI), Mastermind (commercial) | NCBI free; Mastermind licensed |
| C15 ACMG/AMP classification | Combine criteria into a 5-tier class | Published rules: Richards 2015 combining rules, or **Tavtigian points** (P ≥ 10, LP 6–9, VUS 0–5, LB −1 to −6, B ≤ −7). ClinGen SVI modifiers; VCEP CSpecs; **automated suggestion only, human-confirmed**. | Implementing the published rule set is the norm. VarSome, QCI, Franklin and Emedgene each implement it themselves. SIRALOOM must implement it **exactly as published, with no invented criteria**. |
| C16 Prioritised candidate list | What the reviewer sees | Filters: quality, frequency, consequence, gene list/panel, inheritance, phenotype rank | — |

### Phase D: Clinical interpretation and reporting

| Step | Requirements | Notes |
|---|---|---|
| D1 Expert review | Clinical scientist reviews every criterion, edits evidence and records rationale | Every product keeps the human decision; automated classes are proposals |
| D2 Case-level conclusion | Primary findings, incidental/secondary findings (ACMG SF v3.3), VUS reporting policy | Lab policy-driven |
| D3 Orthogonal confirmation | Sanger or other confirmation of reportable calls per lab policy | Policy may waive for high-confidence calls in validated regions (published evidence-based approaches) |
| D4 Report | HGVS on MANE Select, zygosity, classification, evidence summary, limitations, methods, coverage gaps, resource versions, signatures | ACMG/CAP report content requirements |
| D5 Sign-out | Authorised signatory, immutable report version | — |
| D6 Reanalysis | Re-classify when ClinVar, gnomAD, VEP or the literature change; recontact policy | Change-aware reanalysis |

---

## 4. How the market leaders do it (public information)

| Product | Upstream | Interpretation approach |
|---|---|---|
| **VarSome Clinical** (Saphetor) | FASTQ or VCF. Sentieon BWA + DNAscope for capture kits; VarDict for amplicon. | ACMG/AMP germline classifier over a curated knowledge base. Automated criteria are suggested and editable. |
| **Illumina Emedgene** | Tightly paired with **DRAGEN** secondary analysis (version-matched compatibility); accepts other callers' VCFs | Explainable AI prioritisation, ACMG workflow, report generation |
| **QIAGEN QCI Interpret** | VCF from any pipeline | Curated QIAGEN Knowledge Base (including HGMD), ACMG classification with manual-curation content **[verify specifics]** |

**What makes them trusted** is not secret algorithms. They combine:
- established callers and annotation engines;
- comprehensive, versioned, licensed knowledge resources;
- rigorous implementation of ACMG/AMP plus ClinGen rules;
- an auditable expert review workflow;
- published validation;
- regulatory and quality documentation.

SIRALOOM can match this using the same public standards. Where licensed content (HGMD, OMIM, SpliceAI commercial, REVEL commercial) is needed, the customer brings their own licence, or SIRALOOM licenses it.

---

## 5. Commercial licensing summary (critical before selling)

| Resource | Free for commercial use? | Action |
|---|---|---|
| bcftools, samtools, htslib, BWA-MEM2, GATK, DeepVariant, VEP, Nextflow/nf-core | Yes (MIT/BSD/Apache) | Bundle |
| gnomAD, ClinVar, ClinGen, HPO, MONDO, Orphanet, PanelApp, G2P, Ensembl/RefSeq/MANE | Generally yes; some require attribution **[verify each]** | Bundle as versioned resource packs with attribution |
| SpliceAI, REVEL, CADD, AlphaMissense (pre-2024 files), dbNSFP (academic version) | **No**: commercial licence required | Option 1: customer-supplied licence. Option 2: vendor licence. Option 3: use a commercially usable calibrated alternative (e.g. ESM1b) **[verify]** |
| OMIM, HGMD Professional, Mastermind | **No**: paid licence | Optional connectors where the customer holds a licence |
| Exomiser 15.x (Monarch Initiative) + data release (e.g. 2609) | Yes: AGPL-3.0 software run unmodified as a separate process; data free | Lab installs the CLI jar and data as a governed resource; the SIRALOOM image ships Java 21 only; provide the Exomiser source link with the product |
| GeneBe (currently in the repository) | Research/non-commercial in the current configuration | **Must not be used in the commercial clinical product** |

---

## 6. Gap analysis: SIRALOOM repository today vs the reference workflow

| Reference step | In repository? | Gap |
|---|---|---|
| A1–A3 pre-analytical | Yes | — |
| B1–B9 secondary analysis | **No** | Add an optional module that runs nf-core/sarek or raredisease (GATK or DeepVariant) and imports its VCF and QC (coverage, contamination, sex) |
| C1–C2 validation and normalisation | Yes (bcftools 1.25, qualified on AWS) | — |
| C3 VEP annotation | Adapter exists (`adapters/annotation/vep.py`); never run end-to-end with a real cache | Package the **VEP 116 GRCh38 cache** as a resource pack and run it in the worker image |
| C4 HGVS verification | No | Add VariantValidator (self-hosted) as an optional check |
| C5 gnomAD | Adapter exists (remote API and GeneBe aggregate) | Replace with a **local gnomAD v4.1 sites resource pack** (FAF95, popmax, MID); no internet dependency |
| C7–C8 in-silico | Calibration gating exists (`acmg` requires calibrated predictors) | Bundle a commercially licensable calibrated predictor; SpliceAI as a licensed option |
| C10 ClinVar | Release provider exists | Package the ClinVar VCF as a versioned pack; add ClinGen ERepo |
| C11 gene–disease | ClinGen adapters exist | Add a PanelApp / G2P / MONDO pack; OMIM as a licensed option |
| C12 phenotype prioritisation | HPO matching exists (own logic) | Replace custom ranking with **Exomiser** for a standard, benchmarked prioritisation |
| C13 inheritance | Implemented | Verify the rules match published ClinGen points tables |
| C15 ACMG engine | Implemented (`backend/app/acmg`) | **Audit every criterion against Richards 2015 + SVI + CSpecs**, with a citation per rule; remove anything not published; validate against ClinGen expert-panel classifications |
| D1–D6 review, reporting, reanalysis | Implemented | Run a real end-to-end case to a signed report |
| **End-to-end proof** | **Never achieved** (every previous analysis was BLOCKED at resources) | See section 7 |

---

## 7. Validation: what "validated" must mean for SIRALOOM

These follow AMP/CAP (Roy 2018) and ACMG practice. Everything runs on AWS on a real SIRALOOM installation, with real downloaded resources.

1. **Install SIRALOOM** from the release bundle on AWS (done 2026-12-04: 24/24 install checks).
2. **Download and qualify the real resource packs:**
   - GRCh38 analysis-set FASTA;
   - VEP 116 cache;
   - gnomAD v4.1 sites (exome targets);
   - ClinVar (dated release);
   - ClinGen CSpecs;
   - HPO.

   Record checksums and approve them in SIRALOOM.
3. **Secondary-analysis accuracy** (if the module is offered): run the pipeline on GIAB HG002 exome FASTQ. Compare with the GIAB v4.2.1 truth set using hap.py. Report SNV/indel recall and precision inside GIAB high-confidence regions intersected with the exome targets.
4. **VCF-to-classification accuracy:** run SIRALOOM on a validation set of variants with expert truth:
   - (a) **ClinGen VCEP / expert-panel classified variants** (3- and 4-star ClinVar), measuring concordance of SIRALOOM's automated ACMG suggestion against the expert class;
   - (b) GIAB HG002 VCF spiked with known pathogenic variants, checking they are found, normalised, annotated and ranked.

   Report a confusion matrix per class.
5. **End-to-end clinical scenario:** a synthetic case runs VCF → review → signed report → reanalysis after a ClinVar update.
6. **Lab-transferable validation package:** protocols, data, scripts and results that a customer laboratory repeats on its own assay.

**AWS constraints found:**
- **Instance types:** your account is on the AWS Free plan, which allows only free-tier instance types (2 vCPU / 8 GiB) and blocks Spot capacity.
- **Feasible on that plan:** tertiary validation (VEP on exome-scale VCFs, ClinVar concordance).
- **Not feasible on that plan:** secondary analysis of a GIAB exome (alignment + calling) needs roughly 16–32 GiB RAM and 8+ vCPUs. It requires upgrading to a paid AWS plan; your credits still apply.
