# Mitochondrial DNA

Status: research preview, **turned off** in every installation. Not part of the 1.0.0 package.

## What it does

1. Reads the calls on chrM from the same VCF as the other analyses (GRCh38, reference NC_012920.1), with the share of copies that carry
   each variant (level of heteroplasmy). The level comes from the field of the caller: AF, VAF or HF, else from the read counts (AD).
2. Names each variant (HGVS m. and p., vertebrate mitochondrial code) and compares it with gnomAD 3.1 and ClinVar.
3. Proposes the criteria that data prove: PM2, BS1, BA1 (frequency), PVS1 (new stop, shift of the frame), PM4 (length), BP7 (silent).
   The rules are those of ClinGen for mitochondrial DNA (McCormick 2020, PMID 32906214, GN015).
4. The reviewer adds the other criteria, each with its basis. The class follows from them. A person approves it.
5. The report can hold this analysis alone or together with the SNV/indel and copy-number analyses of the case.

## Which calls a person must decide on

Of about 37 variants per person, one or two on average (calculated from the frequencies in gnomAD). The others are listed with the reason, and
the report says how many there were: common (0.5 % of people or more), silent, outside the 37 genes, below the validated level, doubtful for the
caller. **A variant that ClinVar lists as disease-causing with assertion criteria is always shown**, however low, common or doubtful the call is.

## Turning it on

1. Copy `gnomad.genomes.v3.1.sites.chrM.vcf.bgz` to the references folder and install it on the page Reference data. ClinVar must be active too.
2. Validate with your own caller, for each tissue, with samples of known result, down to the lowest level you want to report. The caller must
   be made for mitochondrial DNA (for example Mutect2 in mitochondria mode or DRAGEN): a germline caller misses low levels.
3. The laboratory director turns it on: Settings, Interpretation, Mitochondrial interpretation, with the lowest validated level.
4. When a case is analyzed, choose "Mitochondrial DNA" under "What is analyzed".

The license must include the module `germline-mitochondrial-interpretation`.

## Choices a medical geneticist must approve

| Choice | Now | From |
|---|---|---|
| Frequency | people with the variant in 95 % or more of the copies (gnomAD) | SIRALOOM; the limits themselves: McCormick 2020, made with GenBank sequences |
| PM2, BS1, BA1 | below 0.002 %; 0.5 % to 1 %; above 1 % | McCormick 2020 |
| Lowest level | 10 % until the laboratory sets another (1 % to 50 %) | SIRALOOM, as in gnomAD |
| Homoplasmic | 95 % or more | gnomAD |
| PVS1 | strong; moderate when less than 10 % of the protein is lost | Abou Tayoun 2018, without decay of the RNA |
| Criteria for and against together | uncertain until the reviewer settles it | SIRALOOM |

## Checked against 602 mothers

[`MITOCHONDRIA_MOTHERS_2026-12-28.md`](../validation/MITOCHONDRIA_MOTHERS_2026-12-28.md): the mitochondria come from the
mother alone, so every variant a child carries must be in her. In 602 whole families **99.9% of the variants that all copies
carry are in the mother** — the best number of the nine analyses. Of the variants that only some copies carry and are not in
the mother, three quarters sit below the 10% floor, which is where the default stands. The level moved by more than ten
points between mother and child in 446 cases, so a report must give the child's own level.

## Limits

- **Large deletions** (Kearns-Sayre, Pearson, CPEO) are not read. The report says so.
- The haplogroup of the patient is not determined. gnomAD's haplogroup markers are pointed out, but give no points: m.11778G>A, which causes
  LHON, is such a marker too.
- APOGEE and HmtVAR are not installed, so PP3 and BP4 are left to the reviewer. The MitoTIP value of gnomAD is shown.
- Low levels can come from copies of mitochondrial DNA in the nucleus. Below 10 % the page says so.
- Relatives' levels are entered as text in the basis of PP1, PS2 or PM6.
- Not tried with files of real patients yet.

Comparison with ClinVar and gnomAD: [`MITOCHONDRIAL_CONCORDANCE_2026-12-27.md`](../validation/MITOCHONDRIAL_CONCORDANCE_2026-12-27.md).

## MITOMAP (optional, installed by the laboratory)

When the laboratory installs its licensed copy of MITOMAP's disease table (`MITOMAP_DISEASE_FILE`), the report shows, for
each mitochondrial variant, the disease MITOMAP records for it and the status MITOMAP's curators gave that report
("Cfrm", "Reported"). SIRALOOM ships no MITOMAP data and fetches none; MITOMAP is free for academic use and needs a
license for commercial use, which is the laboratory's decision. **A MITOMAP status is not a class**: it is shown the way
ClinVar is, and the ClinGen rules for mitochondrial DNA (McCormick 2020, PMID 32906214) decide what counts as evidence.
Without the file nothing changes and nothing is said.

## The limits this analysis uses

Every number in this analysis that decides something about a patient is listed in [docs/validation/LIMITS_AND_THEIR_STANDARDS.md](../validation/LIMITS_AND_THEIR_STANDARDS.md), with the published standard behind it and whether the standard fixes the value or leaves it to the laboratory. A value marked as SIRALOOM's default is **not** a validation of your laboratory.

The lowest level of heteroplasmy is **the laboratory's**: the ACGS best practice guidelines for the molecular diagnosis of mitochondrial disease (November 2020) require the limit to be stated, and ACMG 2021 (PMID 33927380) requires the laboratory to establish it. SIRALOOM's default of 10% is the level below which gnomAD reports nothing.
