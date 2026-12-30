"""What the rules for mobile elements show: known disease insertions, and rare insertions of gnomAD.

    bcftools query -i 'SVTYPE="INS"' -f '%CHROM\\t%POS\\t%ALT\\t%FILTER\\t%INFO/AF\\n' gnomad.v4.1.sv.sites.vcf.gz > insertions.tsv
    python scripts/validation/mobile_elements.py --insertions insertions.tsv --mane MANE….gtf.gz --genes ClinGen_gene_….tsv --regions ClinGen_region_….tsv
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.app.cnv.calls import PRIMARY, chromosome_name  # noqa: E402
from backend.app.cnv.sources import DosageMap, Gene, GeneModel  # noqa: E402
from backend.app.rearrangements.calls import INSERTION, Rearrangement  # noqa: E402
from backend.app.rearrangements.evaluate import CANDIDATE, COMMON_FREQUENCY, evaluate  # noqa: E402
from backend.app.rearrangements.known_elements import KNOWN, family  # noqa: E402

# Insertions of ClinVar (pathogenic or likely pathogenic, 27 December 2026) that are described in the coding sequence of a transcript: gene, base
# before the insertion, bases into the intron (- before the next exon), element.
CLINVAR = [("ATM", 7788, 27, "LINE1"), ("BRCA2", 8829, 0, "ALU"), ("BRCA2", 2829, 0, "ALU"), ("BRCA2", 3390, 0, "ALU"), ("BRCA1", 2692, 0, "ALU"), ("SDHB", 256, 0, "ALU"),
           ("SDHB", 251, 0, "ALU"), ("FBN1", 1783, 0, "ALU"), ("PTEN", 545, 0, "ALU"), ("MAK", 1297, 0, "ALU"), ("OCRL", 2557, 0, "LINE1"), ("GK", 338, -52, "ALU"),
           ("CYBB", 484, -262, "LINE1"), ("CASR", 2628, 0, "ALU"), ("FKTN", 911, -24, "ME"), ("F8", 3065, 0, "LINE1")]


def genomic(gene: Gene, base: int, intron: int) -> int:
    """The genomic base before the insertion, on the forward strand."""
    passed = 0
    for start, end in gene.coding:
        if passed + end - start + 1 >= base:
            into = base - passed - 1
            return start + into + intron if gene.strand == "+" else end - into - intron - 1
        passed += end - start + 1
    raise SystemExit(f"{gene.symbol} is shorter than {base}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("insertions", "mane", "genes", "regions"):
        parser.add_argument(f"--{name}", required=True)
    a = parser.parse_args()
    genes, dosage = GeneModel.read(a.mane), DosageMap.read(a.genes, a.regions)

    def judged(chromosome: str, position: int, element: str | None):
        return evaluate(Rearrangement(INSERTION, chromosome, position, chromosome, position, "", True, "0/1", "HETEROZYGOUS", element=element), genes=genes, dosage=dosage)

    print("Known insertions of the program")
    for k in KNOWN:
        print(f"  {k.gene} {k.chromosome}:{k.position}: {judged(k.chromosome, k.position, k.element).proposed}")
    print("Insertions of ClinVar")
    for name, base, intron, element in CLINVAR:
        gene = genes.genes[name]
        found = judged(gene.chromosome, genomic(gene, base, intron), element)
        print(f"  {name} c.{base}{format(intron, '+') if intron else ''} {element}: {found.proposed or found.reason}; {found.text[0] if found.text else '-'}")

    sites, carried = Counter(), Counter()
    for line in Path(a.insertions).open():
        chrom, position, alternate, filters, frequency = line.rstrip("\n").split("\t")
        chromosome = chromosome_name(chrom)
        if filters != "PASS" or frequency in {".", "0"} or chromosome not in PRIMARY or float(frequency) >= COMMON_FREQUENCY:
            continue
        element = family(alternate.strip("<>").split(":")[-1]) if ":ME" in alternate else None
        found = judged(chromosome, int(position), element)
        where = found.reason if found.reason != CANDIDATE else "known" if "Known" in found.text[0] else "coding exon" if not found.genes or not found.genes[0].near else \
            "exon that is not translated" if found.genes[0].untranslated else "near a coding exon"
        key = ("mobile element" if element else "other insertion", where, found.proposed or "-")
        sites[key] += 1
        carried[key] += 2 * float(frequency)
    print("Rare insertions of gnomAD: sites, and average number per person")
    for key in sorted(sites):
        print(f"  {' | '.join(key)}: {sites[key]} sites, {carried[key]:.3f}")


if __name__ == "__main__":
    main()
