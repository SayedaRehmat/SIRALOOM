# Every limit in SIRALOOM, and the standard behind it

A laboratory must be able to answer one question about any number in its software: **who chose this, and on what evidence?**
This page answers it for every number in SIRALOOM that decides something about a patient. The same table lives in the code, in
`backend/app/domain/laboratory_limits.py`, and a test fails if the two drift apart
(`tests/test_laboratory_limits.py`). No lane carries a hidden constant any more: each one reads its value from there.

## The three standards that govern the numbers nobody publishes

The published standards for genetic testing deliberately **do not** publish most of these numbers. They require the
laboratory to establish them and to say what it established:

| Standard | What it requires |
|---|---|
| ACMG, next-generation sequencing for constitutional variants, 2021 revision (Rehder 2021, Genet Med 23:1399, PMID 33927380, [doi](https://doi.org/10.1038/s41436-021-01139-4)) | The laboratory validates its own pipeline and **establishes and reports a limit of detection for each type of variant it reports**. |
| ACMG, chromosomal microarray analysis, 2021 revision (Shao 2021, Genet Med 23:1818, PMID 34131312, [doi](https://doi.org/10.1038/s41436-021-01214-w)) | The limits and parameters for detecting a **mixture of cell lines are determined by each laboratory's own validation**, because they depend on the platform, the sample and the change. |
| AMP and CAP, validating NGS bioinformatics pipelines (Roy 2018, J Mol Diagn 20:4, PMID 29154853, [doi](https://doi.org/10.1016/j.jmoldx.2017.11.003)) | Seventeen consensus recommendations for designing, validating and monitoring a clinical pipeline, including that **the laboratory validates its thresholds**. |

So for those numbers there is no "official value" to copy. What a standard-abiding program can do is three things, and SIRALOOM
now does all three:

1. keep every such number in **one place**, with the standard that governs it;
2. let the **laboratory set it**, and record who set it;
3. **say in the result itself** when a value is only the program's default, in those words.

Attribution: the publications above were found through PubMed.

## Values a published standard fixes

These are not SIRALOOM's to choose, and a laboratory cannot change them without leaving the standard.

| Key | What it decides | Value | Standard |
|---|---|---|---|
| `cnv.common_frequency` | A copy number is common in the population | 0.01 | ACMG/ClinGen technical standard for copy-number variants (Riggs 2020, PMID 31690835): "documented in >1% of the population" scores as benign (4O) |
| `cnv.large_part_of_protein` | A deletion removes a large part of the protein | 0.1 | ClinGen Sequence Variant Interpretation PVS1 decision tree (Abou Tayoun 2018, PMID 30192042) |
| `mito.homoplasmic_from` | All copies carry the variant (homoplasmy) | 0.95 | gnomAD mitochondrial release (Laricchia 2022, PMID 35074858) and the ClinGen rules for mitochondrial DNA (McCormick 2020, PMID 32906214) call 95% and above homoplasmic |
| `mito.minimum_level` | The lowest heteroplasmy SIRALOOM reads without a laboratory's own limit | 0.1 | ACGS best practice guidelines for the molecular diagnosis of mitochondrial disease (ratified November 2020): detection to at least 10% heteroplasmy matters for some variants and sample types, and the limit must be stated; gnomAD publishes mitochondrial variants from 10% upward (Laricchia 2022, PMID 35074858), below which nuclear copies of mitochondrial DNA (NUMTs) imitate a low heteroplasmy |
| `rearrangement.small_part` | A rearrangement removes a large part of the protein | 0.1 | ClinGen Sequence Variant Interpretation PVS1 decision tree (Abou Tayoun 2018, PMID 30192042) |
| `rearrangement.common_frequency` | A rearrangement is common in the population | 0.01 | the same 1% as the copy-number standard (Riggs 2020, PMID 31690835) |
| `snv.benign_frequency` | A small variant is too common to be interpreted (BA1) | 0.05 | ACMG/AMP 2015 criterion BA1 (Richards 2015, PMID 25741868) |

## Values the standards put on the laboratory

Each default below was measured on public data, named in the last column. **A measurement on public genomes is not a
validation of your laboratory.** Until your laboratory sets its own, the program says so wherever it shows the value.

| Key | What it decides | Default | Governed by | Measured on | How the laboratory sets it |
|---|---|---|---|---|---|
| `chromosome.smallest_share` | The smallest share of changed cells that may carry a class | 0.2 | ACMG, chromosomal microarray analysis, 2021 revision (Shao 2021, PMID 34131312) | Dilutions of trisomy 21 measured on public genomes: nothing reported at 5%, unsettled at 10-15%, changed at 20% and above (docs/validation/CHROMOSOMES_PUBLIC_2026-12-28.md) | Settings, Interpretation, Chromosome number interpretation: the lowest share of cells the laboratory's own method detects, from its own dilution series |
| `chromosome.whole` | How near a whole number of copies counts as all cells | 0.15 | ACMG, chromosomal microarray analysis, 2021 revision (Shao 2021, PMID 34131312) | 3,202 public genomes: the X of a woman reads about 1.9 copies, so a narrower band would call ordinary samples mosaic (docs/validation/CHROMOSOMES_PUBLIC_2026-12-28.md) | Not settable in this version: tell us if your validation needs another value |
| `chromosome.noise` | Depth differences below this are noise, not a change | 0.1 | AMP and CAP, validating NGS bioinformatics pipelines (Roy 2018, PMID 29154853) | 3,202 public genomes read with no chromosome wrongly called | Not settable in this version: tell us if your validation needs another value |
| `chromosome.many_changed` | So many changed chromosomes point at the sample, not the patient | 3 | AMP and CAP, validating NGS bioinformatics pipelines (Roy 2018, PMID 29154853) | 3,202 public genomes: no ordinary sample reached three | Not settable in this version: tell us if your validation needs another value |
| `identity.trio_error_rate` | Mendelian errors above this mean the family does not fit | 0.05 | ACMG, next-generation sequencing for constitutional variants, 2021 revision (Rehder 2021, PMID 33927380) | 100 public families: a real family stayed under 0.68% and an unrelated father began at 1.73%, so a limit near 1% separates every one (docs/validation/SNV_FAMILIES_2026-12-28.md). The 5% fallback misses three of a hundred exchanged fathers | max_trio_error_rate with the sample-identity request, or on the quality page |
| `identity.heterozygous_outside_band` | Heterozygous calls outside 0.3-0.7 that still count as clean | 0.12 | ACMG, next-generation sequencing for constitutional variants, 2021 revision (Rehder 2021, PMID 33927380) | 297 clean public genomes (DRAGEN): median 6.54%, worst 10.18%; one HG002 genome (DeepVariant) gave 3.6% (docs/validation/SNV_FAMILIES_2026-12-28.md) | max_het_outlier_rate with the sample-identity request, or on the quality page |
| `identity.homozygous_alt_low` | Homozygous-alternate calls below 0.9 that still count as clean | 0.12 | ACMG, next-generation sequencing for constitutional variants, 2021 revision (Rehder 2021, PMID 33927380) | 297 clean public genomes (DRAGEN): median 5.91%, worst 9.13%; one HG002 genome (DeepVariant) gave 1.0% (docs/validation/SNV_FAMILIES_2026-12-28.md) | max_hom_alt_low_rate with the sample-identity request, or on the quality page |
| `identity.same_person` | Agreement at which two files are the same person | 0.9 | ACMG, next-generation sequencing for constitutional variants, 2021 revision (Rehder 2021, PMID 33927380) | 297 public genomes: the same file twice 100%, a parent 79%, a stranger 65% (docs/validation/SNV_FAMILIES_2026-12-28.md). A genotype fingerprint is a screen; the reference method is a separate identity assay | Not settable yet; the laboratory confirms identity by its own accredited method |
| `gene_copies.most_copies` | The most copies of one gene SIRALOOM reads from a file | 12 | AMP and CAP, validating NGS bioinformatics pipelines (Roy 2018, PMID 29154853) | 3,202 public genomes: the most seen was far below this; a higher number means the caller or the file is wrong (docs/validation/GENE_COPIES_TRIOS_2026-12-28.md) | Not settable in this version: tell us if your validation needs another value |
| `cnv.population_coverage` | How much of a call one population variant must cover to count as the same | 0.8 | AMP and CAP, validating NGS bioinformatics pipelines (Roy 2018, PMID 29154853) | SIRALOOM's own choice, kept because the copy-number standard (Riggs 2020) scores a partial overlap by judgment and publishes no share | Not settable in this version: tell us if your validation needs another value |
| `cnv.catalog_overlap` | How much of a call and of a catalog record must be shared to show the record | 0.5 | AMP and CAP, validating NGS bioinformatics pipelines (Roy 2018, PMID 29154853): the laboratory validates and monitors the thresholds of its pipeline | half of each is the convention public comparisons of structural variants use; DGV and DECIPHER publish no share, and these records are shown to a reviewer, never scored |
| `rearrangement.common_junction` | A junction this common in the population is an artifact | 0.0001 | AMP and CAP, validating NGS bioinformatics pipelines (Roy 2018, PMID 29154853) | 51 public genomes with gnomAD-SV (docs/validation/REARRANGEMENT_POPULATION_2026-12-27.md) | Not settable in this version: tell us if your validation needs another value |
| `rearrangement.same_place` | Two callers place one insertion this far apart | 50 | AMP and CAP, validating NGS bioinformatics pipelines (Roy 2018, PMID 29154853) | the repeated ends of a mobile element; measured against four known insertions (docs/validation/MOBILE_ELEMENTS_2026-12-27.md) | Not settable in this version: tell us if your validation needs another value |
| `repeats.short_read` | A read of this length cannot span a longer repeat | 150 | AMP and CAP, validating NGS bioinformatics pipelines (Roy 2018, PMID 29154853) | the read length of the laboratory's own sequencing, not a judgment: 150 bases is the usual Illumina read | Not settable in this version: tell us if your validation needs another value |
| `identity.least_sites` | Fewest sites before the allele-balance screen says anything | 1000 | AMP and CAP, validating NGS bioinformatics pipelines (Roy 2018, PMID 29154853) | below this the share is too unsteady to compare with a limit | Not settable in this version: tell us if your validation needs another value |
| `identity.least_depth` | Lowest read depth a site must have for the allele-balance screen | 20 | ACMG, next-generation sequencing for constitutional variants, 2021 revision (Rehder 2021, PMID 33927380) | below 20 reads the share of alternate reads moves too much by chance | the laboratory's own minimum depth, which ACMG 2021 requires it to establish |


## Where each limit of the laboratory is set, and the range it may take

The range is this program's guard against a typing mistake, not a standard: no standard publishes one. A
value outside it is refused with a sentence that says why.

| Key | Where the laboratory sets it | Range |
|---|---|---|
| `chromosome.smallest_share` | the lane's own settings (CHROMOSOME_NUMBER_INTERPRETATION) | 0.01 to 0.5 |
| `chromosome.whole` | the limits page (Settings, Limits) | 0.02 to 0.5 |
| `chromosome.noise` | the limits page (Settings, Limits) | 0.01 to 0.5 |
| `chromosome.many_changed` | the limits page (Settings, Limits) | 2 to 10 |
| `identity.trio_error_rate` | the limits page (Settings, Limits) | 0.001 to 0.5 |
| `identity.heterozygous_outside_band` | the limits page (Settings, Limits) | 0.01 to 0.5 |
| `identity.homozygous_alt_low` | the limits page (Settings, Limits) | 0.01 to 0.5 |
| `identity.same_person` | the limits page (Settings, Limits) | 0.5 to 1.0 |
| `gene_copies.most_copies` | the limits page (Settings, Limits) | 4 to 30 |
| `cnv.population_coverage` | the limits page (Settings, Limits) | 0.1 to 1.0 |
| `cnv.catalog_overlap` | the limits page (Settings, Limits) | 0.1 to 1.0 |
| `rearrangement.common_junction` | the limits page (Settings, Limits) | 1e-06 to 0.01 |
| `rearrangement.same_place` | the limits page (Settings, Limits) | 1 to 1000 |
| `repeats.short_read` | the limits page (Settings, Limits) | 50 to 1000 |
| `identity.least_sites` | the limits page (Settings, Limits) | 100 to 100000 |
| `identity.least_depth` | the limits page (Settings, Limits) | 5 to 200 |

## What still needs work

Honest list, in the order we would do it:

1. **Rearrangements have no point system at all.** The ACMG/ClinGen standard of 2020 (Riggs, PMID 31690835) covers losses and
   gains. For a balanced translocation or inversion there is no published scheme, so that lane proposes nothing above
   "candidate" and leans entirely on the reviewer. Its own measurement is the weakest of the nine
   (`docs/validation/REARRANGEMENTS_TRIOS_2026-12-28.md`). It should stay off until that changes.
2. **The genotype fingerprint is a screen, not an identity assay.** ACMG 2021 expects identity to be confirmed; a laboratory
   confirms it by its own accredited method. Its limit is now settable on the limits page, but the report should still say
   plainly that the fingerprint is a screen.
3. **No population source is installed for three lanes.** gnomAD-SV for rearrangements and a mitochondrial population file
   change what reaches a person; the measurements were made without them, which makes them pessimistic.
4. **The limits are on one settings page — done.** Settings, Limits shows every limit of this table with what it decides,
   the standard behind it, and the value this laboratory uses. The fifteen the standards put on the laboratory are set
   there, each with the validation behind it, a range that refuses a typing mistake, and the usual SOP reference and
   reason in the audit trail. Two stay with the lane that owns them, so no limit has two places to set it: the lowest
   heteroplasmy (Mitochondrial interpretation) and the smallest share of changed cells (Chromosome number
   interpretation). The page points at them. A limit a published standard fixes is shown with its standard and cannot be
   changed. What the page cannot do is validate anything: typing a number is not a validation, and the page says so.
5. **The report does not yet print the limits it used.** ACMG 2021 asks a laboratory to report its limit of detection. The
   result holds it; the report should carry it for the lanes that have one.
6. **No laboratory has validated any of this, and no geneticist or clinical pharmacist has reviewed the content.** That is
   the largest gap, and no amount of software work closes it.

## How to repeat any number here

Every default in the second table comes from a script in `scripts/validation/` and a sheet in `docs/validation/`. Run the
script on your own files, with your own callers, and set the limit your data supports. That is the validation the standards
ask for; this page is only its starting point.
