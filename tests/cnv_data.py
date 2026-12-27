"""Small files in the published form of the CNV sources. Names and positions are invented, except where a test says so."""
import gzip

HEAD_GENES = "\t".join(["#Gene Symbol", "Gene ID", "cytoBand", "Genomic Location", "Haploinsufficiency Score", "Haploinsufficiency Description",
                        "Triplosensitivity Score", "Triplosensitivity Description", "Date Last Evaluated", "Haploinsufficiency Disease ID",
                        "Triplosensitivity Disease ID"])
HEAD_REGIONS = HEAD_GENES.replace("#Gene Symbol\tGene ID", "#ISCA ID\tISCA Region Name")


def dosage(path, rows, *, regions=False, date="20 Dec,2026"):
    lines = [f"#ClinGen {'Region' if regions else 'Gene'} Curation Results", f"#{date}", "#Genomic Locations are reported on GRCh38 (hg38): GCF_000001405.36",
             HEAD_REGIONS if regions else HEAD_GENES]
    for first, second, place, loss, gain in rows:
        lines.append("\t".join([first, second, "1p", place, loss, "", gain, "", "2026-01-01", "MONDO:1", ""]))
    path.write_text("\n".join(lines) + "\n")
    return path


def gene(symbol, chromosome, exons, coding, strand="+", number=1):
    """GTF lines of one MANE Select transcript; ``coding`` includes the stop codon."""
    tail = f'gene_id "ENSG{number}"; transcript_id "ENST{number}.1"; gene_type "protein_coding"; gene_name "{symbol}"; tag "MANE_Select"; ' \
           f'db_xref "RefSeq:NM_00{number}.1";'
    line = lambda kind, start, end: "\t".join([f"chr{chromosome}", "MANE", kind, str(start), str(end), ".", strand, ".", tail])  # noqa: E731
    return [line("transcript", exons[0][0], exons[-1][1]), *(line("exon", *e) for e in exons), *(line("CDS", *c) for c in coding)]


# HI1: haploinsufficient, forward, five exons of 100 bases; the coding sequence starts in exon 1 and ends in exon 5.
HI1_EXONS = [(1001, 1100), (2001, 2100), (3001, 3100), (4001, 4100), (5001, 5200)]
HI1_CODING = [(1051, 1100), (2001, 2100), (3001, 3100), (4001, 4099), (5001, 5100)]
# HI2 is its mirror on the other strand.
HI2_EXONS = [(11001, 11200), (12001, 12100), (13001, 13100), (14001, 14100)]
HI2_CODING = [(11101, 11200), (12001, 12100), (13001, 13100), (14001, 14050)]


def write_sources(folder, extra_genes=0):
    """(gene list, dosage gene list, dosage region list)"""
    lines = ["##description: test"]
    lines += gene("HI1", "1", HI1_EXONS, HI1_CODING, number=1) + gene("HI2", "1", HI2_EXONS, HI2_CODING, "-", number=2)
    lines += gene("PLAIN", "2", [(1001, 1300)], [(1101, 1200)], number=3) + gene("REC", "2", [(5001, 5300)], [(5101, 5200)], number=4)
    lines += gene("TS1", "3", [(1001, 1300)], [(1101, 1200)], number=5)
    for i in range(extra_genes):
        lines += gene(f"MANY{i}", "4", [(1000 * i + 1, 1000 * i + 300)], [(1000 * i + 101, 1000 * i + 200)], number=100 + i)
    mane = folder / "MANE.GRCh38.v1.4.ensembl_genomic.gtf.gz"
    mane.write_bytes(gzip.compress("\n".join(lines).encode()))
    genes = dosage(folder / "ClinGen_gene_curation_list_GRCh38.tsv", [
        ("HI1", "11", "chr1:1001-5200", "3", "Not yet evaluated"), ("HI2", "12", "chr1:11001-14100", "3", "0"),
        ("REC", "13", "chr2:5001-5300", "30", "0"), ("TS1", "14", "chr3:1001-1300", "0", "3"), ("LOST", "15", "chr5:1001-2000", "3", "0"),
        ("NOWHERE", "16", "tbd", "3", "0")])
    regions = dosage(folder / "ClinGen_region_curation_list_GRCh38.tsv", [
        ("ISCA-1", "6q11 recurrent region", "chr6:10001-20000", "3", "3"), ("ISCA-2", "7q11 benign region", "chr7:10001-90000", "40", "40")], regions=True)
    return mane, genes, regions


VCF_HEAD = """##fileformat=VCFv4.2
##contig=<ID=chr1,length=248956422>
##ALT=<ID=DEL,Description="Deletion">
##ALT=<ID=DUP,Description="Duplication">
##INFO=<ID=END,Number=1,Type=Integer,Description="End">
##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">
##FORMAT=<ID=CN,Number=1,Type=Integer,Description="Copy number">
#CHROM	POS	ID	REF	ALT	QUAL	FILTER	INFO	FORMAT	S1
"""


def record(chromosome, start, end, alternate="<DEL>", *, genotype="0/1", copies=None, filters="PASS", info=""):
    """``start``: first affected base."""
    copies = {"<DEL>": 1, "<DUP>": 3}.get(alternate, ".") if copies is None else copies
    return f"chr{chromosome}\t{start - 1}\tx\tN\t{alternate}\t50\t{filters}\tEND={end}{info}\tGT:CN\t{genotype}:{copies}\n"
