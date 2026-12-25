"""Does the illness in the family follow the variant? Healthy relatives who carry it, and ill relatives who do not, speak against it.

This only orders the reviewer's work and explains itself. Reduced penetrance, a late start of the disease, phenocopies or
mosaicism can be the reason for a contradiction, so nothing is removed. PP1 and BS4 stay with the reviewer.
"""
from __future__ import annotations

import re
from typing import Any

_HEALTHY, _ILL = "UNAFFECTED", "AFFECTED"


def _alt_copies(genotype: Any) -> tuple[int, int] | None:
    """(alternate copies, copies called); None without a full call."""
    alleles = re.split(r"[/|]", str(genotype or "").strip())
    if not alleles or any(a in {"", "."} for a in alleles):
        return None
    return sum(a != "0" for a in alleles), len(alleles)


def _who(relative: dict) -> str:
    return f"the {'ill' if relative['status'] == _ILL else 'healthy'} {str(relative['relation'] or 'relative').lower().replace('_', ' ')}"


def _judge(carriers: list[tuple[dict, bool]], what: str) -> tuple[str | None, list[str]]:
    """`carriers`: each informative relative and whether the relative has the genotype that would cause the disease."""
    against = [f"{_who(r).capitalize()} also {what}." for r, has in carriers if has and r["status"] == _HEALTHY]
    against += [f"{_who(r).capitalize()} does not {what.replace('carries', 'carry').replace('has', 'have')}." for r, has in carriers if not has and r["status"] == _ILL]
    support = [f"{_who(r).capitalize()} also {what}." for r, has in carriers if has and r["status"] == _ILL]
    if against:
        return "CONTRADICTS", against + support
    return ("SUPPORTS", support) if support else (None, [])


def single_variant_fit(model: str, zygosity: str, relatives: list[dict]) -> tuple[str | None, list[str]]:
    """Dominant, homozygous recessive or X-linked: one variant decides."""
    rows = []
    for relative in relatives:
        copies = _alt_copies(relative.get("genotype"))
        if copies is None or relative.get("status") not in {_HEALTHY, _ILL}:
            continue
        alternate, called = copies
        if model == "AUTOSOMAL_DOMINANT":
            rows.append((relative, alternate > 0))
        elif model == "AUTOSOMAL_RECESSIVE":
            rows.append((relative, alternate == called == 2))
        elif str(relative.get("sex") or "").upper() == "MALE":
            # Only a man's single X is informative: a healthy woman can carry an X-linked variant.
            rows.append((relative, alternate == called))
    what = {"AUTOSOMAL_DOMINANT": "carries the variant", "AUTOSOMAL_RECESSIVE": "has two copies"}.get(model, "carries it on the only X chromosome")
    return _judge(rows, what)


def compound_fit(first: list[list[dict]], second: list[list[dict]]) -> tuple[str | None, list[str]]:
    """Two variants of one gene, one from each parent: does each relative have one of both sides?

    `first`, `second`: for every variant of that side, the relatives' genotypes.
    """
    def carried(side: list[list[dict]]) -> dict[str, tuple[dict, bool | None]]:
        out: dict[str, tuple[dict, bool | None]] = {}
        for variant in side:
            for relative in variant:
                copies = _alt_copies(relative.get("genotype"))
                has = None if copies is None else copies[0] > 0
                before = out.get(relative["member"], (relative, None))[1]
                out[relative["member"]] = (relative, True if has or before else has if before is None else before)
        return out

    one, two = carried(first), carried(second)
    rows = [(relative, bool(has and two[member][1])) for member, (relative, has) in one.items()
            if member in two and has is not None and two[member][1] is not None and relative.get("status") in {_HEALTHY, _ILL}]
    return _judge(rows, "has both variants")


def impossible_homozygote(zygosity: str, chromosome: str, relatives: list[dict]) -> str | None:
    """Two copies in the child although one parent has none: a wrong sample, a deletion, one parent's chromosome twice, or a wrong call."""
    if zygosity not in {"HOMOZYGOUS_ALTERNATE", "HOMOZYGOUS", "HOM_ALT", "HOMOZYGOUS_ALT"} or chromosome in {"X", "Y", "M", "MT"}:
        return None
    for relative in relatives:
        copies = _alt_copies(relative.get("genotype"))
        if relative.get("relation") in {"MOTHER", "FATHER"} and copies and copies[0] == 0:
            return (f"Two copies in the patient, but the {relative['relation'].lower()} has none: check for a deletion of the other copy, "
                    "both copies from one parent, a wrong sample or a wrong call")
    return None
