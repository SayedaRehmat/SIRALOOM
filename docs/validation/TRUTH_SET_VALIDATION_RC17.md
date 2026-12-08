# Germline truth-set validation: SIRALOOM 1.0.0-rc17 on AWS

## Run

- **Platform:** SIRALOOM 1.0.0-rc17, installed with `siraloomctl` on a lab-style server (AWS
  m7i-flex.large, ap-southeast-2), as a laboratory would run it.
- **Resources:**
  - GRCh38 NCBI analysis set;
  - Ensembl VEP 116 (offline cache);
  - gnomAD v4.1 joint (laboratory subset, LABORATORY_DERIVED);
  - ClinGen CSpec registry snapshot: 105 VCEP specifications, of which 45 have BA1/BS1 thresholds
    configured with verbatim citations (`VCEP_POPULATION_THRESHOLDS.md`).
- **Truth set:** 1,250 ClinVar variants reviewed by an expert panel or practice guideline (250 each of
  P, LP, VUS, LB, B), built with `scripts/validation/build_germline_validation_set.sh`.
- **No ClinVar input:** no ClinVar evidence is used during analysis (no circularity).
- **Analysis policy:** `clingen_disease_context = ASSUME_SPECIFICATION_SCOPE_WHEN_CASE_HAS_NONE`;
  the truth set names no disease per variant.
- **Scoring scripts:** `scripts/validation/score_classification_concordance.py` and
  `scripts/validation/score_annotation_and_triage.py`. Raw scores are in the two JSON files beside
  this document.

## Results

### 1. Annotation accuracy (VEP 116)

- **In report:** 1,250 / 1,250 variants.
- **Transcript and consequence reported:** 1,250 / 1,250 (MANE Select, then canonical; ties broken
  by VEP's pick flag).
- **Gene agrees with the ClinVar gene:** 1,209 / 1,250 (96.7%). The 41 others are overlapping-gene
  loci where the selected transcript belongs to the neighbouring gene.
- **VEP impact by expert class:**
  - P: mostly HIGH.
  - LP: mostly MODERATE.
  - LB/B: mostly LOW or MODIFIER.
  - Per-class counts are in `truth-set-rc17-annotation-triage.json`.

### 2. Population-evidence safety (gnomAD v4.1)

- **Expert P/LP variants with gnomAD global AF ≥ 1%:** 0 of 500.
- **gnomAD record available:**
  - B: 248/250;
  - LB: 209/250;
  - VUS: 139/250;
  - LP: 105/250;
  - P: 53/250.
- **Missing records are never zero:** absent observations route to review and are never treated as
  a frequency of zero.

### 3. Triage

Settings: no panel, frequency ≤ 1%, protein-altering or loss of function.

- **Expert P/LP kept:** 454 / 500 (90.8%).
- **Expert B/LB removed:** 388 / 500 (77.6%).
- **Tiers:** Tier 1: 282; Tier 2: 497.

### 4. Classification agreement (automated proposals only)

| Expert \ SIRALOOM | B | not classified |
|---|---|---|
| P | 0 | 250 |
| LP | 0 | 250 |
| VUS | 0 | 250 |
| LB | 2 | 248 |
| B | 28 | 222 |

- **Automatically proposed:** 30 variants.
- **Exact agreement:** 28/30 (93.3%).
- **Three-tier agreement:** 30/30 (100%).
- **Critical discordances (pathogenic ↔ benign):** 0.
- **Every proposal is a BA1 stand-alone benign classification** (ACMG/AMP 2015) in a gene with
  configured VCEP thresholds.
- **All other variants route to human classification.** Reasons:
  - criteria SIRALOOM does not evaluate (PS3, PM1, PP1, …);
  - the PVS1 decision tree is not implemented;
  - no licensed REVEL/SpliceAI data in this installation;
  - specifications left unconfigured on purpose.

## Interpretation

- **Usable now:** SIRALOOM annotates, frequency-annotates and triages the whole truth set with real,
  version-pinned tools.
- **No unsafe automation:** no automated classification contradicted an expert classification
  across the pathogenic/benign boundary.
- **Scope of automation:** limited, by design, to evidence the platform can evaluate and cite.
  Expanding it requires:
  - laboratory-licensed predictor data (REVEL, SpliceAI);
  - a PVS1 decision-tree implementation;
  - laboratory review of the remaining VCEP specifications.
