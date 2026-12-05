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
            "hgvs": {"c": raw.get("hgvsc"), "p": raw.get("hgvsp")},
            "clinical": {},
            "population": {},
            **_vep_plugin_scores(raw.get("predictors")),
            "provenance": {
                "provider": "VEP",
                "provider_field_schema": "vep-json-transcript-consequence-v1",
            },
        }
    raise ValueError(f"No annotation normalizer registered for provider {provider_id!r}")
