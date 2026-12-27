"""Well-known answers that a source file for copy-number variants must give before it can be approved."""
from __future__ import annotations

from typing import Any

from backend.app.cnv import knowledge
from backend.app.cnv.points import GAIN, LOSS
from backend.app.cnv.sources import SourceError

GENES = ("BRCA1", "DMD", "TBX1", "PMP22", "MECP2")
HAPLOINSUFFICIENT = ("RB1", "PTEN", "NSD1", "ELN")          # gene, score 3 for a loss
REGIONS = ("22q11.2", "17p12", "7q11.23")                   # recurrent regions with sufficient evidence for a loss or a gain
MINIMUM_GENES, MINIMUM_CURATED = 15_000, 500


def probe(provider: str, contract: Any) -> dict[str, Any]:
    result: dict[str, Any] = {"probe": f"{provider.lower()}-known-answers-v1", "blockers": [], "review": [], "checks": {}}
    try:
        {"MANE": _genes, "CLINGEN_DOSAGE": _dosage, "GNOMAD_SV": _population}[provider](contract, result)
    except (SourceError, OSError, UnicodeDecodeError, ValueError, KeyError) as exc:
        result["blockers"].append(f"{provider}_RELEASE_UNREADABLE")
        result["error"] = str(exc)[:300]
    result["status"] = "BLOCKED" if result["blockers"] else "REVIEW" if result["review"] else "PASSED"
    return result


def _genes(contract: Any, result: dict[str, Any]) -> None:
    model = knowledge.open_genes(contract)
    result["checks"]["genes"] = len(model.genes)
    if len(model.genes) < MINIMUM_GENES:
        result["blockers"].append("MANE_TOO_FEW_GENES")
    missing = [g for g in GENES if g not in model.genes]
    if missing:
        result["blockers"].append("MANE_KNOWN_GENES_NOT_FOUND")
        result["checks"]["missing"] = missing


def _dosage(contract: Any, result: dict[str, Any]) -> None:
    dosage = knowledge.open_dosage(contract)
    result["checks"] |= {"genes": len(dosage.genes), "regions": len(dosage.regions), "release": dosage.release}
    if len(dosage.genes) < MINIMUM_CURATED or len(dosage.regions) < 50:
        result["blockers"].append("CLINGEN_DOSAGE_TOO_FEW_ENTRIES")
    for gene in HAPLOINSUFFICIENT:
        entry = dosage.genes.get(gene)
        if entry is None or not entry.is_established(LOSS):
            result["review"].append(f"ClinGen {gene}: not established as haploinsufficient in this release")
    for name in REGIONS:
        if not any(name in r.name and (r.is_established(LOSS) or r.is_established(GAIN)) for r in dosage.regions):
            result["review"].append(f"ClinGen region {name}: no established entry in this release")


def _population(contract: Any, result: dict[str, Any]) -> None:
    source = knowledge.open_population(contract)
    # A frequent loss: the RHD gene is absent on many chromosomes (Rh-negative blood group).
    losses = source.overlapping("1", 25_272_393, 25_330_445, LOSS)
    best = max((r.frequency for r in losses), default=0.0)
    result["checks"]["RHD_loss_frequency"] = best
    if not losses:
        result["blockers"].append("GNOMAD_SV_KNOWN_VARIANT_NOT_FOUND")
    elif best < 0.05:
        result["review"].append(f"gnomAD-SV: the loss of RHD has a frequency of {best:.3f}; more than 0.05 is expected")
