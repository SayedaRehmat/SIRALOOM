# Files made with GRCh37 (hg19)

SIRALOOM interprets on GRCh38. A GRCh37 VCF is moved to GRCh38 once, when it is uploaded; the original file and the records that were not moved stay available for download, and the report says that the file was moved and how many records were not.

## How

* Map: Ensembl's assembly map and NCBI's assembly alignment (remap 2.2, best in both directions within the primary assembly) joined. Each alone lacks genes: Ensembl lacks for example HNF1B, RBP3 and GDF2; the best-in-both-directions part of NCBI lacks for example TGM1, PRSS1 and PRPF31. Where the two disagree, nothing is moved. The UCSC chain file is not used: it needs a commercial licence.
* A record is moved only when its whole REF allele, and for insertions and deletions the whole repeat around it, lies in one unbroken stretch, and GRCh38 has the same bases there. Records on the other strand are turned.
* Where GRCh38 has another single base, the genotype is written again for it. Copies that equal GRCh38 are no longer variants.
* A file whose reference bases do not agree is refused (for example a GRCh38 file uploaded as GRCh37).

## Measured (25 December 2026)

| Test | Result |
|---|---|
| ClinVar lists the same variant in both versions: all chromosomes, moved and compared with ClinVar's own GRCh38 entry | 4,626,413 compared, 85 different (0.002 %), nearly all in duplicated regions or repeats |
| Genome in a Bottle publishes HG002 in both versions (v4.2.1): the whole GRCh37 file moved | 4,033,796 records: 4,017,614 moved, 12,392 equal to GRCh38, 3,790 (0.09 %) set aside; 91 seconds, 1 GB of memory |
| Same, genotypes compared on chromosomes 1, 6, 17 and 22 | 728,376 the same, 20 different, 53 not in the GRCh38 file although inside its confident regions |
| Practice patient (chromosome 20, 30 to 36 Mb), analysed from both files | 7,158 of 7,158 annotations and 103 of 103 sets of evidence identical |

The genotype comparison was made with the map before the last correction (a new place belongs to one old place only, 0.05 % of the genome); ClinVar and the practice patient were compared with the final map.

## Limits

* A position where the patient has the old reference base on both copies is not in a VCF. If GRCh38 has another base there, this difference is not seen.
* Parts of GRCh38 that GRCh37 did not have cannot be interpreted (for example chromosome 20 near the centromere).
* Structural variants and hg19's old mitochondrial sequence are not moved.
* For a new test, call the variants on GRCh38.
