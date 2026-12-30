# Number of chromosomes (aneuploidy and mosaicism)

Status: research preview, **turned off** in every installation. Not part of the 1.0.0 package.

A whole chromosome can be missing or additional, in all cells or in a part of them (mosaicism). **SIRALOOM does not count chromosomes. It reads
the result of a caller or a laboratory method and says what it means.**

| Source | All cells | A part of the cells | Names the sample |
|---|---|---|---|
| DRAGEN ploidy caller, `.ploidy.vcf.gz` (genome) | yes | yes; the caller decides what is changed | yes |
| DRAGEN ploidy estimator, `.ploidy_estimation_metrics.csv` | yes | genome: from about 30%; exome: no | no, a person confirms it |
| GATK DetermineGermlineContigPloidy, `contig_ploidy.tsv` | yes | no | yes |
| Typed in: karyotype, FISH, QF-PCR, microarray | yes | yes | |

## What it does

1. **Reads X and Y only when a person marks that they were ordered.** Otherwise the result says "not read". An additional X or Y is often found in
   people who never had a sign of it.
2. Refuses the file of another sample.
3. Turns the depth into copies and a share of cells: three copies in 40% of the cells give an average of 2.4.
4. Says what the change means, with the publication, and proposes a class. The reviewer chooses the class with a basis. A person approves it.
5. When X and Y do not fit the sex recorded for the patient, somebody must decide on that before the report.
6. The report always holds the result, also a normal one. A change that people decide not to report is counted ("1 further result") and not named.

## Turning it on

1. Validate your own caller or method with samples of known karyotype, also with mosaic ones.
2. The laboratory director turns it on: Settings, Interpretation, Chromosome number interpretation.
3. In a case: Analysis, "Add a result about the number of chromosomes".

The license must include the module `germline-chromosome-number-interpretation`.

## Choices a medical geneticist must approve

| Choice | Now | From |
|---|---|---|
| Trisomy 21, 18, 13 in all cells | pathogenic; "order a karyotype" because of translocations | Antonarakis 2020; Pyle 2025; class: SIRALOOM |
| The same in 20% of the cells or more | pathogenic; below: uncertain | SIRALOOM |
| Every other trisomy | uncertain; "test a second tissue" | Hsu 1997 (outcome differs by chromosome); trisomy 8: Amin 2026 |
| Loss of chromosome 7 in blood | uncertain; "speak with a hematologist soon" | Sahoo 2020 |
| 45,X in all cells | pathogenic, Turner syndrome; uncertain when the patient is recorded as male | Gravholt 2024; SIRALOOM |
| 45,X with 46,XX | uncertain; the text names Turner syndrome and the loss of an X with age | Gravholt 2024 |
| 45,X with 46,XY | uncertain; the text names the loss of Y with age and 45,X/46,XY mosaicism | Forsberg 2014, Gravholt 2024 |
| 47,XXY; 47,XXX; 47,XYY | pathogenic; mosaic: likely pathogenic, below 20% uncertain | Zitzmann 2021; Tartaglia 2010; Ridder 2023; class: SIRALOOM |
| Three or more changed autosomes | uncertain; "a problem of the sample" | SIRALOOM |
| "All cells" | within 15% of a whole number of copies | SIRALOOM |
| Smallest change, when the file only has numbers | 0.3 copies (genome), 0.7 (exome) | SIRALOOM |
| GATK quality below 20 | no reliable result | SIRALOOM |

Sources: Down syndrome [doi:10.1038/s41572-019-0143-7](https://doi.org/10.1038/s41572-019-0143-7); trisomy 13 and 18
[doi:10.1542/peds.2025-072719](https://doi.org/10.1542/peds.2025-072719); mosaic trisomy 8 [doi:10.1002/ajmg.a.70387](https://doi.org/10.1002/ajmg.a.70387);
rare trisomies: Hsu 1997, [PMID 9110367](https://pubmed.ncbi.nlm.nih.gov/9110367/); monosomy 7 [doi:10.1016/j.beha.2020.101197](https://doi.org/10.1016/j.beha.2020.101197);
Turner syndrome [doi:10.1093/ejendo/lvae050](https://doi.org/10.1093/ejendo/lvae050); Klinefelter syndrome [doi:10.1111/andr.12909](https://doi.org/10.1111/andr.12909);
trisomy X [doi:10.1186/1750-1172-5-8](https://doi.org/10.1186/1750-1172-5-8); XYY [doi:10.1530/EC-23-0024](https://doi.org/10.1530/EC-23-0024);
loss of Y [doi:10.1038/ng.2966](https://doi.org/10.1038/ng.2966); X and Y in general [doi:10.1016/B978-0-444-63233-3.00024-5](https://doi.org/10.1016/B978-0-444-63233-3.00024-5).

## Measured on 3,202 public genomes

[`CHROMOSOMES_PUBLIC_2026-12-28.md`](../validation/CHROMOSOMES_PUBLIC_2026-12-28.md): every file was read; 3,059 of 3,202
samples gave the usual two sex chromosomes of the recorded sex; 2 did not fit it and were held back as unsettled; and when
every file was read again with the other sex written on the order, **3,200 of 3,202 exchanges were caught**. Below about 10%
of the cells, a read depth cannot be told from noise and nothing is reported.

## Limits

- Tried with the ploidy files of 3,202 public genomes ([`PUBLIC_GENOMES_2026-12-28.md`](../validation/PUBLIC_GENOMES_2026-12-28.md)): all read, one result in 69 names a changed chromosome.
- **Not tried with a file of a patient with a known karyotype.** The files in the tests follow the documentation of
  [DRAGEN](https://help.dragen.illumina.com/dragen-v4.5/product-guides/dragen-v4.5/dragen-dna-pipeline/ploidy-calling/ploidy-caller.md) and GATK.
- The depth is an average. 45,X and 47,XXX in equal parts look like 46,XX. The shown share assumes the simplest mixture.
- **A normal result in blood does not exclude a mosaic change.** In prenatal cases of rare mosaic trisomies, the additional chromosome was found
  again in blood in only 10 to 22% (Hsu 1997).
- Triploidy, translocations and changes of a part of a chromosome are not found. Isochromosomes and rings look like a loss or gain of a part.
- DRAGEN does not report Y when it takes the sample for XX; a small share of cells with Y stays hidden.
- The age of the patient is not used; the text names the age, the reviewer decides.
- Cell lines often show false changes of chromosomes 17, 19 and 22 (DRAGEN documentation).
- Mosaicism of small variants is not part of this analysis. In the SNV/indel analysis, a variant with few reads gets a note that a mosaic is possible.
- Not for the screening of fetal DNA in the blood of the mother, and not tried with prenatal samples.

## The limits this analysis uses

Every number in this analysis that decides something about a patient is listed in [docs/validation/LIMITS_AND_THEIR_STANDARDS.md](../validation/LIMITS_AND_THEIR_STANDARDS.md), with the published standard behind it and whether the standard fixes the value or leaves it to the laboratory. A value marked as SIRALOOM's default is **not** a validation of your laboratory.

The smallest share of changed cells that may carry a class is **the laboratory's**, not ours: ACMG's 2021 technical standard for chromosomal microarray analysis (Shao 2021, PMID 34131312) leaves it to each laboratory's own validation. Set it in Settings, Interpretation, Chromosome number interpretation.
