# Germline SNV/indel interpretation: real laboratory workflow, SIRALOOM screens and report

This is a cross-checked reference. It is based on:
- ACMG/AMP 2015 and the ClinGen SVI recommendations;
- ACMG technical standards for clinical exome and genome sequencing (Rehder 2021);
- AMP/CAP bioinformatics pipeline validation (Roy 2018);
- ACMG SF v3.3;
- the published workflows of large diagnostic programmes (Genomics England, the 100,000 Genomes Project with Exomiser tiering, NHS GMS).

The public product structure of VarSome Clinical, Illumina Emedgene and QIAGEN QCI follows the same sequence.

## 1. The workflow a diagnostic laboratory follows (VCF onwards)

| # | Step | Who | Decision / output | Standard basis |
|---|---|---|---|---|
| 1 | **Test request and case set-up**: indication, test type (panel / exome / genome), **gene panel or virtual panel**, consent (incl. secondary findings opt-in) | Lab scientist | Case defined, analysis scope fixed | ACMG technical standards; consent policy |
| 2 | **Phenotype capture**: structured **HPO** terms, family history, **pedigree** | Clinician / scientist | Phenotype profile | HPO; GA4GH Phenopackets |
| 3 | **Data intake**: VCF (+ BAM for review where available), sample identity, genome build | Bioinformatician | Accepted / rejected input | VCF spec; sample-mapping control |
| 4 | **Technical QC**: caller/assay provenance, variant quality, sex check, relatedness for trios, **coverage gaps in panel genes** | Bioinformatician | QC pass / fail / caveats for report | Lab-validated thresholds (Roy 2018) |
| 5 | **Normalisation and annotation**: consequence, HGVS on MANE Select, population (gnomAD FAF), ClinVar, ClinGen, predictors, splicing | Pipeline | Annotated variant set | VEP, gnomAD, ClinVar, ClinGen-calibrated predictors |
| 6 | **Variant filtering / triage**: quality, frequency (mode-of-inheritance-aware), consequence, panel genes, inheritance model (de novo, recessive, compound het, X-linked) | Pipeline + scientist | **Candidate list** (typically tens of variants from tens of thousands) | Lab SOP; Genomics England tiering |
| 7 | **Phenotype prioritisation**: rank candidates by how well each gene's known disease phenotype matches the patient's HPO terms | Pipeline (Exomiser) | **Phenotype score per gene/variant** | Exomiser / HPO |
| 8 | **Clinical prioritisation**: combine triage tier + phenotype score + known pathogenicity + gene–disease validity into an ordered **review list** | Scientist | Ordered list; what gets curated first | Lab SOP |
| 9 | **Variant curation and classification**: apply each ACMG/AMP criterion with evidence (population, computational, functional, segregation, de novo, allelic, literature); gene-specific ClinGen VCEP rules where they exist | Clinical scientist | Criterion set → **5-tier class** with rationale | ACMG/AMP 2015, ClinGen SVI, VCEP CSpecs, Tavtigian points |
| 10 | **Segregation / family studies** (if relatives available or requested) | Scientist | PP1/BS4, PS2/PM6, PM3 evidence | ClinGen points tables |
| 11 | **Case-level interpretation**: does a variant (or pair) explain the phenotype? Diagnostic / partially explains / uncertain / negative; secondary findings (ACMG SF v3.3, only with consent); carrier/incidental policy | Clinical scientist / geneticist | **Case conclusion** | ACMG; lab policy |
| 12 | **Confirmation**: orthogonal (e.g. Sanger) per lab policy for reportable variants | Lab | Confirmed / waived with justification | Lab policy (evidence-based waivers) |
| 13 | **Report drafting and second review**: independent check by a second qualified person | Scientist + reviewer | Draft → checked | CAP/ISO 15189 |
| 14 | **Sign-out**: authorised signatory signs; immutable version | Lab director / authorised signatory | Released report | CAP / CLIA / ISO 15189 |
| 15 | **Archive and reanalysis**: periodic or event-driven reclassification (new ClinVar/gnomAD/literature, new phenotype); amended reports; recontact policy | Lab | Reanalysis outcome / amended report | ACMG reanalysis points-to-consider |

### Phenotype prioritisation vs clinical prioritisation (they are different)

- **Phenotype prioritisation (step 7)** is computational. It asks: *"How well does this gene's known disease match this patient's symptoms?"*
  - Input: the patient's HPO terms plus gene–phenotype knowledge (HPO annotations, OMIM/Orphanet, model organisms).
  - Output: a score per gene or variant. The standard, benchmarked tool is **Exomiser**.
  - It says nothing about whether the variant is pathogenic.
- **Clinical prioritisation (step 8)** is the laboratory's decision about **what to curate first and what is likely reportable**. It combines:
  - the triage tier (e.g. a rare protein-truncating variant in a panel gene, fitting the inheritance mode);
  - the phenotype score;
  - known pathogenicity (ClinVar / expert panel);
  - gene–disease validity (ClinGen Definitive / Strong …).

  It produces the ordered review list.
- **Classification (step 9)** is separate again. It asks *"Is this variant pathogenic?"*, independent of this patient.
- **Case interpretation (step 11)** asks *"Does it explain this patient?"*

A pathogenic variant may not explain the phenotype. A strong phenotype match may still be a VUS.

## 2. How the SIRALOOM interface presents this (target screens)

| Screen | Steps | What the user sees and does | Exists today |
|---|---|---|---|
| **Cases** | 1–3 | Case, indication, test/panel, consent, specimens with VCF sample mapping, file intake with checksums | ✅ (panel selection ❌) |
| **Phenotype & family** | 2, 10 | HPO term entry with ontology search, pedigree drawing, relatives' genotypes | ✅ basic HPO + pedigree data; visual pedigree ❌ |
| **QC dashboard** | 4 | Per-sample QC metrics, sex/relatedness checks, **low-coverage panel genes**, pass/fail with caveats carried to the report | ⚠️ QC records exist; dashboard ❌ |
| **Analysis progress** | 5 | Each pipeline stage with status, resource versions used, failures/blocks with reasons | ✅ (operations / workspace) |
| **Variant triage** | 6–8 | Filter presets (de novo, recessive/comp-het, X-linked, panel genes, frequency), tiers, **phenotype score column (Exomiser)**, ClinVar/ClinGen badges, sortable review list | ⚠️ complete variant table exists; filter presets, tiers and Exomiser ❌ |
| **Variant curation** | 9–10 | **ACMG criteria grid**: each criterion with proposed status, strength, evidence links (gnomAD FAF, VEP, ClinVar, predictors, literature, segregation), accept/modify/reject with reason; points total and class; VCEP rule set in use | ✅ criterion review, accept/reject, reassessment; points display and VCEP indicator partial |
| **Case interpretation** | 11 | Select reportable variants, case conclusion category, secondary findings (consent-gated), incidental policy | ✅ reportability + secondary findings governance |
| **Confirmation & follow-up** | 12 | Confirmation required/completed/waived; follow-up tasks | ✅ |
| **Report** | 13–14 | Draft preview, second-reviewer check, signatory sign-out, PDF, versioning/amendments | ✅ (two-reviewer check to verify) |
| **Reanalysis inbox** | 15 | Cases affected by new resource releases, changed evidence/classes, amended report workflow | ⚠️ engine exists; inbox screen ❌ |
| **Resources** | — | Data/tool registry, versions, qualification, approvals, licences | ✅ |
| **Audit** | — | Immutable event history per case | ✅ |

## 3. What the final report contains (how everything combines)

1. Patient, specimen and test identifiers; indication; test scope (panel / genes analysed).
2. **Result summary**: case conclusion (positive / uncertain / negative).
3. **Reported variants**, for each one:
   - gene, HGVS c./p. on the MANE Select transcript, genomic coordinates (GRCh38), zygosity, inheritance;
   - classification with the key ACMG criteria;
   - associated condition and mode of inheritance;
   - confirmation status.
4. **Interpretation narrative** linking variants to the phenotype.
5. **Secondary findings** (only if consented), reported separately.
6. **Recommendations**: family testing, clinical correlation, genetic counselling.
7. **Limitations**:
   - coverage gaps in relevant genes;
   - variant types not assessed (CNV/SV/repeat expansions/mitochondrial, which are out of scope for this module);
   - QC caveats.
8. **Methods**:
   - assay and caller provenance;
   - SIRALOOM version;
   - **every resource and tool version** (VEP, gnomAD, ClinVar, ClinGen rules, predictors);
   - classification framework (ACMG/AMP 2015 + ClinGen SVI, VCEP if used).
9. Reanalysis statement and policy.
10. Electronic signatures (analyst, reviewer, authorised signatory), report version and supersession history.

A complete analytical report (all analysed variants with full evidence) is available separately to the laboratory, as an export.

## 4. Gaps to close (from this cross-check)

1. Gene panel / virtual panel selection at case set-up (PanelApp panels).
2. QC dashboard, including low-coverage panel genes.
3. Variant triage screen with inheritance-aware filter presets and tiers.
4. **Exomiser** phenotype prioritisation replacing custom HPO matching.
5. ACMG criteria grid with points total and the VCEP rule set clearly shown.
6. Visual pedigree.
7. Reanalysis inbox.
8. Explicit second-reviewer step before sign-out (verify against current review model).
