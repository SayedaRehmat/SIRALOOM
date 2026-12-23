# Practice in the roles of a laboratory, 23 December 2026

Question: when a geneticist changes a cut-off, a laboratory installs licensed data, or an inspector asks for proof, does
SIRALOOM really do it, or is it only written somewhere? Everything was done in the running system (browser and API) on
the chromosome 20 family case, then checked against answers written down before.

**What this is not:** no geneticist approved a value, no licence was obtained, no authority was asked. The licensed files
were practice files in the publishers' own layout with invented values. HPO disease annotations (2026-12-09), the HPO gene
list and ClinGen gene-disease validity (2026-12-23) were the real public files. Each laboratory repeats this with its own files.

## 1. Licensed data: install, approve, run, combine, report

OMIM genemap2, HGMD Professional, SpliceAI, CADD (and HPO annotations, ClinGen validity) were installed by the
bioinformatician and approved by the director on the page Reference data; then an analysis was run (14,257 variants, 20 candidates).

| Expected answer | Result |
|---|---|
| SpliceAI at 8 variants (0.00 to 0.97, two of them indels) | 8 of 8 |
| CADD at 4 variants (one indel) | 4 of 4 |
| HGMD class at 4 variants (DM, DM?, DP, R); none for another allele at the same position | 5 of 5 |
| OMIM diseases of 3 genes, "[non-disease]" entry left out | 3 of 3 |
| PP3, BP4 from SpliceAI alone and together with REVEL at 7 variants | 7 of 7 after the corrections below |
| Sources, diseases and scores in the report | present |

Found by this practice and corrected:

| Fault | Effect in a laboratory | Now |
|---|---|---|
| The Review page did not show the ClinVar and HGMD records | The person who decides the class did not see them there (they were on the Variants page and in the automatic rules) | Own section at the top; they can be linked to a criterion |
| HPO disease annotations were installed and approved but never used | The file names diseases, not genes; nothing connected the two | The HPO gene list is installed with it; the page shows which findings of the patient belong to the disease |
| A release installed a second time was refused during the analysis | Approved, but silent in the case | Accepted |
| With SpliceAI installed, a new nonsense variant with a quiet splicing score received BP4 | One wrong point towards benign | A splicing score alone is no benign evidence for a protein-changing variant |
| PP3 from SpliceAI was proposed at a splice site where PVS1 is judged | The same effect could be counted twice | The reviewer decides (a geneticist should confirm this rule) |
| CADD was not read between genes | Missing score | Read |
| An HGMD file for GRCh37, an empty and a cut-off file could be approved, with the text "known answers were read correctly" | Every variant "not in HGMD" | Refused with the reason |
| A partial file (few chromosomes) was not mentioned | Silent gaps | Named before approval |

Files refused with a clear message: no index, cut off, empty, renamed column, GRCh37, OMIM login page saved as file, no licence entered.

**New for every analysis:** the table "What each source gave" (Analysis tab): how often each source was asked and answered. A
source that is approved but never asked, or never answers, is a limitation of the analysis and is named.

## 2. A geneticist's cut-offs

BA1 was changed from 0.05 to 0.005 and PM2 from 0.0001 to 0.00002 on the page ACMG specifications. SIRALOOM refused both until the
quoted laboratory text contained the number; then the director approved again. In the next analysis BA1 was newly met at 3 variants
and PM2 no longer met at 3, exactly those with a frequency between the old and new values. Where fewer than 2,000 alleles are
known, the reviewer decides. The published values were set back.

## 3. An inspector's questions

| Question | Answer of the system |
|---|---|
| Signed report changed on the disk | Not opened: "failed integrity verification" |
| Class changed after sign-out | Refused; a reanalysis is needed |
| Bioinformatician or scientist signs, bioinformatician gives a class | Refused |
| Seven wrong passwords | Account locked for a time |
| Audit entry changed directly in the database | **Was not noticed before.** Now the daily check recalculates the newest 20,000 entries and names it |

## 4. Not covered

Real OMIM, HGMD, SpliceAI and CADD files; their size and speed; Exomiser on this case (stand-in); a genome with all sources;
a person changing the database and recalculating every later hash (needs the backup comparison).
