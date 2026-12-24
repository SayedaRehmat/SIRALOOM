# Which disease-causing variants reach the reviewer without help from ClinVar

A variant that ClinVar lists as disease-causing is always a candidate. This check asks the harder question: would the same
variant be a candidate if nobody had described it yet?

- Source: NCBI's ClinVar VCF of 21 December 2026, pathogenic or likely pathogenic, two stars or more (102,000 variants).
- Sample: up to 260 variants of each kind, 3,212 in total, chosen at random (seed 7); fewer where ClinVar has fewer.
- Consequences and splicing scores: Ensembl's public VEP service, read by SIRALOOM's own transcript and candidate rules.
- 24 December 2026. ClinVar's own class was not used.

| Kind of variant | Tested | Missed before | Missed now |
|---|---|---|---|
| Stop, frameshift, splice site, start, missense, inframe, stop lost | 2,061 | 1 | 0 |
| Silent (synonymous) | 260 | 83 | 10 |
| Intron | 260 | 45 | 8 |
| RNA genes, mitochondrial, promoters and other | 513 | 121 | 72 (29 of them mitochondrial) |
| Untranslated regions (5' and 3' UTR) | 118 | 69 | 66 |

"Missed now" assumes that the laboratory has a splicing predictor installed; without one, silent and intron variants stay
as in "missed before". Mitochondrial variants are outside the product's scope and counted as missed. A laboratory can add the
untranslated regions in Settings. Whatever stays is named in the limitations of every report.
