# Copy-number variants (losses and gains)

Status: research preview, **turned off** in every installation. Not part of the 1.0.0 package.

## What it does

1. Reads the copy-number calls of the laboratory's caller from a VCF (GRCh38). It does not detect them itself.
2. Compares each call with the genes (MANE), ClinGen dosage sensitivity and gnomAD-SV.
3. Proposes points by ACMG/ClinGen 2020 (PMID 31690835): sections 1 to 3 and common population variation (4O).
4. The reviewer adds the points for published cases (4A-4N), predictors (2H) and the family (section 5), each with its
   basis. The class follows from the sum. A person approves it, as for every other variant.
5. The report can hold this analysis alone or together with the SNV/indel analysis of the same case.

## Turning it on

1. Copy the files to the references folder and install them on the page Reference data:

| Source | Files | Needed |
|---|---|---|
| MANE | `MANE.GRCh38.v….ensembl_genomic.gtf.gz` | Yes |
| ClinGen dosage sensitivity | `ClinGen_gene_curation_list_GRCh38.tsv` and `ClinGen_region_curation_list_GRCh38.tsv` | Yes |
| gnomAD-SV | `gnomad.v4.1.sv.sites.vcf.gz` and `.tbi` | Recommended; without it common changes stay in the list |

2. Validate it with the laboratory's own caller and samples with a known result.
3. The laboratory director turns it on: Settings, Interpretation, Copy-number interpretation. The place where the validation
   is documented must be named.
4. When a case is analyzed, choose "Copy-number variants" under "What is analyzed".

The license must include the module `germline-cnv-interpretation`.

## Together with the small variants of the case

When a case has a finished SNV/indel analysis and a finished copy-number analysis, SIRALOOM compares the newest of each.
It lists small variants and copy-number changes in the same gene on the review page:

| What is found | What it can mean |
|---|---|
| Variant inside a loss, looks homozygous | It is on the only copy that is left |
| Heterozygous variant and a loss (or a gain that ends inside the gene) | Both copies may be changed. The parents' genotypes tell: different parents, both copies; same parent, one copy |
| Heterozygous variant inside a loss of one copy; any variant where no copy is left | The two calls do not fit together: a wrong call or a mosaic change |
| Homozygous variant beside a loss in the same gene | The loss may reach further than called |

- The heterozygous variant then also stays in the recessive triage list, and "close all others" leaves both open.
- For each loss, the page counts how many well-read small variants inside it are heterozygous.
- The report page warns when only one side would be reported. A report about both analyses has the section "Findings in the
  same gene".
- No class and no points change by themselves. Changes classed as benign, and common copy-number changes, are left out.

## Which files are read

Symbolic records `<DEL>`, `<DUP>` and `<CNV>` with an end, a genotype and, when the caller gives it, the copy number. Tried
with records in the form of DRAGEN and GATK gCNV (full intake) and of Manta (reader only); **not yet with files from
real patients**. A file whose samples have no genotype field (GT) is refused at intake. Calls the caller marked with a filter
are not assessed; the report says how many.

## Choices a medical geneticist must approve

| Choice | Now | From |
|---|---|---|
| Common in the population | more than 1 % | Riggs 2020 |
| How much of the call one population variant must cover | 80 %, and every coding exon the call touches | SIRALOOM |
| Frequent, but not counted as harmless | genes ClinGen lists, and *STRC, OTOA, SMN1, NPHP1, CBS* | SIRALOOM |
| Deletion inside one gene (2E) | PVS1: 0.90 frame lost and decay expected; 0.45 more than 10 % of the protein; 0.30 less | Riggs 2020, Abou Tayoun 2018 |
| Duplication inside one gene (2I) | 0.45 when the frame would be lost in tandem, else 0 | Riggs 2020, Abou Tayoun 2018 |
| Several criteria of section 2 | only the strongest pathogenic one counts | SIRALOOM |
| Part of a known region (2B) | 0 points, with the covered share; the reviewer decides | Riggs 2020 |
| Heterozygous variants that speak against a loss | 3 or more and at least 20 % of the single-base variants inside (depth 10 and genotype quality 20 or more, outside repeated regions) | SIRALOOM |
| Listed for a decision | touches an exon, or a region with some evidence, and is not common | SIRALOOM |

## Checked against 602 families

[`CNV_TRIOS_2026-12-28.md`](../validation/CNV_TRIOS_2026-12-28.md): in 602 whole families **90.2% of a child's calls are in a
parent**, and of the 35.2 calls per child that SIRALOOM puts in front of a person only a tenth are in neither. The exception
is large changes: **of 171 calls of a million bases or more, only 15 are in a parent**, and 156 come from 17 noisy samples.
Look at the sample before the call, and confirm every large change.

## Limits

- **gnomAD-SV is needed in practice.** With 400 public genomes of the DRAGEN re-analysis, 34.7 calls per person reach a reviewer without it, and
  74 of 400 people have a call that the points alone make pathogenic ([`PUBLIC_GENOMES_2026-12-28.md`](../validation/PUBLIC_GENOMES_2026-12-28.md)).
- GRCh38 only. A call that the caller marks as mosaic (`MOSAIC` in the VCF, for example DRAGEN's cytogenomics mode) is shown with a warning and without a zygosity;
  the points stay those of a change in all cells. Missing and additional whole chromosomes have an analysis of their own ([`CHROMOSOMES.md`](CHROMOSOMES.md)). Inversions and translocations have an analysis of their own (`REARRANGEMENTS.md`).
- MANE has no transcript for a few genes, *SHANK3* among them. Then the position given by ClinGen is used, and a partial
  overlap is left to the reviewer.
- Two copy-number changes in one gene (for example two different deletions) are not paired by the program.
- Whether a small variant and a copy-number change lie on different copies is only known when the genotypes of the parents
  are recorded for both. The parents' copy number is entered by hand.
- The pseudoautosomal regions of X and Y are not treated separately.

First comparison with ClinVar: [`CNV_CONCORDANCE_2026-12-27.md`](../validation/CNV_CONCORDANCE_2026-12-27.md).

## DGV and DECIPHER (optional, installed by the laboratory)

With `DGV_VARIANTS_FILE` or `DECIPHER_POPULATION_FILE` installed, the report shows how many people in those public
studies carry a change like this one, beside the gnomAD-SV frequency. **These counts score nothing.** The point system
(Riggs 2020, PMID 31690835) scores ClinGen's curated regions and a frequency the laboratory can defend; a catalog built
from many studies of different kinds is neither, so a reviewer reads it the way they read a publication. A record counts
as the same change when it and the call share at least half of each other (`cnv.catalog_overlap`).

## The limits this analysis uses

Every number in this analysis that decides something about a patient is listed in [docs/validation/LIMITS_AND_THEIR_STANDARDS.md](../validation/LIMITS_AND_THEIR_STANDARDS.md), with the published standard behind it and whether the standard fixes the value or leaves it to the laboratory. A value marked as SIRALOOM's default is **not** a validation of your laboratory.
