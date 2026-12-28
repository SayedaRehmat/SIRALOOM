# The rearrangements, checked against 30 families

`scripts/validation/rearrangement_trios.py`, 28 December 2026.

**Files:** the public DRAGEN 4.4.7 re-analysis of the 1000 Genomes Project, the structural-variant file of 90 people: every
member of 30 whole families (`PUBLIC_GENOMES_2026-12-28.md`). **Truth:** the families. A rearrangement is nearly always
inherited; a brand-new one is rare. **A call that is in the child and in neither parent is, in nearly every case, not real.**

Two calls count as the same rearrangement when both breaks lie within 500 bases, or within the caller's own uncertainty.

## Result

| | Number | Per child |
|---|---|---|
| Calls of the caller in the children | 21,330 | 711 |
| Of them found in a parent | 14,642 (68.6%) | 488 |
| **In neither parent** | **6,688 (31.4%)** | **223** |
| Calls SIRALOOM puts in front of a person | 232 | 7.7 |
| **Of those, in neither parent** | **110 (47%)** | **3.7** |

| Kind | In a parent | In neither parent | Put to a person | Put to a person, in neither parent |
|---|---|---|---|---|
| INVERSION | 907 | 120 | 45 | 8 |
| INVERSION_JUNCTION | 12682 | 5448 | 27 | 13 |
| TRANSLOCATION | 1053 | 1120 | 160 | 89 |

## What this says

**This is the weakest of the nine analyses, and the numbers say why.**

* The caller makes **711 calls per person**, and **a third of them are in neither parent**. Most are inversion junctions:
  single breaks that no second break confirms.
* SIRALOOM already throws away most of that: the reader leaves out everything that is a small variant, a loss or a gain, or
  filtered by the caller, and the lane shows nothing for a translocation that breaks no gene unless a population source is
  installed. What reaches a person is **7.7 calls per child, not 711**.
* **But about half of those 7.7 are still in neither parent.** For translocations it is worse: 89 of 160. **A laboratory
  must treat a single translocation call as a question, never as a result.**

**What to do with this, in order:**

1. **Install a population source (gnomAD-SV).** Without it the lane cannot tell a common artefact from a rare real break.
   This measurement was made without one.
2. **Confirm every rearrangement that would go in a report** with a second method: karyotype, FISH, or long reads.
3. **Run this check on your own trios** and write the two numbers — calls per child, and the share in neither parent — in
   your validation file. They are the honest measure of your caller, not of SIRALOOM.
4. Decide whether your laboratory reports single-junction inversions at all.

### What the reader left out of the files (all 90 people together)

* SEQUENCE_VARIANT: 4178339
* FILTERED_BY_THE_CALLER: 254464
* LOSS_OR_GAIN_AS_BREAKENDS: 253758
* LOSS_OR_GAIN: 37604
* OUTSIDE_PRIMARY_CHROMOSOMES: 4

**A call that is in no parent is not proof of a mistake.** It can be new in the child, or the parents' reads can have missed
it. What the number gives is an upper limit for the trust a single call deserves — and for translocations that limit is low.

## What a laboratory must still do

1. Patients whose rearrangement is known from a karyotype or FISH: at least five, with different kinds (a balanced
   translocation, an inversion, an insertion), from your own archive.
2. The same samples run through your caller, so the comparison is of your pipeline and not of someone else's.
3. A written rule for what a report says when a rearrangement cannot be confirmed.
