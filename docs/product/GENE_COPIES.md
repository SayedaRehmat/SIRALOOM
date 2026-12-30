# Duplicated genes: SMN1, alpha-globin, CYP21A2, GBA1, PMS2

Status: research preview, **turned off** in every installation. Not part of the 1.0.0 package.

These genes have a near copy in the genome: SMN1 and SMN2, HBA1 and HBA2, CYP21A2 and CYP21A1P, GBA1 and GBAP1, PMS2 and PMS2CL. Ordinary
callers cannot tell the two apart. They need a caller of their own or a laboratory method. **SIRALOOM does not count or sort the reads. It
reads that result and says what it means.**

| Gene | Disease | DRAGEN | Paraphase | Others | Typed in |
|---|---|---|---|---|---|
| SMN1 | spinal muscular atrophy | yes | yes | SMNCopyNumberCaller | yes |
| HBA1/HBA2 | alpha-thalassemia | yes | yes | | yes |
| CYP21A2 | congenital adrenal hyperplasia | yes | common changes only | | yes |
| GBA1 | Gaucher disease; risk of Parkinson disease | yes | no | Gauchian | yes |
| PMS2 | Lynch syndrome | no | number of copies only | | yes |

## What it does

1. Takes a result into the case:
   - DRAGEN `<sample>.targeted.json` (as documented for versions 4.3 to 4.5),
   - SMNCopyNumberCaller, `.tsv` or `.json`,
   - Paraphase, `<sample>.paraphase.json`,
   - Gauchian, `.tsv`,
   - or typed in by a person, for example from MLPA or gap-PCR.
2. **Reads only the genes that a person chose as ordered.** One file can hold results nobody asked for, such as a risk of Parkinson disease or cancer.
   Refuses a file of another sample. If the file does not name its sample, a person must confirm it.
3. Says what the result means, in fixed sentences from the publications below. A value that is missing or marked as doubtful stays unknown.
4. Proposes a class for each changed chromosome. The reviewer can choose another class with a basis. A person approves it.
5. Prints the result in the report, **also when it is normal**. If people decide not to report anything found in a gene, for example a
   carrier result nobody asked for, the result of that gene is left out of the report.

The report can hold this analysis alone or together with the other analyses of the case.

## Turning it on

1. Compare your own caller or method with samples of known result (for SMN1: 0, 1, 2 and 3 copies; for alpha-globin: the deletions of your region).
2. The laboratory director turns it on: Settings, Interpretation, Duplicated gene interpretation.
3. In a case: Analysis, "Add a result for SMN1, alpha-globin, CYP21A2, GBA1 or PMS2".

The license must include the module `germline-gene-copy-interpretation`. No reference data has to be installed.

## Choices a medical geneticist must approve

| Choice | Now | From |
|---|---|---|
| SMN1: 0 copies / 1 copy | cause of SMA / carrier; both proposed as pathogenic | Milligan 2022 |
| SMN1: 2 copies with c.\*3+80T>G or c.\*211_\*212del | uncertain, "higher risk of being a carrier" | Milligan 2022 |
| The same, predicted by DRAGEN 4.5 without these variants | uncertain, no risk is given | SIRALOOM |
| SMN1: 2 or more copies otherwise | not a carrier by copies; the remaining risk is printed as a range over all origins | Milligan 2022, Table 1 |
| Expected SMA type by SMN2 copies and c.859G>C | printed only when SMN1 is 0, with a warning | Milligan 2022 |
| −α20.5 | no working gene on that chromosome | Harteveld and Higgs 2010 |
| Changes that are not deletions | the list of Table 1 is proposed as pathogenic, without its two combined changes; everything else is uncertain | Harteveld and Higgs 2010 |
| Two alpha-globin genes missing or changed, one of them not by a deletion | "needs clarification", no disease is named | SIRALOOM |
| ααα | uncertain; harmless alone, with a note to look at HBB | SIRALOOM |
| CYP21A2: class and form of each variant | the list of the EMQN guideline (328 variants); a variant that is not in it is uncertain | Baumgartner-Parzer 2020 |
| CYP21A2: changed on both chromosomes | disease; the milder change decides the form (salt-wasting, simple virilizing, non-classic) | Baumgartner-Parzer 2020 |
| CYP21A2: c.955C>T with more than four copies of gene and pseudogene | uncertain, until its chromosome is known | Baumgartner-Parzer 2020; the limit of four: SIRALOOM |
| GBA1: c.1226A>G mild; c.1448T>C and the fusions RecNciI, RecTL, c.1263del severe | pathogenic | Parlar 2023, Toffoli 2022 |
| GBA1: c.1342G>C (D448H) | likely pathogenic | Toffoli 2022; class: SIRALOOM |
| GBA1: c.1093G>A and c.1223C>T | uncertain; "does not cause Gaucher disease, raises the risk of Parkinson disease a little" | Parlar 2023 |
| GBA1: every other change | uncertain, look it up in ClinVar | SIRALOOM |
| PMS2: one or no copy of its end | likely pathogenic, confirm it with a second method | SIRALOOM |
| Two harmful changes, chromosomes not known | "test the parents", no disease is named | SIRALOOM |

Sources: Milligan et al. 2022, Genes 13:1657, [doi:10.3390/genes13091657](https://doi.org/10.3390/genes13091657) (PMID 36140824).
Harteveld and Higgs 2010, Orphanet J Rare Dis 5:13, [doi:10.1186/1750-1172-5-13](https://doi.org/10.1186/1750-1172-5-13) (PMID 20507641).

Baumgartner-Parzer et al. 2020, Eur J Hum Genet 28:1341, [doi:10.1038/s41431-020-0653-5](https://doi.org/10.1038/s41431-020-0653-5) (PMID 32616876),
CC BY 4.0; its tables 5 and 6 are in `backend/app/gene_copies/cyp21a2.json` (made by `scripts/build_cyp21a2_variants.py`).
Parlar et al. 2023, [PMID 36598340](https://pubmed.ncbi.nlm.nih.gov/36598340/). Toffoli et al. 2022, Commun Biol 5:670, PMID 35794204. Gould et al. 2018, PMID 30268105.

## Checked against 602 families

[`GENE_COPIES_TRIOS_2026-12-28.md`](../validation/GENE_COPIES_TRIOS_2026-12-28.md): in the public DRAGEN files of 602 whole
families, **2,399 of 2,400 copy numbers fit what the parents carry**. The one that does not had the weakest call of all 3,202
samples, which is why a laboratory must set a quality floor of its own.

## Limits

- Tried with 3,202 public genomes of the DRAGEN re-analysis ([`PUBLIC_GENOMES_2026-12-28.md`](../validation/PUBLIC_GENOMES_2026-12-28.md)): all read; SMN1, alpha-globin, CYP21A2 and GBA1 are as frequent as
  published. No patient with a known result was tried, and PMS2 was not in these files.

- **Not tried with a file of a real patient.** The files in the tests follow the documentation of the three programs.
- About 5 % of patients with SMA have one lost copy and a small variant in the other. That variant is not part of this result. With one
  copy the page says so; it is not linked automatically with an SNV/indel finding.
- The files do not say on which chromosome a change of HBA1 or HBA2 lies, and whether it is in HBA1 or HBA2.
- Paraphase does not see deletions of both alpha-globin genes in targeted data. The page says so.
- Rare deletions, deletions of the regulatory region (MCS-R2) and beta-thalassemia are not part of this result.
- The remaining risk by origin is not chosen for the patient; the report gives the range.
- Results of these genes are left out of the ClinVar submission file.
- Relatives' results are not compared automatically.
- CYP21A2: large deletions that reach into TNXB (CAH-X syndrome) are not pointed out. Paraphase's file names only the ten common changes.
- GBA1: fusions that Paraphase reports are not read; type them in. Variants that Gauchian lists as "other" are shown, not interpreted.
- PMS2: small variants of exons 11 to 15 are not read from a file. In the SNV/indel analysis the page warns that these positions exist twice. In
  one study, 69 of 74 harmful variants that short reads found there were not in PMS2 but in the pseudogene
  ([PMC11217311](https://pmc.ncbi.nlm.nih.gov/articles/PMC11217311/)). Confirm them by long-range PCR.
- Other genes with a near copy (for example *STRC, NCF1, CFH, OTOA*) are not read.

## The limits this analysis uses

Every number in this analysis that decides something about a patient is listed in [docs/validation/LIMITS_AND_THEIR_STANDARDS.md](../validation/LIMITS_AND_THEIR_STANDARDS.md), with the published standard behind it and whether the standard fixes the value or leaves it to the laboratory. A value marked as SIRALOOM's default is **not** a validation of your laboratory.
