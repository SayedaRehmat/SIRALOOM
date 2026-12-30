# User manual

SIRALOOM Germline helps a laboratory to go from a variant file (VCF) to a signed report. This manual is for the people who work with it every day. Installing the server is described in the installation guide.

> SIRALOOM supports qualified professionals. It does not make a diagnosis. The class of a variant, the content of the report and the signature are always decisions of a person. Validate SIRALOOM with your own samples before you use it for patients.

| Your role | Read first |
|---|---|
| Laboratory director | [Set up the laboratory](#c3), [Report](#c9), [Settings](#c11) |
| Clinical geneticist, reviewer | [Find the variant](#c7), [Classify](#c8), [Report](#c9) |
| Bioinformatician | [Set up the laboratory](#c3), [From file to analysis](#c5), [Problems](#c12) |
| Laboratory scientist | [From file to analysis](#c5), [Quality](#c6) |
| Administrator | [Sign in](#c2), [Roles](#c4), [Settings](#c11) |

## What SIRALOOM analyzes

| Analyzed | Not analyzed |
|---|---|
| VCF files of panels, exomes and genomes, for one person or a family | FASTQ and BAM files; your pipeline calls the variants |
| Small variants: SNV and indel | Copy number changes, structural variants, repeat expansions |
| Germline (inherited) disease | Tumor samples |
| GRCh38; GRCh37 files are converted automatically | Other genome versions |

Mitochondrial variants are listed, but they receive no ACMG class. Every record of your file is counted. Records that could not be interpreted are listed on the Quality tab and named in the report.

## Sign in

1. Open the invitation link from your administrator. Read the license agreement, accept it, and choose a password.
2. Later, open the address of your laboratory and sign in. The language is changed at the bottom of the menu.
3. Under **My account**, turn on the second sign-in step with an authenticator app. Keep the recovery codes in a safe place.

Never share an account: every action is recorded with a name. If you lose your phone, use a recovery code or ask your IT department.

## Set up the laboratory

The **Overview** page shows which steps are still open.

![The Overview page](dashboard)

1. **People.** In Workspace Settings, invite at least a laboratory director and a clinical geneticist.
2. **Reference data.** Press *Install all files found*. When the checks are finished, the director approves the sources. The reference genome, VEP, gnomAD and ClinVar are required; HPO, ClinGen and prediction scores are recommended.
3. **ACMG rules.** Compare the general rules with your SOP and approve them. Then add the rules of the ClinGen expert panels and approve their frequency cut-offs.
4. **Your test.** Create one assay QC profile for each test, with your own limits. The values shown at the start are examples only.
5. **Report details.** Enter the name, address, director, accreditation and method text of the laboratory.
6. **Caller pipelines.** Name the variant callers and versions that your laboratory has validated.
7. **Gene panels.** Import panels from PanelApp, or enter your own gene list.
8. **Known sample.** Run a sample with a known answer from the file to the signed report, and compare the result.

![The Reference data page](resources)

### Prediction scores and your own frequencies

REVEL, AlphaMissense, SpliceAI and CADD are prepared at the end of the Reference data page. Some of them need a license of their own. You can also add allele counts of your own population; the file must not contain patient data.

### New releases of reference data

Press *Look for new releases*. A new release never changes a finished case. Cases that may be affected appear in the Reanalysis inbox. Within some minutes to hours SIRALOOM compares the new release with the variants of each case. The cases in which something changed come first and show what changed. When you approve another class for a variant, finished cases of other patients with this variant appear there too.

## Roles

| Role | Cases and files | Classify | Sign reports | Settings |
|---|---|---|---|---|
| Laboratory director | Yes | Yes | Yes | Yes |
| Clinical geneticist | Yes | Yes | Yes | No |
| Reviewer | No | Yes | No | No |
| Bioinformatician | Yes | No | No | No |
| Laboratory scientist | Yes | No | No | No |
| Administrator | Yes | Yes | Yes | People, LIMS key |
| Read-only | No | No | No | No |

A case is open only to the people assigned to it, unless the director changes this. The director can also require a second person for the class or the signature.

## From file to analysis

1. **Create the case.** Enter the case number and the reason for the test. An order from your LIMS creates the case automatically.
2. **Add the specimen and the file.** Choose the file first; SIRALOOM shows the sample names inside it. Accepted files are `.vcf`, `.vcf.gz` and `.vcf.bgz`. A large upload continues after a broken connection.
3. **Clinical tab.** Enter the patient, the ordering clinician and the dates of the specimen. Add the findings of the patient as HPO terms, or paste the clinical note and accept the suggested terms. Record important findings that are absent as well.
4. **Family tab.** Add the relatives with their sex and whether they are affected, and link each tested person to a specimen. Use one jointly called file for the family.
5. **Start the analysis.** Choose the assay and, if needed, a gene panel. You can close the page while the analysis runs.

A panel takes minutes, an exome from minutes to an hour, and a genome several hours, depending on the server. After a power cut, the analysis continues from the last finished step.

![The Analysis tab](analysis)

## Check the quality

Open the **Quality** tab before you look at variants.

- **Records in the file:** how many were read, and which could not be interpreted.
- **QC gate:** enter or import the values of the sample. A value outside your limit stops the report until a person decides.
- **Coverage:** import the coverage of each gene. Without it, gaps are not known, and the report says so.
- **Sample identity:** sex, parents, and the same person in another case. Solve a mismatch first; it can mean a swapped sample.

![The Quality tab](quality)

## Find the variant

- **Triage** ranks the genes by rarity, effect, inheritance, ClinVar and the findings of the patient. The reason for every point is shown. The rank orders your work; it is not a class.
- *Run Exomiser* compares the findings of the patient with known diseases, if your laboratory uses Exomiser.
- **Variants** lists all variants, with search, filters and a CSV download.
- *Open reads* shows the position in IGV.

## Classify

Choose a variant on the left and go through the four steps: **Patient and family**, **Evidence**, **Criteria and class**, **Decision**.

1. Check each ACMG criterion. **Met** was proposed from the data. **Needs your judgment** waits for your decision, strength and reason. The box *What your data say* suggests criteria, for example for a variant that is new in the child, or for a gene in which ClinVar lists many disease-causing variants of this kind. A suggestion does not count until you accept it.
2. Enter the condition and the text for the report. *Write a draft* puts the stored facts into the text, and the condition when the gene has only one; correct it and add your conclusion.
3. Read the calculated class. If you do not agree, choose another class and give the reason.
4. Press *Approve classification*. If your laboratory requires it, a second person approves.

Only confirmed criteria are counted. Variants that are not reported are closed with a reason. For each reported variant, record whether a second method confirmed it, or why this is not required.

![The Review page](review)

## Report

1. Open the **Reportability** tab. It lists what is still missing.
2. Decide for each variant whether it is reported.
3. Write the interpretation and recommendations, and press *Generate draft*.
4. Open the PDF and read all of it: patient, specimen, result, variants, method and limitations.
5. Press *Approve / sign out* and enter your password.

The first page of the report shows the patient, the result, the signature and the recommendations. The signed file is protected by a digital fingerprint. It is also available as FHIR and can be sent to your LIMS.

![The Reportability tab](reportability)

## After the report

| Task | What to do |
|---|---|
| Correct a class before the signature | Review tab, *Open again to correct*; then decide reportability again and create a new draft |
| Correct a signed report | Start a reanalysis with a reason and sign the new report. It names the report it replaces |
| Compare SIRALOOM with patients whose answer you know | Open **Check SIRALOOM** and enter case, variant and class |
| See how often your laboratory agreed with SIRALOOM | Open **Check SIRALOOM** and press *Show our numbers* |
| Check old cases against new knowledge | Open the **Reanalysis inbox** |
| Stop a canceled case | Cancel the analysis with a reason, or send the cancellation from the LIMS |
| Share classes with ClinVar | Reportability tab, ClinVar submission file. It contains no patient data |
| Erase the data of a patient | *Erase patient data*: one person asks, a second person approves. This cannot be undone |

## Settings

Open **Workspace Settings**. The laboratory director makes the changes, and earlier versions are kept. A change is used from the next analysis on.

| Setting | Standard value |
|---|---|
| Who may open a case | Only the assigned people |
| Second person for the class or the signature | Not required |
| Password when signing | Required |
| Second sign-in step for all | Each person decides |
| Variants to classify | Clinical candidates with a frequency up to 5% |
| Gene lists for PVS1, PP2, BP1, BS2 and PM1 | Empty; the reviewer decides |
| LIMS and email | Off |

If your license has limits, **People** shows how many accounts and analyses are used.

### Limits

**Settings, Limits** holds every number in SIRALOOM that decides something about a patient: the lowest read depth the
contamination screen trusts, the read length beyond which a repeat cannot be spanned, the agreement at which two files
are called one person, and the rest. Each row says what the number decides and **who chose it**:

- **Fixed by a published standard.** For example the 5% of BA1 or the 1% of the copy-number standard. These are shown with the standard and cannot be changed: moving one would leave the standard.
- **Set by this laboratory.** The standards (ACMG 2021, PMID 33927380; AMP and CAP 2018, PMID 29154853) say that a laboratory establishes these on its own samples, and none of them publishes a number. SIRALOOM carries a default until you set yours, and says in the result that it is only a default.

To change one, type the value, write the validation behind it, give the SOP reference and the reason, and approve. A
value outside its range is refused. **Typing a number is not a validation**: the number must come from your own data.

Two limits are set where their own analysis is set, so that no limit has two places: the lowest level of heteroplasmy
(**Interpretation, Mitochondrial interpretation**) and the smallest share of changed cells
(**Interpretation, Chromosome number interpretation**). The limits page points at both.

### Validation studies

**Settings, Validation** holds the evidence behind each analysis. A laboratory may not run a clinical test it has not
validated, and no inspector accepts software because its maker says it works (CAP, PMID 25152313; ACMG, PMID
33927380). This page is where that validation lives.

- **Write a new study.** A scientist or bioinformatician records what the analysis is used for, what it is not
  validated for, the versions that were run, the reference material, and, per variant type, how much of the material
  SIRALOOM found and how much it reported that the material does not hold. Saving it shows what the study would
  conclude, before anyone signs.
- **Open the report.** The document itself, in the sections an accreditation checklist asks for, with every number
  beside its 95% confidence interval. Agreement and predictive value are used in place of sensitivity and specificity,
  because a reference material is a comparator and not the truth of nature (AMP and CAP, PMID 28341590).
- **The laboratory director approves it**, with the SOP and their own reason. The conclusion is frozen with the
  signature, the approval is in the audit trail, and the study can never be changed again. A correction is a new study
  that names the one it replaces.
- **Turning the analysis on.** In **Settings, Interpretation** the director may name an approved study as the
  validation behind the analysis. A study that is not approved, that is about another analysis, or that concludes
  clinical use is not supported, is refused there.
- **On the report.** The analytical report then names that study: its document number, when it was approved, and what
  the evidence supports. Where no study is named, the report says nothing about validation rather than imply one.

SIRALOOM states what the evidence supports. Whether an analysis is used on patients, and for what, is the director's
decision.

## Problems and solutions

| What you see | What to do |
|---|---|
| A source is not installed | Install it on the Reference data page and let the director approve it |
| The file is refused | Read the reason, correct the file in your pipeline and upload it again |
| The analysis failed | Open the Analysis tab, read the reason and press *Resume analysis* |
| Waiting for memory or disk space | The analysis starts automatically. If it waits for hours, inform your IT department |
| A dash instead of a frequency or score | The source has no value at this position. It is never counted as zero |
| The report cannot be signed | The page lists what is still missing |
| A license message | New analyses may stop, but cases and reports stay open. Inform your administrator |
| An error number | Write down the number and the time for your IT department |
| A result that looks wrong | Do not sign. Compare it with ClinVar, gnomAD and the reads, and inform the supplier without patient data |

## Safe use

- Use your own account, and lock the screen when you leave.
- Check two identifiers of the patient before you sign.
- Confirm reported variants as your SOP requires.
- Remember that a negative result does not exclude a genetic disease.
- Test the restore of a backup every three months.
- Run your known samples again after each new version of SIRALOOM or of a data source.
