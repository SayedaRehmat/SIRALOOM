# Local laboratory end-to-end runs, 11–12 December 2026

Every resource was registered, staged, qualified, approved and activated through the public API
(`scripts/validation/local_lab_e2e.py`), and the case was run by the real API and Celery worker
with real Ensembl VEP 116.3. Results are read back from the database with
`scripts/validation/local_lab_verify.py`.

## Resources

| Resource | Data | Qualification |
|---|---|---|
| GRCh38 NCBI analysis set package | real | QUALIFIED (bcftools executed against the package) |
| VEP 116.3, chr20 cache, plugins NMD, REVEL 1.3, AlphaMissense | real | QUALIFIED; every plugin module and file verified by SHA-256 |
| gnomAD v4.1 joint, chr20 30-36 Mb subset | real | QUALIFIED |
| ClinVar VCV XML 2026-12 | real (6.09 GB) | QUALIFIED; index of 4,623,947 GRCh38 variants and 11,971,822 records, built in 6,786 s on 4 vCPU, 13.3 GB |
| OMIM genemap2 | synthetic fixture, published layout | QUALIFIED; 7 genes, 16 relationships, 1 unparsed entry (deliberate) |
| HGMD Professional VCF | synthetic fixture, published layout | QUALIFIED; header declares all mapped INFO fields |
| ClinGen registry snapshot + general ACMG/AMP + SVI specification | real specification text | APPROVED_FOR_AUTOMATION with BA1, PM2, PP3, BP4 configured and cited |

## Case

HG002 (GIAB, DRAGEN caller) chr20 30-36 Mb, 10,192 records, plus four spiked heterozygous variants:
three rare missense variants in ASXL1, DNMT3B, GDF5 and the ClinVar pathogenic ASXL1 variant
chr20:32433408 C>T (VCV000030986).

## Faults the first run found (fixed in this branch)

1. HGMD was selected by the analysis plan but its capability was not executable by `build_evidence`;
   the step stopped at the first variant and persisted no evidence from any source.
2. VEP `--json` nests AlphaMissense and SpliceAI output under the plugin name; SIRALOOM read only the
   flat names, so neither score reached the analysis (AlphaMissense 0 of 10,445 annotations).
3. A registry snapshot with no gene-specific specification was rejected, blocking ACMG.

## Result after the fixes (analysis e9c667db)

- Resource executions in `build_evidence`: ClinVar 12 queries (2 matched), HGMD 12 (2 matched),
  OMIM 12 (4 genes matched). Population: 10,446 gnomAD queries.
- Annotations: REVEL on the selected transcript 17, on other transcripts only 6, AlphaMissense 18,
  NMD prediction recorded for every annotation.
- Evidence: ClinVar 13 records (VCV and SCVs), HGMD 2, OMIM 5, computational 6, population 20.
- Graded PP3 from REVEL (Pejaver et al. 2022 Table 2): ASXL1 0.718 → PP3_Supporting; GDF5 0.92 →
  PP3_Moderate; DNMT3B: no REVEL score on the MANE transcript, score 0.793 on ENST00000201963 listed
  for the reviewer.
- The ClinVar pathogenic spike carries VCV000030986.13 and eight SCVs as evidence.

## Gaps the 11 December run showed, and how they were closed

| Gap | Fix | Evidence in the 12 December run |
|---|---|---|
| PM2/BA1 left for review when a variant is absent from gnomAD | The gnomAD v4.1 exomes all-sites allele-number table is staged with the gnomAD resource and pinned by SHA-256 at qualification. An allele absent at a site gnomAD called with AN at or above the laboratory minimum meets PM2 (absence from the whole dataset means AC=0 in every group) and does not meet BA1/BS1. Sites gnomAD did not call stay for review. | PM2 PROPOSED 6 (was 1); BA1 NOT_MET 10; e.g. GDF5 chr20:35437352 T>A absent at AN 1,461,180 |
| PVS1 always for review under the general specification | Laboratory policy `LOF_DISEASE_MECHANISM` lists the genes where loss of function is an established mechanism, each with a basis and an https reference. The script `scripts/resources/clingen_dosage_lof_candidates.py` builds the list from the ClinGen Dosage Sensitivity haploinsufficiency score 3 curations (424 genes, 9 Dec 2026). The director approves it. | PVS1 PROPOSED VERY_STRONG for both nonsense variants (ASXL1 ClinVar pathogenic and spiked GDF5), with NMD predicted on the MANE Select transcript |
| ClinVar index: 13.3 GB, about 2 h | Index schema 3: one pass per archive, payload digests instead of XML re-serialisation, batched inserts, indexes created after load | 2,161 s (3.1× faster), 12.2 GB, plus 11,492,459 same-residue missense rows for PS1/PM5 |

Further faults the 12 December runs found and fixed:

1. PVS1 and PM4 were evaluated as met but downgraded to review because the criterion was not bound
   to a persisted Evidence record. They now bind to the VEP consequence evidence of the same analysis;
   PS1/PM5 bind to the ClinVar same-residue evidence.
2. PVS1, PS1 and PM5 asked for review on variants where they cannot apply (PVS1 on missense; PS1/PM5
   on nonsense or in-frame indels). They now read NOT_MET with the reason.

## Result of the final run (analysis f5604876, 12 December 2026)

Case: the same HG002 chr20 30–36 Mb DRAGEN VCF with six spikes (10,195 records).

| Spike | Criteria proposed | Other notable states |
|---|---|---|
| ASXL1 chr20:32433408 C>T, stop_gained (ClinVar pathogenic, VCV000030986.13) | PVS1 Very Strong, PM2 Supporting | ClinVar VCV + 8 SCVs as evidence |
| GDF5 chr20:35437352 T>A, stop_gained | PVS1 Very Strong (NMD predicted), PM2 Supporting | BA1 not met (absent at AN 1,461,180) |
| GDF5 chr20:35434200 CAGT>C, in-frame deletion | PM4 Moderate, PM2 Supporting | PVS1 not met (not a null variant) |
| GDF5 chr20:35434000 C>A, missense | PP3 Moderate (REVEL 0.92), PM2 Supporting | HGMD DM?, OMIM; PS1/PM5 not met (no 2-star P/LP at Ser472) |
| ASXL1 chr20:32432948 T>A, missense | PP3 Supporting (REVEL 0.718), PM2 Supporting | HGMD DM; PS1/PM5 not met at Trp350 |
| DNMT3B chr20:32780324 A>G | PM2 Supporting | start_lost on the selected transcript; PVS1 for review because DNMT3B is not on the laboratory LoF list |

Every case stops at REQUIRES_REVIEW: SIRALOOM proposes criteria; a laboratory scientist reviews,
edits and approves before a classification or report exists.

Step outcomes: validate, normalize, annotate, population and evidence SUCCEEDED; ACMG REQUIRES_REVIEW.
Resource executions: VEP 6 batches; gnomAD 10,448 queries; ClinVar 16 (2 matched); HGMD 16
(2 matched); OMIM 14 (6 genes matched). The `POPULATION_OBSERVATIONS_MISSING` warning on the
population step counts the 9,668 sites outside the exome capture that gnomAD exomes did not call; it
is correct for an exome resource and would clear with gnomAD genomes.

## Remaining limits of this local validation

- One chromosome region and one sample; full-size exome, genome and trio runs are the AWS stage.
- OMIM and HGMD were exercised with synthetic files in the published layouts; a licensed laboratory
  repeats qualification with its own files.
- SpliceAI is switched off until a laboratory registers its Illumina licence; splice and synonymous
  criteria (BP7, PS1 splice branch, PP3 for non-missense) stay for review.
