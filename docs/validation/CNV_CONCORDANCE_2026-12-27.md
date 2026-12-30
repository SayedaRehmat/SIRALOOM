# Copy-number points compared with ClinVar, 27 December 2026

**This is a plausibility check, not a clinical validation.** It compares what the program proposes by itself with the
classes laboratories gave in ClinVar. Points for published cases, predictors of haploinsufficiency and the family are
entered by a person and are missing here, so many pathogenic variants stay "uncertain" on purpose.

Data: ClinVar variant summary of 27 December 2026; MANE 1.5; ClinGen gene and region lists of 27 December 2026;
gnomAD-SV 4.1. Included: losses and gains of 1,000 bases or more on GRCh38 with assertion criteria, without conflict: 8,615.
Script: `scripts/validation/cnv_concordance.py`.

| ClinVar | Proposed: pathogenic or likely pathogenic | Uncertain | Benign or likely benign |
|---|---|---|---|
| Pathogenic or likely pathogenic (5,564) | 2,481 (45 %) | 3,079 | **4** |
| Uncertain (2,773) | 42 | 2,717 | 14 |
| Benign or likely benign (278) | **3** | 230 | 45 |

## What it means

- The program rarely contradicts a laboratory outright: 4 of 5,564 and 3 of 278.
- **More than half of the pathogenic variants need points from a person.** 1,862 of the 3,079 touch no gene or region that
  ClinGen lists as established (most are in genes of recessive diseases); 878 change part of one gene; 339 cover part
  of a known region.
- Few benign variants are recognized: only common variation and ClinGen's benign regions give negative points.
- ClinVar is not independent: laboratories used the same ClinGen lists. Only 197 records have an expert panel or several
  laboratories in agreement; 103 of 188 pathogenic ones among them are proposed as pathogenic, none as benign.

## The contradictions

- Pathogenic, proposed benign: one is common in gnomAD (1q31.3, *CFHR3/CFHR1*), three lie in regions ClinGen lists as
  benign for this kind of change (gain of 15q11.2 and of Xp22.31, loss at 17q21).
- Benign, proposed pathogenic: two contain more than 35 genes (0.90 by the number of genes alone; 8p23.1, 11q11), one is the
  17q21.31 polymorphism next to *KANSL1*.

## What this check changed

The first run proposed "benign" for 11 pathogenic variants. Frequent changes in genes known for disease (for example
*STRC*, whose loss on both copies causes deafness, and *PRSS1*) are therefore no longer counted as harmless; a person
decides. In a genome this adds about nine calls to the list (estimated from the gnomAD frequencies).

## Still needed before clinical use

A comparison with patients whose copy-number result is known, with the laboratory's own caller, and with a geneticist
who enters the missing points. See `docs/product/COPY_NUMBER.md`.
