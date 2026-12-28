# Genes and medicines (pharmacogenomics, HLA)

Status: research preview, **turned off** in every installation. Not part of the 1.0.0 package.

Some genes change how a medicine works, and some HLA alleles bring a risk of severe reactions of the skin or the immune system. This analysis is not
about finding a disease. It stores no variant and proposes no ACMG class.

**SIRALOOM does not call star alleles or HLA types.** It reads the genotypes of a caller or a laboratory method, looks up what CPIC says, and quotes it.

| Source | Names the sample |
|---|---|
| DRAGEN `targeted.json`: star-allele caller, CYP2D6 and CYP2B6 callers, HLA | yes |
| DRAGEN `.hla.tsv` (format since 4.4) | no, a person confirms it |
| PharmCAT, table of calls (`.report.tsv`, option `-reporterCallsOnlyTsv`) | only with several samples |
| Table of gene and genotype (PharmCAT's format for outside calls) | no |
| Typed in | |

Genes: CYP2C19, CYP2D6, CYP2C9, CYP2B6, CYP3A5, DPYD, TPMT, NUDT15, UGT1A1, SLCO1B1, ABCG2, NAT2, G6PD, MT-RNR1, RYR1, CACNA1S; for warfarin VKORC1 and
CYP4F2; HLA-A\*31:01, HLA-B\*15:02, HLA-B\*57:01, HLA-B\*58:01.

## What it does

1. **Reads only the genes that a person chose as ordered.** RYR1, G6PD or MT-RNR1 can show something nobody asked about.
2. Takes the function of each allele from CPIC and works out the phenotype, for example "poor metabolizer".
3. Lists the medicines with special advice, with the text of CPIC **word for word, in English**, its strength, and the guideline.
4. **A doubtful result never leads to "use the usual dose".** When places could not be read, when several genotypes are possible, when an allele is not
   in CPIC's list, or when the caller names another phenotype, the medicines are named under "no advice". A warning stays.
5. When the advice for a medicine also depends on a gene that was not ordered, that gene is named.
6. The report says "do not stop or change a medicine without the doctor who prescribed it". A person signs it; that is the decision.

## Turning it on

1. Validate your own caller or method with samples of known genotype, for example the GeT-RM samples.
2. The laboratory director turns it on: Settings, Interpretation, Pharmacogenomic interpretation.
3. In a case: Analysis, "Add a result for genes and medicines".

The license must include the module `germline-pharmacogenomic-interpretation`.

## The data

`backend/app/pharmacogenomics/cpic.json`, made by `scripts/build_cpic.py` from the CPIC database on 27 December 2026. The report prints this date.
**It must be made again for each release:** advice changes, and old advice can harm.

CPIC dedicates its content to the public domain (CC0 1.0). Its [license page](https://github.com/cpicpgx/cpic-data/blob/master/LICENSE.md) adds that the
database is "also bound by" the data usage policy of ClinPGx, which uses CC BY-SA 4.0. **Ask ClinPGx in writing before a release is sold.** CPIC® and its
logo must not be used in advertising without permission.

## Choices a clinical pharmacist or pharmacologist must approve

| Choice | Now | From |
|---|---|---|
| Function, phenotype, advice, strength | unchanged | CPIC |
| "Usual advice" | the text is the same as for the usual result of the gene | SIRALOOM |
| Usual result of CYP3A5 | poor metabolizer, because CPIC gives the usual dose of tacrolimus to it | CPIC's texts; choice: SIRALOOM |
| CYP2D6 with several copies that CPIC does not list | the values of the copies are added | rule of CPIC, applied by SIRALOOM |
| HLA | two fields decide (`*57:01`); `*57` alone and alleles ending in Q are not a result; alleles ending in N do not count | SIRALOOM |
| G6PD | one allele in men, two in women; other combinations are not a result | SIRALOOM |
| Warfarin | genotypes are shown, no dose is calculated | CPIC gives an algorithm |

## Checks

- **CPIC lists 107,412 pairs of alleles for the 16 genes with a phenotype. The program gives the same phenotype for all of them**
  (`scripts/validation/cpic_phenotypes.py`, 27 December 2026).
- This checks the lookup, not a caller and not a patient. **No file of a real patient was tried**; the files in the tests follow the documentation of
  DRAGEN and PharmCAT.

## On 3,202 public genomes

[`PUBLIC_GENOMES_2026-12-28.md`](../validation/PUBLIC_GENOMES_2026-12-28.md): every file was read; 18 medicines with special advice per person. The four HLA alleles agree with a second
typing of the project in 10,251 of 10,272 answers. **NAT2 and UGT1A1 of DRAGEN are of little use** with CPIC's list: their allele names differ, or
two genotypes stay possible, so no advice is given for 2,853 and 1,220 people.

## Against the consensus genotypes of GeT-RM

[`PGX_GETRM_2026-12-28.md`](../validation/PGX_GETRM_2026-12-28.md): 208 cell lines whose genotypes several laboratories agreed on, read from the public DRAGEN files.
**848 of 876 answers about what a gene means for a medicine are the same**, and 877 of 1,022 genotypes. The differences come
from the older targeted assays seeing fewer variants, and from older allele names; none is a wrong reading of the file.
A deletion of exon 4 of *DPYD* that GeT-RM lists is not in the caller's file at all: **short reads do not see it.**

## Limits

- A rare allele that the method does not look for is reported as normal by the caller. For DPYD and NUDT15 this can be dangerous.
- Other medicines (some block CYP2D6 or CYP2C19), kidneys, liver, age, weight and pregnancy are not taken into account.
- After a transplant of bone marrow or liver, blood does not show the genes that count.
- NAT2 has an old and a new way to name its alleles; compare the list of your caller with the one of CPIC.
- CFTR (ivacaftor) and IFNL3 are left out. HLA types that belong to diseases (for example HLA-B27, celiac disease) are not interpreted, nor HLA for transplants.
- The advice of other bodies (DPWG, FDA) is not shown.
