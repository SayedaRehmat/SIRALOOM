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


# Transcript-specific predictor scores (REVEL v1.3 and AlphaMissense are reported per transcript).
TRANSCRIPT_SPECIFIC_SCORES = {"revel": "revel", "alphamissense": "am_pathogenicity"}


def _scores_on_other_transcripts(raw: dict[str, Any], computational: dict[str, Any]) -> dict[str, Any]:
    """When the selected transcript has no score, record the scores VEP gave on other transcripts.

    They are never used as the selected transcript's score; the reviewer sees them when the
    criterion is left for review.
    """
    out: dict[str, Any] = {}
    for name, field in TRANSCRIPT_SPECIFIC_SCORES.items():
        if name in computational:
            continue
        others = {}
        for consequence in raw.get("consequences") or []:
            if not isinstance(consequence, dict):
                continue
            flat = {str(k).lower(): v for k, v in consequence.items()}
            if isinstance(flat.get(name), dict):  # VEP --json nests some plugins under their name
                flat.update({str(k).lower(): v for k, v in flat[name].items()})
            score = _number(flat.get(field))
            if score is not None and consequence.get("transcript_id"):
                others[str(consequence["transcript_id"])] = score
        if others:
            out[f"{name}_other_transcripts"] = dict(sorted(others.items()))
    return out


NMD_PLUGIN_TERMS = {"stop_gained", "frameshift_variant", "splice_donor_variant", "splice_acceptor_variant"}


def _vep_nmd(raw: dict[str, Any]) -> dict[str, Any] | None:
    """NMD prediction for the selected transcript from the VEP NMD plugin, when the plugin ran.

    The plugin evaluates only stop_gained, frameshift and canonical splice variants, by the place of the variant, and
    adds NMD_escaping_variant when a rule matches. Without that flag the place of the new stop decides (domain/nmd.py).
    Without the plugin no prediction is made.
    """
    predictors = raw.get("predictors") if isinstance(raw.get("predictors"), dict) else {}
    if "NMD" not in predictors:
        return None
    terms = {t.strip() for t in str(raw.get("effect") or "").split(",") if t.strip()}
    if not terms & NMD_PLUGIN_TERMS:
        return {"predicted": None, "method": "VEP NMD plugin", "reason": "consequence not evaluated by the plugin"}
    flag = str((predictors.get("NMD") or {}).get("nmd") or "")
    if "NMD_escaping_variant" in flag:
        return {"predicted": False, "escaping": True, "method": "VEP NMD plugin"}
    if not terms & {"stop_gained", "frameshift_variant"}:
        return {"predicted": None, "method": "VEP NMD plugin", "reason": "a splice variant changes the RNA itself: the place of a new stop is not known"}
    # No flag means only that the variant itself lies early enough. What counts is the new stop.
    from backend.app.domain.nmd import breaks_down

    predicted, reason = breaks_down(raw.get("transcript"), raw.get("hgvsp"), length_change=len(str(raw.get("alt") or "")) - len(str(raw.get("ref") or "")))
    return {"predicted": predicted, **({} if predicted is None else {"escaping": not predicted}), "method": "VEP NMD plugin and position of the new stop", "reason": reason}


def _vep_hgvs(raw: dict[str, Any]) -> dict[str, Any]:
    """HGVS as VEP reports it, plus the MANE Select RefSeq form laboratories report.

    MANE Select transcripts are, by definition, identical between Ensembl (ENST) and
    RefSeq (NM_) in the 5' UTR, CDS and 3' UTR, so the c. description VEP computes on
    the ENST applies unchanged to the NM_ accession VEP reports in ``mane_select``.
    The RefSeq form is produced only when the selected transcript is the MANE Select.
    """
    hgvsc, hgvsp = raw.get("hgvsc"), raw.get("hgvsp")
    out: dict[str, Any] = {"c": hgvsc, "p": hgvsp}
    status = str((raw.get("transcript_selection") or {}).get("status") or "")
    # MANE Plus Clinical transcripts are matched between Ensembl and RefSeq in the same way.
    mane = str(raw.get("mane_plus_clinical" if status.startswith("SELECTED_MANE_PLUS") else "mane_select") or "").strip()
    if mane.startswith("NM_") and status.startswith("SELECTED_MANE_") and isinstance(hgvsc, str) and ":" in hgvsc:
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
        scores = _vep_plugin_scores(raw.get("predictors"))
        scores["computational"].update(_scores_on_other_transcripts(raw, scores["computational"]))
        nmd = _vep_nmd(raw)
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
            "mane_plus_clinical": raw.get("mane_plus_clinical"),
            "clinical": {},
            "population": {},
            **scores,
            **({"nmd": nmd} if nmd else {}),
            "provenance": {
                "provider": "VEP",
                "provider_field_schema": "vep-json-transcript-consequence-v1",
            },
        }
    raise ValueError(f"No annotation normalizer registered for provider {provider_id!r}")
