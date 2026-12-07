"""Semantic and composite manipulation check using Gemini Vision API.

Detects Photoshop composites, physical/logical impossibilities, and visual
splicing that pixel-level AI-generation detectors miss.
"""

from __future__ import annotations

import base64
import json
import logging
import mimetypes
from pathlib import Path
from typing import Any

import httpx

log = logging.getLogger("aimv.vision_forensics")

_PROMPT = (
    "You are a digital media forensics expert. Analyze this image strictly for "
    "visual manipulation, Photoshop compositing/splicing, or physical/logical "
    "impossibilities (e.g. impossible perspective, physics violations, mismatched "
    "lighting/shadows, pasted subjects, or obvious AI artifacts). "
    "Respond ONLY with a valid JSON object matching this exact schema: "
    '{"is_manipulated": boolean, "manipulation_probability": number (0-100), '
    '"manipulation_type": "none" | "photoshop_composite" | "ai_generated" | "edited", '
    '"reason_ar": "short Arabic explanation of the concrete visual/physical evidence"}. '
    "Be conservative on normal real photos (give <= 15), and give >= 85 only when "
    "there is clear visual, composite, or physical-impossibility evidence."
)


def analyze_vision_forensics(
    path: str,
    api_key: str,
    model: str = "gemini-2.5-flash",
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any] | None:
    """Inspect an image via Gemini Vision API and return normalized manipulation findings."""
    if not api_key:
        return None

    file_path = Path(path)
    content = file_path.read_bytes()
    mime = mimetypes.guess_type(file_path.name)[0] or "image/jpeg"
    b64 = base64.b64encode(content).decode("ascii")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{
            "parts": [
                {"text": _PROMPT},
                {"inline_data": {"mime_type": mime, "data": b64}},
            ],
        }],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }

    try:
        with httpx.Client(timeout=httpx.Timeout(15.0, connect=4.0), transport=transport) as client:
            response = client.post(url, headers={"x-goog-api-key": api_key}, json=payload)
        response.raise_for_status()
        data = response.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)
        prob = float(parsed["manipulation_probability"])
        prob = max(0.0, min(100.0, round(prob, 2)))
        return {
            "is_manipulated": bool(parsed.get("is_manipulated", prob >= 70.0)),
            "manipulation_probability": prob,
            "manipulation_type": str(parsed.get("manipulation_type", "none")),
            "reason_ar": str(parsed.get("reason_ar", "")).strip(),
            "model": model,
        }
    except Exception as exc:  # noqa: BLE001
        log.warning("Vision forensics check failed: %s", exc)
        return None
