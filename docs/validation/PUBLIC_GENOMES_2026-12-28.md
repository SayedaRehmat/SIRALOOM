# The new analyses on 3,202 public genomes

Files: the DRAGEN 4.4.7 re-analysis of the 1000 Genomes Project, on the Registry of Open Data of AWS
([`ilmn-dragen-1kgp`](https://registry.opendata.aws/ilmn-dragen-1kgp/), bucket `1000genomes-dragen-v4-4-7`). 3,202 people whose DNA was given for
public research; the registry page gives their license as "TBD", so **before a release ask Illumina and the 1000 Genomes Project whether results of
these files may be published.** The files here were read, not kept.

**This is not a clinical validation.** These people are mostly healthy, their true results are not known, and there is no reference method for
most of the answers. What it shows: the program reads the files of a real caller, how much work a result makes for a reviewer, and where it is wrong.

| Analysis | Files | Result |
|---|---|---|
| Medicines and HLA | 3,202 `targeted.json` | read without an error; 18 medicines with special advice per person |
| HLA against a second method | 2,568 with an HLA typing of the project | 21 of 10,272 answers differ (0.2%) |
| Number of chromosomes | 3,202 `ploidy.vcf.gz` and `ploidy_estimation_metrics.csv` | read without an error; 1 result in 69 needs a decision |
| Duplicated genes | 3,202 `targeted.json` | read without an error; SMN1, alpha-globin, CYP21A2 and GBA1 as frequent as published |
| Repeat expansions | 51 `repeats.vcf.gz` | **a bug was found and fixed**; 0.16 lengths to decide on per person |
| Rearrangements and mobile elements | 51 `sv.vcf.gz` | **a rule was changed**; the file holds no mobile element |
| Copy number | 400 `cnv.vcf.gz` | read without an error; without gnomAD-SV 35 calls to decide on per person |
| Mitochondrial DNA | 20 files, chrM only | read without an error; 24 to 72 calls per person |

## What was found and changed

1. **Repeat expansions: no file could be read.** DRAGEN's catalog holds the locus *MARCHF6* twice: once with its name, once named after its place
   only (`chr5_10356348_10356408`). The two records give different lengths, and SIRALOOM refused the whole file. Now the record that carries the
   name of the locus counts. Without this, the analysis would have been useless with every DRAGEN file.
2. **A translocation that breaks no gene is only counted when no population source is installed.** DRAGEN gives about 6 of them per person; a
   balanced translocation is found in about 1 person in 500. Without gnomAD-SV nothing can tell them apart, so they are no longer put before a
   reviewer. With gnomAD-SV installed they are shown again.
3. **A small shift that the caller marks as unreliable is noise.** All 294 such calls of the ploidy caller in 3,202 genomes were shifts of less
   than 10%. They no longer make the result uncertain.
4. **Names as a caller writes them.** DRAGEN writes allele names without spaces and commas (`KalyanKeralaJamnagaRohini`, `B(wildtype)`) and joins
   two changes with a plus (`c.1129-5923C>G+c.1236G>A(HapB3)`). These are now understood. `./.` and `None` are read as "no result" instead of as an
   unknown allele.
5. **A place that could not be read counts only when an allele can matter.** DRAGEN could not read one place of *SLCO1B1* in 2,202 of 3,202 people,
   and one of *NUDT15* in 145. Only the alleles that CPIC does not call normal are named now (and *SLCO1B1* `*45`, `*46` still are).
6. **Two possible genotypes with two different meanings.** For *TPMT* `*3A/*1 or *3B/*3C` (83 people) both results change the dose. The page now
   names both and says that the usual dose must not be used before it is clear.

## Numbers

**Medicines (3,202 people).** 18.1 medicines with special advice per person. Most frequent: citalopram and escitalopram (63% of people),
tricyclic antidepressants (61%), sertraline (60%), efavirenz (53%), tacrolimus (48%). Without a result: *CYP4F2* in 168 people, *DPYD* in 457
(the caller writes `./.`), *CYP2C19* in 15. Uncertain and therefore without advice: *NAT2* in 2,853 people (its allele names differ from CPIC's
list), *SLCO1B1* in 2,319, *UGT1A1* in 1,220 (two possible genotypes). **NAT2 and UGT1A1 of DRAGEN are of little use with CPIC's list.**

**HLA (2,568 people with a second typing, project file `20181129_HLA_types_full_1000_Genomes_Project_panel.txt`).** For the four alleles that CPIC
uses: 19 answers were positive where the other method says negative, 2 negative where it says positive; 10,251 of 10,272 agree. The whole genotype
of HLA-A agrees in 2,488 of 2,568 people, HLA-B in 2,490. The differences are of the callers, not of SIRALOOM.

**Chromosomes (3,202 people).** 46 results name a changed chromosome (1 in 69), most often chromosome 12 (24) and 9 (10); only one trisomy 21,
one monosomy. The sex chromosomes: 95 women and 23 men with a part of the cells missing an X or a Y (the loss that comes with age), 9 women with
45,X, 8 men with 47,XYY, 4 women with 47,XXX, 1 man with 47,XXY, 1 person whose result does not fit the recorded sex. HG00142 has trisomy 11 and
trisomy 13 in about two thirds of its cells — that is a cell line, not a patient, and both files say the same.

**Duplicated genes (3,202 people).** 51 carriers of spinal muscular atrophy (1 in 63; published: about 1 in 50) and 138 with a sign of a silent
carrier. 485 carriers of alpha-thalassemia (15%, as expected in these populations). 276 carriers of a CYP21A2 variant and 12 with two changed
copies, 10 of them expected to be the non-classic form. 15 carriers of a GBA1 variant and 40 with a variant that raises the risk of Parkinson
disease only. 41 people have c.955C>T with an extra gene copy and are named as needing clarification, as the guideline asks.

**Repeats (51 people).** 47 of the 50 loci are in each file, 0.16 lengths to decide on per person: *TCF4* (common in healthy people), *TBP*,
*ATXN10*, one carrier of an *ARX* expansion.

**Rearrangements (51 people).** Without gnomAD-SV 13.6 changes per person would be shown, 5.9 of them translocations without a broken gene (now
counted only). **gnomAD-SV must be installed**; with it the number was 0.6 per person in the earlier count on gnomAD itself.
The files hold no mobile element: DRAGEN's structural-variant caller does not look for them, and the page and the report say so.

**Copy number (400 people).** 34.7 calls per person reach a reviewer without gnomAD-SV. 74 of 400 people have a call that reaches 1.00 points
(pathogenic) by the gene content alone, among them the 15q11.2 deletion, a duplication at 16p13.3 and a deletion of *STS*. These are real
findings of the ACMG/ClinGen rules; a population source and a person must decide what is reported. **The copy-number analysis is of little use
without gnomAD-SV.**

**Mitochondrial DNA (20 people, chrM of the small-variant VCF).** 24 to 72 calls per person; 506 at 95% or more, 59 between 10% and 95%, 383
below 10%. Nothing was left unread.

## What this does not show

The files a laboratory must run before a patient sees a result of these analyses are listed in
[`FILES_NEEDED_FOR_VALIDATION.md`](FILES_NEEDED_FOR_VALIDATION.md).

- No patient with a known disease, so **it says nothing about whether the program finds what it should find**.
- Nobody checked the answers against a clinical report.
- The medicines, the chromosomes and the duplicated genes were read from one caller (DRAGEN 4.4.7) only; PharmCAT, MELT, xTea, GATK, Manta and
  laboratory methods were tried with invented files only.
- `scripts/validation/public_genomes.py` holds the commands; the files are not in the repository.
