# Market readiness assessment, 12 December 2026

This compares SIRALOOM with the germline interpretation platforms laboratories already buy
(Franklin by Genoox, VarSome Clinical, Emedgene, QIAGEN QCI Interpret, Agilent Alissa). It uses public
product descriptions, not hands-on access to those systems. Evidence for SIRALOOM is the code on this
branch, the unit suite (2,638 tests passing) and the local laboratory run in
`docs/validation/LOCAL_LAB_E2E.md`.

## Verdict

For **germline small variants (SNV, indel) from an exome or a gene panel**, SIRALOOM covers the
laboratory workflow end to end and does several things the market leaders do not do as strictly:
every resource version is qualified before use and frozen into each analysis, licensed sources run
only with a recorded licence, and no criterion is proposed without persisted evidence.

It is **not yet ready to compete as a complete replacement** for those platforms. Four gaps would stop a
laboratory from switching today:

1. **No CNV or structural variant interpretation.** Leaders interpret CNVs with the ACMG/ClinGen 2020
   CNV points system. Exome and genome laboratories report CNVs routinely. SIRALOOM rejects symbolic
   and breakend ALT records, visibly.
2. **Whole-genome scale is not validated.** Exome-region runs pass locally; a full genome failed earlier
   on AWS and has not been rerun. Full exome, genome and trio runs are the planned AWS stage, which
   needs your approval to resize.
3. **Fewer criteria are automated.** SIRALOOM proposes 9 criteria from data (PVS1 nonsense/frameshift
   with NMD, PS1, PM5, PM4, PM2, BA1, BS1, PP3, BP4) plus calculators for PS2/PM6 and PM3 from family
   data. Leaders also propose PM1 (hotspots and domains), PP2/BP1 (gene missense constraint), BS2,
   BP7 and the splice branches of PVS1 and PP3.
4. **No independent concordance study and no regulatory status.** Laboratories validate software
   under CAP/CLIA or ISO 15189 and expect the vendor to supply a validation package. Some competitors
   carry CE-IVDR marking. SIRALOOM has neither yet.

## Capability comparison

| Laboratory need | Market leaders | SIRALOOM today |
|---|---|---|
| VCF intake from DRAGEN, GATK, DeepVariant; large files; lab storage import | Yes | Yes; caller profiles, resumable upload, import from storage path |
| Normalisation against a qualified reference | Yes | Yes; bcftools 1.25 pinned toolchain |
| Annotation | Proprietary pipelines | Ensembl VEP 112–116, laboratory chooses the version; NMD, REVEL, AlphaMissense; SpliceAI and CADD gated on licence |
| Population frequency including absence at covered sites | Yes | Yes; gnomAD v4.1 with the all-sites allele-number table |
| ClinVar, with monthly updates | Yes | Yes; governed monthly release, same-residue index for PS1/PM5 |
| OMIM, HGMD | Bundled licences | Connectors run only with the laboratory's own licence |
| ClinGen VCEP specifications and SVI general rules | Partial, varies | Yes; specification text cited per criterion, director approval, version retirement |
| Automated ACMG criteria | About 15–20 | 9 automated + family calculators |
| Combination to a classification | Points or rules | Both (Richards 2015 rules; Tavtigian points) |
| Phenotype-driven prioritisation | Yes | Exomiser with HPO; PanelApp panels |
| Trio and family analysis | Yes | Yes; pedigree, segregation, identity QC, de novo and in-trans calculators |
| Internal laboratory knowledge base and prior classifications | Yes | Yes (laboratory history) |
| Review, second reviewer, sign-out, audit trail | Yes | Yes; every action audited |
| Reports to laboratory standard | Yes | Yes; with frozen resource versions; FHIR R4 Genomics export |
| Reanalysis when sources update | Some | Yes; every resource type raises reanalysis candidates; staleness reminders |
| Secondary findings (ACMG SF) | Yes | Yes |
| CNV / SV interpretation | Yes | CNV: research preview, turned off (`docs/product/COPY_NUMBER.md`); SV: **No** |
| Mitochondrial variants | Some | Research preview, turned off (`docs/product/MITOCHONDRIAL.md`) |
| Duplicated genes: SMN1, alpha-globin, CYP21A2, GBA1, PMS2 (copies) | Some | Research preview, turned off; reads the result of a special caller or MLPA (`docs/product/GENE_COPIES.md`) |
| Repeat expansions | Some | Research preview, turned off; reads ExpansionHunter, DRAGEN and TRGT (`docs/product/REPEAT_EXPANSIONS.md`) |
| Inversions, translocations, insertions, mobile elements (Alu, LINE-1, SVA) | Some | Research preview, turned off; needs the VCF of a structural-variant caller, or of MELT or xTea (`docs/product/REARRANGEMENTS.md`) |
| Missing or additional whole chromosomes, also mosaic | Some | Research preview, turned off; needs the ploidy result of DRAGEN or GATK, or a laboratory result (`docs/product/CHROMOSOMES.md`) |
| Repeat expansions | Some | **No** |
| Somatic / tumour (AMP/ASCO/CAP) | QCI, VarSome | No (germline product) |
| Pharmacogenomics and HLA | Some | Research preview, turned off; reads the genotypes of DRAGEN or PharmCAT and quotes CPIC (`docs/product/PHARMACOGENOMICS.md`) |
| LIMS / EHR integration | HL7/FHIR, APIs | REST API, FHIR export; no HL7 v2 or LIMS connectors |
| Multi-language | English | English and Arabic |
| Regulatory marking (CE-IVDR, FDA) | Some | None |
| Whole-genome scale validated | Yes | **Not yet** |

## How source updates are handled

See `docs/RESOURCE_UPDATES.md`. In short:

- ClinVar is released monthly, OMIM changes continuously, and HGMD quarterly. ClinGen and HPO change
  every one to two months. VEP releases two or three times a year. gnomAD has no fixed cycle.
- An update is registered as a new version, then qualified (checksum and parse) and approved. It is
  only used after it is activated.
- Completed analyses keep the versions they ran with. Activating a new version raises reanalysis
  candidates for the affected cases. A changed publisher format blocks activation with a named
  reason, so it cannot fail silently inside a case.

## Recommended build order to close the gaps

1. **Whole-exome, whole-genome and trio validation on AWS.** Fix whatever breaks at scale. This needs
   approval to resize.
2. **Concordance study.** Run ClinVar expert-panel (3-star) and VCEP-curated variants through the
   pipeline and report criterion- and classification-level agreement. Publish it as the validation
   package laboratories need for CAP/ISO 15189.
3. **More automated criteria from public data.**
   - PP2/BP1 from gnomAD missense constraint.
   - PM1 from ClinGen VCEP hotspot definitions.
   - BS2 with OMIM inheritance.
   - BP7 and the splice branches once a laboratory licenses SpliceAI.
4. **CNV interpretation.**
   - Intake of DRAGEN/GATK CNV VCFs.
   - ClinGen dosage and gnomAD-SV overlap.
   - ACMG/ClinGen 2020 CNV points with review.
   - This is the largest item.
5. **HL7 v2 / LIMS integration and mitochondrial variants**, as laboratories ask for them.
