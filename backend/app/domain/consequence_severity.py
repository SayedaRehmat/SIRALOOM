"""How strongly a consequence affects a gene: used to choose between genes that lie at the same position.

``severity`` returns (impact, order). Impact follows VEP's categories as triage uses them; splice-region changes stand
between a protein change and the rest, because they can disrupt splicing. Order is Ensembl's published severity order
(https://www.ensembl.org/info/genome/variation/prediction/predicted_data.html), higher is more severe.
"""
from __future__ import annotations

SEVERITY_ORDER = (
    "transcript_ablation", "splice_acceptor_variant", "splice_donor_variant", "stop_gained", "frameshift_variant",
    "stop_lost", "start_lost", "transcript_amplification", "feature_elongation", "feature_truncation",
    "inframe_insertion", "inframe_deletion", "missense_variant", "protein_altering_variant",
    "splice_donor_5th_base_variant", "splice_region_variant", "splice_donor_region_variant",
    "splice_polypyrimidine_tract_variant", "incomplete_terminal_codon_variant", "start_retained_variant",
    "stop_retained_variant", "synonymous_variant", "coding_sequence_variant", "mature_mirna_variant",
    "5_prime_utr_variant", "3_prime_utr_variant", "non_coding_transcript_exon_variant", "intron_variant",
    "nmd_transcript_variant", "non_coding_transcript_variant", "coding_transcript_variant", "upstream_gene_variant",
    "downstream_gene_variant",
)
_ORDER = {term: len(SEVERITY_ORDER) - index for index, term in enumerate(SEVERITY_ORDER)}


def severity(terms, gene: str | None = None) -> tuple[int, int]:
    from backend.app.application.triage import IMPACT_ORDER, consequence_impact
    from backend.app.domain.candidate_scope import in_disease_rna

    names = [str(term).strip().lower() for term in terms or [] if str(term).strip()]
    joined = ",".join(names)
    if in_disease_rna(joined, [gene] if gene else ()):
        impact = IMPACT_ORDER["MODERATE"]
    elif any(name.startswith("non_coding_transcript") for name in names):
        impact = IMPACT_ORDER["MODIFIER"]  # no protein is made: never chosen over a protein-coding gene
    else:
        impact = IMPACT_ORDER[consequence_impact(joined)]
    return impact, max((_ORDER.get(name, 0) for name in names), default=0)
