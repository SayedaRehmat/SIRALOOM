# The repeats, checked against 100 families

`scripts/validation/repeat_concordance.py`, 28 December 2026.

**Files:** the public DRAGEN 4.4.7 re-analysis of the 1000 Genomes Project. The repeat results of 298 people were fetched,
every member of 100 whole families, and only the 50 places SIRALOOM looks at (`PUBLIC_GENOMES_2026-12-28.md`).
**Truth:** the families. A child takes one repeat from each parent, so each of its two lengths must look like one of theirs.

A repeat grows and shrinks as it passes from parent to child, so the check allows a tenth of the length, and at least two
units. What it finds is a length that can come from neither parent.

## Result

Every file was read; **47 of the 50 places** have a result in each. **4,477 of 4,600 lengths fit the family (97.3%).**

Of the 123 that do not, **93 hold at least one length that the caller estimated instead of counting**, and 30 were counted
from end to end.

| Gene | Fits the family | Does not fit, a length estimated | Does not fit, every length counted | No result for one of the three |
|---|---|---|---|---|
| AR | 98 | 1 | 1 | 0 |
| BEAN1 | 91 | 9 | 0 | 0 |
| C9orf72 | 99 | 1 | 0 | 0 |
| CNBP | 96 | 0 | 4 | 0 |
| DAB1 | 90 | 10 | 0 | 0 |
| FMR1 | 99 | 1 | 0 | 0 |
| MARCHF6 | 99 | 1 | 0 | 0 |
| NOTCH2NLC | 91 | 3 | 6 | 0 |
| NUTM2B-AS1 | 84 | 5 | 11 | 0 |
| RFC1 | 62 | 38 | 0 | 0 |
| SAMD12 | 91 | 7 | 2 | 0 |
| STARD7 | 88 | 12 | 0 | 0 |
| TBP | 94 | 0 | 6 | 0 |
| TCF4 | 95 | 5 | 0 | 0 |

Genes where every family fits and nothing is missing: ****32** (ABCD3, AFF2, ARX, ATN1, ATXN1, ATXN10, ATXN2, ATXN3, ATXN7, ATXN8OS, CACNA1A, CBL, CSTB, DMPK, FOXL2, FXN, GIPC1, GLS, HOXD13, HTT, JPH3, LRP12, NOP56, PABPN1, PHOX2B, PPP2R2B, PRDM12, RILPL1, RUNX2, THAP11, ZFHX3, ZIC2)**

### The first of the lengths that do not fit

| Child | Gene | Parents | Child |
|---|---|---|---|
| HG00405 | RFC1 | father 10/46 (estimated), mother 10/12 | child 12/52 (estimated) |
| HG00408 | TBP | father 35/35, mother 35/35 | child 30/35 |
| HG00420 | STARD7 | father 13/21, mother 11/21 | child 21/60 (estimated) |
| HG00423 | RFC1 | father 51/51 (estimated), mother 8/39 (estimated) | child 70/70 (estimated) |
| HG00429 | RFC1 | father 41/41 (estimated), mother 10/58 (estimated) | child 10/48 (estimated) |
| HG00438 | FMR1 | father 29, mother 29/49 (estimated) | child 29/55 (estimated) |
| HG00447 | NOTCH2NLC | father 0/0 (estimated), mother 15/19 | child 19/19 |
| HG00447 | RFC1 | father 10/10, mother 11/47 (estimated) | child 10/68 (estimated) |
| HG00453 | RFC1 | father 10/11, mother 10/57 (estimated) | child 11/64 (estimated) |
| HG00459 | RFC1 | father 38/38 (estimated), mother 11/12 | child 12/47 (estimated) |
| HG00459 | SAMD12 | father 13/201 (estimated), mother 13/13 | child 15/258 (estimated) |
| HG00465 | NOTCH2NLC | father 0/0 (estimated), mother 13/30 | child 13/13 |

## What this says

**A short read cannot count a long repeat.** When the repeat is longer than a read, the caller estimates its length from the
reads around it; that estimate can differ by far more than a tenth. This is where almost every difference lies:

* **RFC1 is the worst by a long way: 38 of 100 families do not fit, every one of them estimated.** Its expansion is also a
  different motif (AAGGG instead of AAAAG), which a count of length cannot see at all. SIRALOOM says so: in these 298 people
  it called RFC1 "a long repeat, but the file does not say whether it has the motif that causes the disease" 41 times, and
  asked for repeat-primed PCR or long reads.
* **DAB1, STARD7, BEAN1, SAMD12, NOTCH2NLC and NUTM2B-AS1** come next. All of them are long repeats with changing motifs.
* **32 of the 47 genes fit in every family**, among them the ones a clinic asks for most: HTT, DMPK, FXN, ATXN1, ATXN2,
  ATXN3, ATXN7, ATN1, CACNA1A, PPP2R2B, JPH3 and ATXN10.

**SIRALOOM does not hide the estimate.** A length the caller did not count becomes "uncertain size" or "the motif is not
known" instead of a plain result, and the sentence asks for a second method. In these 298 people it proposed only 0.11
findings per person for a human to decide.

**For a laboratory this gives a clear line:** offer the 32 genes that fit everywhere, and for RFC1 and the other long,
motif-changing repeats either offer them only with a confirming method (repeat-primed PCR, or long reads), or leave them out
of the panel. Write that decision in the validation file.

## What a laboratory must still do

1. Run this script over **your own trios**. Nothing needs to be bought, and it measures your machine and your caller.
2. Buy reference material with repeat counts measured by PCR: fragile X (normal, intermediate, premutation, full), Huntington
   disease (normal, reduced penetrance, expanded), myotonic dystrophy, and Friedreich ataxia.
3. Compare them with `--known`, a table of sample, gene and repeats.
4. Decide which long repeats your laboratory reports at all, and with which second method.
