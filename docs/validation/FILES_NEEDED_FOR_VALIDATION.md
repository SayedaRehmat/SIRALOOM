# Which files the nine new analyses need before a patient sees a result

For the laboratory director. Every analysis beside SNV/indel is **turned off** until the laboratory has done its own validation
(CAP MOL/GEN, CLIA 42 CFR 493.1253, ISO 15189:2022 §7.3). This page says exactly which samples to run, how many, and what each
file proves. It does not replace the laboratory's own plan; it is the shortest list that answers the questions a reviewer will ask.

**Where the files come from.** Most of them need no patient of your own:

| Source | What it gives | Cost and access |
|---|---|---|
| [GeT-RM](https://www.cdc.gov/lab-quality/php/get-rm/reference-materials.html) (CDC) with [Coriell](https://www.coriell.org) | DNA of cell lines with a **consensus result agreed by several laboratories**: 363 samples for pharmacogenes and HLA (34 genes), 179 for CYP2D6, 33 for DPYD, 30 for TPMT and NUDT15, 108 for 11 HLA loci | DNA is bought per sample; the tables are free. Public sequencing data (FASTQ, BAM) exist for 70 of the 137 PGx samples in the European Nucleotide Archive |
| Coriell / NIGMS repository | Cell lines with a **known karyotype**: trisomy 21, 18, 13, 45,X, 47,XXY, 47,XXX, mosaics | DNA per sample |
| | `scripts/validation/chromosome_concordance.py` compares your files with those karyotypes and with the recorded sex, and reads every file a second time with the other sex to prove that an exchanged sample is caught ([measured on 3,202 public genomes](CHROMOSOMES_PUBLIC_2026-12-28.md)) | |
| [Genome in a Bottle](https://www.nist.gov/programs-projects/genome-bottle) (NIST) | HG002 and its parents with a published truth set for large deletions and insertions (Zook 2020, [doi:10.1038/s41587-020-0538-8](https://doi.org/10.1038/s41587-020-0538-8)) and for difficult genes (Wagner 2022, [doi:10.1038/s41587-021-01158-1](https://doi.org/10.1038/s41587-021-01158-1)) | Free; DNA also from Coriell |
| Your own archive | Patients with a **finished, signed report** from another method | Needs ethics approval and removal of names |

**The sequencing is yours.** SIRALOOM reads the files your pipeline writes. A reference sample proves nothing until **your**
machine and **your** caller have produced its file.

---

**Free, and you already own it, for all three sample checks:** `scripts/validation/snv_families.py` measures the Mendelian error
rate of your trios, the allele balance of your samples and the genotype fingerprint, and repeats every family with an unrelated man in the
father's place. On 100 public families the Mendelian check separated every exchanged father from every real one
([`SNV_FAMILIES_2026-12-28.md`](SNV_FAMILIES_2026-12-28.md)); the allele-balance limit of the program warned about 87% of clean samples and
must be set for your own caller before it is used.

## 1. Copy number (`cnv-v1`)

| What | How many | Where from |
|---|---|---|
| Patients with a known pathogenic deletion or duplication, confirmed by microarray or MLPA | **20**, different sizes: one exon, one gene, several genes, a whole arm | Your archive |
| | **Free, and you already own it:** `scripts/validation/cnv_trios.py` counts how many of a child's calls are in neither parent. On 602 public families 90.2% are inherited, but **of 171 calls of a million bases or more only 15 are**, and they gather in 17 noisy samples ([`CNV_TRIOS_2026-12-28.md`](CNV_TRIOS_2026-12-28.md)) | |
| Patients with a normal microarray | **10** | Your archive |
| GIAB HG002 | 1 | Public |

Proves: your caller's file is read, the points of ACMG/ClinGen come out as your geneticist expects, nothing is lost.
**gnomAD-SV must be installed**, or a reviewer gets 35 calls per person (measured, `PUBLIC_GENOMES_2026-12-28.md`).

## 2. Mitochondrial DNA (`mito-v1`)

| What | How many | Where from |
|---|---|---|
| Patients with a known mitochondrial variant, with a measured heteroplasmy | **10**, among them 2 below 20% | Your archive |
| A sample measured twice (same DNA, two runs) | 1 pair | Your laboratory |

**Free, and you already own it:** `scripts/validation/mito_mothers.py` checks a child's variants against the mother's,
because mitochondria come from her alone. On 602 public families 99.9% of the full-level variants are in the mother, and
three quarters of the low-level ones that are not sit below the 10% floor
([`MITOCHONDRIA_MOTHERS_2026-12-28.md`](MITOCHONDRIA_MOTHERS_2026-12-28.md)).

Proves: the level is read correctly and the lowest level you validated is kept. Large deletions of mitochondrial DNA are **not**
interpreted; say so in your report.

## 3. Duplicated genes: SMN1, alpha-globin, CYP21A2, GBA1, PMS2 (`gene-copies-v1`)

| What | How many | Where from |
|---|---|---|
| SMA: patients with 0 copies of SMN1, carriers with 1 copy, normal with 2 | **5 + 5 + 5** | Your archive (SMA carrier screening) |
| Alpha-thalassemia: `--SEA`, `-α3.7`, normal | **5** | Your archive |
| CYP21A2: a patient with 21-hydroxylase deficiency, a carrier, and one with the duplication and c.955C>T | **5** | Your archive |
| GBA1 and PMS2 | **2 each**, if your laboratory offers them | Your archive |

Proves the reading of DRAGEN, SMNCopyNumberCaller, Gauchian or Paraphase, and that a result typed in by hand matches.
Without a patient with known SMN1 copies this analysis must stay off.

**Free, and you already own it:** `scripts/validation/copy_number_trios.py` checks every trio you have ever sequenced, because
a child's copy numbers must fit the parents'. Run on 602 public families, 2,399 of 2,400 numbers fit
([`GENE_COPIES_TRIOS_2026-12-28.md`](GENE_COPIES_TRIOS_2026-12-28.md)). This does not replace a sample with a known result,
but it measures the caller on hundreds of people at no cost.

## 4. Repeat expansions (`repeats-v1`)

| What | How many | Where from |
|---|---|---|
| Patients with a known expansion, measured by PCR: fragile X (*FMR1*), Huntington (*HTT*), myotonic dystrophy (*DMPK*), Friedreich ataxia (*FXN*) | **3 each**, with the length from the laboratory | Your archive |
| A premutation and an intermediate length | **2** | Your archive |
| Normal | **10** | Your archive or public genomes |

Proves: the length your caller reports is turned into the right answer, and a length that short reads cannot settle is named as
"no reliable result". **Short reads do not measure a long expansion**; the report must keep saying that.

**Free, and you already own it:** `scripts/validation/repeat_concordance.py` checks every trio you have sequenced, because a
child's repeat must look like a parent's. Run on 100 public families, 4,477 of 4,600 lengths fit, and the ones that do not
show exactly which genes short reads cannot size — RFC1 worst of all
([`REPEATS_TRIOS_2026-12-28.md`](REPEATS_TRIOS_2026-12-28.md)).

## 5. Inversions, translocations, insertions, mobile elements (`rearrangements-v1`)

| What | How many | Where from |
|---|---|---|
| Patients with a known balanced translocation or inversion from a karyotype | **5** | Your archive |
| GIAB HG002 with the published truth set | 1 | Public |
| A file of MELT or xTea, if you want mobile elements | **5**, among them one known Alu insertion | Your archive; the four known insertions are listed in `docs/product/REARRANGEMENTS.md` |

Proves: junctions are put together correctly and the broken gene is right. **gnomAD-SV must be installed.**

**Free, and you already own it:** `scripts/validation/rearrangement_trios.py` counts how many of a child's calls are in
neither parent, which for a rearrangement means almost always "not real". Run on 30 public families: the caller made 711
calls per child, a third in neither parent, and **about half of what reaches a person is still in neither parent**
([`REARRANGEMENTS_TRIOS_2026-12-28.md`](REARRANGEMENTS_TRIOS_2026-12-28.md)). Measure this on your own machine before you
offer this analysis at all.

## 6. Number of chromosomes (`chromosomes-v1`)

| What | How many | Where from |
|---|---|---|
| Cell lines with a known karyotype: trisomy 21, 18, 13, 45,X, 47,XXY, 47,XXX | **1 each** | Coriell |
| A known mosaic (karyotype with a counted share of cells) | **2** | Coriell or your archive |
| Normal men and women | **5 + 5** | Public genomes are enough |

Proves: the share of changed cells agrees with the karyotype count, and X and Y are read only when ordered.

## 7. Genes and medicines, HLA (`pgx-v1`)

| What | How many | Where from |
|---|---|---|
| GeT-RM samples with a consensus genotype, run through **your** pipeline | **20**, chosen so that every gene you offer has at least one changed result, with CYP2D6 duplications and deletions among them | Coriell DNA; the consensus tables are free |
| HLA: GeT-RM samples typed for HLA-A and HLA-B | **10**, with at least one *57:01 and one *15:02 | Coriell |
| A patient with a result from a validated PGx method | **5** | Your archive |

Proves the whole chain: caller, star alleles, phenotype, advice. `scripts/validation/getrm_concordance.py` compares your
files with the free consensus table and writes the sheet; it was already run with public files ([`PGX_GETRM_2026-12-28.md`](../validation/PGX_GETRM_2026-12-28.md)). **NAT2 and UGT1A1 from DRAGEN did not give a usable result for
most people** in the public test; decide whether you offer them at all.

## 8. The report and the laboratory's process

| What | How many |
|---|---|
| A case with two analyses in one report (for example SNV/indel and copy number) | 2 |
| A case where the reviewer decides **not** to report a finding | 2 |
| A case in Arabic, read by a person whose first language is Arabic | 2 |
| The same file analysed twice, to show the same result comes out | 1 pair per analysis |

## What is still missing from SIRALOOM itself

- **PMS2** needs Paraphase, which the public files do not hold. Long reads do this better
  ([doi:10.1038/s41467-025-57505-2](https://doi.org/10.1038/s41467-025-57505-2)).
- **Mobile elements** were never read from a real MELT or xTea file.
- **CPIC** must confirm in writing that the medicine advice may be used in a product that is sold (`docs/product/PHARMACOGENOMICS.md`).
- A **medical geneticist** must approve the rules in every `docs/product/*.md` and sign it.
- A **clinical pharmacist or pharmacologist** must do the same for the medicines.

## How to run the test once you have the files

1. The laboratory director turns the analysis on under Settings, with the reference of your validation document.
2. Each sample is entered as a case with its known result written in the clinical question.
3. Run it, review it, sign it, and compare the report with the known result, one by one.
4. Keep every difference, with its reason, in your validation file. Where SIRALOOM is wrong, send me the file (without names) and
   the expected result.
