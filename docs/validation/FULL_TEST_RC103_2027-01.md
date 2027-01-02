# Full test of package rc103, January 2027

The package 1.0.0-rc103 (SHA-256 33e24182d11de011a9376918ed1adb2688b036c7be5b8f9e414b9334bf767991) is installed on an empty rented
server (16 processors, 64 GB) and used through the browser, as a new laboratory would use it. This is a test of the software by its
developer, not a clinical validation. A program moves the mouse and types; the pictures are looked at afterwards.

Marks: **passed with proof**, or **not passed / not tested**. There is nothing in between.

## The right answers, written down before the cases were started (2 January 2027)

The sequencing files are public (Genome in a Bottle). Variants and clinical findings are of published patients
(GA4GH Phenopacket Store); each variant was added to a public file as one more line. The people of the files have no diagnosis.

| Case | File | Caller | Right answer | Source |
|---|---|---|---|---|
| 1 | exome HG002 | DRAGEN | GLRA1 chr5:151886762 T>A, one copy | PMID 24969041 |
| 2 | exome HG002 | GATK | NSUN2 chr5:6611067 G>A, two copies | PMID 22541559 |
| 3 | exome HG002 | DeepVariant | SUPT7L chr2:27661144 dup and chr2:27661323 C>T; not known if on different copies | PMID 38592547 |
| 4 | exome family | DRAGEN | FBRSL1 chr12:132508348 C>T, new in the child | PMID 32424618 |
| 5 | whole genome HG002 | DRAGEN | KIF5A chr12:57569274 C>T, one copy | PMID 15452312 |
| 6 | whole genome family | DRAGEN | CAD chr2:27226130 G>A from the father, chr2:27242098 G>A from the mother | PMID 25678555 |
| 7 (difficult) | exome of the father HG003 | DRAGEN | IRF6 chr1:209792278 AGCTGA>CTCCAGAAC, one copy; six bases replaced by nine | PMID 41046129 |
| 8 (difficult) | exome of the mother HG004 | DRAGEN | DHRS3 chr1:12580534 C>T, two copies; missense, a gene with little known | PMID 40519748 |
| 9 (GRCh37) | chromosomes 7 and 17 of HG002, NIST 4.2.1 | benchmark | POT1 chr7:124493119 A>G in GRCh37 must become chr7:124853065 A>G in GRCh38 | PMID 35420632 |
| 10 (nobody ill) | exome HG003 | DRAGEN | no finding recorded and no disease variant added: the report must not name a diagnosis by itself | the file |

| Part | Right answer | Where it comes from |
|---|---|---|
| Nothing is lost | every alternative allele that the person carries on chromosomes 1 to 22, X and Y is in SIRALOOM, and no other; the rest is counted by kind | the delivered file, counted with bcftools norm outside SIRALOOM |
| Genotypes of the relatives | as in the file | bcftools query |
| Gene, effect, protein | as Ensembl VEP gives them | Ensembl REST, release 116 |
| gnomAD frequency | as in the file | gnomAD 4.1, asked directly |
| ClinVar class | as at NCBI | ClinVar VCF of the same month |
| Gene order | rank and score of each gene equal to the result file of Exomiser | Exomiser's own output |
| Wrong files | each is refused, or kept with a clear warning; nothing is analyzed under a wrong name | the VCF standard and the sample names |
| Report | every value in the PDF equal to the database and to the decision of the person | read line by line |
| Roles | what a role must not do is refused by the server, not only hidden | the table of roles in the manual |
| After a stop | the analysis goes on, and the counts are the same as without the stop | count before and after |
| Backup and upgrade | the restored laboratory is equal: patients, decisions, files, fingerprints | count and SHA-256 |
| Another laboratory, a stranger | sees nothing | each address asked without and with a foreign account |

## Results (being filled in)

| Part | What was compared | Result | Proof | Mark |
|---|---|---|---|---|
| 12a. A stranger | each of the 222 addresses of the program, asked without sign-in and with three false tokens | 212 ask for a sign-in; the others are the sign-in itself, invitations, which need their own secret number, and version and health | server of this test, 2 January 2027, 15:30 UTC | passed with proof |
| 12b. Guessing a password | 12 wrong passwords for one account | locked from the 6th on, also for the right password; an unknown address gets the same answer as a wrong password | same | passed with proof |
| 7a. Pages of a new laboratory | 16 pages, 6 roles, 2 languages (192 views); the director's pages looked at | no refused request, nothing cut off; in Arabic only names and quotations are English | same | passed with proof |
| 12c. Changed license file | a real, signed license file, changed in 12 single ways (end date, number of analyses also by one only, accounts, edition, laboratory, server code, online check, installation; lines removed) and uploaded; 5 further changes (several values, foreign signature, no signature) | all refused: "damaged or was not signed by SIRALOOM"; the laboratory stays without license | same, 15:36 UTC | passed with proof |
| 12d. License of another laboratory | two unchanged older licenses, uploaded; then with their installation ID copied into the settings of the server; enforcement switched off in the settings; an own key with an own license | all refused; the settings have no effect on the package for sale | same, one-off containers with the settings of the laboratory | passed with proof |
