# Detailed check, January 2027

Each step is compared with its source or with a calculation written separately. "Checked in detail" means: the code of the step was
read, and real examples with a known answer were run, also difficult and wrong ones. Everything else is "not checked" here, whatever
older tests say; there is nothing in between. Practice data: chromosome 20 and parts of X; the gnomAD practice file ends at position 33,000,000 of chromosome 20.

## Group 1: reading the file, VEP, gnomAD, ClinVar

| Step | Compared with | Result | State |
|---|---|---|---|
| Splitting and moving indels to the standard place | own program (method of Tan et al. 2015), 1,500 difficult records, 1,832 alleles | 1,832 of 1,832 equal | checked in detail |
| A family file from upload to the list of variants | bcftools run separately, 19,407 alleles | 18,767 carried by somebody, all there; 640 missing, all of them alleles nobody carries | checked in detail |
| Sorting records by kind (large deletions, mitochondrial, `*`, gVCF) | code read | no fault | checked in detail |
| Strict check of the file format, caller profiles, index | the VCF standard and what bcftools 1.25 accepts: 28 kinds of odd records, 3,000 annotated records, 6 kinds of undeclared tags | faults N427 and N428 corrected, then no variant lost | checked in detail |
| Chromosome names | NCBI assembly reports | 50 of 50 chromosomes equal | checked in detail |
| GRCh37 to GRCh38 | ClinVar's two files, chromosomes 9 and X | 405,171 equal; 10 different: 2 are written differently in ClinVar, 8 lie in a part of X that exists twice; 252 set aside by name; 111 places with a new reference base, 242 genotypes rewritten there, all right | checked in detail |
| VEP: effect, DNA and protein name | Ensembl's server, release 116, 406 ClinVar variants, mostly indels, stops and splice sites | 406 of 406 equal | checked in detail |
| Breakdown of the RNA (PVS1) | own calculation from the RNA sequence, 173 variants | fault N419 corrected, then 173 of 173 equal | checked in detail |
| gnomAD numbers | official file 4.1, 150 variants, 579 values | 579 of 579 equal; chromosome X, 1,500 variants, 2,612 of 2,612 equal. With the file or its index gone every variant was "not listed": N429 corrected | checked in detail |
| ClinVar class and stars | NCBI's VCF of 28 December, chromosome 20, 18,400 variants | 8 classes differ: 3 changed between the releases, 5 belong to combinations of variants, which SIRALOOM keeps apart | checked in detail |

## Group 2: filters and family

| Step | Compared with | Result | State |
|---|---|---|---|
| Genotypes of the parents | the file, 56,301 genotypes | 54,379 equal; 1,923 written 0 because the person has another allele there; 2 from a place that the file lists twice | checked in detail |
| Dominant, recessive, X, new in the child | own calculation, 104 rare variants of the practice trio | fault N422 corrected, then all four lists equal (62, 85, 3, 1) | checked in detail |
| Rare or common | code read; gnomAD's file | fault N420 corrected | checked in detail |
| Order of the genes | Exomiser's own rank | SIRALOOM's own points removed (N418) | not checked: Exomiser itself was not run after the change (its data do not fit on this computer) |
| Stretches with identical copies | ten made-up genomes and exomes with known stretches: none, parents who are cousins, many reading errors, one whole chromosome, short ones | 169 to 176 of 176 million bases found, at most 0.1 million too much; both copies from one parent recognized on chromosome 15; stretches under 3 million bases are left out by design | checked in detail |

## Group 3: ACMG rules

| Step | Compared with | Result | State |
|---|---|---|---|
| Combining criteria to a class | table 5 of Richards et al. 2015, 359 combinations | 358 equal; the other one (very strong with one supporting is likely pathogenic) is ClinGen's recommendation with PM2 supporting | checked in detail |
| PM2, BA1, BS1 | code and text read | fault N421 corrected | checked in detail |
| PM5 | ClinGen expert panels, 1,750 variants | fault N423. The panels used PM5 for 56 % before; for 69 % where it now counts by itself | checked in detail |
| PP1 | the British guideline, which uses Jarvik and Browning 2016 (the paper itself was not open to me) | fault N424 corrected | checked in detail (dominant disease, one family; a person counts the others) |
| PP3 with PM1, PP1 with PP4 | Pejaver et al. 2022, Biesecker et al. 2024 (summary only) | N425: now named on the review page | checked in detail |
| PVS1 | 13,933 published changes of the Evidence Repository, read by Ensembl's VEP | where SIRALOOM gives very strong and the panel used PVS1: 1,651 of 1,680 the same strength. 41 more were refused or not named by the panel, mostly genes such as MYOC in which loss of function is not the cause; those genes are on no list, so SIRALOOM does not apply it there. 188 other changes, mostly near a splice site, got PVS1 from the panel, for example after an RNA study; a person must add that | checked in detail |
| PS1 | 136 variants with the same amino acid change in ClinVar | fault N434 corrected. With a pathogenic one the panels used PS1 for 30 and refused it for 19 | checked in detail |
| PM4, PM1, BP7 | the same 13,933 changes | fault N433 corrected. PM4: used by the panels for 187, refused for 36; for one amino acid nearly half used supporting, which the text now says. BP7 (the splicing score itself is not here): 1,002 used, 143 refused | checked in detail |
| PS2, PM6, PM3 | ClinGen's two documents, every cell of the tables | tables equal; the rule for one tested parent was missing (N438), corrected | checked in detail |
| PP2, BP1, BS2 | code read | count only for genes that the laboratory has put on its list | not checked: the lists are the laboratory's |
| Splicing score (PP3, BP4) | code read | the licensed scores are not on this computer | not checked |
| Frequency limits of the expert panels | the text of all 130 rule sets, read one by one | every limit that SIRALOOM proposes stands in the text; "less than or equal" was read as "less than"; the condition "no homozygotes" of eleven sets was not looked at (N430). Both corrected. The first reading accepted wrong numbers in the list of choices; the second found them: the upper end of a range for 25 sets, the share of patients for seven, and a rule for 14 genes that needs a value gnomAD does not give (N479, N480). All corrected, every changed proposal read again | checked in detail |
| How the expert panels combine criteria | the registry's own table and 6,887 published variants | fault N431 corrected: 6,744 equal to the panel's class, 6,658 before; 38 sets with their own points or document are left to the reviewer, and two sets for one gene too | checked in detail |
| Import of the rule sets, Evidence Repository | all 130 documents; the real download and the real service of ClinGen | faults N432 and N435 corrected | checked in detail |

PP2: the line that suggests it uses a gnomAD Z score of 2.0, which is SIRALOOM's own limit. The published one is 3.09. On 3,120 amino acid changes
2.0 agreed with the panels in 68 % and 3.09 in 56 %. The line never counts by itself.

## Group 4: report and reanalysis

| Step | Compared with | Result | State |
|---|---|---|---|
| Names, parents, classes and family table of 39 variants in a signed report | Ensembl's server (release 116), ClinVar, the family file; made-up parents with known answers | gene, DNA and protein name, transcript, zygosity, class and parents: 39 of 39 equal, also in the PDF. The list of criteria called PVS1 "not met" although the software had found it (N453), corrected | checked in detail |
| A new release of ClinVar | own comparison of the two releases | 2 of 2 changed variants named | checked in detail |
| A new release of gnomAD, own frequencies, VEP, OMIM, HGMD, HPO, HPO annotations, ClinGen validity | code read; each source once unchanged and once with changes made by hand | unchanged: nothing reported; every change that was made was named. The text claimed too much (N442), corrected | checked in detail |
| What a revised report says | code read | fault N426 corrected | checked in detail |
| Result line, secondary findings, coverage list, Arabic words | code read completely | faults N436 and N437 corrected | checked in detail |
| Message to the hospital (FHIR, HL7) | code read; every LOINC code asked at HL7's own terminology server | faults N436, N437 and N440 corrected. No real hospital system was there | checked in detail |
| Signed report | code read; one bit of the PDF changed, the PDF removed, a class changed in the database | the first two were refused; the third was not noticed (N439), corrected | checked in detail |

## Group 5: everything else

| Step | Compared with | Result | State |
|---|---|---|---|
| Sign-in, roles, one laboratory cannot see another | code of `auth/` read; a second laboratory with four of its roles asked all 96 reading addresses with the numbers of the first one, three roles tried 86 writing addresses; nobody signed in tried all 220 | nothing of the first laboratory was shown or changed; without sign-in only the version and health pages answer. The ClinGen rule sets belong to the installation: two laboratories on one installation would share them, so each laboratory needs its own | checked in detail |
| An analysis whose program is killed in the middle | the same file three times, twice with the worker killed during annotation | went on by itself after the waiting time; annotation, frequencies, family genotypes, evidence and criteria equal to the undisturbed run | checked in detail |
| Archiving an old analysis | code read; 38 pages of a signed analysis before and after | 34 equal; the list of all variants says that it is archived; 18,603 of 18,767 annotation rows removed | checked in detail |
| Erasing a patient | code read; one practice patient, then the whole database searched | rows and files gone, wrong number and wrong password refused; the number of the erased case still stood in reports of other patients (N441), corrected for new reports | checked in detail |
| License file: signature, dates, server, module | 14 altered or wrong licenses | all refused | checked in detail |
| License: moved server, clock, online check | code read; 28 tests with a moved server, a clock set back, no contact, an old list | no fault found | checked in detail |
| Settings of the laboratory | code read; every setting with a good value and 876 wrong ones | fault N444 corrected, no server error is left | checked in detail |
| Wrong requests to the program | 6,501 requests with wrong values to one practice case | one server error, corrected (N444) | checked in detail |
| Files on the disk, free space | code read; ten difficult file names | fault N443 corrected | checked in detail |
| Backup and restore | code read; restore on a new server, damaged, newer and older backups with a stand-in for Docker | fault N445 corrected | checked in detail |
| All menu pages and case tabs, director, English and Arabic | looked at; limits in Arabic were drawn in the wrong order (N455) | corrected | checked in detail |
| Every button, all six roles | every page and case tab: about 1,900 controls pressed or filled by a program, the review of one variant for three roles; each refusal looked at by hand | no server error. One button that a reviewer may not use was not switched off (N456), corrected. Buttons that send a file or need a text first were switched off in this run | checked in detail |
| Phone width | 24 pages for five roles, English and Arabic, looked at | fault N454 corrected | checked in detail |
| Installation, backup, restore, upgrade with Docker | code read; done by hand with real Docker, PostgreSQL, Redis and web server, with small stand-ins for SIRALOOM's own programs; 13 wrong answers, a killed service, lost data | fault N452 corrected. GitHub installs the real package at every release | checked in detail |
| The same with Apptainer | code read; done by hand with real Apptainer and the same stand-ins, also a worker at another address and killed services | fault N448 corrected | checked in detail |
| Kubernetes chart | every line read; installed, upgraded, removed and installed again at a real Kubernetes API server, which starts no containers; eleven kinds of settings | faults N449 to N451 corrected. GitHub starts the real package on a small cluster at every release | checked in detail |
| The program that runs the steps of an analysis (workflow) | code read completely; nine difficult files, among them no variant carried, only large changes, a wrong reference base, unknown genotypes; the gnomAD index removed before and during an analysis | the wrong file and the missing index were refused; faults N446 and N447 corrected | checked in detail |
| Background jobs (queue, restarts, retries) | read completely; the worker killed during the check of an upload, and a gene ranking left behind | faults N457 and N458 corrected: both go on one to two minutes after the start | checked in detail |
| Entries: case, patient, specimen, family, findings, follow-up | read completely; families and findings with known, difficult and wrong entries, two persons who save at the same time | faults N459 to N462 corrected | checked in detail |
| Reanalysis inbox, gene panels, access to cases, work list, emails, monitoring, command line, registration of data sources | read completely; 600 wrong requests; turnaround times with a known answer | faults N463 and N464 corrected | checked in detail |
| Installing and approving reference data: finding the files, copying, checksums, tests before use, approval, choice for an analysis | read completely; files of the wrong kind, a source deferred, decided from an old page, approved later; the bcftools test on the practice genome with a wrong checksum and a wrong version | faults N465, N466, N470 and N471 corrected | checked in detail |
| What an analysis keeps of the patient and family | read completely; another sample for a relative, before and after signing | faults N467 and N468 corrected | checked in detail |
| Identity of the reference genome | read completely; the published GA4GH checksum of a short sequence | equal | checked in detail |
| Comparing two analyses of one case (program for the command line) | read completely; run on a real pair of analyses | fault N469 corrected. That pair still cannot be compared row by row, because two of its sources carry no checksum; the program says so | checked in detail |
| Storage in Google's cloud, the GeneBe service | code read | neither is reachable from here; laboratories do not need them | not checked |
| Orders from a hospital system: characters that cannot be stored | code read; a good order, one with NUL and one with half of a character, in FHIR and HL7 | fault N474 corrected: one order could make the case list unreadable | checked in detail |
| Sign-in through the hospital's identity service | code read; tokens with the word "true", "false", nothing and a number, a wrong key, another program | fault N472 corrected. No real hospital service was used | checked in detail |
| Opening the reads in another program | code read; known positions in GRCh38, GRCh37 and a moved file | fault N473 corrected | checked in detail |
| What can change after the signature | code of all 27 addresses that change a decision or the quality of an analysis, watched by an automatic test; eight of them tried on signed and replaced reports in the practice laboratory | fault N475 corrected | checked in detail |
| Addresses without a sign-in | all 221 called on the running practice laboratory | no gap; the automatic test for this was blind and is corrected (N476) | checked in detail |
| ClinVar's words as evidence | code read; eleven wordings with a known meaning | fault N477 corrected | checked in detail |
| Approving rule sets and cut-offs | code read; an older and a newer version, limits that contradict each other | fault N481 corrected | checked in detail |
| Upload of large files in pieces | code read; 72 MB sent, the same piece twice at the same moment | fault N483 corrected | checked in detail |
| Orders refused more than once | code read; an unknown test, then another patient's order number | fault N482 corrected | checked in detail |
| Accounts, invitations, changes of role | code read; a colleague removed and invited again with a second sign-in step, in the browser | fault N484 corrected | checked in detail |
| Name check of a reported variant | code read; 3,000 stored names of genes without a protein, a wrong base, a missing version | fault N485 corrected. A complete report for such a gene was not made: the practice data hold chromosome 20 only | checked in detail |
| Findings read from a note | code read; eleven sentences with a known meaning | fault N486 corrected. Free text has more forms than these; a person accepts every finding | checked in detail |
| Coverage file | code read; ten ways to name a region | fault N487 corrected | checked in detail |
| The laboratory's own history of a variant | code read; a canceled analysis | fault N488 corrected | checked in detail |
| History package for an auditor | code read; the package of one signed case | 10 of 10 files equal to their fingerprints, all 363 events there | checked in detail |
| System page | code read; the practice laboratory with a wrong cut-off and a busy server | the wrong cut-off was named | checked in detail |
| Tables of the database | definitions read | no example belongs to it; the steps above use them | not checked |
| Other automatic tests that check nothing | every test that searches files or addresses | the two found before (N476) were the only ones | checked in detail |
| Code of the pages in the browser | all pages, their parts and the helper programs read; in the practice laboratory: a case without an analysis, the file of a relative, changing the browser tab while typing, a server that is away, numbers with a comma, saving one setting while typing in another | faults N489 to N502 corrected, several of them serious | checked in detail |
| Public website | code of all pages read; each figure has its record named beside it; the results PDF, the video and the first picture still showed the old order of the genes and its figures | replaced (N505); the other pictures and the three example reports are of December 2026 and were not made again | checked in detail |
| Texts of the pages and the server in English and Arabic (two lists, about 580,000 characters) | read from beginning to end, each English text beside its Arabic one; no native speaker has read them | faults N503 and N504 corrected | checked in detail |

How much was read: 99.6 % of the characters of the server code, counted by a program from what was shown during this check. The rest are mostly
long Arabic sentences cut at the edge of the screen. Reading finds many faults, not all: the wrong cut-offs (N479, N480) stood in code that had
been read before.

## What this does not prove

No full exome or genome was run after these corrections, and no geneticist has looked at the result. Until one package has passed a
complete round without a serious fault, no laboratory should get it.
