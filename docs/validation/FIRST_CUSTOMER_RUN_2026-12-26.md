# First customer run, 25 and 26 December 2026

SIRALOOM was installed on an empty server from the release package and then used only through the browser, as a new
laboratory would. This is a software test, not a clinical validation.

**The patients.** 100 patients from published articles (GA4GH Phenopacket Store), drawn at random and not used before.
Their disease-causing variants and clinical features are real. Their sequencing files are not public, so each variant was
placed into the public exome of HG002 (Genome in a Bottle), as called by GATK, DeepVariant, DRAGEN, FreeBayes, bcftools or
Strelka2. A test script operated the browser; no geneticist reviewed the cases.

| Measure | Result |
| --- | --- |
| Published variants found | 117 of 117 |
| Zygosity as published | 117 of 117 |
| Published gene at rank 1 / first 5 / first 20 | 68 / 84 / 90 of 100 |
| The same before the correction N213, which was made with these patients in view | 61 / 80 / 87 of 100 |
| Cases with a signed PDF report | 100 of 100 |

The rank leaves out the class given by a person. One published gene (P094, RBSN) is not a candidate: the variant has a
frequency of 1.06% in one population, above the limit of 1%. All rows: `data/first-customer-run-100-patients.csv`.

The class from the automatic criteria alone is "uncertain" for most variants. Literature, functional studies and family
evidence are decided by a person.

| Family or genome | Result |
| --- | --- |
| Exome trio, GATK | UBAP2L de novo at rank 1; LONP1 in trans at rank 2; sex of all three correct after N215 |
| Whole genome, DRAGEN, 4.9 million records | KDM6A at rank 1, one copy in a boy |
| Whole genome trio, benchmark files put together, no chromosome X | SPTA1 de novo at rank 1; PAH in trans at rank 2; ACADVL two copies at rank 3; two GAA variants shown as both from the mother; LDLR shown as from the healthy father |

**Limits.** The faults found (N191 to N218 in `FAILURE_MODES.md`) were corrected during the run, so the patients were
not all analyzed with the last version. All exomes have the same person as background. The server had 16 processors and
64 GB of memory; the database took 137 GB for these 104 analyses.
