# How SIRALOOM compares with Emedgene, Franklin and VarSome

Written 30 December 2026 from the public documentation of the three platforms. Their pages change, and several of the pages
read were months old, so **check each claim against the vendor's current documentation before quoting it to a customer.**
Nothing here was tested against a running copy of their software: SIRALOOM has no license for any of them.

## The three platforms, in one line each

| Platform | What it is | Regulatory wording on its own pages |
|---|---|---|
| **Emedgene** (Illumina) | Interpretation for rare disease, tied to DRAGEN; explainable AI for prioritization | Listed as a phenotype-driven prioritization platform; listing is not authorization for autonomous diagnosis |
| **Franklin** (Genoox) | Interpretation with an AI prioritization engine and a community variant database | Its help center calls it a research tool, **not intended for diagnostic purposes** |
| **VarSome Clinical** (Saphetor) | Interpretation with an automated ACMG classifier over a large annotation store | Sold for clinical use; its ACMG classifier is published and independently measured |

An independent study of the VarSome classifier found **58.9% concordance** with another laboratory's interpretation of
BRCA1 missense variants. That number is the honest measure of what "automated ACMG classification" means today: a
proposal a person must check, which is exactly how SIRALOOM behaves.

## Lane by lane

| What | Emedgene | Franklin | VarSome | SIRALOOM |
|---|---|---|---|---|
| **SNV and indel** | Automated ACMG classification | AI prioritization + ACMG | Automated ACMG classifier | Proposes each criterion with its basis; a person decides. ClinGen gene-specific thresholds |
| **Copy number** | Automated ACMG classification, DGV and DECIPHER frequency tracks, cytoband, **ISCN for DEL/DUP** | Own caller (Rainbow) with a confidence level; automated ACMG/ClinGen score with bands | ACMG/ClinGen implemented | The ACMG/ClinGen point system itself, with the points shown and their basis; gnomAD-SV; **ISCN since this version** |
| **Other structural variants** | Automated classification for deletions and duplications only | Clinical evidence and literature per gene | Translocations and inversions shown; says formal guidelines are less established | Candidate only, and says in the report that **no point system exists** for balanced changes |
| **Mitochondria** | MITOMAP status lookup | Takes PacBio Mitorsaw output | Low-allele-fraction detection noted; no published classification rules | The **ClinGen mitochondrial rules** (McCormick 2020) applied criterion by criterion, with the heteroplasmy level the laboratory validated |
| **Repeat expansions** | ExpansionHunter; prioritization limited to loci with evidence | ExpansionHunter and PacBio TRGT, own catalog | Shown in the same environment | Published locus thresholds (Hiatt 2025); the laboratory's own read length decides what can be sized |
| **Duplicated genes** (SMN1, CYP21A2, HBA, GBA1, PMS2) | not documented | not documented | not documented | **A lane of its own**, on the EMQN CYP21A2 guideline and the published tables |
| **Number of chromosomes** | Cytoband and ISCN for losses and gains | not documented | not documented | **A lane of its own**, with mosaic shares and the full ISCN karyotype |
| **Medicines (PGx) and HLA** | Not in Emedgene; Illumina's DRAGEN types 21 CPIC genes | A webinar, not a documented feature | not documented | **A lane of its own**: CPIC quoted word for word, no ACMG class, no star-allele calling of our own |
| **Phenotype ranking** | Explainable AI | AI engine with inheritance and segregation | Annotation-driven | Exomiser-style ranking with HPO terms |
| **Who may sign** | Platform output | Research tool | Platform output | **Two reviewers and the director in the software itself**, with audit, and every lane off until the laboratory validates it |

## What they have and SIRALOOM did not

1. **ISCN nomenclature — now built.** Emedgene writes the ISCN name of a loss or gain; SIRALOOM wrote only HGVS. SIRALOOM
   now writes both, to **ISCN 2020** (McGowan-Jordan, Hastings and Moore, editors), which ACMG's 2021 microarray standard
   (Shao 2021, PMID 34131312) requires a report to use: `arr[GRCh38] 7q11.23(72,726,578_74,139,390)x1`, `t(9;22)(q34.1;q11.23)`,
   `inv(3)(p21.1q27.1)`, `47,XY,+21`, `mos 47,XX,+21[25]/46,XX[75]`. A chromosome-number result carries its karyotype with no
   extra file. A band name for a copy number or a rearrangement needs the band file of the build, which **the laboratory
   installs** (`CYTOGENETIC_BANDS_FILE`): without it SIRALOOM writes no band rather than guess one.
2. **MITOMAP for mitochondrial variants — now built.** Emedgene shows the MITOMAP status of each variant. SIRALOOM now
   reads the MITOMAP table the laboratory installs (`MITOMAP_DISEASE_FILE`) and prints the disease and MITOMAP's own
   status beside ClinVar. SIRALOOM ships no MITOMAP data and fetches none: MITOMAP is free for academic use and needs a
   license for commercial use, which is the laboratory's decision. The status is never turned into a class; the ClinGen
   mitochondrial rules (McCormick 2020, PMID 32906214) still decide.
3. **DGV and DECIPHER for copy numbers — now built.** SIRALOOM reads either table when the laboratory installs it
   (`DGV_VARIANTS_FILE`, `DECIPHER_POPULATION_FILE`) and shows, beside gnomAD-SV, how many people in those studies carry
   a change like this one. It does **not** score with them: the ACMG/ClinGen point system (Riggs 2020, PMID 31690835)
   scores ClinGen's curated regions and a frequency the laboratory can defend, and a catalog of many heterogeneous
   studies is neither. A reviewer reads these counts the way they read a publication.
4. **A literature search — it was already there, and now reaches every lane.** This document first said SIRALOOM does not
   search; that was wrong. SIRALOOM has searched PubMed per gene since before these lanes, behind an organization-approved
   resource, storing each candidate with the search terms. What was missing is that only a small variant's own gene could
   be searched. A gene **inside a copy-number change** and a gene of a **mitochondrial effect** can now be searched too,
   which is where the published evidence for a region usually is. The search still proposes no class and asserts nothing.
5. **A shared variant database — the standard one, built the deliberate way.** Franklin shares classifications between
   laboratories automatically. For a self-hosted product that must never happen by itself, so SIRALOOM writes a **ClinVar
   submission file** from its own signed reports: the laboratory reviews it and submits it with its own ClinVar account.
   That existed for small variants; **copy numbers are now in it too**, by chromosome coordinates with the copies counted,
   in the form NCBI's submission schema defines, citing the ACMG/ClinGen copy-number standard. Nothing leaves the server
   on its own, and no patient identifier is in the file.

## What SIRALOOM has that they do not

- **Nine germline lanes, not four.** Duplicated genes, whole chromosomes, medicines and HLA are lanes of their own.
- **The decision stays with people, in the software.** Two independent reviewers, a director's signature, an audit trail, and
  every new lane off until the laboratory validates it and the director turns it on. Franklin's own documentation says it is
  not for diagnosis; SIRALOOM is built for the signed report at the end.
- **Every limit names its standard.** `docs/validation/LIMITS_AND_THEIR_STANDARDS.md` lists all 22, says which are fixed by a
  published standard and which the laboratory must establish, and the program prints that distinction in its own results.
- **It runs inside the laboratory.** No patient data leaves the installation.
- **Arabic alongside English**, right to left, in the report.

## What SIRALOOM can do, and what the laboratory must do

| SIRALOOM can | Only the laboratory can |
|---|---|
| Apply a published rule set criterion by criterion and show the basis of each | Validate its own caller and pipeline, as ACMG 2021 (PMID 33927380) and AMP/CAP 2018 (PMID 29154853) require |
| Carry the standard's own numbers, and name every other number as a default | Establish and report its own limit of detection for each variant type |
| Write both the HGVS and the ISCN name | Confirm a rearrangement or a mosaic by a second method |
| Keep the decision with two reviewers and the director | Sign the report, and answer for it |
| Measure itself on public data and publish the sheets | Repeat those measurements on its own files with known results |

**Honest position:** on the four lanes everyone has, SIRALOOM is at the level of these platforms in what it applies and ahead
of them in how it shows its reasoning and in keeping the decision with people. On five lanes it is ahead because they do not
offer them. It is behind on annotation breadth: MITOMAP, DGV, DECIPHER and a literature search. It is behind all three on the
only thing that finally matters: **they have been used on real patients in real laboratories, and SIRALOOM has not.**
