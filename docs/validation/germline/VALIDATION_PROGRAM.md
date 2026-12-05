# Germline SNV/indel interpretation: validation programme

This programme follows the AMP/CAP/AMIA recommendations for validating NGS bioinformatics pipelines (Roy et al. 2018) and ACMG/AMP practice. It is executed on AWS on a real SIRALOOM installation, with real downloaded resources. The reference workflow and the tool choices are in [`../../research/GERMLINE_SNV_INDEL_REFERENCE_WORKFLOW.md`](../../research/GERMLINE_SNV_INDEL_REFERENCE_WORKFLOW.md).

| # | Stage | Evidence produced | Status |
|---|---|---|---|
| V0 | Packaged installation on clean infrastructure | `../release/RELEASE_QUALIFICATION_2026-12-04.md` (24/24) | **Done** |
| V1 | Public resources downloaded with publisher checksums: Ensembl VEP 116 indexed cache, Ensembl GRCh38 FASTA, NCBI GRCh38 analysis set, ClinVar, GIAB HG002 v4.2.1 | Download manifest + checksums | In progress |
| V2 | Validation truth set: ClinVar germline SNV/indel classified by ClinGen expert panels or practice guidelines; 250 per class (P/LP/VUS/LB/B); seed 20261204 | `scripts/validation/build_germline_validation_set.sh`, `truth.tsv`, `SHA256SUMS` | In progress |
| V3 | Resource packs registered, staged, qualified and approved in SIRALOOM (two-person approval) | Resource registry + audit export | Pending |
| V4 | End-to-end run of the validation VCF: normalisation, VEP annotation (MANE/HGVS), gnomAD v4.1, ClinVar, ACMG/AMP evidence, review, report | Analysis provenance, report PDF | Pending |
| V5 | Annotation accuracy: VEP consequence and HGVS against ClinVar-provided HGVS for the truth variants | Concordance table | Pending |
| V6 | Classification concordance: SIRALOOM automated ACMG proposal vs expert class. Measured both with and without ClinVar-derived evidence, to avoid circularity. | Confusion matrix per class | Pending |
| V7 | Real-world VCF throughput: GIAB HG002 v4.2.1 restricted to the truth-set genes' regions | Runtime, completeness | Pending |
| V8 | Lab-transferable validation package | Protocol + scripts + results | Pending |

**Circularity control.** ClinVar assertions are in the truth set. Classification concordance (V6) is therefore reported separately:
1. with all evidence;
2. with ClinVar-derived evidence excluded (PP5/BP6 are retired by ClinGen SVI anyway).

**Not covered by this programme.** Secondary analysis (FASTQ → VCF) is out of product scope for the first release. Clinical validity for a specific laboratory assay is always the deploying laboratory's responsibility.
