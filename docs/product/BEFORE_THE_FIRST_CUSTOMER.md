# Before the first customer: what only people can do

The software cannot do these four things. Each part says who is needed, what to give them, and what to get back.

## 1. A medical geneticist approves the cut-offs

Send this table and the ACMG specification page. Every value can be changed by the laboratory. Get back: each value
approved or changed, with name, date and signature.

| Value | Now | Where it comes from | Approved / changed to |
|---|---|---|---|
| BA1 (too frequent, benign alone) | 5 %, with ClinGen's exceptions | ClinGen SVI | |
| PM2 (absent or very rare) | supporting strength only | ClinGen SVI, PM2 version 1.0 | |
| PP3 / BP4 from REVEL | PP3 from 0.644; BP4 to 0.290 | Pejaver 2022, table 2 | |
| BS1, BS2, PM1, PP2, BP1 | no general number; per gene, by an expert panel or the laboratory | ClinGen expert panels | |
| Variants shown for review | up to 5 % population frequency | SIRALOOM's choice | |
| Triage, dominant and X-linked | up to 0.01 % | SIRALOOM's choice | |
| Triage, recessive or any | up to 1 % | SIRALOOM's choice | |
| Variant near a splice site | shown as Tier 2 (Tier 3 outside the panel) | SIRALOOM's addition to the published tiers | |
| Order of the list "Genes to look at first" | Exomiser's own rank; without Exomiser the Genomics England tiers | Exomiser; Genomics England | |
| Expert-panel cut-off pack | drafted from the panels' text, inactive until the director approves it | ClinGen expert panels | |

"SIRALOOM's choice" values change what is shown first. None of them gives a variant its class.

## 2. Data licenses

The laboratory buys or signs its own license; SIRALOOM does not include these data
([list of all sources](../LICENSED_RESOURCES.md)).

| Data | Ask | Question to send |
|---|---|---|
| OMIM | Johns Hopkins University (omim.org) | "A hospital laboratory uses its own copy of genemap2 inside software installed on its own server. Which license does the laboratory need, and does the software company need one?" |
| HGMD Professional | QIAGEN | The same question for the download version |
| SpliceAI scores | Illumina | The same question for clinical use |
| CADD | University of Washington (CoMotion) | The same question for clinical use |
| REVEL | authors' website | "Is use in a paid diagnostic service allowed?" |
| Exomiser (AGPL-3.0 program) | a software lawyer | "Our product starts this program as a separate program that the customer installs. What must we do?" |

SIRALOOM works without them; the report then says which source was not used.

## 3. Regulatory advice

Ask a regulatory consultant for medical software, for each country of sale:

1. Is SIRALOOM a medical device there (European Union: IVDR; United States: FDA; others: national authority)?
2. In which class, and is a notified body needed?
3. May it be sold for research use, or for use inside one laboratory under its own validation, before that?
4. What must the label, the intended purpose and the contract say?

Give them: `docs/validation/VALIDATION_PACKAGE.md`, `LAB_RUN_2026-12-17.md`, `FAILURE_MODES.md`, `docs/security.md`.
Until there is an answer, do not write "certified", "approved" or "for diagnosis" in sales material.

## 4. A pilot laboratory

Purpose: to learn whether SIRALOOM finds and shows the same as the laboratory's present method.

1. Installation by the laboratory with the Installation Guide alone; write down every question they had to ask.
2. At least 50 finished, de-identified cases (30 with a known cause, 20 without), including families, chosen by the
   laboratory. The person using SIRALOOM does not know the earlier result.
3. For each case write down: cause found (yes/no), its place in the list, class given, time for the review, any problem.
4. Agree on the limits **before** starting. Proposal: no known cause missing from the variants shown; every difference
   in class explained by a geneticist; no case that stops without a clear message.
5. A case below the limit is examined and corrected, then **all** cases are repeated on the corrected version.
6. The laboratory director signs the result. The number 50 is a proposal; the laboratory's accreditation rules decide.

SIRALOOM reports small variants (SNV and indel) of inherited disease. It does not interpret CNVs, structural variants,
repeat expansions, mitochondrial or tumor variants. Tell the pilot laboratory this first.

The technical side of these steps was practiced in every role with practice files: `docs/validation/PRACTICE_BY_ROLE_2026-12-23.md`.
