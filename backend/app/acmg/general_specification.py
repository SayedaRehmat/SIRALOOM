"""General ACMG/AMP specification for genes without a ClinGen expert-panel specification.

Most genes have no ClinGen Variant Curation Expert Panel (VCEP) specification. Clinical
laboratories classify variants in those genes with the ACMG/AMP 2015 criteria (Richards
et al., 2015) as refined by the ClinGen Sequence Variant Interpretation (SVI) Working
Group. This module provides that general specification as an installable snapshot so the
same governed path used for VCEP specifications applies:

* the criterion texts below are verbatim quotations of the published recommendations;
* the laboratory director configures every numeric evaluator parameter with a citation
  to that text (or to a laboratory SOP), exactly as for an imported CSpec specification;
* the director approves the specification for automation (audited);
* the selector uses it only for a gene that has no gene-specific validated
  specification, and the binding records that the general specification was applied.

Criteria without an automated evaluator are listed so that the classification is never
combined from a subset of the evidence: they are left for the reviewer, who completes
and approves the classification.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

GENERAL_SPECIFICATION_ID = "CLINGEN-SVI-GENERAL-ACMG-AMP"
GENERAL_SPECIFICATION_VERSION = "1.3.0"
GENERAL_GENE_SCOPE = "*"

SOURCES: dict[str, dict[str, str]] = {
    "RICHARDS_2015": {
        "citation": "Richards S, et al. Standards and guidelines for the interpretation of sequence variants. "
                    "Genet Med. 2015;17:405-424.",
        "doi": "10.1038/gim.2015.30",
    },
    "GHOSH_2018": {
        "citation": "Ghosh R, et al. Updated recommendation for the benign stand-alone ACMG/AMP criterion. "
                    "Hum Mutat. 2018;39:1525-1530.",
        "doi": "10.1002/humu.23642",
    },
    "SVI_PM2_2020": {
        "citation": "ClinGen Sequence Variant Interpretation Recommendation for PM2 - Version 1.0 "
                    "(approved September 4, 2020).",
        "url": "https://clinicalgenome.org/site/assets/files/5182/pm2_-_svi_recommendation_-_approved_sept2020.pdf",
    },
    "WALKER_2023": {
        "citation": "Walker LC, et al. Using the ACMG/AMP framework to capture evidence related to predicted and "
                    "observed impact on splicing: Recommendations from the ClinGen SVI Splicing Subgroup. "
                    "Am J Hum Genet. 2023;110:1046-1067.",
        "doi": "10.1016/j.ajhg.2023.06.002",
    },
    "PEJAVER_2022": {
        "citation": "Pejaver V, et al. Calibration of computational tools for missense variant pathogenicity "
                    "classification and ClinGen recommendations for PP3 and BP4 criteria. "
                    "Am J Hum Genet. 2022;109:2163-2177.",
        "doi": "10.1016/j.ajhg.2022.10.013",
    },
}

# Pejaver et al. 2022, Table 2, REVEL row (benign intervals Very Strong, Strong, Moderate,
# Supporting; pathogenic intervals Supporting, Moderate, Strong; no Very Strong pathogenic).
_REVEL_TABLE_2 = (
    "REVEL | Benign (BP4) Very Strong ≤0.003 | Strong (0.003, 0.016] | Moderate (0.016, 0.183] | "
    "Supporting (0.183, 0.290] | Pathogenic (PP3) Supporting [0.644, 0.773) | Moderate [0.773, 0.932) | "
    "Strong ≥0.932"
)
_PEJAVER_RECOMMENDATION = (
    "For missense variants, to determine evidence for codes PP3 and BP4, we recommend that, for most "
    "situations, clinical laboratories use a single tool, genome-wide, that can reach the strong level of "
    "evidence for pathogenicity and moderate for benignity (BayesDel, MutPred2, REVEL, or VEST4 among the "
    "tools evaluated here)."
)
_PEJAVER_PM1 = (
    "we recommend that laboratories limit the sum of the evidence strength of PP3 and PM1 to strong."
)

_AUTOMATED: dict[str, dict[str, Any]] = {
    "BA1": {
        "strengths": ["Stand Alone"],
        "specification_text": [{
            "strength": "Stand Alone",
            "text": "Allele frequency is >0.05 in any general continental population dataset of at least "
                    "2,000 observed alleles and found in a gene without a gene- or variant-specific BA1 "
                    "modification.",
        }],
        "sources": ["GHOSH_2018"],
    },
    "PM2": {
        "strengths": ["Supporting"],
        "specification_text": [{
            "strength": "Supporting",
            "text": "The ClinGen Sequence Variant Interpretation (SVI) Working Group proposes decreasing the "
                    "weight of criterion PM2 (“Absent from controls, or at extremely low frequency if "
                    "recessive, in Exome Sequencing Project, 1000Genomes Project, or Exome Aggregation "
                    "Consortium”) from a Moderate strength level to a Supporting strength level "
                    "(PM2_Supporting).",
        }],
        "sources": ["SVI_PM2_2020"],
        "configuration_note": "The recommendation states no numeric frequency; the laboratory sets the "
                              "frequency and allele-number limits by SOP (laboratory policy citation).",
    },
    "PP3": {
        "strengths": ["Supporting", "Moderate", "Strong"],
        "specification_text": [
            {"strength": "Supporting", "text": _REVEL_TABLE_2},
            {"strength": "Moderate", "text": _REVEL_TABLE_2},
            {"strength": "Strong", "text": _REVEL_TABLE_2},
            {"strength": None, "text": _PEJAVER_RECOMMENDATION},
            {"strength": None, "text": _PEJAVER_PM1},
        ],
        "sources": ["PEJAVER_2022"],
    },
    "BP4": {
        "strengths": ["Supporting", "Moderate", "Strong", "Very Strong"],
        "specification_text": [
            {"strength": "Supporting", "text": _REVEL_TABLE_2},
            {"strength": "Moderate", "text": _REVEL_TABLE_2},
            {"strength": "Strong", "text": _REVEL_TABLE_2},
            {"strength": "Very Strong", "text": _REVEL_TABLE_2},
            {"strength": None, "text": _PEJAVER_RECOMMENDATION},
        ],
        "sources": ["PEJAVER_2022"],
    },
    # Richards et al. 2015, Table 3. Automated from the laboratory's ClinVar release (same amino acid
    # on the MANE Select RefSeq transcript, ClinVar aggregate classification pathogenic or likely
    # pathogenic with at least two-star review status); the reviewer confirms the established
    # variant's effect is not through splicing.
    "PS1": {
        "strengths": ["Strong"],
        "specification_text": [{"strength": "Strong", "text": "Same amino acid change as a previously established "
                                "pathogenic variant regardless of nucleotide change"}],
        "sources": ["RICHARDS_2015"],
    },
    "PM5": {
        "strengths": ["Moderate"],
        "specification_text": [{"strength": "Moderate", "text": "Novel missense change at an amino acid residue where "
                                "a different missense change determined to be pathogenic has been seen before"}],
        "sources": ["RICHARDS_2015"],
    },
    "PM4": {
        "strengths": ["Moderate"],
        "specification_text": [{"strength": "Moderate", "text": "Protein length changes as a result of in-frame "
                                "deletions/insertions in a nonrepeat region or stop-loss variants"}],
        "sources": ["RICHARDS_2015"],
        "configuration_note": "Not applied together with PVS1 (Abou Tayoun et al. 2018); the reviewer confirms "
                              "the region is not a repeat.",
    },
    # Richards et al. 2015, Table 3. Gene-level judgements: automated only for genes the laboratory has
    # curated with a basis and a reference (laboratory policy GENE_LEVEL_CRITERIA); otherwise reviewer-assessed.
    "PP2": {
        "strengths": ["Supporting"],
        "specification_text": [{"strength": "Supporting", "text": "Missense variant in a gene that has a low rate "
                                "of benign missense variation and in which missense variants are a common "
                                "mechanism of disease"}],
        "sources": ["RICHARDS_2015"],
        "configuration_note": "Proposed only for genes in the laboratory's GENE_LEVEL_CRITERIA curation (PP2).",
    },
    "PM1": {
        "strengths": ["Moderate"],
        "specification_text": [{"strength": "Moderate", "text": "Located in a mutational hot spot and/or critical "
                                "and well-established functional domain (e.g., active site of an enzyme) without "
                                "benign variation"}],
        "sources": ["RICHARDS_2015"],
        "configuration_note": "Proposed only for missense changes inside protein regions the laboratory curated "
                              "(GENE_LEVEL_CRITERIA pm1_regions, MANE Select positions).",
    },
    "BP1": {
        "strengths": ["Supporting"],
        "specification_text": [{"strength": "Supporting", "text": "Missense variant in a gene for which primarily "
                                "truncating variants are known to cause disease"}],
        "sources": ["RICHARDS_2015"],
        "configuration_note": "Proposed only for genes in the laboratory's GENE_LEVEL_CRITERIA curation (BP1).",
    },
    "BS2": {
        "strengths": ["Strong"],
        "specification_text": [{"strength": "Strong", "text": "Observed in a healthy adult individual for a "
                                "recessive (homozygous), dominant (heterozygous), or X-linked (hemizygous) "
                                "disorder, with full penetrance expected at an early age"}],
        "sources": ["RICHARDS_2015"],
        "configuration_note": "Proposed only for genes the laboratory curated as fully penetrant at an early age "
                              "(GENE_LEVEL_CRITERIA, with inheritance and a genotype-count threshold); "
                              "X-linked disorders stay with the reviewer.",
    },
    "BS1": {
        "strengths": ["Strong"],
        "specification_text": [],
        "sources": ["RICHARDS_2015"],
        "configuration_note": "BS1 depends on the prevalence, penetrance and genetic heterogeneity of the "
                              "disorder; there is no general threshold. Configure per laboratory SOP or "
                              "leave for the reviewer.",
    },
    "PVS1": {
        "strengths": ["Very Strong"],
        "specification_text": [],
        "sources": ["RICHARDS_2015"],
        "configuration_note": "Loss of function as the disease mechanism is a gene-level curation (Abou Tayoun "
                              "et al. 2018, Table 1); this specification covers all genes and asserts none, so "
                              "the reviewer applies the PVS1 decision tree. The nonsense/frameshift NMD branch "
                              "is automated in gene-specific specifications that establish the mechanism.",
    },
}

_AUTOMATED["BP7"] = {
    "strengths": ["Supporting"],
    "specification_text": [{"strength": "Supporting", "text":
        "Synonymous variants, and intronic variants at or beyond +7 (donor side) or -21 (acceptor side), with no "
        "predicted splicing impact (SpliceAI maximum delta score <= 0.1). Summary of the ClinGen SVI Splicing "
        "Subgroup recommendation; see the cited publication for the full decision tree."}],
    "sources": ["WALKER_2023"],
    "predictor": "SpliceAI",
}

# Criteria of Richards et al. 2015 without an automated evaluator. They remain in the
# specification so the reviewer completes them before a classification is final.
_REVIEWER_ASSESSED = (
    "PS2", "PS3", "PS4", "PM3", "PM6",
    "PP1", "PP4", "PP5", "BS3", "BS4", "BP2", "BP3", "BP5", "BP6",
)


def general_specification_criteria() -> dict[str, dict[str, Any]]:
    criteria = {code: dict(entry) for code, entry in _AUTOMATED.items()}
    for code in _REVIEWER_ASSESSED:
        criteria[code] = {
            "strengths": [],
            "specification_text": [],
            "sources": ["RICHARDS_2015"],
            "assessment": "REVIEWER",
        }
    return criteria


def general_specification_payload() -> dict[str, Any]:
    """The immutable snapshot content, with a SHA-256 over its canonical JSON."""
    body = {
        "specification_id": GENERAL_SPECIFICATION_ID,
        "version": GENERAL_SPECIFICATION_VERSION,
        "framework": "ACMG/AMP",
        "title": "ACMG/AMP 2015 criteria with ClinGen SVI general recommendations",
        "applies_to": "Genes without a gene-specific validated ClinGen specification",
        "gene_scope": [GENERAL_GENE_SCOPE],
        "disease_scope": [],
        "criteria": general_specification_criteria(),
        "sources": SOURCES,
        "compiled_by": "SIRALOOM from the published recommendations cited per criterion; "
                       "not a ClinGen Criteria Specification Registry record.",
    }
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return {**body, "sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest()}


def is_general_specification(gene_scope: Any) -> bool:
    return isinstance(gene_scope, (list, tuple)) and list(gene_scope) == [GENERAL_GENE_SCOPE]
