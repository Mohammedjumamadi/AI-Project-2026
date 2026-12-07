"""عميل تكامل مع واجهة Hive API للكشف عن الصور المولّدة وتحديد النماذج المصدرية.

يوفر اتصالًا آمنًا مع خدمة Hive Detect الرسمية (https://hivedetect.ai)
مع معالجة متقدمة للمهل الزمنية، وإعادة المحاولة، والتحويل المعياري للنتائج.
إذا لم يتوفر مفتاح API أو فشل الاتصال، يتم الرجوع التلقائي إلى المحرك المحلي.
"""

from __future__ import annotations

import logging
import math
import mimetypes
import os
import time
from pathlib import Path
from typing import Any

import httpx

log = logging.getLogger("aimv.hive")

DEFAULT_HIVE_URL = "https://api.thehive.ai/api/v3/hive/ai-generated-and-deepfake-content-detection"

# تعيين فئات النماذج في استجابة Hive إلى أسماء واضحة وموحدة
HIVE_MODEL_CLASS_MAP: dict[str, str] = {
    "midjourney": "Midjourney",
    "dall_e": "DALL·E / GPT Image",
    "dall_e_3": "DALL·E / GPT Image",
    "dall-e": "DALL·E / GPT Image",
    "stable_diffusion": "Stable Diffusion / SDXL",
    "stable-diffusion": "Stable Diffusion / SDXL",
    "sdxl": "Stable Diffusion / SDXL",
    "flux": "FLUX",
    "flux_1": "FLUX",
    "adobe_firefly": "Adobe Firefly",
    "firefly": "Adobe Firefly",
    "imagen": "Google Imagen / Gemini",
    "google_imagen": "Google Imagen / Gemini",
    "bing_image_creator": "Bing Image Creator",
    "sora": "Sora",
    "gptimage2": "GPT Image 2",
    "gptimage1_5": "GPT Image 1.5",
    "4o": "GPT Image / GPT-4o",
    "dalle": "DALL·E",
    "stablediffusion": "Stable Diffusion",
    "stablediffusionxl": "Stable Diffusion XL",
    "adobefirefly": "Adobe Firefly",
    "bingimagecreator": "Bing Image Creator",
}


class HiveError(Exception):
    """خطأ عام في استدعاء Hive API."""


class HiveNotConfigured(HiveError):
    """مفتاح Hive API غير مهيأ."""


class HiveAuthError(HiveError):
    """مفتاح Hive API غير مصرح به أو منتهي الصلاحية."""


class HiveRateLimitError(HiveError):
    """تجاوز حد الاستدعاءات لـ Hive API."""


class HiveClient:
    def __init__(self, api_key: str | None = None, api_url: str | None = None, timeout: float = 20.0) -> None:
        self.api_key = (api_key if api_key is not None else os.environ.get("HIVE_API_KEY", "")).strip()
        self.api_url = (api_url or os.environ.get("HIVE_API_URL", DEFAULT_HIVE_URL)).strip()
        self.timeout = timeout

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def detect_image(self, file_path: str | Path) -> dict[str, Any]:
        """يرسل صورة إلى Hive API ويستخرج احتمال التوليد والمصدر المحتمل."""
        if not self.is_configured:
            raise HiveNotConfigured("Hive API key is not configured")

        endpoint = httpx.URL(self.api_url)
        if endpoint.scheme != "https" or endpoint.host not in {"api.thehive.ai", "api.hivemoderation.com"} or endpoint.username or endpoint.password:
            raise HiveError("Hive API endpoint must use an official HTTPS host")

        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Image not found at {path}")

        started = time.perf_counter()
        headers = {
            "Authorization": f"{'Bearer' if '/api/v3/' in endpoint.path else 'token'} {self.api_key}",
            "Accept": "application/json",
        }

        # A timed-out paid submission may already have been processed. Do not
        # automatically submit it again or expose provider response bodies.
        try:
            with path.open("rb") as fh:
                files = {"media": ("upload" + path.suffix.lower(), fh, mimetypes.guess_type(path.name)[0] or "application/octet-stream")}
                with httpx.Client(timeout=httpx.Timeout(self.timeout, connect=5.0), follow_redirects=False) as client:
                    resp = client.post(self.api_url, headers=headers, files=files)
            if resp.status_code in (401, 403):
                raise HiveAuthError(f"Hive authentication failed: HTTP {resp.status_code}")
            if resp.status_code == 429:
                raise HiveRateLimitError("Hive rate limit exceeded")
            if resp.status_code != 200:
                raise HiveError(f"Hive API returned HTTP {resp.status_code}")
            data = resp.json()
        except httpx.RequestError as exc:
            raise HiveError("Hive API connection failed") from exc
        except ValueError as exc:
            raise HiveError("Hive API returned invalid JSON") from exc
        return self._parse_hive_response(data, time.perf_counter() - started)

    def _parse_hive_response(self, data: dict[str, Any], duration: float) -> dict[str, Any]:
        """تحليل هيكل استجابة Hive واستخراج الاحتمال والنموذج وفئات الكشف."""
        classes_list: list[dict[str, Any]] = []

        if not isinstance(data, dict):
            raise HiveError("Hive response must be an object")
        # Official V2 envelope: status[].status.code and status[].response.output[].
        if isinstance(data.get("status"), list):
            for task in data["status"]:
                if not isinstance(task, dict) or str(task.get("status", {}).get("code")) != "0":
                    raise HiveError("Hive task did not complete successfully")
                for output in task.get("response", {}).get("output", []):
                    classes_list.extend(output.get("classes", []))
        elif isinstance(data.get("data"), list) and data["data"]:
            for task in data["data"]:
                for output in task.get("response", {}).get("output", []):
                    classes_list.extend(output.get("classes", []))
        elif isinstance(data.get("output"), list) and data["output"]:
            classes_list = data["output"][0].get("classes", [])
        elif isinstance(data.get("classes"), list):
            classes_list = data["classes"]

        ai_score = None
        not_ai_score = None
        model_scores: dict[str, float] = {}
        deepfake_score: float | None = None

        for item in classes_list:
            if not isinstance(item, dict):
                raise HiveError("Invalid Hive classification")
            cls_name = str(item.get("class", "")).lower()
            try:
                raw_score = item["score"] if "score" in item else item["value"]
                if isinstance(raw_score, bool):
                    raise ValueError("boolean score")
                score = float(raw_score)
            except (KeyError, TypeError, ValueError) as exc:
                raise HiveError("Invalid Hive probability") from exc
            if not math.isfinite(score) or not 0 <= score <= 1:
                raise HiveError("Hive probability is outside 0..1")

            if cls_name in ("yes_ai_generated", "ai_generated", "synthetic"):
                ai_score = score
                continue
            elif cls_name in ("not_ai_generated", "human", "real", "authentic"):
                not_ai_score = score
                continue
            elif cls_name in ("deepfake", "face_swap", "head_swap"):
                deepfake_score = score * 100.0
                continue

            # التحقق مما إذا كانت الفئة تخص نموذج توليد معين
            if cls_name and cls_name not in {"none", "inconclusive", "inconclusive_video", "no_deepfake", "yes_deepfake", "ai_generated_audio", "not_ai_generated_audio"}:
                canonical = HIVE_MODEL_CLASS_MAP.get(cls_name, cls_name)
                model_scores[canonical] = score * 100.0

        if ai_score is None:
            raise HiveError("Hive response has no AI-generated classification")
        if not_ai_score is not None and not math.isclose(ai_score + not_ai_score, 1.0, abs_tol=0.01):
            raise HiveError("Hive generation probabilities are inconsistent")

        # تحويل الدرجات إلى نسب مئوية 0..100
        manipulation_prob = round(ai_score * 100.0, 2)
        authenticity_prob = round(100.0 - manipulation_prob, 2)
        confidence = round(max(manipulation_prob, authenticity_prob), 2)

        # تحديد النموذج المصدر
        # إذا وجد نموذج بنسبة ثقة معتبرة (> 35%) نعتمد اسمه، وإلا "مصدر غير محدد"
        source_name = "مصدر غير محدد"
        source_conf: float | None = None
        if model_scores and ai_score >= 0.5:
            best_model, best_score = max(model_scores.items(), key=lambda x: x[1])
            if best_score >= 35.0:
                source_name = best_model
                source_conf = round(best_score, 2)

        return {
            "provider": "hive",
            "api_version": "v3" if "/api/v3/" in httpx.URL(self.api_url).path else "v2",
            "manipulation_probability": manipulation_prob,
            "authenticity_probability": authenticity_prob,
            "confidence": confidence,
            "processing_time": round(duration, 2),
            "source_attribution": {
                "source": source_name,
                "confidence": source_conf,
                "method": "hive_detection" if source_name != "مصدر غير محدد" else "undetermined",
                "breakdown": {k: round(v, 1) for k, v in model_scores.items()},
            },
            "deepfake_score": deepfake_score,
            "raw_classes": classes_list,
        }
