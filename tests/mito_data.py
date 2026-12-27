"""A small gnomAD file of mitochondrial variants in the published form, a ClinVar stand-in and a VCF. The counts are gnomAD's, rounded."""
import gzip
from types import SimpleNamespace

from backend.app.mito.genome import sequence

PEOPLE = 56434


def gnomad(path, rows=None):
    """rows: (position, reference, alternate, people in nearly all copies, people in a part, more INFO, FILTER)"""
    rows = rows or [(263, "A", "G", 55900, 11, "hap_defining_variant", "PASS"), (3243, "A", "G", 0, 6, "mitotip_score=13.3483;mitotip_trna_prediction=possibly_pathogenic", "PASS"),
                    (8860, "A", "G", 55900, 0, "hap_defining_variant", "PASS"), (11778, "G", "A", 11, 13, "hap_defining_variant", "PASS"),
                    (310, "T", "C", 5, 5, "", "artifact_prone_site"), (7028, "C", "T", 34000, 0, "hap_defining_variant", "PASS"), (3394, "T", "C", 400, 3, "", "PASS")]
    lines = ["##fileformat=VCFv4.2", "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO"]
    for position, reference, alternate, most, part, more, passed in rows:
        lines.append(f"chrM\t{position}\t.\t{reference}\t{alternate}\t.\t{passed}\tAN={PEOPLE};AC_hom={most};AC_het={part};max_hl=0.5{';' + more if more else ''}")
    path.write_bytes(gzip.compress(("\n".join(lines) + "\n").encode()))
    return path


class ClinVar:
    """m.3243A>G, m.11778G>A and m.8993T>C are disease-causing; m.3244G>A has no assertion criteria."""
    known = {(3243, "A", "G"): "Pathogenic", (11778, "G", "A"): "Pathogenic; risk factor", (8993, "T", "C"): "Pathogenic/Likely pathogenic"}

    def query_variant(self, *, chromosome, position, reference, alternate):
        assert chromosome == "MT"
        place = (position, reference, alternate)
        if place not in self.known and place != (3244, "G", "A"):
            return []
        status = "criteria provided, multiple submitters, no conflicts" if place in self.known else "no assertion criteria provided"
        return [SimpleNamespace(record_type="VCV", accession=f"VCV{position}", version="1", variation_id="1", rcv_accessions=(), genome_build="GRCh38", chromosome="MT",
                                position=position, reference=reference, alternate=alternate, classification=self.known.get(place, "Pathogenic"), review_status=status,
                                condition="Mitochondrial disease", submitter=None, assertion_method=None, record_sha256="0" * 64, payload={})]


HEAD = """##fileformat=VCFv4.2
##contig=<ID=chrM,length=16569>
##FILTER=<ID=weak_evidence,Description="x">
##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">
##FORMAT=<ID=AD,Number=R,Type=Integer,Description="Depths">
##FORMAT=<ID=AF,Number=A,Type=Float,Description="Fraction">
##FORMAT=<ID=DP,Number=1,Type=Integer,Description="Depth">
#CHROM	POS	ID	REF	ALT	QUAL	FILTER	INFO	FORMAT	S1
"""


def record(position, alternate, level, *, reference=None, filters="PASS", depth=1000, chromosome="chrM"):
    reference = reference or sequence()[position - 1]
    count = round(depth * level)
    return f"{chromosome}\t{position}\t.\t{reference}\t{alternate}\t.\t{filters}\t.\tGT:AD:AF:DP\t0/1:{depth - count},{count}:{level}:{depth}\n"
