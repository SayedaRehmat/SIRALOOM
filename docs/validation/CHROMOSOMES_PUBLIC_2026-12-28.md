# The number of chromosomes, measured on 3,202 public genomes

`scripts/validation/chromosome_concordance.py`, 28 December 2026.

**Files:** the public DRAGEN 4.4.7 re-analysis of the 1000 Genomes Project, one ploidy file for each of 3,202 people
(`PUBLIC_GENOMES_2026-12-28.md`). **Truth:** the sex recorded for every person in the project's own family table, and, for a
test of the method itself, the same files read a second time with the other sex written on the order.

These are cell lines, not patients. A cell line loses a chromosome as it grows, so a changed result here is not proof of a
mistake. What can be measured with them is whether SIRALOOM reads every file, whether it agrees with the recorded sex, and
whether it refuses to stay silent when it does not.

## What SIRALOOM read

| | Samples |
|---|---|
| Files read | **3,202 of 3,202** |
| Files refused | 0 |
| The usual two sex chromosomes of the recorded sex | 3,059 |
| Does not fit the recorded sex | **2** |
| Fits the sex but holds a second cell line | 141 |
| Findings put to a person to decide | 202 |

### The two that do not fit the recorded sex

| Sample | Recorded sex | What SIRALOOM read |
|---|---|---|
| HG02300 | male | 46,XX |
| NA19226 | male | 45,X |

Both are shown as **unsettled**, with the sentence "Check for exchanged samples, a wrong record, a transplant of bone marrow,
or a difference of sex development", and neither can be signed as a plain negative. Whether the file or the record is wrong
cannot be decided from the file; a laboratory would ask for a new sample. **This is the behaviour a laboratory needs.**

### Would an exchanged sample be caught?

Every one of the 3,202 files was read a second time with the other sex written on the order, which is what two exchanged
samples look like.

**Caught: 3,200 of 3,202.** The two that were not are the two above: their own file already disagrees with the record, so
with the sex reversed the result fits. Under their real record SIRALOOM flags them, as the table shows.

### The 141 with a second cell line

The share of cells sits mostly at the lowest values SIRALOOM will report (15% and 20%), which is where the error of the
measurement and a true small cell line meet. SIRALOOM calls these **unsettled**, not changed, and asks for a karyotype or FISH
and a second tissue. Loss of an X or of the Y in a growing cell line is well described, so for these samples that is the
likely cause; in a patient it would have to be settled before any report.

| Share of the cells | Samples |
|---|---|
| 10% | 9 |
| 15% | 33 |
| 20% | 19 |
| 25-45% | 15 |
| 50% or more | 12 |

## The smallest share SIRALOOM will report

Made-up numbers for chromosome 21, to show where the floor lies:

| Share of cells with trisomy 21 | Average copies | What SIRALOOM says | Class |
|---|---|---|---|
| 5% | 2.05 | nothing is reported | - |
| 10% | 2.10 | three copies in about 10% of the cells: mosaic Down syndrome | unsettled |
| 15% | 2.15 | three copies in about 15% of the cells | unsettled |
| 20% | 2.20 | three copies in about 20% of the cells | changed, pathogenic |
| 50% | 2.50 | three copies in about 50% of the cells | changed, pathogenic |
| 100% | 3.00 | three copies in all or nearly all cells: Down syndrome | changed, pathogenic |

**Below about 10% of the cells, a read depth cannot be told from noise, and SIRALOOM reports nothing.** A laboratory that
must find smaller mixtures needs a karyotype of many cells, FISH, or a method made for it. This limit belongs in the report
footer and in the laboratory's own validation file.

## What a laboratory must still do

1. Buy DNA of cell lines whose karyotype is published: at least one trisomy 21, one trisomy 18, one trisomy 13, one 45,X,
   one 47,XXY, and one with a known mixture of two cell lines (Coriell lists the karyotype of every line it sells).
2. Sequence them on **your** machine and run this script with your own files and their karyotypes in the table.
3. Dilute one trisomy sample into a normal one (for example 50%, 30%, 20%, 10%) and write down what SIRALOOM says at each
   step. That is your own limit of detection, and it is the number a director signs.
4. Decide, with a cytogeneticist, what your laboratory does with every unsettled result.
