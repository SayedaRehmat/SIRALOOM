# VCEP population thresholds used in the truth-set validation run

`vcep-population-thresholds.json` holds the BA1/BS1 parameters entered, as a laboratory director,
for the AWS germline truth-set run. It is applied with
`scripts/validation/configure_vcep_thresholds.py`. Each entry went through the same validation the
product enforces (`backend/app/acmg/criterion_configuration.py`).

## Rules followed

- **Every frequency is cited.** Each frequency threshold carries a quote copied verbatim from the
  imported ClinGen CSpec criterion text, and the number appears in that quote. Where the text says
  ">" the strict comparison is configured. Where it says "≥", "greater than or equal to" or "from",
  the inclusive one is.
- **The population metric is stated in the text.** It is either the filtering allele frequency
  (FAF, popmax/grpmax) or the highest continental-group frequency.
- **The minimum allele number is cited.** It comes from the specification where the text states one
  (GN010, GN125, GN170, GN173). Otherwise it is a laboratory policy of 2,000 alleles, labelled
  `LABORATORY_POLICY` with an SOP reference. That value is not a ClinGen number.
- **One strength per criterion.** Only Strong BS1 is configured. BS1_Supporting bands, where a
  specification defines them, are not automated.

## Specifications deliberately not configured

Any rule whose condition SIRALOOM cannot evaluate automatically is left for human review.

- **Metric not stated:** GN006 (PAH) gives frequencies without a population metric.
- **Additional conditions:**
  - GN115, GN137, GN138 and GN139 require founder-variant exclusion.
  - GN180 to GN189 maintain a "benign frequency exceptions" list.
  - GN092 and GN097 use gnomAD v2.1/v3.1 non-cancer subsets, not the v4.1 joint dataset installed.
  - GN146 to GN149 use exome-only or genome-only FAF.
  - GN032 to GN037 use sub-population counting rules.
  - GN106, GN112 and GN126 use male-only or legacy databases.
- **Threshold form the evaluator does not support:**
  - GN068 to GN070 add allele-count conditions.
  - GN084 and GN164 use non-FAF MAF values.
  - GN120 uses superscript notation.
  - GN167, GN208 and GN226 define BS1 ranges.
  - GN011 uses a 99.99% CI calculation.
  - GN014 does not name the metric.
- **Not reviewed for this run:** the remaining specifications in the registry snapshot.
