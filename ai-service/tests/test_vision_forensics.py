"""Tests for Gemini Vision semantic/composite manipulation detection."""

import json
import sys
from pathlib import Path

import httpx
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.vision_forensics import analyze_vision_forensics


def test_vision_forensics_returns_none_without_api_key(tmp_path):
    path = tmp_path / "img.jpg"
    Image.new("RGB", (64, 64), "white").save(path)
    assert analyze_vision_forensics(str(path), "") is None


def test_vision_forensics_parses_composite_finding(tmp_path):
    path = tmp_path / "pilot.jpg"
    Image.new("RGB", (64, 64), "white").save(path)

    body = {
        "candidates": [{
            "content": {
                "parts": [{
                    "text": json.dumps({
                        "is_manipulated": True,
                        "manipulation_probability": 94,
                        "manipulation_type": "photoshop_composite",
                        "reason_ar": "استحالة فيزيائية: إخراج عصا سيلفي من نافذة طائرة أثناء التحليق.",
                    }),
                }],
            },
        }],
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=body))
    result = analyze_vision_forensics(str(path), "fake-key", transport=transport)

    assert result is not None
    assert result["is_manipulated"] is True
    assert result["manipulation_probability"] == 94.0
    assert result["manipulation_type"] == "photoshop_composite"
    assert "سيلفي" in result["reason_ar"]


def test_analyze_image_elevates_score_on_semantic_composite(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from app.analyzers import image
    from app.registry import SPECS

    path = tmp_path / "composite.jpg"
    Image.new("RGB", (512, 512), "gray").save(path)
    monkeypatch.setattr(image.settings, "engine_provider", "local")
    monkeypatch.setattr(image.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(image, "detect_faces", lambda rgb: [])
    gen = SimpleNamespace(spec=SPECS["image_gen"], version="test")
    monkeypatch.setattr(image, "_safe_get", lambda key: gen if key == "image_gen" else None)
    monkeypatch.setattr(image, "_score", lambda *_: 0.01)
    monkeypatch.setattr(
        image,
        "analyze_vision_forensics",
        lambda *_: {
            "is_manipulated": True,
            "manipulation_probability": 95.0,
            "manipulation_type": "photoshop_composite",
            "reason_ar": "تركيب فوتوشوب غير ممكن فيزيائياً.",
            "model": "gemini-2.5-flash",
        },
    )

    result = image.analyze_image(str(path))

    assert result["manipulation_probability"] == 95.0
    codes = {ind["code"]: ind for ind in result["indicators"]}
    assert "semantic_manipulation_detected" in codes
    assert codes["semantic_manipulation_detected"]["score"] == 95.0
