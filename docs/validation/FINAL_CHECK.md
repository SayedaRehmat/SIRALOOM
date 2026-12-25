# Final check, part 1 (without a paid server), 23 and 24 December 2026

Rule: write the right answer down first, run it in the running system, compare, and break it once. "Passed" means that
the answer was right after the corrections listed here; what was not run is called **not tested**.
Data: chromosomes 20 and X, planted variants and families, practice files for licensed sources.
No geneticist, laboratory director or authority has approved anything here.

## 1. Is everything that is built also connected?

`python scripts/validation/connection_check.py` compares the code with the pages: 191 API functions, 24 background jobs,
11 laboratory settings, all kinds of evidence. Result: 0 unexplained. The marked "NOTE" lines are functions that only
scripts or other programs use. Found with it: a planned follow-up could not be completed on any page (N100).

## 2. Results

| Area | Known answers | Result |
|---|---|---|
| Inheritance | 3 families, 17 planted variants: new, dominant, recessive (one and two variants), both variants from one parent, X-linked in boys and girls, father without data, ill and healthy relatives, a stranger as father | **Passed** after N89, N90; repeated on this version |
| Following releases on the disk | Replaced versions of a source | **Passed** after N104, tried on the screen in English and Arabic: a reason is needed, versions in use are protected, only the director sees the button |
| Relatives' results arrive late or are lost | Worker killed and queue emptied at the moment the analysis ended | **Passed** after N94 |
| ACMG, automatic | 22 planted variants, 71 expected decisions: yes, no, at the limit; two expert panels | **70 of 71**, see below; after N91 |
| ACMG, entered by a person | 26 criteria, every strength (101 values) and 8 combinations against the published point scale | **109 of 109**. PP5 and BP6 are retired by ClinGen and cannot be used |
| Settings | Case access, independent second person, laboratory identity, candidate rule (0.2%), test codes, result delivery, loss-of-function list, gene list for PP2/BP1/BS2/PM1, expert-panel scope, phenotype species | **Passed**, each changed and then seen in the next step, after N93 |
| Setting "accepted caller pipelines" | One DRAGEN version removed and added again on the Settings page, the same file uploaded each time | **Passed**: accepted, then "review needed", then accepted |
| Patient features | Exact term, more specific term, term that does not fit, feature that is absent, contradiction, code that does not exist | **Passed** after N109: matches and mismatch exactly as expected from the HPO files; the wrong entries are refused in English and Arabic |
| Order to delivered result | HL7 order in English, FHIR order in Arabic, wrong test code, changed order, order number of another patient, receiver switched off and on again | **Passed** after N95 to N98: gene, HGVS, zygosity, class and PDF arrived in both messages |
| Reanalysis | A new gnomAD release in which the reported variant has 1% | **Passed**: both signed cases in the inbox, PM2 "met" became "not met", signed report unchanged; after N99 |
| Data sources present, missing, damaged, unused | | See `PRACTICE_BY_ROLE_2026-12-23.md` |

The one difference in ACMG: BP4 for a stop variant without a SpliceAI score is "for the reviewer"; "not met" was expected.
Both give no point. It is left as it is, because no score exists.

## 3. Failures during an analysis

| Fault | Result |
|---|---|
| Disk too small before the start | Refused in plain words, the case waits and starts by itself when there is room |
| Disk full during normalization and during annotation | **Passed** after N101: named in plain words, Resume gives exactly the result of an undisturbed run. Later steps do not write to this disk |
| Worker killed, database restarted, queue restarted, power loss, each at 6 steps (24 runs) | First round: 21 recovered by themselves with exactly the result of an undisturbed run; 3 were refused at the start with a wrong message (N107). The search also found N106 and N108. After the corrections 9 runs were repeated (queue restart at all 6 steps, power loss at 2, database restart at 1): **all passed, identical**. The other 15 were not repeated after the corrections |
| Not enough disk space, then room again | The waiting case started by itself; another waiting case was canceled with the button |
| Receiver of results switched off | Kept and sent again |

## 4. Repeated on the final version (commit a259d21)

ACMG automatic 70 of 71 (the same difference) and entered by a person 109 of 109; patient features; 9 failure runs; HL7 order
in English and FHIR order in Arabic to the delivered report (through the programming interface; the pages were checked in the first round).
The three families were repeated one version earlier; only the check of patient features changed after that.
Not repeated: the other settings, reanalysis with a new gnomAD, disk full during an analysis.

## 5. Not tested in this part

* A complete genome or exome on this version, a family genome, many genomes at once, restart of the database during a genome (part 2, paid server).
* Exomiser itself: it does not fit on this machine. Here a stand-in was used; the real program ran on the laboratory server with version rc64.
* The final package on a clean machine with only the customer guide (part 3).
* Real licensed files (OMIM, HGMD, SpliceAI, CADD): only practice files in the same layout.
* The Arabic report was not read by an Arabic-speaking geneticist.

## 6. Part 2 on the laboratory server (version rc69, 24 December 2026)

| Test | Result |
|---|---|
| Whole genome HG002 called by DRAGEN and by DeepVariant, against the published answers | 3,920,299 and 3,906,125 variants: none lost, added or changed by SIRALOOM |
| 111 planted disease-causing variants | 111 found, none set aside or called benign |
| Annotations compared with Ensembl's own service | 383 of 383 and 376 of 376 the same |
| Frequencies compared with the gnomAD files | 48 of 48 and 40 of 40 the same |
| ClinVar classes | about 1,900 compared, 12 differ: 5 checked (records for a combination of variants, fixed after this run), 3 not checked |
| Choice of candidates on a genome | 252 seconds, the same 6,268 variants as before the change |
| Family genome (child and both parents, 3,717,294 variants) with five faults made on purpose | Finished by itself after database restart, 5 GB memory limit, queue restart, worker killed and power cut: 3 hours 7 minutes. About 30 minutes of it were waiting before it went on (two times 15 minutes), a weakness of rc69 that was fixed afterwards |
| The same result against the published answers | 0 variants lost, added or changed; 3,717,216 of 3,717,216 genotypes equal the published ones |
| 7 planted variants in 5 family situations | 7 found, none set aside or called benign; new in the child, one from each parent, both from the mother (not shown as a pair), two copies, healthy father has it too: all described correctly |
| Annotations and frequencies of the family genome | 369 of 369 the same as Ensembl's own service, 36 of 36 the same as the gnomAD files |
| ClinVar classes of the family genome | 562 compared, 5 differ in the comparison; all 5 looked at: ClinVar's own class is stored each time, beside a second ClinVar record for a combination of variants (marked as such since rc71) |
| Ranking of the published patient's gene (SPTA1) in the family | without the patient's symptoms place 3; with them place 1 (Exomiser alone: place 4) |

## 7. Six functions added on 25 December 2026 (version rc72)

Password at signing, second sign-in step, erasing a patient, email, monitoring, GRCh37 files, opening the raw reads: used by hand on the practice laboratory in English and Arabic, see rows N154 to N165 of [FAILURE_MODES.md](FAILURE_MODES.md). The package was installed by the automatic tests with Docker, Apptainer and Kubernetes.

Not tested: a real mail server of a hospital, a real monitoring program, the real IGV program (a stand-in received the request), a real phone app (the codes follow the published standard and its test values), erasing a complete genome, a GRCh37 file made by a real laboratory (the published HG002 file was used).

## 8. First customer, on the practice computer (25 December 2026, after version rc74)

A new, empty laboratory was set up only through the browser, with the user manual, the way a customer does it: first administrator,
six people by invitation, reference data, ACMG rules, settings, quality profile, gene panel, a family case in English and a single
case in Arabic, both to the signed report by a second person. No script and no direct request was used for the setup.

Until then every test laboratory had been set up by a script. That is why the most serious faults of this walk had not been seen:
ClinVar and the ClinGen expert-panel rules, installed on the page as a customer does, were not usable (N174, N175), and the general
rules could only be entered as codes (N176). All faults: N174 to N183 of [FAILURE_MODES.md](FAILURE_MODES.md).

| Known answer | Result |
|---|---|
| Planted ASXL1 c.1210C>T, new in the child | First place in Triage; PVS1 and PM2 proposed; ClinVar shown; likely pathogenic; in the signed report |
| Planted AHCY pair, one variant from each parent | Second place, "one from each parent" |
| Real sample HG002, region of chromosome 20, no disease variant planted | Negative report in Arabic |
| Text file named .vcf, wrong sample name | Refused with the reason |
| Report signed by the person who prepared it, although the laboratory requires a second one | Refused |
| Upgrade of a laboratory with a patient from rc73 to rc74, and restore of its backup on an empty installation | Docker and Apptainer: the patient, the file and the accounts are the same (package test) |

**Limits:** this computer is too small for complete reference data. ClinVar, VEP and gnomAD held only chromosome 20 and X or parts
of them; Exomiser was not installed. Not done in this walk: a complete exome and genome through the browser, the download of all
reference data with `fetch-references`, and the installation on a new server with only the package.
