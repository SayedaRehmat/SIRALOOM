"""HGVS check of every reported variant before a report can be generated or signed.

Offline and deterministic: the c. and p. descriptions VEP wrote are checked against the variant itself, so a
report cannot carry a nomenclature that contradicts the genotype call.

* a coding or splice variant must have a c. description on a versioned transcript;
* for a substitution, the c. alleles must be the VCF alleles on the transcript's strand (complemented on the
  minus strand);
* a protein-changing consequence must have a p. description, a missense must change the amino acid and a
  synonymous variant must not;
* the transcript in the c. description must be the transcript the report names.

Status per finding: PASS, WARN (nomenclature not required or not checkable, e.g. intergenic) or FAIL (blocks).
"""
from __future__ import annotations

import re
from typing import Any

_COMPLEMENT = str.maketrans("ACGTacgt", "TGCAtgca")
_C_SUBSTITUTION = re.compile(r":[cn]\.[^A-Za-z]*?([ACGT])>([ACGT])$")
_VERSIONED = re.compile(r"^(ENST\d+|NM_\d+|NR_\d+|XM_\d+|LRG_\d+t\d+)\.\d+(\([^)]*\))?:[cn]\.")   # n. for a gene without a protein, such as RNU4-2
CODING_TERMS = frozenset({
    "missense_variant", "synonymous_variant", "stop_gained", "stop_lost", "start_lost", "frameshift_variant",
    "inframe_insertion", "inframe_deletion", "protein_altering_variant", "splice_acceptor_variant",
    "splice_donor_variant", "splice_region_variant", "splice_donor_5th_base_variant", "splice_donor_region_variant",
    "splice_polypyrimidine_tract_variant", "coding_sequence_variant", "stop_retained_variant",
    "incomplete_terminal_codon_variant", "start_retained_variant", "5_prime_UTR_variant", "3_prime_UTR_variant",
    "intron_variant",
})
PROTEIN_TERMS = frozenset({"missense_variant", "stop_gained", "stop_lost", "start_lost", "frameshift_variant",
                           "inframe_insertion", "inframe_deletion", "protein_altering_variant", "synonymous_variant"})


def _terms(consequence: Any) -> set[str]:
    if isinstance(consequence, dict):
        consequence = consequence.get("terms") or consequence.get("consequence_terms") or consequence.get("effect") or ""
    if isinstance(consequence, (list, tuple)):
        return {str(t).strip() for t in consequence if str(t).strip()}
    return {t.strip() for t in str(consequence or "").replace("&", ",").split(",") if t.strip()}


def check_finding(finding: dict[str, Any], *, strand: int | None = None, effect: Any = None) -> dict[str, Any]:
    hgvs = finding.get("hgvs") or {}
    c = str(hgvs.get("c") or hgvs.get("coding") or "").strip()
    p = str(hgvs.get("p") or hgvs.get("protein") or "").strip()
    genomic = finding.get("genomic") or {}
    ref, alt = str(genomic.get("reference") or ""), str(genomic.get("alternate") or "")
    terms = _terms(effect if effect is not None else finding.get("consequence"))
    problems: list[str] = []
    notes: list[str] = []
    coding = bool(terms & CODING_TERMS)
    if not c:
        if coding:
            problems.append("No c. description: a coding or splice variant must be reported with HGVS on its transcript.")
        else:
            notes.append("No transcript-level description (not in a transcript); reported by genomic position.")
    else:
        if not _VERSIONED.match(c):
            problems.append(f"{c}: the transcript accession must carry its version (e.g. NM_000546.6:c.).")
        transcript = str(finding.get("transcript") or "").split(":")[0]
        c_transcript = c.split(":")[0].split("(")[0]
        if transcript and c_transcript and transcript.split(".")[0] != c_transcript.split(".")[0]:
            problems.append(f"The c. description is on {c_transcript} but the report names transcript {transcript}.")
        match = _C_SUBSTITUTION.search(c)
        if match and len(ref) == 1 and len(alt) == 1:
            expected = (ref.upper(), alt.upper()) if strand != -1 else (ref.translate(_COMPLEMENT).upper(), alt.translate(_COMPLEMENT).upper())
            if strand is None:
                if (match.group(1), match.group(2)) not in {(ref.upper(), alt.upper()),
                                                            (ref.translate(_COMPLEMENT).upper(), alt.translate(_COMPLEMENT).upper())}:
                    problems.append(f"{c} does not describe the called alleles {ref}>{alt} on either strand.")
            elif (match.group(1), match.group(2)) != expected:
                problems.append(f"{c} does not match the called alleles {ref}>{alt} on the transcript's "
                                f"{'minus' if strand == -1 else 'plus'} strand (expected {expected[0]}>{expected[1]}).")
        elif len(ref) == 1 and len(alt) == 1 and ">" not in c and "=" not in c:
            problems.append(f"{c}: a single-base substitution must be written as a substitution (X>Y).")
    if terms & PROTEIN_TERMS and "splice" not in " ".join(terms):
        if not p:
            problems.append("No p. description for a protein-coding consequence.")
        else:
            protein_change = p.split(":")[-1]
            if "missense_variant" in terms and protein_change.endswith("="):
                problems.append(f"{p}: a missense variant must change the amino acid.")
            if terms == {"synonymous_variant"} and not protein_change.endswith("="):
                problems.append(f"{p}: a synonymous variant must be written p.(...=).")
    status = "FAIL" if problems else ("WARN" if notes else "PASS")
    return {"status": status, "problems": problems, "notes": notes, "c": c or None, "p": p or None}


def blocking_problems(findings: list[dict[str, Any]]) -> list[str]:
    out = []
    for finding in findings:
        check = finding.get("hgvs_check") or {}
        if check.get("status") == "FAIL":
            label = finding.get("gene") or finding.get("canonical_key") or finding.get("variant_id")
            out.extend(f"{label}: {problem}" for problem in check.get("problems") or [])
    return out
