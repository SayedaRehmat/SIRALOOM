# SIRALOOM user manual

Germline SNV and indel interpretation for the laboratory. For everybody who works with SIRALOOM: director, clinical geneticist, reviewer, bioinformatician, laboratory scientist and administrator. Installing and running the server is described in the installation guide.

> SIRALOOM supports the decision of qualified people. It does not make a diagnosis. The class of a variant, what is reported and the signature are always decisions of a person of your laboratory. Before you use it for patients, your laboratory validates it for its own test.

## 1. What SIRALOOM does and does not do

| It does | It does not |
|---|---|
| Reads VCF files of panels, exomes and genomes, of one person or a family | Read FASTQ or make variant calls: your pipeline does that |
| Small changes: single letters (SNV) and small insertions and deletions (indel) | Copy number changes, large rearrangements, repeat expansions |
| Mitochondrial variants are listed separately | Give them an ACMG class: the nuclear rules do not apply |
| Germline (inherited) disease | Tumor samples |
| GRCh38. GRCh37 files are moved to GRCh38 automatically | T2T and other genome versions |

Every record of your file is counted. What could not be interpreted is listed on the Quality tab and in the report; nothing is dropped silently.

## 2. Sign in

Open the address your IT department gave you. Choose English or العربية at the bottom of the menu.

An administrator invites you by email or with a link. Open the link, enter your name and a password of your own. Never share an account: every action is recorded with the name of the person.

Under **My account** you change your password and turn on the second sign-in step: scan the code with an authenticator app, enter the six digits, and keep the recovery codes in a safe place. The laboratory can require this step for everybody.

Phone lost? Use a recovery code. Without one, your IT department removes the second step.

## 3. Before your first patient

The **Overview** page shows what is still missing. Do it in this order.

![The page Overview](dashboard)

1. **People.** Workspace Settings → Invite staff. You need at least a laboratory director and a clinical geneticist.
2. **Reference data.** The page Reference data lists each source. Press *Install all files found*, wait until they are checked, and let the laboratory director approve them together. A single source can be installed by itself. Needed: reference genome, VEP, gnomAD, ClinVar. Recommended: HPO, ClinGen, prediction scores. *Prediction scores* (REVEL, AlphaMissense, SpliceAI, CADD) have their own part at the end of the page: tick a score, enter your license where one is needed, press *Check and prepare these scores*, and let the director approve. *Look for new releases* asks the publishers. Installing a new release never changes a finished case; the case is listed under Reanalysis. **Own population frequencies**: a file with totals of your own people (AC and AN, no patient columns, GRCh38). It is shown beside gnomAD. To let a rule use it, write `GRPMAX, OWN_POPULATION` as the populations of BA1, BS1 or PM2 on the page ACMG specifications. *Stop using* takes an optional source out of new analyses, for example when its license ended.
3. **ACMG rules.** The page ACMG specifications. *General rules* shows each published number beside its source: compare with your SOP, enter your own PM2 limit, and approve. Then add the rules of the ClinGen expert panels and approve them; they replace the general rules for their genes. Under *Expert-panel frequency cut-offs*, compare the numbers SIRALOOM read from the panels' sentences and approve them too; without this step the reviewer decides these frequency rules. A single number can be changed at the bottom of the page; it must stand in the text you quote as its source, otherwise it is refused.
4. **Your test.** The page Assay QC profiles: one profile for each test, with your own limits (mean depth, percent above 20x, duplicates and so on). The values shown at the start are only examples.
5. **Report details.** Workspace Settings → Report laboratory identity: name, address, director, accreditation, method text, and the text about what a negative result means.
6. **Pipelines.** Workspace Settings → Validated caller pipelines: name the caller and version your laboratory has validated, for example DRAGEN 4.3.
7. **Gene panels.** Import from PanelApp or enter your own gene list. The version of the panel is kept with each case.
8. **A sample you already know.** Run a sample with a known answer first, from the file to the signed report, and compare.

![The page Reference data](resources)

## 4. Who may do what

| | Create cases, upload, start | Classify, approve | Sign reports | Settings, people |
|---|---|---|---|---|
| Laboratory director | yes | yes | yes | yes |
| Clinical geneticist | yes | yes | yes | no |
| Reviewer | no | yes | no | no |
| Bioinformatician | yes | no | no | no |
| Laboratory scientist | yes | no | no | no |
| Read-only | no | no | no | no |
| Organization administrator | yes | yes | yes | people, LIMS key |

By default a case can be opened only by the people assigned to it. The director can open all cases to the whole laboratory, and can require that a second person approves the class or signs the report (Workspace Settings).

## 5. A patient, step by step

### Create the case

Cases → enter the case number of your laboratory and the reason for the test → Create case. When your LIMS is connected, the order creates the case by itself; add only what is missing.

### Register the specimen and upload the file

Enter the specimen number and type. The **VCF sample name** must be the same as in the file; choose the file first and SIRALOOM shows the names inside it. Accepted: `.vcf`, `.vcf.gz`, `.vcf.bgz`. An index (`.tbi`, `.csi`) is optional.

Large files go on after a broken connection. If the server can see your sequencer's storage, choose *Import from laboratory storage* instead of uploading.

A damaged file, a wrong genome version, a missing sample or a somatic file is refused with the reason. A GRCh37 file is moved to GRCh38; SIRALOOM shows how many variants could not be moved.

### Clinical tab

Enter the patient's details and the ordering clinician; the report needs them. Then the findings: search the HPO term, or paste the clinic note and accept the terms that SIRALOOM finds. Also record important findings the patient does **not** have. Good findings make the gene ranking much better: in our test family the right gene moved from place 3 to place 1.

### Family tab

Add mother, father and others, with sex and affected or not affected, and link each tested person to a specimen. Ask your pipeline for one **jointly called** file of the family. When files were only merged, SIRALOOM says so and does not call a relative "not a carrier" where nobody looked.

### Start the analysis

Choose the assay, the gene panel if there is one, and press Start. SIRALOOM first checks reference data, disk space and memory, then runs. A panel takes minutes, an exome some minutes to an hour, a genome hours, depending on the server. You can close the page.

![The Analysis tab](analysis)

If something stops it, the Analysis tab says what happened and what to do. A power cut or a restart of the server is no reason to start again: SIRALOOM goes on from the last finished step.

## 6. Quality first

Open the **Quality** tab before you look at variants.

![The Quality tab](quality)

- **Records in the file**: how many were read, and which could not be interpreted.
- **QC gate**: enter or import the values of this sample. A value outside your limit stops the report until a person decides.
- **Coverage**: import the per-gene file of mosdepth. Without it a gap in a gene is not known and the report says so.
- **Sample identity**: sex, parents, and the same person in another case. A mismatch can mean a swapped sample: solve it first.

## 7. Find the important variants

**Triage** ranks genes by how rare and harmful the change is, how it fits the inheritance, ClinVar, and the patient's findings. Every point is shown with its reason. *Run Exomiser* adds the comparison of the patient's findings with known diseases, if your laboratory installed Exomiser. A rank is an order for your work, not a class.

**Variants** lists everything: candidates, coding and splice, or all, with a search and a download as CSV.

*Open reads* opens the place in IGV, or in the viewer your laboratory set.

## 8. Review and class

![The Review tab](review)

The review of a variant has four steps: *Patient and family*, *Evidence*, *Criteria and class*, *Decision*. The chosen step stays open when you go to the next variant. *Everything on one page* shows all steps together.

Choose a variant on the left. For each one you see the gene, transcript and protein change, frequency in gnomAD, ClinVar and HGMD records, prediction scores, the patient's reads, the relatives, literature, and earlier decisions of your laboratory.

1. Go through the ACMG criteria. **Met** was proposed from the data; **Needs your judgment** is for you: read, decide, choose the strength and write the reason.
2. A criterion you did not confirm is not counted.
3. Enter the condition and the text for the report.
4. SIRALOOM adds the points of the confirmed criteria (Tavtigian 2020, or the rule set of the expert panel for that gene) and shows the class. *Choose a class yourself* records another one with your reason.
5. Press *Approve classification*. If your laboratory asks for a second person, that person approves.

Variants you do not report are closed with a reason, one by one or together. The report states how many were considered. Changes that probably destroy the protein are never closed together: look at each.

For a variant you report, also record under *Orthogonal confirmation* whether it was confirmed (for example by Sanger sequencing) or why this is not required. Without this decision no report can be made.

When a ClinGen expert panel or several laboratories in ClinVar call the variant pathogenic and a frequency rule points to benign, SIRALOOM holds the benign rule back and asks you.

## 9. Report and signature

![The Reportability tab](reportability)

1. **Reportability** tab: *Still needed before this report* lists what is missing.
2. Press *Evaluate reportability*, decide for each variant: report or do not report.
3. Write the interpretation and recommendations. Press *Generate draft*. The report can be English or Arabic (the language of the case).
4. Open the PDF and read all of it: patient, specimen, variants, method, limits.
5. Press *Approve / sign out* and enter your password. The signed file gets a fingerprint; a changed file is no longer opened.

The report is also available as a FHIR file, and is sent to the LIMS if it is connected.

## 10. After the report

| You want to | Do this |
|---|---|
| Correct a class before the signature | Review tab → *Open again to correct*, with a reason. Then decide reportability again and create a new draft |
| Correct a signed report | Start a reanalysis with a reason, and sign its report. The new report says which one it replaces; the old one stays in the history |
| Look at an old case again with new knowledge | Reanalysis inbox. When a new ClinVar or another source is approved, SIRALOOM lists the cases that may change, and why |
| Stop a case because the hospital canceled | The LIMS message does it, or cancel the analysis with a reason |
| Share classes with ClinVar | Reportability tab → ClinVar submission file. It holds no patient data |
| Delete a patient's data | Erase patient data. One person asks, a second approves. It cannot be undone. Backups keep the data until they expire |

## 11. Settings of the laboratory

All of these are in **Workspace Settings**, in parts: People, Interpretation, Files and reads, Access and approval, Report, Email and LIMS. A setting opens with a click; beside its name you see whether your laboratory has set it or the standard value is used. Only the laboratory director changes them (the administrator can create the key for the LIMS and test the email). Every earlier version is kept.

| Setting | Without a choice |
|---|---|
| Who may open a case | Only people assigned to it |
| Second person for class or signature | Not required |
| Password again when signing | Asked |
| Second sign-in step for all | Each person's choice |
| Variants classified | Clinical candidates with a frequency up to 5 % |
| Limits for weak calls | gnomAD's published limits; a weak call is marked, never removed |
| Loss-of-function genes (PVS1) | Empty: you decide PVS1 yourself. Load ClinGen's free list |
| Genes for PP2, BP1, BS2, PM1 | Empty: you decide |
| Gene ranking | Human, mouse and fish knowledge |
| Viewer for reads | IGV on your own computer |
| LIMS, email | Off |

A change is used from the next analysis on. Finished cases do not change by themselves; they appear in the Reanalysis inbox.

## 12. When something is wrong

| You see | What to do |
|---|---|
| "Not installed" at a source | The bioinformatician installs it on the page Reference data, the director approves |
| The file is refused | Read the reason, correct it in the pipeline, upload again. The first file stays in the history |
| The analysis failed | Open the Analysis tab. *Resume analysis* goes on from the failed step |
| "Waiting for free memory or disk space" | It starts by itself. If it stays for hours, tell IT |
| A frequency or score shows "—" | The source has no value there. It is never read as zero |
| The signature is refused | The page lists what is still missing |
| The page shows an error number | Write down number and time for IT |
| A result looks wrong | Do not sign. Compare with ClinVar, gnomAD and the reads, and tell the vendor the case number, never patient data |

## 13. Rules for safe work

- Your own account, always. Lock the screen when you leave.
- Two identifiers of the patient before you sign.
- Confirm a reported variant in the way your SOP requires.
- No variant found does not mean no disease: read the limits printed in the report.
- Test a restore of the backup every three months.
- After each new version of SIRALOOM or of a source, run your known samples again and compare.
