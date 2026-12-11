# Local laboratory end-to-end run, 11 December 2026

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

## Gaps this run shows

- PM2 and BA1 remain for review when a variant is absent from gnomAD: the gnomAD sites VCF has no
  allele number for absent alleles. gnomAD v4.1 publishes allele numbers for all callable sites
  (`gnomad.exomes.v4.1.allele_number_all_sites.tsv.bgz`, 1.1 GB; genomes 12 GB) for this purpose.
- PVS1 stays for review under the general specification (no gene-level LoF mechanism is asserted).
- The ClinVar index stores every submission (13.3 GB) and takes about two hours to build on 4 vCPU.
