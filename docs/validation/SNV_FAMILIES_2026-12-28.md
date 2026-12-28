# The three sample checks of the small-variant analysis, measured on 100 families

`scripts/validation/snv_families.py`, 28 December 2026.

**Files:** the public DRAGEN 4.4.7 re-analysis of the 1000 Genomes Project, chromosome 22 of 297 people: every member of
100 whole families (`PUBLIC_GENOMES_2026-12-28.md`).

SIRALOOM does not call small variants; it interprets them. How well it classifies is measured against truth sets and
ClinVar elsewhere. **This sheet measures something else: the three questions SIRALOOM asks of the file before any
interpretation, each with a limit written into the program.** A limit is only worth what it separates, so every family was
also measured with **an unrelated man in the father's place**.

## 1. Is this family really a family?

The Mendelian error rate, measured with `bcftools +mendelian2`, as the program itself runs it.

| | Median | Lowest | Highest |
|---|---|---|---|
| The real families | **0.45%** | 0.28% | 0.68% |
| With an unrelated man as the father | **6.77%** | 1.73% | 13.27% |

**The alarm in the program stands at 5%. It caught 97 of 100 exchanged fathers, and troubled none of the 100 real
families.**

**But it can be much better, and the numbers say exactly how.** The worst real family was 0.68%. The best-hidden stranger
was 1.73%. **Nothing lies between them.** A limit anywhere from 1% to 1.5% would have caught **all 100** exchanged fathers
and still cleared **all 100** real families.

**What a laboratory must do:** set its own limit (`laboratory_max_error_rate`) near **1%**, measured on its own trios, and
not rely on the 5% alarm, which is only the fallback when no limit is set. The three fathers it missed were not borderline
by chance: an unrelated man can share enough common variants to stay under 5%.

## 2. Is this one clean sample?

The allele-balance screen: heterozygous calls that fall outside 0.3-0.7, and homozygous-alternate calls below 0.9.

| | Median | Lowest | Highest | The limit in the program |
|---|---|---|---|---|
| Heterozygous outside 0.3-0.7 | 6.54% | 3.73% | 10.18% | **10%** |
| Homozygous-alternate below 0.9 | **5.91%** | 4.04% | 9.13% | **5%** |

**Warned about 257 of 297 samples** of 297 — **87%**.

**This is a defect, and it is in the shipped program.** These are 297 ordinary, uncontaminated public genomes. A warning
that fires on 87% of clean samples teaches a laboratory to ignore it, which is worse than having no warning at all.

**Why:** the limits were set from one genome called by DeepVariant, where 1.0% of homozygous-alternate calls fell below
0.9. With DRAGEN the middle of the range is **5.91%** — already above the limit. The limit is not wrong about
contamination; it is wrong about this caller.

**What must happen before this screen is used:** the laboratory measures its own clean samples, as here, and the limit is
set above their range — for DRAGEN that is about 12%, not 5%. The heterozygous limit of 10% is sound: only one sample of
297 came near it. **Until a person sets the limit, the warning must not be shown as a finding.** This is written as an open
failure (`FAILURE_MODES.md`, W2) and it is not for the software to decide alone.

## 3. Is this the same person?

The genotype fingerprint, as the program builds and compares it.

| The two files | Sites in both | Genotypes that agree | Called the same person |
|---|---|---|---|
| child and its own parent (200) | 79.3% | 73.0% | 0 |
| child and a stranger (100) | 65.3% | 65.2% | 0 |
| the same file twice (20) | 100.0% | 100.0% | 20 |

**The check is sound.** The same file twice: 100% on both, and called the same person 20 times out of 20. A child and its
own parent reach 79.3% and 73.0% — **correctly not the same person**, because they are not. A stranger reaches 65.3% and
65.2%. Nothing was ever wrongly called the same person.

**The gap between a parent (79%) and a stranger (65%) is also usable**, but the program does not claim a relationship from
it, and should not: 14 points is a narrower gap than a laboratory would want for that purpose.

## What this sheet does not measure

* **How well a variant is classified.** That is the truth-set and ClinVar work, and the GIAB HG001 protocol
  (`GIAB_HG001_GRCh38_BENCHMARK.md`), which is **prepared and not yet run**: it needs the NIST truth file, the confidence
  regions, the reference, `hap.py`, and acceptance limits written down before the result is seen.
* **The caller itself.** A Mendelian error can be the caller's or the file's; this sheet cannot tell them apart.

## What a laboratory must still do

1. 10 of its own trios, measured as here, to set the Mendelian limit near 1%.
2. 20 of its own clean samples, to set the allele-balance limits of its caller.
3. One sample sequenced twice, to see the fingerprint reach 100% on its own data.
4. The GIAB benchmark, run against the laboratory's own pipeline with limits agreed in advance.
