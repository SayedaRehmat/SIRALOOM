from __future__ import annotations

from typing import Any


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None  # reject NaN


def _vep_plugin_scores(predictors: Any) -> dict[str, dict[str, Any]]:
    """Map governed VEP plugin output onto the provider-neutral predictor fields.

    Only plugins the laboratory declared (and SIRALOOM verified) appear in
    ``predictors``; absent plugins yield no keys, never default scores.
    """
    predictors = predictors if isinstance(predictors, dict) else {}
    computational: dict[str, Any] = {}
    splice: dict[str, Any] = {}
    revel = predictors.get("REVEL") or {}
    if _number(revel.get("revel")) is not None:
        computational["revel"] = _number(revel.get("revel"))
    alphamissense = predictors.get("AlphaMissense") or {}
    if _number(alphamissense.get("am_pathogenicity")) is not None:
        computational["alphamissense"] = _number(alphamissense.get("am_pathogenicity"))
        computational["alphamissense_prediction"] = alphamissense.get("am_class")
    cadd = predictors.get("CADD") or {}
    if _number(cadd.get("cadd_phred")) is not None:
        computational["cadd_phred"] = _number(cadd.get("cadd_phred"))
    spliceai = predictors.get("SpliceAI") or {}
    deltas = {key: _number(spliceai.get(key)) for key in (
        "spliceai_pred_ds_ag", "spliceai_pred_ds_al", "spliceai_pred_ds_dg", "spliceai_pred_ds_dl")}
    deltas = {key: value for key, value in deltas.items() if value is not None}
    if deltas:
        splice["spliceai"] = max(deltas.values())
        splice["spliceai_delta_scores"] = deltas
        splice["spliceai_positions"] = {key: spliceai.get(key) for key in (
            "spliceai_pred_dp_ag", "spliceai_pred_dp_al", "spliceai_pred_dp_dg", "spliceai_pred_dp_dl")}
    return {"computational": computational, "splice": splice}


def _vep_hgvs(raw: dict[str, Any]) -> dict[str, Any]:
    """HGVS as VEP reports it, plus the MANE Select RefSeq form laboratories report.

    MANE Select transcripts are, by definition, identical between Ensembl (ENST) and
    RefSeq (NM_) in the 5' UTR, CDS and 3' UTR, so the c. description VEP computes on
    the ENST applies unchanged to the NM_ accession VEP reports in ``mane_select``.
    The RefSeq form is produced only when the selected transcript is the MANE Select.
    """
    hgvsc, hgvsp = raw.get("hgvsc"), raw.get("hgvsp")
    out: dict[str, Any] = {"c": hgvsc, "p": hgvsp}
    mane = str(raw.get("mane_select") or "").strip()
    status = str((raw.get("transcript_selection") or {}).get("status") or "")
    if mane.startswith("NM_") and status.startswith("SELECTED_MANE_SELECT") and isinstance(hgvsc, str) and ":" in hgvsc:
        out["c_mane_refseq"] = f"{mane}:{hgvsc.split(':', 1)[1]}"
    if isinstance(hgvsp, str) and ":" in hgvsp:
        out["p_change"] = hgvsp.split(":", 1)[1]
    return out


def normalize_annotation_payload(provider_id: str, raw: dict[str, Any]) -> dict[str, Any]:
    provider = provider_id.strip()
    if provider == "GeneBe":
        from backend.app.adapters.annotation.genebe_normalizer import normalize_gene_be_variant
        return normalize_gene_be_variant(raw)
    if provider == "VEP":
        return {
            "genomic": {
                "genome": raw.get("genome"),
                "chromosome": raw.get("chr"),
                "position": raw.get("pos"),
                "reference": raw.get("ref"),
                "alternate": raw.get("alt"),
            },
            "gene": {"symbol": raw.get("gene_symbol"), "gene_id": raw.get("gene")},
            "transcript": raw.get("transcript"),
            "transcript_selection": raw.get("transcript_selection"),
            "effect": raw.get("effect"),
            "hgvs_consequences": raw.get("consequences") or [],
            "hgvs": _vep_hgvs(raw),
            "mane_select": raw.get("mane_select"),
            "clinical": {},
            "population": {},
            **_vep_plugin_scores(raw.get("predictors")),
            "provenance": {
                "provider": "VEP",
                "provider_field_schema": "vep-json-transcript-consequence-v1",
            },
        }
    raise ValueError(f"No annotation normalizer registered for provider {provider_id!r}")
