"""Hive V2 contract and provider isolation; no real credentials or network."""
from unittest.mock import patch

import httpx
import pytest
from PIL import Image

from app.engine.hive import HiveAuthError, HiveClient, HiveError, HiveNotConfigured, HiveRateLimitError


def response_payload(ai=0.928):
    return {"status": [{"status": {"code": "0", "message": "SUCCESS"}, "response": {"output": [{
        "classes": [
            {"class": "ai_generated", "score": ai},
            {"class": "not_ai_generated", "score": 1-ai},
            {"class": "gptimage2", "score": 0.943},
            {"class": "other_image_generators", "score": 0.057},
            {"class": "deepfake", "score": 0.0},
        ]
    }]}}]}


def test_official_v2_envelope_preserves_scores_and_new_generator_names():
    result = HiveClient(api_key="test")._parse_hive_response(response_payload(), 0.1)
    assert result["manipulation_probability"] == 92.8
    assert result["authenticity_probability"] == 7.2
    assert result["deepfake_score"] == 0.0
    assert result["source_attribution"]["source"] == "GPT Image 2"
    assert result["source_attribution"]["confidence"] == 94.3
    assert result["source_attribution"]["breakdown"]["other_image_generators"] == 5.7


@pytest.mark.parametrize("data", [{}, {"status": []}, {"status": [{"status": {"code": "401"}}]},
                                  {"classes": [{"class": "flux", "score": 0.9}]}])
def test_missing_or_failed_classification_never_becomes_zero_percent(data):
    with pytest.raises(HiveError):
        HiveClient(api_key="test")._parse_hive_response(data, 0.1)


@pytest.mark.parametrize("score", [float("nan"), float("inf"), -0.1, 1.1, True, "invalid"])
def test_invalid_probabilities_are_rejected(score):
    data = response_payload()
    data["status"][0]["response"]["output"][0]["classes"][0]["score"] = score
    with pytest.raises(HiveError):
        HiveClient(api_key="test")._parse_hive_response(data, 0.1)


def test_real_classification_does_not_claim_a_generator():
    result = HiveClient(api_key="test")._parse_hive_response(response_payload(ai=0.01), 0.1)
    assert result["source_attribution"]["source"] == "مصدر غير محدد"


@pytest.mark.parametrize("status,error", [(401, HiveAuthError), (403, HiveAuthError), (429, HiveRateLimitError), (500, HiveError)])
def test_http_errors_are_explicit_and_not_retried(tmp_path, status, error):
    path = tmp_path / "image.jpg"
    path.write_bytes(b"test")
    with patch("app.engine.hive.httpx.Client") as client:
        post = client.return_value.__enter__.return_value.post
        post.return_value = httpx.Response(status, text="provider details that must not be logged")
        with pytest.raises(error) as raised:
            HiveClient(api_key="secret").detect_image(path)
        assert post.call_count == 1
        assert "provider details" not in str(raised.value)
        assert "secret" not in str(raised.value)


def test_upload_uses_token_header_and_multipart_media(tmp_path):
    path = tmp_path / "private-original-name.jpg"
    path.write_bytes(b"image")
    with patch("app.engine.hive.httpx.Client") as client:
        post = client.return_value.__enter__.return_value.post
        post.return_value = httpx.Response(200, json=response_payload())
        result = HiveClient(api_key="test-key", api_url="https://api.thehive.ai/api/v2/task/sync").detect_image(path)
        assert post.call_args.kwargs["headers"]["Authorization"] == "token test-key"
        assert post.call_args.kwargs["files"]["media"][0] == "upload.jpg"
        assert result["provider"] == "hive"


def test_v3_upload_uses_bearer_and_value_scores(tmp_path):
    path = tmp_path / "photo.jpg"
    path.write_bytes(b"image")
    payload = {"output": [{"classes": [
        {"class": "ai_generated", "value": 0.928},
        {"class": "not_ai_generated", "value": 0.072},
        {"class": "gptimage2", "value": 0.943},
        {"class": "deepfake", "value": 0},
        {"class": "not_ai_generated_audio", "value": 1.0},
        {"class": "ai_generated_audio", "value": 0.0},
    ]}]}
    with patch("app.engine.hive.httpx.Client") as client:
        post = client.return_value.__enter__.return_value.post
        post.return_value = httpx.Response(200, json=payload)
        result = HiveClient(api_key="test-key").detect_image(path)
        assert post.call_args.kwargs["headers"]["Authorization"] == "Bearer test-key"
        assert result["manipulation_probability"] == 92.8
        assert result["source_attribution"]["source"] == "GPT Image 2"
        assert "not_ai_generated_audio" not in result["source_attribution"]["breakdown"]
        assert result["api_version"] == "v3"


def test_missing_key_never_uses_environment_fallback(monkeypatch):
    monkeypatch.setenv("HIVE_API_KEY", "another-key")
    with pytest.raises(HiveNotConfigured):
        HiveClient(api_key="").detect_image("unused.jpg")


def test_untrusted_endpoint_cannot_receive_credentials():
    with pytest.raises(HiveError, match="official HTTPS"):
        HiveClient(api_key="secret", api_url="https://untrusted.example/api").detect_image("unused.jpg")


def test_successful_hive_analysis_keeps_independent_local_evidence(tmp_path, monkeypatch):
    from app.analyzers import image
    from app.schemas import AnalysisResponse
    from app.registry import SPECS
    from types import SimpleNamespace

    path = tmp_path / "sample.jpg"
    Image.new("RGB", (128, 128), "gray").save(path)
    monkeypatch.setattr(image.settings, "engine_provider", "hive")
    monkeypatch.setattr(image.settings, "hive_api_key", "test")
    monkeypatch.setattr(image, "detect_faces", lambda rgb: [])
    monkeypatch.setattr(HiveClient, "detect_image", lambda self, path: self._parse_hive_response(response_payload(), 0.1))

    gen = SimpleNamespace(spec=SPECS["image_gen"], version="test")
    monkeypatch.setattr(image, "_safe_get", lambda key: gen if key == "image_gen" else None)
    monkeypatch.setattr(image, "_score", lambda *_: 0.2)
    monkeypatch.setattr(image, "community_forensics_score", lambda *_: (0.1, 0.01))
    result = AnalysisResponse(**image.analyze_image(str(path)))
    assert result.provider_used == "hive"
    assert result.manipulation_probability == 92.8
    assert result.deepfake["score"] == 0.0
    assert {row["key"] for row in result.image_audit["models"]} >= {
        "image_gen", "image_gen_community_forensics",
    }


def test_exclusive_hive_mode_without_a_key_fails(tmp_path, monkeypatch):
    from app.analyzers import image
    from app.registry import ModelUnavailable

    path = tmp_path / "sample.jpg"
    Image.new("RGB", (128, 128), "gray").save(path)
    monkeypatch.setattr(image.settings, "engine_provider", "hive")
    monkeypatch.setattr(image.settings, "hive_api_key", "")
    with pytest.raises(ModelUnavailable, match="key is not configured"):
        image.analyze_image(str(path))


def test_deepfake_score_changes_image_verdict_even_when_generation_score_is_low(tmp_path, monkeypatch):
    from app.analyzers import image

    path = tmp_path / "sample.jpg"
    Image.new("RGB", (128, 128), "gray").save(path)
    monkeypatch.setattr(image.settings, "engine_provider", "multi")
    monkeypatch.setattr(image, "detect_faces", lambda rgb: [])
    payload = response_payload(ai=0.04)
    payload["status"][0]["response"]["output"][0]["classes"][-1]["score"] = 0.97
    hive = HiveClient(api_key="test")._parse_hive_response(payload, 0.1)
    primary = {**hive, "provider": "sightengine", "deepfake_score": None, "provider_results": [
        {"provider": "sightengine", "status": "success", "score": 4.0},
        {"provider": "hive", "status": "success", "score": 4.0, "deepfake_score": hive["deepfake_score"]},
    ]}
    monkeypatch.setattr(image, "detect_multiple", lambda *_: primary)

    result = image.analyze_image(str(path))

    assert result["manipulation_probability"] == 97.0
    assert result["deepfake"]["status"] == "detected"
    scores = {row["code"]: row["score"] for row in result["indicators"]}
    assert scores["model_ai_generated_score"] == 4.0
    assert scores["model_deepfake_score"] == 97.0


def test_local_no_face_uses_generation_model_without_inflating_watermark_score(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from app.analyzers import image
    from app.registry import SPECS

    path = tmp_path / "sample.jpg"
    Image.new("RGB", (128, 128), "gray").save(path)
    monkeypatch.setattr(image.settings, "engine_provider", "local")
    monkeypatch.setattr(image, "detect_faces", lambda rgb: [])
    monkeypatch.setattr(image, "detect_ai_watermark", lambda *_: {
        "found": True, "tool": "Example", "confidence": 0.95, "method": "test_watermark",
    })
    gen = SimpleNamespace(spec=SPECS["image_gen"], version="test")
    requested = []

    def get_model(key):
        requested.append(key)
        return gen

    monkeypatch.setattr(image, "_safe_get", get_model)
    monkeypatch.setattr(image, "_score", lambda *_: 0.54)

    result = image.analyze_image(str(path))

    assert requested == ["image_gen"]
    assert result["manipulation_probability"] == 54.0
    assert result["source_attribution"]["source"] == "Example"


def test_local_ensemble_does_not_average_away_a_strong_detector_signal(monkeypatch):
    from types import SimpleNamespace

    import numpy as np
    from PIL import Image

    from app.analyzers import image
    from app.registry import SPECS

    gen = SimpleNamespace(spec=SPECS["image_gen"], version="test")
    monkeypatch.setattr(image, "_safe_get", lambda key: gen if key == "image_gen" else None)
    monkeypatch.setattr(image, "_score", lambda *_: 0.9878)
    monkeypatch.setattr(image, "community_forensics_score", lambda *_: (0.0, 0.01))

    _, _, _, p_gen, p_community, local_probability = image._run_local_models(
        Image.new("RGB", (128, 128), "gray"), np.zeros((128, 128, 3), dtype=np.uint8), [], {}
    )

    assert p_gen == 0.9878
    assert p_community == 0.0
    assert local_probability == 98.78


def test_disagreeing_generation_detectors_are_reported_as_conflicting():
    from app.analyzers.image_verdict import build_image_verdict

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

    assert verdict["decision"] == "conflicting_evidence"
    assert "ai_detectors_disagree" in verdict["signals"]


def test_low_res_image_falls_back_to_local_when_cloud_misses_ai(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from app.analyzers import image
    from app.registry import SPECS

    path = tmp_path / "thumb.jpg"
    Image.new("RGB", (225, 225), "gray").save(path)
    monkeypatch.setattr(image.settings, "engine_provider", "multi")
    monkeypatch.setattr(image, "detect_faces", lambda rgb: [])
    hive = HiveClient(api_key="test")._parse_hive_response(response_payload(ai=0.06), 0.1)
    primary = {**hive, "provider": "hive", "provider_results": [
        {"provider": "hive", "status": "success", "score": 6.0},
    ]}
    monkeypatch.setattr(image, "detect_multiple", lambda *_: primary)
    gen = SimpleNamespace(spec=SPECS["image_gen"], version="test")
    monkeypatch.setattr(image, "_safe_get", lambda key: gen if key == "image_gen" else None)
    monkeypatch.setattr(image, "_score", lambda *_: 0.82)

    result = image.analyze_image(str(path))

    assert result["provider_used"] == "local_ensemble"
    assert result["manipulation_probability"] == 82.0
    assert result["technical"]["provider_results"] == primary["provider_results"]


def test_multi_mode_falls_back_to_local_when_all_cloud_providers_fail(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from app.analyzers import image
    from app.engine.hive import HiveError
    from app.registry import SPECS

    path = tmp_path / "sample.png"
    Image.new("RGB", (256, 256), "gray").save(path)
    monkeypatch.setattr(image.settings, "engine_provider", "multi")
    monkeypatch.setattr(image, "detect_faces", lambda rgb: [])

    def fail_cloud(*_):
        raise HiveError("Image providers are unavailable")

    monkeypatch.setattr(image, "detect_multiple", fail_cloud)
    gen = SimpleNamespace(spec=SPECS["image_gen"], version="test")
    monkeypatch.setattr(image, "_safe_get", lambda key: gen if key == "image_gen" else None)
    monkeypatch.setattr(image, "_score", lambda *_: 0.91)

    result = image.analyze_image(str(path))

    assert result["provider_used"] == "local_ensemble"
    assert result["manipulation_probability"] == 91.0
