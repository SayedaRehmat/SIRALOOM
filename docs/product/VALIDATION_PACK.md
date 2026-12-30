# The analytical validation pack

A laboratory may not run a clinical test it has not validated, and may not validate it on the vendor's word. This part
of SIRALOOM does the measuring and prints the document the inspector reads. It decides nothing: the laboratory
director signs, and only then is a lane turned on in the laboratory's settings.

## What it produces

One report per lane, in the sections an accreditation checklist asks for (CAP, Aziz 2015, PMID 25152313):

1. **What this test is for** — the laboratory's intended use, and plainly what it is *not* validated for.
2. **What it was measured against** — each reference material with its version and source, and how many samples.
3. **Exactly what was run** — SIRALOOM's version, the caller, the reference genome, every knowledge source with its
   version, and **the limits in force during the study**. A limit changed afterwards makes the study out of date.
4. **What came out** — per variant type: positive percentage agreement and positive predictive value, each with a 95%
   confidence interval; repeat measurements; the limit of detection from a dilution or mixture series.
5. **What was not tested** — every deviation, and the laboratory's policy on confirming a reported result.
6. **Conclusion** — what this evidence supports, every reason it supports no more, and two signature lines.

## The words, and why they are these words

- **Positive percentage agreement**, not sensitivity. A reference material is a comparator, not the truth of nature
  (AMP/CAP, Jennings 2017, PMID 28341590). A laboratory that writes "sensitivity 100%" against GIAB is claiming more
  than it measured.
- **Every number carries a 95% confidence interval** by Wilson's score method. Ten of ten is "above 72%", not "100%".
- **At least 59 samples per variant type** is what AMP and CAP ask for. A smaller study is not worthless; it is a
  smaller claim, and the report says which it is.
- **A limit of detection that the series does not support is not printed.** ACMG 2021 (PMID 33927380) asks the
  laboratory to establish one; a series where no level reached the required share establishes none, and the report
  says so.

## What the conclusion can say

| Conclusion | When |
| --- | --- |
| Clinical use within the stated scope is supported | Every part of the plan was met |
| Clinical use is supported only where every reported result is confirmed by another method | It found what the material holds, but something is missing: no repeat measurement, no dilution series, or too few samples |
| Clinical use is not supported | Nothing was compared, or the weakest variant type missed what the material holds |

The weakest variant type decides, never the average. A pack that is 100% on SNVs and 94% on indels is a pack that is
not ready for indels.

## How a laboratory runs one, in the app

**Settings, Validation.**

1. Run the reference material through SIRALOOM exactly as a patient sample is run.
2. Count the agreement: from SIRALOOM's own result against the material's truth set (the scripts in
   `scripts/validation/` do this, for example `truth_set_report.py` for SNV and indel, `cnv_concordance.py` for copy
   numbers, `repeat_concordance.py` for repeats), or from the laboratory's own confirmed cases.
3. **Write a new study** on the Validation page: the analysis, what it is used for, what it is *not* validated for, the
   versions, the reference material, and the counts per variant type. A scientist or bioinformatician may write it.
   Saving it shows, before anyone signs, what the study would conclude.
4. **Open the report** to read the document itself, exactly as it will be signed.
5. **The laboratory director approves it**, with the SOP and their own reason. The conclusion is frozen with the
   signature, the approval goes into the audit trail, and the study can never be changed again — a correction is a new
   study that names the one it replaces.
6. In **Settings, Interpretation**, the director turns the analysis on and may name this study as its validation.
   A study that is not approved, or is about another analysis, or concludes that clinical use is not supported, is
   refused there.

The same report can also be produced outside the app:
`scripts/validation/validation_report.py --template > study.json`, fill it in, then
`scripts/validation/validation_report.py --study study.json --out validation-cnv-001.html`.

## What the report says

The **analytical report** names the validation study behind each analysis it covers: the document number, the title,
when it was approved and under which SOP, and what the evidence supports. It is printed only where the laboratory
itself named an approved study in the setting that turned the analysis on, so silence claims nothing: an analysis with
no study named is one the report makes no validation claim for. Small variants are the one exception, because they
have no setting to turn on; there the laboratory's most recently approved study of that analysis is named.

The clinical report does not carry it. How each value was made belongs in the analytical report, which is part of the
stored record; the clinical report holds what the ordering physician needs.

## What is not built yet

The limits and knowledge-source versions of a study are typed in rather than read from the running system.
