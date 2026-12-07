"""Conservative, task-aware decision filter for image evidence."""

from __future__ import annotations


def build_image_verdict(
    *,
    generation_scores: list[float],
    face_score: float | None,
    localized_edit_score: float | None,
    localized_edit_status: str,
    source_name: str | None,
    source_method: str | None,
    c2pa_present: bool,
    faces_detected: int,
    known_case: dict | None = None,
) -> dict:
    """Return a readable verdict without mixing generation, face, and edit scores.

    The conservative thresholds are decision rules, not claims about model accuracy.
    Provenance text is reported as a source claim because its signature is not verified here.
    """
    scores = [max(0.0, min(100.0, float(score))) for score in generation_scores]
    strong_ai = (len(scores) >= 2 and min(scores) >= 80.0) or (len(scores) == 1 and scores[0] >= 95.0)
    generation_disagreement = len(scores) >= 2 and max(scores) >= 70.0 and min(scores) <= 20.0
    strong_face = face_score is not None and face_score >= 85.0
    possible_edit = localized_edit_score is not None and localized_edit_score >= 85.0
    source_claim = bool(source_name and source_name != "مصدر غير محدد" and source_method)

    signals: list[str] = []
    if source_claim:
        signals.append("source_metadata_claim")
    if strong_ai:
        signals.append("ai_detectors_agree")
    if generation_disagreement:
        signals.append("ai_detectors_disagree")
    if known_case and known_case.get("matched"):
        signals.append("known_user_labeled_ai_image_match" if known_case.get("category") == "ai_generated" else "known_fact_checked_image_match")
    if strong_face:
        signals.append("face_manipulation_model_high")
    if possible_edit:
        signals.append("localized_edit_model_high")

    strong_count = sum((strong_ai, strong_face, possible_edit))
    if known_case and known_case.get("matched"):
        decision = "known_ai_generated_image" if known_case.get("category") == "ai_generated" else "known_manipulated_image"
    elif strong_count > 1:
        decision = "likely_manipulated"
    elif strong_ai:
        decision = "likely_ai_generated"
    elif strong_face:
        decision = "likely_face_manipulated"
    elif possible_edit:
        # FUSED remains experimental, so its result is a review signal, not proof.
        decision = "possible_local_edit"
    elif generation_disagreement:
        decision = "conflicting_evidence"
    else:
        complete = (
            len(scores) >= 2
            and (faces_detected == 0 or face_score is not None)
            and localized_edit_status != "pending"
        )
        low_generation = bool(scores) and max(scores) <= 20.0
        low_face = faces_detected == 0 or (face_score is not None and face_score <= 20.0)
        low_edit = localized_edit_score is None or localized_edit_score <= 20.0
        decision = "no_strong_evidence" if complete and low_generation and low_face and low_edit and not source_claim else "inconclusive"

    generation_peak = round(max(scores), 2) if scores else None
    return {
        "rule_version": 2,
        "decision": decision,
        "signals": signals,
        "generation_scores": [round(score, 2) for score in scores],
        "generation_peak": generation_peak,
        "generation_aggregation": "maximum_suspicion_signal",
        "generation_models_agree": strong_ai,
        "face_score": round(float(face_score), 2) if face_score is not None else None,
        "localized_edit_score": round(float(localized_edit_score), 2) if localized_edit_score is not None else None,
        "localized_edit_status": localized_edit_status,
        "known_case": known_case,
        "source_claim": {
            "found": source_claim,
            "name": source_name if source_claim else None,
            "method": source_method if source_claim else None,
            "c2pa_present": bool(c2pa_present),
            "signature_verified": False,
        },
        "note": "This is an evidence filter, not a proof of authenticity or a model-accuracy percentage.",
    }
