# Rearrangement rules on gnomAD and ClinVar

`scripts/validation/rearrangement_population.py`, with gnomAD-SV 4.1, MANE 1.4, the ClinGen lists of 27 December 2026 and ClinVar's
`variant_summary.txt.gz` of the same day. **This is not a clinical validation:** the rules were chosen after a look at these data.
Mobile elements near an exon were added later and are counted in [`MOBILE_ELEMENTS_2026-12-27.md`](MOBILE_ELEMENTS_2026-12-27.md).

- **How much work:** an average person carries about 0.3 rare complete changes (inversions, translocations, insertions) that break a gene, nearly
  all of them insertions, and about 0.3 single junctions that the rules show.
- **Single junctions** (gnomAD: BND, all marked as unresolved) would be 29 per person with the 1 % limit. Therefore a single junction is shown
  only in a gene that ClinGen lists for the loss of one copy, and only when fewer than 1 in 10,000 chromosomes of gnomAD have it.
- **ClinVar, inversions of 50 bases or more:** 24 of 26 that laboratories call pathogenic or likely pathogenic break a gene and would be shown,
  13 with the proposal "likely pathogenic" and 11 as uncertain. Two are not shown: one inside an intron of *PRKN*, one that breaks no gene.
  None was proposed as benign; the program never proposes that.
- One inversion that a laboratory calls uncertain is proposed as likely pathogenic.
- The first version left out genes that ClinGen does not list. It missed 7 more of these 26, for example in *APOA1*, *PCCA* and *SGCB*.

Sites are changes in the file; the second number is the average number per person.

```
gnomAD: sites, and average number per person
  BND not passed  CANDIDATE VUS: 4368 sites, 0.265; COMMON: 147864 sites, 7870.512; GENE_WITHOUT_EVIDENCE: 31208 sites, 1.916; NO_GENE: 26957 sites, 1.754
  CTX PASS        CANDIDATE LIKELY_PATHOGENIC: 1 sites, 0.000; CANDIDATE VUS: 91 sites, 0.002
  CTX not passed  COMMON: 7 sites, 2.386
  INS PASS        CANDIDATE LIKELY_PATHOGENIC: 15 sites, 0.006; CANDIDATE VUS: 1016 sites, 0.278; COMMON: 12389 sites, 4297.257; NO_GENE: 282764 sites, 149.762
  INS not passed  CANDIDATE VUS: 17 sites, 0.028; COMMON: 2748 sites, 984.993; NO_GENE: 5696 sites, 14.629
  INV PASS        CANDIDATE LIKELY_PATHOGENIC: 3 sites, 0.000; CANDIDATE VUS: 378 sites, 0.022; COMMON: 43 sites, 16.544; NO_GENE: 1761 sites, 0.459
  INV not passed  CANDIDATE VUS: 1 sites, 0.000; NO_GENE: 7 sites, 0.000

ClinVar: inversions of 50 bases or more on GRCh38, by class in ClinVar
  Likely pathogenic: {'VUS': 6, 'NO_GENE': 1, 'LIKELY_PATHOGENIC': 4}
  Pathogenic: {'VUS': 5, 'LIKELY_PATHOGENIC': 9, 'NO_GENE': 1}
  Uncertain significance: {'LIKELY_PATHOGENIC': 1, 'VUS': 5, 'NO_GENE': 1}
  no classification for the single variant: {'VUS': 3}
  17918 NC_000011.10:g.116830247_116836307inv | ClinVar Pathogenic | VUS | APOA1 exon 4 62% score None, APOC3 intron 1 100% score None
  90611 NM_000251.2(MSH2):c.1277-?_*(272_?)inv | ClinVar Pathogenic | LIKELY_PATHOGENIC | MSH2 intron 7 to exon 16 55% score 3
  626310 NC_000004.12:g.8398067_17505522inv | ClinVar Pathogenic | VUS | ACOX3 intron 8 58% score None, QDPR intron 2 73% score None
  627499 NM_005219.5(DIAPH1):c.3575-50_3661+36inv | ClinVar Likely pathogenic | VUS | DIAPH1 intron 26 to intron 27 2% score 30
  635965 NC_000023.11:g.86041956_86048370inv | ClinVar Pathogenic | LIKELY_PATHOGENIC | CHM intron 1 98% score 3
  638576 NC_000023.11:g.48681722_48688043inv | ClinVar Pathogenic | LIKELY_PATHOGENIC | WAS intron 7 51% score 3
  1027679 NM_004562.3(PRKN):c.618+7842_618+7934inv | ClinVar Pathogenic | NO_GENE | 
  1074817 NM_001005242.3(PKP2):c.1217_1379-790inv | ClinVar Pathogenic | VUS | PKP2 exon 5 to intron 5 6% score 3
  1678524 NC_000017.11:g.30660608_31159168inv | ClinVar Pathogenic | LIKELY_PATHOGENIC | NF1 intron 3 97% score 3
  1693165 NC_000002.12:g.216370024_216479573inv | ClinVar Likely pathogenic | VUS | MARCHF4 exon 1 81% score None, SMARCAL1 intron 17 8% score None
  1701464 NM_023067.4(FOXL2):c.673_*315inv (p.Ala225_Leu376delinsTrpAlaGlyAspAla | ClinVar Pathogenic | LIKELY_PATHOGENIC | FOXL2 exon 1 to exon 1 41% score 3
  1800339 NM_000038.6(APC):c.934-303_1312+190inv | ClinVar Pathogenic | VUS | APC intron 9 to intron 10 4% score 3
  1879783 NM_001282531.3(ADNP):c.-89-3923_201+2793inv | ClinVar Likely pathogenic | VUS | ADNP intron 2 to intron 5 6% score 3
  2583165 Single allele | ClinVar Likely pathogenic | VUS | CDYL intron 1 99% score None, GMDS intron 9 12% score None
  2672311 Single allele | ClinVar Likely pathogenic | NO_GENE | 
  3240031 NM_000282.4(PCCA):c.449_468+437inv | ClinVar Likely pathogenic | VUS | PCCA exon 6 to intron 6 1% score None
  3764742 Single allele | ClinVar Pathogenic | LIKELY_PATHOGENIC | DMD intron 44 42% score 3, NHS intron 1 89% score 3
  3764743 Single allele | ClinVar Pathogenic | LIKELY_PATHOGENIC | DMD intron 44 42% score 3
  4077503 NM_000232.5(SGCB):c.34-393_243+1479inv | ClinVar Likely pathogenic | VUS | SGCB intron 1 to intron 2 22% score None
  4086266 NC_000017.11:g.36934029_37729547inv | ClinVar Likely pathogenic | LIKELY_PATHOGENIC | HNF1B intron 4 38% score 3
  4280325 NC_000012.12:g.56173943_56407078inv | ClinVar Pathogenic | VUS | SMARCC2 intron 16 60% score None
  4845658 NC_000007.14:g.69938691_95720897inv | ClinVar Likely pathogenic | LIKELY_PATHOGENIC | AUTS2 intron 2 86% score 3
  4857746 Single allele | ClinVar Likely pathogenic | LIKELY_PATHOGENIC | HMGA2 intron 1 66% score 3, PDZRN4 exon 4 66% score None
  4880191 NC_000002.12:g.47406871_47425934inv | ClinVar Pathogenic | LIKELY_PATHOGENIC | MSH2 intron 1 to intron 6 31% score 3
  5043620 NC_000010.11:g.86859494_91323500inv | ClinVar Likely pathogenic | LIKELY_PATHOGENIC | BMPR1A intron 2 100% score 3
  5044297 NC_000023.11:g.31072874_31349618inv | ClinVar Pathogenic | LIKELY_PATHOGENIC | DMD intron 60 18% score 3
```
