# SIRALOOM: road to a product laboratories can buy

Written 16 December 2026 after the whole-genome lab runs. The benchmark is Illumina Emedgene, the product most
laboratories compare against. "Done" means **proven on the validation laboratory with real data and written into
the validation package**, not "code exists".

## 1. Where SIRALOOM stands against Emedgene (SNV/indel)

| Capability | Emedgene | SIRALOOM today | Proven? |
|---|---|---|---|
| VCF intake from DRAGEN, GATK, DeepVariant, others | Yes | Yes; 12 real caller files + 1,500 generated odd files handled without a crash | Yes (exome/chr20 scale) |
| Whole-genome scale | Yes (cloud scale) | Runs to annotation; database growth and memory stop it at scale | **No** |
| Annotation (VEP, gnomAD, ClinVar, predictors) | Yes | Yes, version-locked, licensed sources supported | Yes on exomes |
| ACMG/AMP automation with ClinGen specifications | Yes | Yes: 13 automated criteria, VCEP specifications, cut-off pack, expert-panel conflict guard | Partly (ClinGen comparison to rerun) |
| Phenotype-driven ranking | Yes (AI) | Exomiser + explained candidate list + notes→HPO | Benchmark run, **not yet scored** |
| Family / trio analysis | Yes | Pedigree, inheritance, Mendelian check, segregation | chr20 trio |
| Literature evidence | Yes (curated graph) | Per-variant literature links; no automated extraction | Partial |
| Review, sign-out, audit, reanalysis | Yes | Yes, with signed PDF and audit trail | Yes |
| Sample identity, contamination, QC | Yes | Sex check, trio check, genotype fingerprint, allele-balance screen, coverage | Unit + real-file tests |
| LIMS/HL7/FHIR | Yes | Yes, with fuzzed inputs | Yes |
| CNV / SV | Yes | CNV: research preview, turned off ([details](COPY_NUMBER.md)); SV: out of scope (stated in reports) | — |
| Self-hosted install, upgrade, backup | Cloud | Yes; incremental backups since 16 Dec | Lab-tested |

## 2. Work, in order (each item ends with lab evidence)

1. **Genome-scale storage** (2–4 days). Keep per-variant annotation and population detail in compressed files per
   analysis; put only clinical candidates (and anything a reviewer opens) in the database. Target: whole genome
   < 15 GB of database, < 8 GB memory per analysis. Done today: population execution records per chunk.
2. **Same robustness rules for every data source** (1 day). Quick trial and bounded set-aside for population,
   ClinVar, predictors, OMIM and evidence lookups, as for VEP; a test that every field SIRALOOM reads is in the
   strictly checked list.
3. **Speed** (1 day after 1). Parallel annotation is built (rc47); split population and evidence the same way.
   Target: whole genome upload → review in < 2 hours on a 16-CPU server.
4. **Whole genome per caller to doctor review** (lab, about 6 hours of server time): DRAGEN, GATK, DeepVariant,
   and the GIAB trio.
5. **Accuracy evidence** (half a day, mostly offline): score the 100-case Phenopacket diagnosis benchmark
   (top-1/top-5/top-10), rerun the ClinGen expert-panel comparison after this week's fixes, GIAB concordance
   per caller.
6. **Failure drills on the lab** (half a day): database restart mid-analysis, worker memory limit, disk full,
   the overnight web 502s.
7. **Validation report** for laboratories — **built** (`docs/product/VALIDATION_PACK.md`): intended use, materials,
   exactly what was run with its versions and limits, agreement and predictive value per variant type with 95%
   confidence intervals, repeatability, limit of detection, deviations, and two signature lines (CAP/ISO 15189 style).
   Still to do: the study as a page in the app, stored beside the audit trail, linked to the lane it turns on.

## 3. What can be sold, and when

- **Now:** an evaluation and validation pilot for exomes and gene panels, with a person signing every report.
- **After items 1–7:** exome + genome SNV/indel interpretation with a complete validation package.
- **Later:** CNV/SV, automated literature extraction (PS3/BS3/PS4), regulatory submission where required.
