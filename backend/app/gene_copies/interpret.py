"""What a result means, in fixed sentences from published recommendations. CYP21A2, GBA1 and PMS2 are in ``alleles``.

SMN: Milligan et al. 2022 (PMID 36140824), which summarizes the recommendations of ACMG and others; residual risks from its
Table 1, expected types from its Table 3. HBA: Harteveld and Higgs 2010 (PMID 20507641).
A changed chromosome that causes disease is proposed as pathogenic. A person decides.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from backend.app.gene_copies import alleles as pairs
from backend.app.gene_copies.results import ALLELES, GeneResult, HbaResult, SmnResult

SMN_SOURCE = "Milligan et al. 2022, Genes 13:1657 (PMID 36140824)"
HBA_SOURCE = "Harteveld and Higgs 2010, Orphanet J Rare Dis 5:13 (PMID 20507641)"
# GRCh38. SMN1 as the DRAGEN caller gives it; HBA2 to HBA1. The breakpoints of a deletion are not known from these results.
PLACES = {"SMN1": ("5", 70_925_087, 70_953_015), "HBA1/HBA2": ("16", 172_876, 177_522),
          pairs.CYP21A2: ("6", 32_038_415, 32_041_644), pairs.GBA1: ("1", 155_234_452, 155_241_249), pairs.PMS2: ("7", 5_970_925, 6_009_049)}

# Changes that are not deletions and cause alpha-thalassemia (Table 1 of the source, without its two combined changes): name, effect.
NON_DELETIONAL = {
    "c.427T>C": ("Hb Constant Spring", "α+"), "c.427T>A": ("Hb Icaria", "α+"), "c.428A>C": ("Hb Koya Dora", "α+"), "c.427T>G": ("Hb Seal Rock", "α+"),
    "c.429A>T": ("Hb Paksé", "α+"), "c.*94A>G": ("polyadenylation signal AATAAG", "α+ to α0"), "c.*92A>G": ("polyadenylation signal AATGAA", "α+ to α0"),
    "c.*93_*94del": ("polyadenylation signal AATA--", "α+ to α0"), "c.*74_*89del": ("polyadenylation signal deletion", "α+ to α0"),
    "c.*94A>C": ("polyadenylation signal AATAAC", "α+ to α0"), "c.95+2_95+6del": ("IVS I (-5 nt)", "α+"), "c.95+1G>A": ("IVS I-1", "α+"),
    "c.96-1G>A": ("IVS I-117", "α+"), "c.96-2A>G": ("IVS I-116", "α+"), "c.300+2T>A": ("IVS II-2", "α+ to α0"), "c.301-1G>A": ("IVS II-142", "α+ to α0"),
    "c.301-2A>G": ("IVS II-148", "α+"), "c.1A>G": ("start codon", "α+ to α0"), "c.2T>C": ("start codon", "α+"), "c.2del": ("start codon", "α+"), "c.1del": ("start codon", "α+"),
    "c.44G>A": ("p.Trp15Ter", "α0"), "c.60del": ("codon 19", "α+"), "c.70G>T": ("p.Glu24Ter", "α0"), "c.349G>T": ("p.Glu117Ter", "α+"), "c.271A>T": ("p.Lys91Ter", "α+"),
    "c.179G>A": ("Hb Adana", "α+ to α0"), "c.89T>C": ("Hb Agrinio", "α+"), "c.99G>A": ("Hb Amsterdam", "α+ to α0"), "c.314G>A": ("Hb Sallanches", "α+"),
    "c.329T>G": ("Hb Suan Dok", "α+"), "c.377T>C": ("Hb Quong Sze", "α+"), "c.377T>G": ("Hb Plasencia", "α+"), "c.358C>T": ("Hb Groene Hart", "α+"),
    "c.389T>C": ("p.Leu130Pro", "α+"), "c.391G>C": ("Hb Sun Prairie", "α+"),
    "c.69C>T": ("codon 22 splice site", "α+"), "c.-3_-2del": ("before the start codon", "α+ to α0"), "c.69del": ("codon 22", "not stated"),
    "c.94_95del": ("codon 30/31", "α0"), "c.155_167del": ("codon 51-55", "α+"), "c.187del": ("codon 62", "not stated"),
    "c.237del": ("codon 78", "not stated"), "c.326del": ("codon 108", "α+ to α0"), "c.342_343del": ("codon 113/114", "not stated"),
    "c.396_397insT": ("Hb Pak Num Po", "α0"), "c.43T>G": ("Hb Evanston", "α+"), "c.64G>T": ("Hb Zoetermeer", "α+"),
    "c.64G>C": ("Hb Fontainebleau", "α+"), "c.91_93del": ("p.Glu31del", "α+ to α0"), "c.95G>A": ("codon 31", "α+ to α0"),
    "c.101T>C": ("Hb Chartres", "α+"), "c.106T>C": ("Hb Evora", "α+ to α0"), "c.112_114del": ("Hb Heraklion", "α+ to α0"),
    "c.184_186del": ("Hb Clinic", "α+ to α0"), "c.187_189del": ("Hb Aghia Sophia", "α0"), "c.196_228del": ("codon 64-74", "α0"),
    "c.200T>C": ("Hb Dartmouth", "α+ to α0"), "c.281T>G": ("Hb Bronte", "α+"), "c.280_300dup": ("codon 93-99", "α+ to α0"),
    "c.311A>T": ("Hb Bronovo", "α+"), "c.313T>A": ("Hb Oegstgeest", "α+"), "c.326C>A": ("Hb Bleuland", "α+"), "c.332C>A": ("Hb Petah Tikva", "α+"),
    "c.377T>A": ("Hb Westeinde", "α0"), "c.394T>C": ("Hb Questembert", "α+"), "c.398T>G": ("Hb Caen", "α+"), "c.410T>C": ("Hb Bibba", "α+"),
}
SMA_TYPES = {(1, 0): "0", (2, 0): "1", (2, 1): "2 or 3", (2, 2): "3 or 4", (3, 0): "2 or 3", (3, 1): "3"}
PATHOGENIC, UNCERTAIN = "PATHOGENIC", "VUS"


@dataclass(frozen=True)
class Finding:
    """A changed chromosome that a person must decide on."""
    gene: str
    symbol: str             # part of the identity of the variant, for example "SMN1:CN0"
    name: str
    zygosity: str
    measured: str           # stands where other variants have a genotype
    proposed: str
    basis: str


@dataclass
class Statement:
    """The result of one gene in the report, also when it is normal."""
    gene: str
    result: str
    category: str
    text: list[str] = field(default_factory=list)
    source: str = ""


def _number(copies: int) -> str:
    return "1 copy" if copies == 1 else f"{copies} copies"


def _sma_type(smn2: int | None, modifier: int | None) -> str | None:
    if not smn2:
        return None
    return "3 or 4" if smn2 >= 4 and not modifier else SMA_TYPES.get((smn2, modifier or 0))


def _smn(r: SmnResult) -> tuple[Statement, list[Finding]]:
    shown = f"SMN1: {'no result' if r.smn1 is None else r.smn1}; SMN2: {'no result' if r.smn2 is None else r.smn2}"
    text, found = [], []

    def finding(symbol: str, name: str, zygosity: str, proposed: str) -> None:
        found.append(Finding("SMN1", f"SMN1:{symbol}", name, zygosity, _number(r.smn1), proposed, text[0]))

    if r.smn1 is None:
        category = "NO_RESULT"
        text.append("The number of SMN1 copies could not be determined. Repeat the test with another method, for example MLPA")
    elif r.smn1 == 0:
        category = "AFFECTED"
        text.append("No copy of SMN1 with exon 7: this is the cause of spinal muscular atrophy (5q-SMA)")
        finding("CN0", "SMN1: no copy (exon 7)", "HOMOZYGOUS_ALTERNATE", PATHOGENIC)
        expected = _sma_type(r.smn2, r.modifier)
        if r.smn2 is None:
            text.append("The number of SMN2 copies is needed for the prognosis and for treatment; it could not be determined")
        elif expected:
            text.append(f"With {r.smn2} SMN2 copies{f' and c.859G>C on {r.modifier}' if r.modifier else ''}, most patients have SMA type {expected}. "
                        "There are exceptions: the number of copies alone does not predict the course")
        text.append("Confirm the result with a second method before treatment is decided; do not let this delay the referral")
    elif r.smn1 == 1:
        category = "CARRIER"
        text.append("One copy of SMN1: carrier of spinal muscular atrophy")
        finding("CN1", "SMN1: one copy (exon 7)", "HETEROZYGOUS", PATHOGENIC)
        text.append("If the patient has signs of SMA, look for a small variant in the remaining SMN1 copy: about 5% of patients have one copy lost and a small variant in the other")
    elif r.smn1 == 2 and (r.marker or r.marker_model):
        category = "RISK_RAISED"
        text.append("Two copies of SMN1 with a sign that both lie on one chromosome (silent carrier, 2+0). This does not prove it")
        finding("CN2:MARKER", "SMN1: two copies with a marker of a silent carrier", "NOT_DETERMINED", UNCERTAIN)
        if r.marker:
            text.append("The risk of being a carrier is 1 in 99 to nearly certain, depending on origin. Testing the parents can clarify it")
        else:
            text.append("The sign is a prediction of the caller from many places, not one of the two variants of the recommendations. No published risk belongs to it")
    elif r.smn1 == 2:
        category = "NOT_CARRIER"
        text.append("Two copies of SMN1: not a carrier by the number of copies")
        text.append("A small risk remains, because both copies can lie on one chromosome or one can have a small variant: "
                    + ("1 in 375 to 1 in 906, depending on origin (markers c.*3+80T>G and c.*211_*212del not found)" if r.marker is False
                       else "1 in 96 to 1 in 781, depending on origin (the markers of a silent carrier were not examined)"))
    else:
        category = "NOT_CARRIER"
        text.append(f"{r.smn1} copies of SMN1: very probably not a carrier (remaining risk 1 in 1,604 to 1 in 7,574, depending on origin)")
    return Statement("SMN1/SMN2", shown, category, text + list(r.doubts), SMN_SOURCE), found


def _hba(r: HbaResult) -> tuple[Statement, list[Finding]]:
    found: list[Finding] = []
    named = [f"{v.name}{f' ({NON_DELETIONAL[v.name][0]})' if v.name in NON_DELETIONAL else ''} on {v.copies} of the copies" for v in r.variants]
    for v in r.variants:
        known = NON_DELETIONAL.get(v.name)
        found.append(Finding(
            "HBA1/HBA2", f"HBA:{v.name}", f"HBA1 or HBA2 {v.name}" + (f" ({known[0]})" if known else ""), "NOT_DETERMINED", _number(v.copies), PATHOGENIC if known else UNCERTAIN,
            f"Known cause of alpha-thalassemia, effect {known[1]}" if known else "Not in the list of known causes of alpha-thalassemia; look it up in HbVar and ClinVar"))
    if r.alleles is None:
        return Statement("HBA1/HBA2", "; ".join(["no result", *named]), "NO_RESULT",
                         ["The alpha-globin genotype could not be determined. Repeat the test with another method, for example gap-PCR or MLPA", *r.doubts], HBA_SOURCE), found
    first, second = sorted(r.alleles, key=lambda a: (-ALLELES[a], a))
    left, none = ALLELES[first] + ALLELES[second], [a for a in (first, second) if ALLELES[a] == 0]
    for name in dict.fromkeys(a for a in (second, first) if ALLELES[a] != 2):
        both, genes = first == second, ALLELES[name]
        found.insert(0, Finding(
            "HBA1/HBA2", f"HBA:{name}", f"HBA {name}", "HOMOZYGOUS_ALTERNATE" if both else "HETEROZYGOUS", f"{first}/{second}", UNCERTAIN if genes == 3 else PATHOGENIC,
            {0: "No working alpha-globin gene on this chromosome (α0-thalassemia)", 1: "One working alpha-globin gene on this chromosome (α+-thalassemia)",
             3: "One alpha-globin gene more on this chromosome; harmless alone"}[genes]))
    changed = sum(v.copies for v in r.variants if v.name in NON_DELETIONAL)
    working, text = left - changed, []
    if changed and working >= 3:
        category = "CARRIER"
        text.append("Carrier of a non-deletional form of alpha-thalassemia; usually no or mild anemia")
    elif changed and working == 2:
        category = "UNSETTLED"
        text.append("Two alpha-globin genes are missing or changed. Whether they lie on one chromosome is not known. Non-deletional forms act more strongly than deletions; "
                    "on both chromosomes they can cause Hb H disease")
    elif changed and working < 2:
        category = "AFFECTED"
        text.append("Hb H disease or a more severe form is expected: non-deletional forms together with a deletion are more severe than deletions alone")
    elif left == 0:
        category = "AFFECTED"
        text.append("No working alpha-globin gene: Hb Bart's hydrops fetalis")
    elif left == 1:
        category = "AFFECTED"
        text.append("One working alpha-globin gene: Hb H disease")
    elif none:
        category = "CARRIER"
        text.append("Carrier of α0-thalassemia: small red cells, no or mild anemia")
    elif left == 2:
        category = "CARRIER"
        text.append("One gene is missing on each chromosome (homozygous α+-thalassemia): small red cells, no or mild anemia")
    elif 1 in (ALLELES[first], ALLELES[second]):
        category = "CARRIER"
        text.append("Carrier of α+-thalassemia (silent carrier): usually no anemia")
    elif left > 4:
        category = "EXTRA_COPY"
        text.append("More than four alpha-globin genes: harmless alone. Together with a beta-thalassemia variant in HBB the anemia can be more severe; look at HBB")
    else:
        category = "NORMAL"
        text.append("Four alpha-globin genes: no deletion found")
    if none and left > 0:
        text.append("If the partner is a carrier of α0-thalassemia too, each child has a risk of 1 in 4 of Hb Bart's hydrops fetalis. Offer the partner a test")
    if not r.variants_examined and not r.variants:
        text.append("Non-deletional variants of HBA1 and HBA2 were not examined with this method")
    if any(v.doubtful for v in r.variants):
        text.append("The caller marked a variant as doubtful. Confirm it by another method")
    return Statement("HBA1/HBA2", "; ".join([f"{first}/{second}", *named]), category, text + list(r.doubts), HBA_SOURCE), found


def interpret(result: GeneResult) -> tuple[list[Statement], list[Finding]]:
    statements, findings = [], []
    for part, read in ((result.smn, _smn), (result.hba, _hba)):
        if part is not None:
            statement, found = read(part)
            statements.append(statement)
            findings += found
    for part in result.others:
        shown, category, text, changes = pairs.interpret(part)
        statements.append(Statement(part.gene, shown, category, text + list(part.doubts), pairs.SOURCES[part.gene]))
        findings += [Finding(part.gene, f"{part.gene}:{'+'.join(c.names)}", c.title(part.gene), c.zygosity, "both copies" if c.zygosity == "HOMOZYGOUS_ALTERNATE" else "one copy",
                             c.proposed, c.basis) for c in changes]
    return statements, findings
