# Data sources: what SIRALOOM needs from each, how it checks it, and what happens to an unusual record

For the laboratory director and for the validation file. SNV/indel interpretation depends on a fixed set of
inputs and reference sources. For each one this page states what SIRALOOM reads, how the laboratory obtains it,
what is checked before any patient is analysed, and what SIRALOOM does when one record is unusual.

The rule for every source is the same, learned from the validation laboratory (the HLA contig and VEP skips in
December 2026):

1. **Checked before use.** A source that is missing, unreadable by the worker, of the wrong build or version,
   altered (checksum) or expired (licence) is reported on the System readiness page and blocks new analyses
   until it is fixed. It never fails halfway through a patient.
2. **One unusual record never stops an analysis, and is never silently dropped.** It is set aside for that
   variant, listed with the reason, and disclosed in the report. The variant's affected criteria go to review.
3. **Many unusual records stop the analysis with a named reason.** More than a small fraction of affected
   records means a damaged or unsupported release, not a rare record. The analysis stops before any result is
   produced and tells the laboratory which source and why.
4. **Every parser is tested with generated odd input.** It must read a record or refuse it with its own named
   error. Any other exception fails the test suite.

| Source | What SIRALOOM reads | How the lab obtains it | Checked before use | One unusual record | Too many | Tests |
|---|---|---|---|---|---|---|
| Patient VCF (DRAGEN, GATK, DeepVariant, other callers) | CHROM, POS, REF, ALT, FILTER, GT, AD, DP, GQ (and the caller's sample name) | the lab's validated caller | at upload: VCF standard, header, build, sample, caller profile | fields SIRALOOM does not read: tolerated and counted; contigs outside chr1–22, X, Y, M (alt, decoy, HLA, EBV, unplaced): excluded and listed (`NON_PRIMARY_ASSEMBLY_CONTIG`) | more than 20% non-primary records: refused (`NON_PRIMARY_CONTIG_FRACTION_TOO_HIGH`) | 1,500 generated files, 15-file caller corpus, real HG002 files from 3 callers |
| Reference genome (GRCh38; GRCh37) | FASTA, FAI, sequence dictionary, contig names and lengths | reference package registered once | SHA-256 of every file; per-contig sequence identity, cached by checksum | a call on a contig the reference lacks: excluded and listed (`CONTIG_NOT_IN_SELECTED_REFERENCE`) | a primary chromosome missing from the reference: analysis refused | `test_reference_identity_cache.py`, known-answer tests |
| VEP and its cache (versions 112, 114, 115, 116 checked) | consequence, transcripts, MANE/canonical, HGVS c./p./g. | worker image and cache, pinned per release | version, cache manifest checksums, plugin files; a sample of up to 2,000 records annotated before the run (trial) | a record VEP declines (its warnings file): set aside (`annotation_quarantine`) and disclosed | more than 0.1% (minimum 5): refused; an omission VEP does not explain: refused | `test_annotation_trial.py`, VEP batch tests, duplicate-allele test |
| Missense and splicing predictors (REVEL, AlphaMissense, SpliceAI or Pangolin) | scores per transcript (VEP plugins) | licensed or open releases registered as resources | plugin files present and checksummed | a missing or non-numeric score: no PP3/BP4 from it; splice-region variants without a splicing score: BP4 not proposed | – | generated odd values (`test_source_fuzz.py`) |
| gnomAD v4.1 (local, tabix-indexed) | AC, AN, AF, homozygotes, grpmax, FAF95, per-ancestry counts; all-sites AN | public release, staged locally | file, index, readable by the worker | a record SIRALOOM cannot read: the variant gets `SOURCE_ERROR` (frequency criteria go to review, never "absent") | more than 0.1% of variants (minimum 5): refused (`POPULATION_SOURCE_RECORDS_UNREADABLE`) | generated odd records, `test_gnomad.py` |
| ClinVar (monthly XML release) | variant-level and residue-level assertions, review status, submissions | NCBI release, derived index built once | file present; index rebuilt when SIRALOOM's index format changes | a failed lookup: recorded as a limitation; the criteria that need it go to review | – | `test_clinvar_adapter.py` |
| ClinGen specifications (CSpec) and gene–disease validity | criteria, strengths, frequency cut-offs, combination method | ClinGen registry snapshot | stored snapshot; unknown combination method: classification goes to review | – | – | specification tests, expert-panel comparison (13,233 variants) |
| OMIM, HGMD (licensed) | gene–phenotype, variant records | the lab's licence | licence expiry warned 30 days ahead; expired: blocked | a failed lookup: limitation, review | – | intake fuzz (OMIM files), licence tests |
| HPO ontology and annotations | terms, ancestors, disease–phenotype links | HPO release | parsed and checked at registration | odd lines refused with a named error | – | intake fuzz (OBO, HPOA) |
| Exomiser data (phenotype ranking) | gene and variant ranks | Exomiser release | data release folders present and readable by the worker | ranking failure: recorded with its error, the analysis continues without a ranking | – | generated odd result files |
| Pedigree | relationships, sex, affected status | entered or imported by the lab | lineage and cycle checks; sex and relatedness checked against genotypes | – | – | trio validation (GIAB HG002/HG003/HG004) |

## What the laboratory still verifies itself

SIRALOOM proves that it reads these sources correctly and safely. The laboratory confirms, during its own
verification, that the releases it registers are the ones its SOPs name. It also runs its own known samples
after every change of release (SIRALOOM raises the cases for reanalysis).
