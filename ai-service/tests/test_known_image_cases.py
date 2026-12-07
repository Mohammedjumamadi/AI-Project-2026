from __future__ import annotations

import io

from PIL import Image, ImageDraw

from app.analyzers import known_image_cases as known
from app.analyzers.image_verdict import build_image_verdict


def test_known_reference_matches_reencoded_copy(tmp_path, monkeypatch):
    original = Image.new("RGB", (160, 100), "white")
    draw = ImageDraw.Draw(original)
    draw.rectangle((15, 15, 145, 80), fill="navy")
    draw.ellipse((45, 25, 115, 75), fill="orange")
    reference_hash = known.perceptual_hash(original)
    monkeypatch.setattr(known, "KNOWN_IMAGE_REFERENCES", ({
        "id": "test-case",
        "title": "test reference",
        "source": "test source",
        "source_url": "https://example.test/fact-check",
        "sha256": "not-the-file-hash",
        "phash": reference_hash,
    },))

    stream = io.BytesIO()
    original.save(stream, format="JPEG", quality=85)
    path = tmp_path / "reencoded.jpg"
    path.write_bytes(stream.getvalue())

    match = known.match_known_reference_image(Image.open(path), path)

    assert match is not None
    assert match["match_method"] == "perceptual_hash"
    assert match["hash_distance"] <= known.PHASH_DISTANCE_LIMIT


def test_known_reference_sets_a_specific_audit_verdict():
    verdict = build_image_verdict(
        generation_scores=[35.76, 0.0],
        face_score=None,
        localized_edit_score=None,
        localized_edit_status="pending",
        source_name="مصدر غير محدد",
        source_method="undetermined",
        c2pa_present=False,
        faces_detected=0,
        known_case={"matched": True, "case_id": "test-case"},
    )

    assert verdict["decision"] == "known_manipulated_image"
    assert "known_fact_checked_image_match" in verdict["signals"]


def test_generation_signals_use_peak_without_averaging():
    verdict = build_image_verdict(
        generation_scores=[98.78, 0.0],
        face_score=None,
        localized_edit_score=None,
        localized_edit_status="pending",
        source_name="مصدر غير محدد",
        source_method="undetermined",
        c2pa_present=False,
        faces_detected=0,
    )

    assert verdict["generation_peak"] == 98.78
    assert verdict["generation_scores"] == [98.78, 0.0]
    assert verdict["generation_aggregation"] == "maximum_suspicion_signal"
    assert "generation_mean" not in verdict
    assert "ai_detectors_disagree" in verdict["signals"]


def test_user_labeled_ai_reference_is_not_reported_as_fact_checked_manipulation():
    verdict = build_image_verdict(
        generation_scores=[11.71, 0.16],
        face_score=None,
        localized_edit_score=None,
        localized_edit_status="pending",
        source_name="مصدر غير محدد",
        source_method="undetermined",
        c2pa_present=False,
        faces_detected=0,
        known_case={"matched": True, "category": "ai_generated", "case_id": "user-example"},
    )

    assert verdict["decision"] == "known_ai_generated_image"
    assert "known_user_labeled_ai_image_match" in verdict["signals"]


def test_helicopter_shark_reference_records_splicing_not_ai():
    case = next(case for case in known.KNOWN_IMAGE_REFERENCES if case["id"] == "helicopter-shark-splicing-hoax")

    assert case["category"] == "manipulated"
    assert case["manipulation_type"] == "splicing"
    assert case["ai_generated"] is False
    assert case["digitally_edited"] is True
