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

## How a laboratory runs one

1. Run the reference material through SIRALOOM exactly as a patient sample is run.
2. Count the agreement with the scripts in `scripts/validation/` (for example `truth_set_report.py` for SNV and indel,
   `cnv_concordance.py` for copy numbers, `repeat_concordance.py` for repeats) or from its own confirmed cases.
3. Write the study file: `scripts/validation/validation_report.py --template > study.json`, then fill it in.
4. Print the report: `scripts/validation/validation_report.py --study study.json --out validation-cnv-001.html`.
5. The director reads it, signs it, and — if the evidence supports it — turns the lane on in Settings, naming this
   document as the validation.

## What is not built yet

The study is written in a file and run from the command line. It is not yet a page in the app, the studies are not yet
stored in the database beside the audit trail, and turning a lane on does not yet link to its study automatically. The
numbers, the report and the standards behind them are built and tested.
