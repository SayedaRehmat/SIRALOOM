# Inversions, translocations, insertions and mobile elements

Status: research preview, **turned off** in every installation. Not part of the 1.0.0 package.

These changes leave the number of copies as it is, so the copy-number analysis does not see them. They can break a gene.

## What it does

1. Reads the VCF of the laboratory's structural-variant caller (GRCh38): `<INV>`, `<INS>`, breakends (Manta, DRAGEN) and the form of DELLY.
   It does not find changes itself. Losses and gains in the file are counted and left to the copy-number analysis.
   A VCF of a caller for mobile elements (MELT, xTea: `<INS:ME:ALU>`, `<INS:ME:LINE1>`, `<INS:ME:SVA>`) is read in the same way.
   When a file names no mobile element, the page and the report say so: most structural-variant callers do not look for them.
2. Puts together what belongs together: the two records of a junction, and the two junctions of an inversion or a translocation.
   When only one junction is found, the page says that the change may not be balanced, or not be real.
3. Finds the genes that break (MANE), the exon or intron, and how much of the coding sequence is affected.
   A mobile element is also shown when it lies in an intron close to a coding exon, or in an exon that is not translated. The text asks for a test of the RNA.
4. Knows four insertions that are an established cause of disease and proposes "pathogenic" for them, also far from the coding sequence:

   | Gene | Element, place (GRCh38) | Disease | Source |
   |---|---|---|---|
   | *FKTN* | SVA, 9:105,639,656 (not translated part) | Fukuyama congenital muscular dystrophy, recessive | [doi:10.1038/nature10456](https://doi.org/10.1038/nature10456) |
   | *TAF1* | SVA, X:71,440,493 (intron 32) | X-linked dystonia-parkinsonism | Makino 2007, [PMID 17273961](https://pubmed.ncbi.nlm.nih.gov/17273961/) |
   | *BRCA2* | Alu, 13:32,319,165 (exon 3, c.156_157insAlu) | hereditary breast and ovarian cancer | [doi:10.1007/s10549-008-9978-4](https://doi.org/10.1007/s10549-008-9978-4) |
   | *MAK* | Alu, 6:10,791,693 (exon 9) | retinitis pigmentosa, recessive | [doi:10.1073/pnas.1108918108](https://doi.org/10.1073/pnas.1108918108) |

5. Compares with ClinGen (does the loss of one copy cause disease?) and with gnomAD-SV.
6. Proposes "likely pathogenic" or "uncertain". The reviewer chooses the class with a basis. A person approves it.

The report can hold this analysis alone or together with the other analyses of the case.

## Turning it on

1. Install MANE, ClinGen dosage sensitivity and gnomAD-SV on the page Reference data, as for the copy-number analysis
   ([`COPY_NUMBER.md`](COPY_NUMBER.md)). gnomAD-SV is optional, but **without it frequent errors of the caller stay in the list**.
2. Validate your own caller with samples of known result, for example with a known karyotype.
3. The laboratory director turns it on: Settings, Interpretation, Rearrangement interpretation.
4. When a case is analyzed, choose "Inversions, translocations, insertions" under "What is analyzed".

The license must include the module `germline-rearrangement-interpretation`.

## Choices a medical geneticist must approve

There is no point system for these changes: the ACMG/ClinGen standard of 2020 (Riggs, PMID 31690835) covers losses and gains only.

| Choice | Now | From |
|---|---|---|
| Likely pathogenic | breaks a gene for which ClinGen has sufficient evidence for the loss of one copy; 10 % or more of the coding sequence; both junctions found; no end in repeated DNA | SIRALOOM; 10 % as in PVS1 (Abou Tayoun 2018) |
| Everything else | uncertain | SIRALOOM |
| Common | 1 % or more in gnomAD-SV; for a single junction 0.01 % | SIRALOOM |
| Shown for a decision | a broken gene; for a single junction only genes that ClinGen lists; every translocation with both junctions | SIRALOOM, after the look at gnomAD |
| Similar change in gnomAD | both ends within 1,000 bases; insertions within 100 | SIRALOOM |
| The two junctions belong together | both ends within 1,000 bases | SIRALOOM |
| Insertion | counts only inside a coding exon; for mobile elements see below | SIRALOOM |
| Mobile element in an intron | shown up to 50 bases from a coding exon; up to 100 in a gene that ClinGen lists or that is in the panel; always uncertain | SIRALOOM; 100 as in Payer 2019 ([doi:10.1093/nar/gky1086](https://doi.org/10.1093/nar/gky1086)) |
| Mobile element in an exon that is not translated | shown in a gene that ClinGen lists or that is in the panel; always uncertain | SIRALOOM |
| Same insertion as a known one | within 50 bases and the same kind of element; when the file does not name the element: uncertain | SIRALOOM |

## Checked against 30 families

[`REARRANGEMENTS_TRIOS_2026-12-28.md`](../validation/REARRANGEMENTS_TRIOS_2026-12-28.md): in 30 whole families the caller made
711 calls per child and **a third of them are in neither parent**. SIRALOOM narrows that to 7.7 per child in front of a
person, but **about half of those are still in neither parent**, and for translocations 89 of 160. Install a population
source, and confirm every rearrangement before it is reported.

## Limits

- **gnomAD-SV is needed in practice.** With 51 public genomes of the DRAGEN re-analysis, without it 13.6 changes per person would be shown
  ([`PUBLIC_GENOMES_2026-12-28.md`](../validation/PUBLIC_GENOMES_2026-12-28.md)). A translocation that breaks no gene is therefore only counted while no population source is installed.
- **Not tried with a file of a real patient.** Counted with gnomAD and compared with ClinVar:
  [`REARRANGEMENT_POPULATION_2026-12-27.md`](../validation/REARRANGEMENT_POPULATION_2026-12-27.md).
- Short reads miss many inversions and translocations, because their ends often lie in repeated DNA. The inversions of *F8* that cause many
  cases of severe hemophilia A are an example. **No finding does not mean no rearrangement**; a karyotype is not replaced.
- A change can cause disease without breaking a gene, by moving its control regions. In a study of 273 people with balanced changes and birth
  defects, 7.3 % disturbed such a region near a known gene (Redin 2017, [doi:10.1038/ng.3720](https://doi.org/10.1038/ng.3720)). This is not examined.
- **Mobile elements:** checked with ClinVar and gnomAD ([`MOBILE_ELEMENTS_2026-12-27.md`](../validation/MOBILE_ELEMENTS_2026-12-27.md)), not with a real file of
  MELT or xTea. An insertion deeper in an intron can cause disease and is only counted (example: LINE-1 in *CYBB*, 262 bases from the exon). Insertions that
  carried other DNA with them, and losses caused by an insertion, are not recognized as such. SCRAMble writes no genotype column and cannot be uploaded.
- Fusions of two genes, other insertions near an exon and in introns, and complex changes (`<CPX>`) are not assessed. The report counts the last.
- Insertions written as a sequence belong to the SNV/indel analysis.
- Breakends that leave out or repeat a stretch can stand for a loss or a gain. No analysis reads them (the copy-number analysis reads `<DEL>`, `<DUP>`
  and `<CNV>`); the report says how many there were.
- A broken gene is not linked automatically with a small variant on the other copy. Relatives are not compared.
- These findings are left out of the ClinVar submission file.

## The limits this analysis uses

Every number in this analysis that decides something about a patient is listed in [docs/validation/LIMITS_AND_THEIR_STANDARDS.md](../validation/LIMITS_AND_THEIR_STANDARDS.md), with the published standard behind it and whether the standard fixes the value or leaves it to the laboratory. A value marked as SIRALOOM's default is **not** a validation of your laboratory.
