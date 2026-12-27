# Inversions, translocations and insertions

Status: research preview, **turned off** in every installation. Not part of the 1.0.0 package.

These changes leave the number of copies as it is, so the copy-number analysis does not see them. They can break a gene.

## What it does

1. Reads the VCF of the laboratory's structural-variant caller (GRCh38): `<INV>`, `<INS>`, breakends (Manta, DRAGEN) and the form of DELLY.
   It does not find changes itself. Losses and gains in the file are counted and left to the copy-number analysis.
2. Puts together what belongs together: the two records of a junction, and the two junctions of an inversion or a translocation.
   When only one junction is found, the page says that the change may not be balanced, or not be real.
3. Finds the genes that break (MANE), the exon or intron, and how much of the coding sequence is affected.
4. Compares with ClinGen (does the loss of one copy cause disease?) and with gnomAD-SV.
5. Proposes "likely pathogenic" or "uncertain". The reviewer chooses the class with a basis. A person approves it.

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
| Insertion | counts only inside a coding exon | SIRALOOM |

## Limits

- **Not tried with a file of a real patient.** Counted with gnomAD and compared with ClinVar:
  [`REARRANGEMENT_POPULATION_2026-12-27.md`](../validation/REARRANGEMENT_POPULATION_2026-12-27.md).
- Short reads miss many inversions and translocations, because their ends often lie in repeated DNA. The inversions of *F8* that cause many
  cases of severe hemophilia A are an example. **No finding does not mean no rearrangement**; a karyotype is not replaced.
- A change can cause disease without breaking a gene, by moving its control regions. In a study of 273 people with balanced changes and birth
  defects, 7.3 % disturbed such a region near a known gene (Redin 2017, [doi:10.1038/ng.3720](https://doi.org/10.1038/ng.3720)). This is not examined.
- Fusions of two genes, insertions near an exon and in introns, and complex changes (`<CPX>`) are not assessed. The report counts the last.
- Insertions written as a sequence belong to the SNV/indel analysis.
- Breakends that leave out or repeat a stretch can stand for a loss or a gain. No analysis reads them (the copy-number analysis reads `<DEL>`, `<DUP>`
  and `<CNV>`); the report says how many there were.
- A broken gene is not linked automatically with a small variant on the other copy. Relatives are not compared.
- These findings are left out of the ClinVar submission file.
