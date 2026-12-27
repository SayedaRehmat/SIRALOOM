# Mobile element rules on ClinVar and gnomAD

`scripts/validation/mobile_elements.py`, with MANE 1.5, the ClinGen lists and gnomAD-SV 4.1 of 27 December 2026. **This is not a clinical
validation:** the rules were chosen after a look at these data, and no file of a caller was used.

- **Known insertions in ClinVar:** 16 that laboratories call pathogenic or likely pathogenic and that are described in a coding sequence.
  15 are shown: 8 as likely pathogenic, 1 (*MAK*) as pathogenic from the list of known insertions, 6 as uncertain. One is not shown: LINE-1
  in *CYBB*, 262 bases before an exon.
- **How much work:** an average person carries about 0.5 rare mobile elements that the rules show: 0.1 in a coding exon, 0.38 near one,
  0.03 in an exon that is not translated. Without a gene panel this comes on top of the other changes of that analysis.
- 87 rare mobile elements per person are counted and not shown.
- gnomAD places the *MAK* insertion 13 bases from the place in ClinVar. Callers differ like this because the ends of an insertion repeat the
  sequence around it; the program accepts 50 bases.

```
Known insertions of the program
  FKTN 9:105639656: PATHOGENIC
  TAF1 X:71440493: PATHOGENIC
  BRCA2 13:32319165: PATHOGENIC
  MAK 6:10791693: PATHOGENIC
Insertions of ClinVar
  ATM c.7788+27 LINE1: VUS; A mobile element lies in ATM (NM_000051.4), intron 52, 27 bases from the coding sequence. It can change the splicing
  BRCA2 c.8829 ALU: LIKELY_PATHOGENIC; A mobile element lies in BRCA2 (NM_000059.4), exon 22; it affects 14% of the coding sequence
  BRCA2 c.2829 ALU: LIKELY_PATHOGENIC; A mobile element lies in BRCA2 (NM_000059.4), exon 11; it affects 72% of the coding sequence
  BRCA2 c.3390 ALU: LIKELY_PATHOGENIC; A mobile element lies in BRCA2 (NM_000059.4), exon 11; it affects 67% of the coding sequence
  BRCA1 c.2692 ALU: LIKELY_PATHOGENIC; A mobile element lies in BRCA1 (NM_007294.4), exon 10; it affects 52% of the coding sequence
  SDHB c.256 ALU: LIKELY_PATHOGENIC; A mobile element lies in SDHB (NM_003000.3), exon 3; it affects 70% of the coding sequence
  SDHB c.251 ALU: LIKELY_PATHOGENIC; A mobile element lies in SDHB (NM_003000.3), exon 3; it affects 70% of the coding sequence
  FBN1 c.1783 ALU: LIKELY_PATHOGENIC; A mobile element lies in FBN1 (NM_000138.5), exon 15; it affects 79% of the coding sequence
  PTEN c.545 ALU: LIKELY_PATHOGENIC; A mobile element lies in PTEN (NM_000314.8), exon 6; it affects 55% of the coding sequence
  MAK c.1297 ALU: PATHOGENIC; Known cause of disease: an Alu insertion at this place in MAK causes retinitis pigmentosa
  OCRL c.2557 LINE1: VUS; A mobile element lies in OCRL (NM_000276.4), exon 23; it affects 6% of the coding sequence
  GK c.338-52 ALU: VUS; A mobile element lies in GK (NM_001205019.2), intron 4, 51 bases from the coding sequence. It can change the splicing
  CYBB c.484-262 LINE1: NO_GENE; -
  CASR c.2628 ALU: VUS; A mobile element lies in CASR (NM_000388.4), exon 7; it affects 19% of the coding sequence
  FKTN c.911-24 ME: VUS; A mobile element lies in FKTN (NM_001079802.2), intron 8, 23 bases from the coding sequence. It can change the splicing
  F8 c.3065 LINE1: LIKELY_PATHOGENIC; A mobile element lies in F8 (NM_000132.4), exon 14; it affects 57% of the coding sequence
Rare insertions of gnomAD: sites, and average number per person
  mobile element | NO_GENE | -: 214993 sites, 87.477
  mobile element | coding exon | LIKELY_PATHOGENIC: 7 sites, 0.002
  mobile element | coding exon | VUS: 679 sites, 0.095
  mobile element | exon that is not translated | VUS: 218 sites, 0.029
  mobile element | known | PATHOGENIC: 1 sites, 0.001
  mobile element | near a coding exon | VUS: 1359 sites, 0.379
  other insertion | NO_GENE | -: 66194 sites, 61.876
  other insertion | coding exon | LIKELY_PATHOGENIC: 8 sites, 0.004
  other insertion | coding exon | VUS: 336 sites, 0.181
```
