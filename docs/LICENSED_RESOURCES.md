# Licensed and public annotation resources

SIRALOOM never ships licensed data. Each laboratory obtains its own license and files, registers them
as resources, and SIRALOOM pins every file by SHA-256, qualifies it, requires the director's approval,
freezes the exact version into each analysis, and prints it in the report's resource table.

| Source | License (check the publisher's current terms) | SIRALOOM provider | Used for |
|---|---|---|---|
| OMIM `genemap2.txt` | Johns Hopkins University: free registration for academic/non-profit/government users; commercial license for commercial use or use inside software (omim.org/downloads, JHTT-Communications@jhmi.edu) | `OMIM`, version `genemap2`, resource type `GENE_DISEASE` | Gene–phenotype relationships, inheritance and MIM numbers: reviewer context and the report's associated condition. Never an ACMG criterion. |
| HGMD Professional VCF | QIAGEN Digital Insights subscription (download version) | `HGMD`, version `professional-vcf`, resource type `LITERATURE_VARIANT_DATABASE` | Literature-reported variants (DM, DM?, DP, DFP, FP, R) with accession and phenotype, shown to the reviewer. Never an ACMG criterion by itself. |
| SpliceAI scores (VEP plugin) | Illumina: CC BY-NC 4.0; commercial use needs an Illumina license | VEP plugin `SpliceAI` | Splicing predictions. Refused unless the plugin declaration records `license: {status: VERIFIED, reference: ...}`. |
| CADD scores (VEP plugin) | Free for non-commercial use; commercial license via UW CoMotion | VEP plugin `CADD` | Refused unless the license is recorded, as for SpliceAI. |
| AlphaMissense (VEP plugin) | CC BY 4.0 since 13 March 2024 (commercial use permitted with attribution) | VEP plugin `AlphaMissense` | Missense pathogenicity score, shown to the reviewer. |
| REVEL 1.3 (VEP plugin) | Confirm the terms on the REVEL site before use | VEP plugin `REVEL` | Calibrated PP3/BP4 (Pejaver et al. 2022, Table 2) when the specification configures it. |
| Exomiser program and data | Program: AGPL-3.0. The data combine several sources with their own terms. A lawyer should confirm the use inside a sold product; the laboratory installs it itself | phenotype prioritization resource | Ranking of genes by the patient's phenotype. Never an ACMG criterion. |
| HGNC gene names | Free to use; confirm on genenames.org | gene name table | Older gene names in panels, files and policies. |
| gnomAD missense constraint | Free to use (CC0); confirm on gnomad.broadinstitute.org | gene constraint table | Whether a gene has fewer amino acid changes than expected, for the suggestion PP2. |
| MANE gene positions (NCBI, EMBL-EBI) | Free to use; confirm on ncbi.nlm.nih.gov/refseq/MANE | gene position table | First and last base of each gene, to see whether a large deletion touches it. |
| MANE exon junctions (NCBI, EMBL-EBI) | Free to use; confirm on ncbi.nlm.nih.gov/refseq/MANE | last junction table | Last exon junction of each transcript, to see whether a new stop leads to breakdown of the RNA (PVS1). |
| NMD (VEP plugin) | Ensembl, Apache-2.0, no data file | VEP plugin `NMD` | NMD prediction for the PVS1 nonsense/frameshift branch. |

## Registering a licensed source

1. Register the resource with a source contract that names the publisher, the release, and
   `access_mode: LICENSE_REQUIRED`, `license_status: VERIFIED` with the license or terms URL. Qualification
   blocks OMIM and HGMD with `LICENSE_NOT_VERIFIED` otherwise.
2. Stage the file from laboratory storage. Qualification checks the SHA-256, then parses the file:
   - OMIM: the `# Chromosome …` header with the published columns; every phenotype entry is parsed with
     the two patterns of OMIM's own `parseGeneMap2.py` (entries matching neither are counted as unparsed).
   - HGMD: bgzipped and tabix-indexed; the header must declare every INFO field the execution contract
     maps (`toolchain.info_fields`, defaults `CLASS, GENE, DNA, PROT, PHEN, RANKSCORE, MUT, DB`).
3. The director approves and activates it. The analysis plan selects it for the profile's optional
   `GENE_DISEASE` (OMIM) or `LITERATURE_VARIANT_DATABASE` (HGMD) capability.
4. During evidence building, every candidate variant is queried; each query is recorded as a resource
   execution (`OMIM_GENE_PHENOTYPE_QUERY`, `HGMD_VARIANT_QUERY`) with its request fingerprint and response digest.

A new release (a new OMIM snapshot, the next HGMD quarter) is registered as a new resource version with its
own qualification and approval.

## VEP versions

Worker images exist for VEP 112.0, 113.4, 114.2, 115.2 and 116.3; the cache must be the same release.
The plugin modules used above ship with each of these releases and read the same arguments, so the
plugin declarations are identical across versions.

## Testing without a license

`tests/fixtures/licensed/` holds synthetic files in the published OMIM and HGMD layouts (illustrative
content, never for clinical use). `tests/test_licensed_evidence_sources.py` exercises the adapters, and
`scripts/validation/local_lab_e2e.py` registers them through the public API and runs a case so the
outputs can be inspected end to end (`scripts/validation/local_lab_verify.py`). With a real license,
the laboratory repeats the same registration with its own file and compares the results with the
publisher's website for a set of known genes and variants.
