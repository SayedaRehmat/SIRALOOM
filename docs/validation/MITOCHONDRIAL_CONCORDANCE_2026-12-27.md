# Mitochondrial variants compared with gnomAD and ClinVar, 27 December 2026

**This is a plausibility check, not a clinical validation.** Data: gnomAD 3.1 chrM (18,164 variants, 56,434 people); the
mitochondrial part of ClinVar's VCF as published on that day (3,136 records). Script: `scripts/validation/mito_concordance.py`.

## Names and effects

- The reading frame, start and stop of all 13 proteins give exactly the protein sequences of GenBank NC_012920.1.
- Effects of the 18,164 gnomAD variants compared with Ensembl VEP: all missense and silent changes that VEP gives have the same protein name. Differences:
  start codons changed to another start codon (VEP: start lost; here: a person looks at it), names of insertions, and genes that VEP leaves out
  where two genes overlap.
- HGVS names of ClinVar: 3,128 of 3,135 identical. The other seven are the same variants, written as inversion or repeat in ClinVar.

## What is shown and proposed, without the knowledge of ClinVar

Records with assertion criteria and without conflict, each treated as present in all copies:

| ClinVar | Shown to a person | Not shown: common | silent | outside genes | Proposed benign or likely benign |
|---|---|---|---|---|---|
| Pathogenic or likely pathogenic (139) | 138 | 0 | 0 | 1 | **0** |
| Uncertain (1,241) | 1,220 | 2 | 16 | 2 | 1 |
| Benign or likely benign (1,613) | 1,181 | 296 | 136 | 0 | 244 |

- The one disease-causing record outside the genes is m.15C>T. In an analysis it is shown, because ClinVar lists it.
- **No disease-causing variant gets its class from the program**: all 139 stay uncertain until a person enters patients, family and functional
  studies. The rules of 2020 ask for these.
- The check changed one rule: m.7445A>G keeps the stop of MT-CO1 and causes deafness. Such changes are no longer treated as silent.

## Still needed before clinical use

Samples with known variants and levels, measured by another method, for each tissue and with the laboratory's own caller, including negative
samples and low levels. No file of a real patient has been used.
