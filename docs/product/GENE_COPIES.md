# SMN1 (spinal muscular atrophy) and alpha-globin (alpha-thalassemia)

Status: research preview, **turned off** in every installation. Not part of the 1.0.0 package.

SMN1 and SMN2 are almost the same, and so are HBA1 and HBA2. Ordinary variant and copy-number callers cannot tell them apart. They need
a caller of their own or a laboratory method. **SIRALOOM does not count the copies. It reads that result and says what it means.**

## What it does

1. Takes a result into the case:
   - DRAGEN `<sample>.targeted.json` (as documented for versions 4.3 to 4.5),
   - SMNCopyNumberCaller, `.tsv` or `.json`,
   - Paraphase, `<sample>.paraphase.json`,
   - or typed in by a person, for example from MLPA or gap-PCR.
2. Refuses a file of another sample. If the file does not name its sample, a person must confirm it.
3. Says what the result means, in fixed sentences from the publications below. A value that is missing or marked as doubtful stays unknown.
4. Proposes a class for each changed chromosome. The reviewer can choose another class with a basis. A person approves it.
5. Prints the result in the report, **also when it is normal**. If people decide not to report anything found in a gene, for example a
   carrier result nobody asked for, the result of that gene is left out of the report.

The report can hold this analysis alone or together with the other analyses of the case.

## Turning it on

1. Compare your own caller or method with samples of known result (for SMN1: 0, 1, 2 and 3 copies; for alpha-globin: the deletions of your region).
2. The laboratory director turns it on: Settings, Interpretation, SMN1 and alpha-globin interpretation.
3. In a case: Analysis, "Add a result for SMN1 or alpha-globin".

The license must include the module `germline-gene-copy-interpretation`. No reference data has to be installed.

## Choices a medical geneticist must approve

| Choice | Now | From |
|---|---|---|
| SMN1: 0 copies / 1 copy | cause of SMA / carrier; both proposed as pathogenic | Milligan 2022 |
| SMN1: 2 copies with c.\*3+80T>G or c.\*211_\*212del | uncertain, "higher risk of being a carrier" | Milligan 2022 |
| The same, predicted by DRAGEN 4.5 without these variants | uncertain, no risk is given | SIRALOOM |
| SMN1: 2 or more copies otherwise | not a carrier by copies; the remaining risk is printed as a range over all origins | Milligan 2022, Table 1 |
| Expected SMA type by SMN2 copies and c.859G>C | printed only when SMN1 is 0, with a warning | Milligan 2022 |
| −α20.5 | no working gene on that chromosome | Harteveld and Higgs 2010 |
| Changes that are not deletions | the list of Table 1 is proposed as pathogenic, without its two combined changes; everything else is uncertain | Harteveld and Higgs 2010 |
| Two alpha-globin genes missing or changed, one of them not by a deletion | "needs clarification", no disease is named | SIRALOOM |
| ααα | uncertain; harmless alone, with a note to look at HBB | SIRALOOM |

Sources: Milligan et al. 2022, Genes 13:1657, [doi:10.3390/genes13091657](https://doi.org/10.3390/genes13091657) (PMID 36140824).
Harteveld and Higgs 2010, Orphanet J Rare Dis 5:13, [doi:10.1186/1750-1172-5-13](https://doi.org/10.1186/1750-1172-5-13) (PMID 20507641).

## Limits

- **Not tried with a file of a real patient.** The files in the tests follow the documentation of the three programs.
- About 5 % of patients with SMA have one lost copy and a small variant in the other. That variant is not part of this result. With one
  copy the page says so; it is not linked automatically with an SNV/indel finding.
- The files do not say on which chromosome a change of HBA1 or HBA2 lies, and whether it is in HBA1 or HBA2.
- Paraphase does not see deletions of both alpha-globin genes in targeted data. The page says so.
- Rare deletions, deletions of the regulatory region (MCS-R2) and beta-thalassemia are not part of this result.
- The remaining risk by origin is not chosen for the patient; the report gives the range.
- Results of these genes are left out of the ClinVar submission file.
- Relatives' results are not compared automatically.
