# The mitochondria, checked against 602 mothers

`scripts/validation/mito_mothers.py`, 28 December 2026.

**Files:** the public DRAGEN 4.4.7 re-analysis of the 1000 Genomes Project, chrM taken out of the small-variant file of 1,815
people: every member of the 602 whole families (`PUBLIC_GENOMES_2026-12-28.md`). **Truth:** the mothers. The mitochondria
come from the mother alone, so **every variant a child carries must be in the mother**, unless the level moved on the way
(the bottleneck, which is biology) or the call is wrong.

**No population source for chrM (gnomAD) was installed for this measurement**, which is the harder case. The level floor is
SIRALOOM's own default, 10%.

## Result

### Variants that all copies carry (homoplasmic)

| | Number | Per child |
|---|---|---|
| Variants in the children | 24,931 | 41.4 |
| **In the mother** | **24,895 (99.9%)** | 41.3 |
| Not in the mother | 36 (0.14%) | 0.06 |
| Of those, in the father | 4 | |

**This is the best number in all nine analyses.** 999 of every 1,000 variants that all copies carry are where the biology
says they must be. The reading of chrM at full level can be trusted.

### Variants that only some copies carry (heteroplasmic)

| | Number | Per child |
|---|---|---|
| Variants in the children | 2,240 | 3.7 |
| In the mother | 827 (36.9%) | 1.4 |
| Not in the mother | 1,413 (63.1%) | 2.35 |
| Of those, in the father | 48 | |

**This looks bad and is mostly not.** A level can fall from the mother's egg to nothing in the child, and rise the same way:
that is the bottleneck, and it is why a mother with a small amount can have a badly ill child. But some of these are noise,
and the level says which.

| Level in the child | Variants not in the mother |
|---|---|
| 1% to 5% | 728 |
| 5% to 10% | 313 |
| 10% to 20% | 182 |
| 20% and above | 190 |

**1,041 of the 1,413 — three quarters — are below 10%, which is exactly where SIRALOOM's default floor stands.** With the
floor in place only 372 remain, 0.62 per child. **The floor is doing its job, and a laboratory that lowers it will read many
variants the mother does not have.**

### What a person sees

| | Number | Per child |
|---|---|---|
| Variants SIRALOOM puts in front of a person | 8,571 | 14.2 |
| Of those, not in the mother | 234 | 0.39 |

### How much the level moves between mother and child

On the 25,722 variants both carry: median difference **0.02%**, largest **97.0%**, **more than ten points in 446**.

**A level cannot be predicted from the mother.** In 446 of these families it moved by more than ten points, and in one case
by 97 — from almost nothing to almost everything, or the other way. **A report must give the child's own level, never the
mother's.**

### What the reader left out of the files

Nothing was left out.

## What this says to a laboratory

1. **Trust a full-level variant.** 99.9% agree with the mother.
2. **Keep the level floor at 10% or higher** until you have measured your own caller. Three quarters of the variants the
   mother does not have sit below it.
3. **Report the child's own level.** It moves by more than ten points in nearly one family of seventy.
4. **A variant in the father and not in the mother is a warning**, not a finding: 52 of them here. It means an old
   mitochondrial copy inside the nuclear genome, or a mixed-up sample. Look at the sample, not at the patient.
5. Run `scripts/validation/mito_mothers.py` on your own mother-and-child pairs and write these numbers down.

## What a laboratory must still do

1. Patients with a known mitochondrial disease variant, confirmed by another method, with the level measured: at least five,
   among them one below 20%.
2. A dilution series (a known variant mixed at 50%, 20%, 10%, 5%, 2%) to find your own limit of detection, which is what
   sets the floor above.
3. 10 samples with no finding, to count how much a person reads for nothing.
4. A written rule for what a report says about a level near the floor.
