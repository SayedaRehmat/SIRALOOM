# The duplicated genes, checked against 602 families

`scripts/validation/copy_number_trios.py`, 28 December 2026.

**Files:** the public DRAGEN 4.4.7 re-analysis of the 1000 Genomes Project; the star-allele file of each of 3,202 people
holds SMN1, SMN2, the alpha-globin genes, CYP21A2 and GBA1 (`PUBLIC_GENOMES_2026-12-28.md`). **Truth:** the families. A child
takes one chromosome from each parent, so its copy numbers must fit what the parents carry. 602 of the families have all
three members in the set.

This truth costs nothing and a laboratory already owns it: **every trio it has ever sequenced can be used again.**

## Result

| Gene | Fits the family | Does not fit | No result for one of the three |
|---|---|---|---|
| SMN1 | 594 | 0 | 8 |
| alpha-globin | 601 | 1 | 0 |
| CYP21A2 | 602 | 0 | 0 |
| GBA1 | 602 | 0 | 0 |

**2,399 of 2,400 results fit the family.**

### The one that does not

| Child | Alpha-globin of the father | of the mother | of the child |
|---|---|---|---|
| NA10836 | none on one chromosome, three on the other (`--/aaa4.2`) | two and two | two and two |

A child of such a father must carry either no alpha-globin gene or three on the chromosome it took from him; two is
impossible. The father's call is the **weakest in the whole set**: the caller gave it a quality of 16, where the middle of all
3,202 samples is 73. So the likely cause is the father's call, not the child's. 0.8% of all samples have a quality below 20.

**What this says for a laboratory: set a quality floor of your own.** SIRALOOM reads the caller's own "no call" and its
filter, but a number like this one passes the filter with a low quality. Decide with your own data where you stop trusting
it, and write that number in your validation file.

### The eight families without an SMN1 result

19 of the 3,202 files hold no number for SMN1 at all. SIRALOOM says "no result for SMN1" and gives no carrier risk, which is
the safe answer; a laboratory must repeat the test by another method (MLPA) for such a sample.

## How the check works

Each parent passes on one of its two chromosomes, so the child's number must be the sum of one number from each parent. The
script needs to know the most copies one chromosome can carry: 3 for SMN1 and for the alpha-globin genes, and 5 for CYP21A2
and GBA1, where the caller counts the gene together with its pseudogene in the same RCCX module. For the alpha-globin genes
the caller states each chromosome by itself, so there the check is sharper: each chromosome of the child must be a chromosome
of a parent.

**A family that does not fit is not proof that SIRALOOM is wrong.** The caller, the sample, or the recorded family can be at
fault; 1000 Genomes families are recorded, not proven. Each one belongs in the validation file with its reason.

## What a laboratory must still do

1. Run this script over **your own trios**, with your machine and your caller. Nothing needs to be bought.
2. Buy DNA with a known SMN1 result, confirmed by MLPA: one carrier (1 copy), one affected (0 copies), one with 3 copies and
   one with two copies on one chromosome (the "2+0" carrier that a copy count cannot see).
3. For alpha-globin, buy a known `-a3.7` carrier, an `--SEA` or `--MED` carrier, and an `aaa` sample.
4. For CYP21A2, buy samples with a known deletion, a known chimera, and c.955C>T with an extra copy.
5. GBA1 and PMS2 need samples typed by long reads or by a method that separates the gene from the pseudogene.
6. Decide the quality floor named above, and record who checks every "no result".
