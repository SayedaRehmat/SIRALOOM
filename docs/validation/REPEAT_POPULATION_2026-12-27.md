# Repeat rules on 19,241 people of gnomAD

`scripts/validation/repeat_population.py` applied the rules to the ExpansionHunter genotypes that gnomAD published
(`gnomAD_STR_genotypes__2022_01_20.tsv.gz`, release 3.1.3, GRCh38).

**This is not a validation with known results.** Nobody confirmed these lengths by another method, and the health of the people is not
known. It counts how often a person would have to decide, and it shows where short reads give no reliable length.

- On average 0.17 findings per person. A third of them are expansions of TCF4 (an eye disease of old age), which about 1 in 20 people have.
- The first version of the rules asked for a decision whenever the margin of a normal length reached the disease range. That gave more than
  four findings per person. Now such a length is listed, and printed in the report, as "no reliable result".
- FMR1 has no reliable result in 11 % of the people, PHOX2B and PRDM12 in 12 to 13 %. **A normal genome with short reads does not exclude these diseases.**
- Loci with a second motif (BEAN1, DAB1, MARCHF6, SAMD12, STARD7, RFC1): ExpansionHunter counts the harmless motif. Long repeats are
  "motif unknown", not a finding.
- The file has no kind of reads (SO). A length without a margin was counted as spanned. A laboratory file has this field.
- Six of the 50 loci are not in the gnomAD file.

"To decide" is the share of people with a finding. RFC1 is listed by motif; its first two rows are 55 people in all.

```
Locus                 Motif    People  To decide  Categories
CANVAS_RFC1           AAGGG        26   100.00%   SIZE_UNCERTAIN 26
CANVAS_RFC1           GAAAG        29   100.00%   SIZE_UNCERTAIN 29
FECD3_TCF4            CAG       19241     5.30%   EXPANDED 814, SIZE_UNCERTAIN 205, INTERMEDIATE 81, NO_RESULT 11
FXS_FMR1              CGG       19180     1.82%   NO_RESULT 2170, SIZE_UNCERTAIN 307, PREMUTATION 43, INTERMEDIATE 19
SCA8_ATXN8OS          CTG       19240     1.36%   SIZE_UNCERTAIN 167, EXPANDED 95, NO_RESULT 9
SCA17_TBP             GCA       19241     1.07%   NO_RESULT 1002, REDUCED 106, SIZE_UNCERTAIN 98, EXPANDED 1
FRAXE_AFF2            GCC       19159     1.03%   NO_RESULT 651, SIZE_UNCERTAIN 198, INTERMEDIATE 34
FRDA_FXN              GAA       19241     0.81%   CARRIER 99, SIZE_UNCERTAIN 56, NO_RESULT 23, INTERMEDIATE 17
EPM1_CSTB             CGCGGGGCGGGG  19241     0.71%   SIZE_UNCERTAIN 136, INTERMEDIATE 95, NO_RESULT 7, CARRIER 1
OPDM2_GIPC1           CCG       19241     0.71%   SIZE_UNCERTAIN 133, INTERMEDIATE 46, NO_RESULT 14, EXPANDED 3
NIID_NOTCH2NLC        GGC       19234     0.60%   SIZE_UNCERTAIN 115, NO_RESULT 101, INTERMEDIATE 7
DM2_CNBP              CAGG      19241     0.56%   INTERMEDIATE 190, SIZE_UNCERTAIN 105, EXPANDED 2
SCA1_ATXN1            TGC       19241     0.52%   INTERMEDIATE 914, NO_RESULT 240, SIZE_UNCERTAIN 68, EXPANDED 33
HD_HTT                CAG       19240     0.34%   INTERMEDIATE 929, SIZE_UNCERTAIN 41, NO_RESULT 22, REDUCED 21, EXPANDED 3
FTDALS1_C9orf72       GGCCCC    19241     0.28%   NO_RESULT 297, SIZE_UNCERTAIN 47, REDUCED 6
EIEE1_ARX             NGC       19151     0.18%   NO_RESULT 1930, CARRIER 24, EXPANDED 10
SCA10_ATXN10          ATTCT     19241     0.16%   SIZE_UNCERTAIN 31
CCHS_PHOX2B           GCN       19241     0.10%   NO_RESULT 2373, EXPANDED 13, INTERMEDIATE 12, REDUCED 6
SCA2_ATXN2            GCT       19240     0.09%   INTERMEDIATE 259, NO_RESULT 225, REDUCED 9, SIZE_UNCERTAIN 7, EXPANDED 2
DM1_DMPK              CAG       19241     0.08%   INTERMEDIATE 38, SIZE_UNCERTAIN 10, EXPANDED 6
HSAN-VIII_PRDM12      GCC       19241     0.08%   NO_RESULT 2424, INTERMEDIATE 63, CARRIER 8, SIZE_UNCERTAIN 8
SBMA_AR               GCA       19127     0.07%   NO_RESULT 85, INTERMEDIATE 14, CARRIER 5, EXPANDED 5, SIZE_UNCERTAIN 3
PRTS_ARX              NGC       19147     0.06%   NO_RESULT 2100, INTERMEDIATE 11, CARRIER 8, EXPANDED 4
BPES_FOXL2            NGC       19238     0.05%   NO_RESULT 336, EXPANDED 10
SCA3_ATXN3            GCT       19241     0.04%   NO_RESULT 35, REDUCED 8
OPML1_NUTM2B-AS1      GGC       19223     0.04%   INTERMEDIATE 384, SIZE_UNCERTAIN 7, NO_RESULT 2
HPE5_ZIC2             GCN       19241     0.03%   NO_RESULT 1447, INTERMEDIATE 142, EXPANDED 6
CCD_RUNX2             GCN       19238     0.03%   NO_RESULT 892, INTERMEDIATE 6, EXPANDED 5
GDPAG_GLS             GCA       19241     0.03%   SIZE_UNCERTAIN 5
SCA7_ATXN7            GCA       19241     0.02%   NO_RESULT 1240, INTERMEDIATE 5, REDUCED 3, SIZE_UNCERTAIN 1
OPMD_PABPN1           GCG       19241     0.02%   NO_RESULT 310, EXPANDED 4
HDL2_JPH3             CTG       19241     0.01%   INTERMEDIATE 31, EXPANDED 2
OPDM1_LRP12           CGC       19241     0.01%   NO_RESULT 36, EXPANDED 2
SCA12_PPP2R2B         GCT       19241     0.01%   INTERMEDIATE 4, REDUCED 2, NO_RESULT 1
DRPLA_ATN1            CAG       19239     0.01%   INTERMEDIATE 2, NO_RESULT 2, SIZE_UNCERTAIN 1
SPD1_HOXD13           GCG       19241     0.01%   INTERMEDIATE 511, NO_RESULT 306, EXPANDED 1
SCA36_NOP56           GGCCTG    19241     0.01%   NO_RESULT 3, INTERMEDIATE 2, SIZE_UNCERTAIN 1
SCA31_BEAN1           TAAAA     18639     0.00%   MOTIF_UNKNOWN 7376
SCA6_CACNA1A          CTG       19238     0.00%   NO_RESULT 11, INTERMEDIATE 4
SCA37_DAB1            AAAAT     19235     0.00%   MOTIF_UNKNOWN 3936
FAME3_MARCHF6         ATTTT     19193     0.00%   MOTIF_UNKNOWN 2389
CANVAS_RFC1           AAAAG     15844     0.00%   INTERMEDIATE 7044, MOTIF_UNKNOWN 2011
FAME1_SAMD12          TAAAA     18822     0.00%   MOTIF_UNKNOWN 6621
FAME2_STARD7          AAAAT     15842     0.00%   MOTIF_UNKNOWN 2023

Loci: 44. Findings to decide on per person, on average: 0.17
```
