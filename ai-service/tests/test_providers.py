import asyncio
import time
from types import SimpleNamespace

import httpx
import pytest

from app.engine.hive import DEFAULT_HIVE_URL, HiveError
from app.engine.providers import detect_multiple, parse_aiornot, parse_sightengine, provider_status


def settings(**changes):
    return SimpleNamespace(**({"image_providers": ("hive", "sightengine", "aiornot"),
                              "hive_api_key": "hive-test", "hive_api_url": DEFAULT_HIVE_URL,
                              "sightengine_user": "user-test", "sightengine_secret": "secret-test",
                              "aiornot_api_key": "aion-test"} | changes))


def payload(host):
    if host == "api.thehive.ai":
        return {"output": [{"classes": [{"class": "ai_generated", "value": 0.928},
                                         {"class": "not_ai_generated", "value": 0.072}]}]}
    if host == "api.sightengine.com":
        return {"status": "success", "type": {"ai_generated": 0.1}}
    return {"report": {"ai_generated": {"ai": {"confidence": 0.7}, "generator": {"flux": 0.8}}}}


def image(tmp_path):
    path = tmp_path / "private-photo.jpg"
    path.write_bytes(b"test-image")
    return str(path)


def test_parallel_results_remain_independent_and_hive_has_priority(tmp_path):
    seen = []
    async def handler(request):
        seen.append(request)
        if request.url.host == "api.thehive.ai":
            await asyncio.sleep(0.02)
        return httpx.Response(200, json=payload(request.url.host))
    result = detect_multiple(image(tmp_path), settings(), transport=httpx.MockTransport(handler))
    assert result["provider"] == "hive"
    assert result["manipulation_probability"] == 92.8
    assert [r["score"] for r in result["provider_results"]] == [92.8, 10, 70]
    assert len(seen) == 3
    aion = next(r for r in seen if r.url.host == "api.aiornot.com")
    assert aion.url.params["only"] == "ai_generated"
    assert aion.headers["Authorization"] == "Bearer aion-test"
    assert b'name="image"' in aion.content
    sight = next(r for r in seen if r.url.host == "api.sightengine.com")
    assert b'secret-test' in sight.content
    assert b'private-photo' not in sight.content


def test_missing_credentials_never_make_network_requests_or_zero_scores(tmp_path):
    seen = []
    def handler(request):
        seen.append(request.url.host)
        return httpx.Response(200, json=payload(request.url.host))
    result = detect_multiple(image(tmp_path), settings(sightengine_secret="", aiornot_api_key=""),
                             transport=httpx.MockTransport(handler))
    assert seen == ["api.thehive.ai"]
    assert result["provider_results"][1]["status"] == "not_configured"
    assert "score" not in result["provider_results"][1]


def test_failed_primary_uses_next_success_without_hiding_failure(tmp_path):
    def handler(request):
        return httpx.Response(403) if request.url.host == "api.thehive.ai" else httpx.Response(200, json=payload(request.url.host))
    result = detect_multiple(image(tmp_path), settings(), transport=httpx.MockTransport(handler))
    assert result["provider"] == "sightengine"
    assert result["provider_results"][0]["status"] == "unauthorized"
    assert "score" not in result["provider_results"][0]


def test_slow_service_is_cancelled_within_shared_budget(tmp_path):
    cancelled = []
    async def handler(request):
        if request.url.host == "api.sightengine.com":
            try:
                await asyncio.sleep(10)
            except asyncio.CancelledError:
                cancelled.append(True)
                raise
        return httpx.Response(200, json=payload(request.url.host))
    start = time.monotonic()
    result = detect_multiple(image(tmp_path), settings(), budget=0.05, transport=httpx.MockTransport(handler))
    assert time.monotonic()-start < 1.0
    assert cancelled
    assert result["provider_results"][1]["status"] == "timeout"
    assert result["provider"] == "hive"


def test_all_providers_failing_returns_error_not_real_classification(tmp_path):
    with pytest.raises(HiveError):
        detect_multiple(image(tmp_path), settings(), transport=httpx.MockTransport(lambda r: httpx.Response(500)))


@pytest.mark.parametrize("value", [None, True, -1, 2, float("nan"), "bad"])
def test_invalid_provider_scores_fail_closed(value):
    with pytest.raises((ValueError, TypeError)):
        parse_sightengine({"status": "success", "type": {"ai_generated": value}})


def test_aiornot_processing_error_is_not_a_result():
    with pytest.raises(ValueError):
        parse_aiornot({"report": {"meta": {"processing_status": {"ai_generated": "error"}},
                                 "ai_generated": {"ai": {"confidence": 0}}}})


def test_status_never_contains_credentials():
    text = str(provider_status(settings()))
    assert "secret-test" not in text and "hive-test" not in text and "aion-test" not in text


def test_unknown_provider_is_rejected(tmp_path):
    with pytest.raises(HiveError):
        detect_multiple(image(tmp_path), settings(image_providers=("untrusted",)))
