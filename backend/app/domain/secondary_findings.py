"""Genes in which a disease-causing variant matters to the patient even when nobody asked about it.

ACMG SF v3.3 (Lee et al., Genet Med 2025;27:101454, doi:10.1016/j.gim.2025.101454, table 1): a laboratory that offers
exomes or genomes looks at these genes and reports such a finding when the patient agreed to it. SIRALOOM names the gene
and the table's rule; whether it answers the test question, and whether the patient agreed, a person decides.
"""
from __future__ import annotations

LIST_NAME, LIST_VERSION = "ACMG SF", "3.3"
_ONE = "ONE"            # every pathogenic or likely pathogenic variant
_TWO = "TWO"            # recessive: two variants, or one on both copies
_TABLE = {
    "familial adenomatous polyposis": "APC", "multiple endocrine neoplasia type 2 or familial medullary thyroid cancer": "RET",
    "hereditary breast and ovarian cancer": "BRCA1 BRCA2 PALB2",
    "hereditary paraganglioma-pheochromocytoma syndrome": "SDHD SDHAF2 SDHC SDHB MAX TMEM127",
    "juvenile polyposis syndrome": "BMPR1A", "juvenile polyposis or hereditary hemorrhagic telangiectasia": "SMAD4",
    "Li-Fraumeni syndrome": "TP53", "Lynch syndrome": "MLH1 MSH2 MSH6 PMS2", "multiple endocrine neoplasia type 1": "MEN1",
    "NF2-related schwannomatosis": "NF2", "Peutz-Jeghers syndrome": "STK11", "PTEN hamartoma tumor syndrome": "PTEN",
    "retinoblastoma": "RB1", "tuberous sclerosis complex": "TSC1 TSC2", "von Hippel-Lindau syndrome": "VHL",
    "WT1-related Wilms tumor": "WT1", "aortopathy": "FBN1 TGFBR1 TGFBR2 SMAD3 ACTA2 MYH11",
    "arrhythmogenic right ventricular cardiomyopathy": "PKP2 DSP DSC2 TMEM43 DSG2",
    "catecholaminergic polymorphic ventricular tachycardia": "RYR2",
    "dilated cardiomyopathy": "TNNT2 LMNA FLNC TTN BAG3 DES RBM20 TNNC1 PLN",
    "vascular Ehlers-Danlos syndrome": "COL3A1", "familial hypercholesterolemia": "LDLR APOB PCSK9",
    "hypertrophic cardiomyopathy": "MYH7 MYBPC3 TNNI3 TPM1 MYL3 ACTC1 PRKAG2 MYL2",
    "long QT syndrome": "KCNQ1 KCNH2 CALM1 CALM2 CALM3", "long QT syndrome 3 or Brugada syndrome": "SCN5A",
    "Fabry disease": "GLA", "ornithine transcarbamylase deficiency": "OTC",
    "hereditary hemorrhagic telangiectasia": "ACVRL1 ENG", "hereditary transthyretin amyloidosis": "TTR",
    "malignant hyperthermia": "RYR1 CACNA1S", "maturity-onset diabetes of the young": "HNF1A",
}
_TWO_COPIES = {
    "MUTYH-associated polyposis": "MUTYH", "catecholaminergic polymorphic ventricular tachycardia": "CASQ2 TRDN",
    "biotinidase deficiency": "BTD", "cerebrotendinous xanthomatosis": "CYP27A1", "hereditary hemochromatosis": "HFE",
    "Pompe disease": "GAA", "X-linked adrenoleukodystrophy": "ABCD1", "RPE65-related retinopathy": "RPE65", "Wilson disease": "ATP7B",
}
GENES: dict[str, tuple[str, str]] = {
    gene: (disease, rule) for table, rule in ((_TABLE, _ONE), (_TWO_COPIES, _TWO))
    for disease, genes in table.items() for gene in genes.split()}
_SPECIAL = {
    "HFE": "only p.Cys282Tyr on both copies is reported",
    "ABCD1": "one variant in a girl or woman is not reported",
    "TTN": "only variants that shorten the protein are reported",
    "LMNA": "missense variants only when they have been seen with heart disease",
    "RYR1": "for malignant hyperthermia, not for congenital myopathy",
}


def note(gene: object, *, known_pathogenic: bool, shortens_protein: bool) -> str | None:
    """What a reviewer must know about this candidate; None when the gene is not listed or nothing speaks for disease."""
    from backend.app.domain.gene_names import official

    symbol = official(str(gene or "")) or str(gene or "")
    if symbol not in GENES or not (known_pathogenic or shortens_protein):
        return None
    disease, rule = GENES[symbol]
    condition = _SPECIAL.get(symbol) or ("two variants, or one on both copies, are needed" if rule == _TWO else "one variant is enough")
    return (f"{symbol} is on the {LIST_NAME} v{LIST_VERSION} list of secondary findings ({disease}; {condition}). If it is disease-causing "
            "but does not answer the test question, report it only with the patient's consent to secondary findings")
