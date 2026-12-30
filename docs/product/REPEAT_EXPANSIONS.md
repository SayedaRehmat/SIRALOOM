# Repeat expansions

Status: research preview, **turned off** in every installation. Not part of the 1.0.0 package.

## What it does

1. Reads the VCF of a repeat caller on GRCh38: ExpansionHunter, DRAGEN (the same format), or TRGT for long reads.
   **SIRALOOM does not measure repeats.**
2. Finds the call for each of 50 disease loci by position and motif (for example HTT, FMR1, FXN, C9orf72, DMPK, CNBP, the ataxia genes).
3. Compares the length, with its margin, with the ranges of [STRchive](https://strchive.org).
4. Proposes a class for a length beyond the normal range. The reviewer can choose another class with a basis. A person approves it.
5. The report names the loci with normal length, those without a reliable result and those not in the file.

The report can hold this analysis alone or together with the other analyses of the case.

## What nobody asked for

Many of these diseases begin in adults and cannot be cured. Therefore:

- **With a gene panel only its genes are read.** Of the others, only their number is kept.
- For diseases that usually begin in adults, the review page asks for the consent of the patient.
- A finding that people decide not to report, and a length between normal and disease, are counted in the report without the name of the gene.
- The case history has numbers only, no genes.

Use a panel for every case in which not all 50 loci were ordered.

## Turning it on

1. Compare your own caller with samples whose length was measured by PCR or Southern blot, for each locus you want to report.
2. The laboratory director turns it on: Settings, Interpretation, Repeat expansion interpretation.
3. Add the VCF of the repeat caller to the case and choose "Repeat expansions" under "What is analyzed".

The license must include the module `germline-repeat-expansion-interpretation`. No reference data has to be installed.

## Choices a medical geneticist must approve

| Choice | Now | From |
|---|---|---|
| Normal range and disease range | STRchive of 2026-12-27, loci with moderate, strong or definitive evidence | Hiatt 2025 |
| FMR1 55 to 200 | premutation, proposed as likely pathogenic | notes of STRchive |
| HTT 36 to 39 | likely pathogenic, "only some people become ill" | notes of STRchive; class: SIRALOOM |
| ATXN2 33-34, ATXN3 45-59, ATXN7 34-36, TBP 41-48, PPP2R2B 40-49, FGF14 250-319, C9orf72 31-60, PHOX2B 24-25 | uncertain, "only some become ill, or the limit is not settled" | notes of STRchive; class: SIRALOOM |
| ATXN8OS, TCF4, RUNX2 in the disease range | likely pathogenic, "healthy people can have this too" | notes of STRchive; class: SIRALOOM |
| Other lengths in the disease range | pathogenic, when the whole margin lies in the range | SIRALOOM |
| Longer than normal, but the margin or the reads do not settle it | uncertain | SIRALOOM |
| Normal, but the margin reaches the disease range | no reliable result, named in the report | SIRALOOM |
| Alanine repeats (GCN) that the reads do not span | no reliable result | SIRALOOM, after the look at gnomAD |
| One expanded allele of a recessive or X-linked gene | carrier, the allele is proposed as pathogenic | SIRALOOM |

Other lists draw some limits differently: the one of Stranger, made mostly from GeneReviews, starts the disease range of FXN at 51 (here 56), of FGF14 at 250 (320) and of ATXN8OS at 80 (71).

Source: Hiatt et al. 2025, Genome Med 17:29, [doi:10.1186/s13073-025-01454-4](https://doi.org/10.1186/s13073-025-01454-4) (PMID 40140942), data under
CC BY 4.0. SIRALOOM keeps a part of the fields (`backend/app/repeats/loci.json`, made by `scripts/build_repeat_loci.py`).

## Checked against 100 families

[`REPEATS_TRIOS_2026-12-28.md`](../validation/REPEATS_TRIOS_2026-12-28.md): in the public DRAGEN files of 100 whole families,
**4,477 of 4,600 repeat lengths fit what the parents carry**. 93 of the 123 that do not hold a length the caller estimated
instead of counting, and **RFC1 alone accounts for 38**. 32 of the 47 genes fit in every family, HTT, DMPK, FXN and the
ataxias among them.

## Limits

- Tried with 51 public genomes of the DRAGEN re-analysis of the 1000 Genomes Project ([`PUBLIC_GENOMES_2026-12-28.md`](../validation/PUBLIC_GENOMES_2026-12-28.md)): all files read, 0.16 lengths to decide on
  per person. No patient with a known expansion was tried.

- **Not tried with a file of a patient with a known expansion.** How often a person must decide was counted with
  19,241 people of gnomAD: [`REPEAT_POPULATION_2026-12-27.md`](../validation/REPEAT_POPULATION_2026-12-27.md).
- Short reads often give no reliable length, for example for FMR1. **Fragile X is not excluded by a genome with short reads.**
- Interruptions (for example AGG in FMR1, CAT in ATXN1), methylation and mosaic expansions are not read.
- RFC1, BEAN1, DAB1, MARCHF6, SAMD12, STARD7: the motif decides. ExpansionHunter usually does not name it; then the page says "motif unknown".
- PABPN1 with 11 repeats on both alleles is not pointed out. Diseases by a missing repeat (MIR7-2, COMP), XYLT1, and long units such as
  MUC1 are not read.
- An expansion of FXN on one allele is not linked automatically with a small variant on the other.
- A length measured by PCR cannot be entered as a result. Write it in the confirmation and in the interpretation.
- Relatives' lengths are not compared automatically. These findings are left out of the ClinVar submission file.

## The limits this analysis uses

Every number in this analysis that decides something about a patient is listed in [docs/validation/LIMITS_AND_THEIR_STANDARDS.md](../validation/LIMITS_AND_THEIR_STANDARDS.md), with the published standard behind it and whether the standard fixes the value or leaves it to the laboratory. A value marked as SIRALOOM's default is **not** a validation of your laboratory.
