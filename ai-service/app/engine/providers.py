"""Official image APIs, independent results, bounded parallel requests.

The first successful provider in configured priority order supplies the headline
score. Other scores remain independent; they are never averaged into accuracy.
"""
from __future__ import annotations

import asyncio
import logging
import math
import mimetypes
from pathlib import Path
from typing import Any

import httpx

from .hive import HiveClient, HiveError

NAMES = {"hive": "Hive", "sightengine": "Sightengine", "aiornot": "AI or Not"}
log = logging.getLogger("aimv.providers")


def probability(value) -> float:
    if isinstance(value, bool):
        raise ValueError("boolean probability")
    number = float(value)
    if not math.isfinite(number) or not 0 <= number <= 1:
        raise ValueError("invalid probability")
    return round(number * 100, 2)


def normalized(provider, score, generators=None, deepfake=None):
    breakdown = {str(k): probability(v) for k, v in (generators or {}).items() if v is not None}
    source, confidence = "مصدر غير محدد", None
    if score >= 50 and breakdown:
        candidate, confidence = max(breakdown.items(), key=lambda item: item[1])
        if confidence >= 35:
            source = candidate
        else:
            confidence = None
    return {"provider": provider, "api_version": "v1", "manipulation_probability": score,
            "authenticity_probability": round(100-score, 2), "confidence": max(score, 100-score),
            "deepfake_score": deepfake, "raw_classes": [],
            "source_attribution": {"source": source, "confidence": confidence,
                                   "method": provider + "_detection", "breakdown": breakdown}}


def parse_sightengine(data):
    if data.get("status") != "success":
        raise ValueError("provider rejected analysis")
    result = data["type"]
    return normalized("sightengine", probability(result["ai_generated"]), result.get("ai_generators"))


def parse_aiornot(data):
    report = data["report"]
    status = report.get("meta", {}).get("processing_status", {}).get("ai_generated")
    if status is not None and status != "processed":
        raise ValueError("classification was not processed")
    generated = report["ai_generated"]
    result = normalized("aiornot", probability(generated["ai"]["confidence"]), generated.get("generator"))
    result["api_version"] = "v2"
    return result


def provider_status(settings):
    configured = {"hive": bool(settings.hive_api_key),
                  "sightengine": bool(settings.sightengine_user and settings.sightengine_secret),
                  "aiornot": bool(settings.aiornot_api_key)}
    return [{"provider": key, "name": name, "enabled": key in settings.image_providers,
             "configured": configured[key]} for key, name in NAMES.items()]


async def _request(key, content, suffix, settings, transport=None):
    mime = mimetypes.guess_type("upload"+suffix)[0] or "application/octet-stream"
    headers, data, params, field = {"Accept": "application/json"}, {}, {}, "media"
    if key == "hive":
        url = settings.hive_api_url
        endpoint = httpx.URL(url)
        if endpoint.scheme != "https" or endpoint.host not in {"api.thehive.ai", "api.hivemoderation.com"} or endpoint.username or endpoint.password:
            raise ValueError("invalid provider endpoint")
        headers["Authorization"] = ("Bearer " if "/api/v3/" in endpoint.path else "token ") + settings.hive_api_key
        parser = lambda value: HiveClient(api_key=settings.hive_api_key, api_url=url)._parse_hive_response(value, 0)
    elif key == "sightengine":
        url = "https://api.sightengine.com/1.0/check.json"
        data = {"api_user": settings.sightengine_user, "api_secret": settings.sightengine_secret, "models": "genai"}
        parser = parse_sightengine
    elif key == "aiornot":
        if len(content) > 10 * 1024 * 1024:
            raise ValueError("file exceeds provider limit")
        url = "https://api.aiornot.com/v2/image/sync"
        field = "image"
        headers["Authorization"] = "Bearer " + settings.aiornot_api_key
        # Request only image generation detection, avoiding unrelated paid scans.
        params = {"only": "ai_generated"}
        parser = parse_aiornot
    else:
        raise ValueError("unsupported provider")
    async with httpx.AsyncClient(timeout=httpx.Timeout(15, connect=3), follow_redirects=False, transport=transport) as client:
        response = await client.post(url, headers=headers, data=data, params=params,
                                     files={field: ("upload"+suffix, content, mime)})
    response.raise_for_status()
    return parser(response.json())


async def _run(content, suffix, settings, budget, transport):
    states = {item["provider"]: item for item in provider_status(settings)}
    unknown = set(settings.image_providers) - NAMES.keys()
    if unknown:
        raise HiveError("Unknown configured image provider")
    async def one(key):
        if not states[key]["configured"]:
            return key, None, "not_configured"
        try:
            result = await asyncio.wait_for(_request(key, content, suffix, settings, transport), timeout=budget)
            return key, result, "success"
        except (asyncio.TimeoutError, httpx.TimeoutException):
            return key, None, "timeout"
        except httpx.HTTPStatusError as exc:
            log.warning("Image provider %s returned HTTP %s", key, exc.response.status_code)
            return key, None, "unauthorized" if exc.response.status_code in {401, 403} else "unavailable"
        except Exception as exc:
            log.warning("Image provider %s failed (%s)", key, type(exc).__name__)
            return key, None, "unavailable"
    return await asyncio.gather(*(one(key) for key in settings.image_providers))


def detect_multiple(path: str, settings, *, budget: float = 18.0, transport=None) -> dict[str, Any]:
    image = Path(path)
    outcomes = asyncio.run(_run(image.read_bytes(), image.suffix.lower(), settings, budget, transport))
    reports, primary = [], None
    for key, result, status in outcomes:
        report = {"provider": key, "name": NAMES[key], "status": status}
        if result is not None:
            primary = primary or result
            report.update(score=result["manipulation_probability"], deepfake_score=result.get("deepfake_score"))
        reports.append(report)
    if primary is None:
        raise HiveError("No configured image provider returned a valid result")
    primary["provider_results"] = reports
    primary["selection_policy"] = "first_successful_in_priority_order"
    return primary
