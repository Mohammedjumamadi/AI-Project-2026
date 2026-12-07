"""محلل الصور المتقدم: دعم متعدد المحركات (Hive Detect + المحرك المحلي المتخصص)

يشتمل التحليل على:
1. الكشف عن الصور المولّدة بالذكاء الاصطناعي (Hive API أو النموذج المحلي umm-maybe).
2. فحص الوجوه المزيفة والتزييف العميق (Deepfake ViT عند وجود وجوه).
3. البحث عن إشارات المنشأ في بيانات C2PA وEXIF.
4. عرض المصدر المحتمل للتوليد عندما توجد مؤشرات عليه.
5. الكشف عن التعديل أو المعالجة الموضعية بالذكاء الاصطناعي (AI Editing / Inpainting).
6. الفحوصات الجنائية المساعدة (ELA، طيف الترددات 2D FFT، تباين الحواف ونعومة البشرة).
"""

from __future__ import annotations

import logging
import time
from typing import Any

import numpy as np
from PIL import Image, ImageOps

from .. import forensics
from ..config import load_calibration, settings
from ..engine.hive import HiveClient, HiveError, HiveNotConfigured
from ..engine.providers import NAMES as PROVIDER_NAMES, detect_multiple
from ..engine.vision_forensics import analyze_vision_forensics
from ..faces import crop_with_margin, detect_faces
from ..media import MediaError
from ..registry import LoadedModel, ModelUnavailable, registry
from .c2pa_reader import inspect_provenance
from .common import ensemble_model_info, indicator, severity
from ..forensics import detect_ai_watermark, detect_metadata_ai_signals, detect_visual_watermark
from .fused import analyze as analyze_fused, status as fused_status
from .community_forensics import MODEL_ID as COMMUNITY_MODEL_ID, MODEL_REVISION as COMMUNITY_MODEL_REVISION
from .community_forensics import score as community_forensics_score
from .image_verdict import build_image_verdict
from .known_image_cases import match_known_reference_image

log = logging.getLogger("aimv.analyzer.image")

LOCAL_MODEL_NAME = "aimv-image-ensemble"
LOCAL_MODEL_VERSION = "2.2.0"


def _score(lm: LoadedModel, image: Image.Image) -> float:
    inputs = lm.processor(images=image.convert("RGB"), return_tensors="pt")
    return lm.fake_probability(dict(inputs))


def _safe_get(key: str) -> LoadedModel | None:
    try:
        return registry.get(key)
    except ModelUnavailable:
        return None


def _run_local_models(
    img: Image.Image,
    rgb: np.ndarray,
    faces: list,
    cal: dict[str, Any],
) -> tuple[LoadedModel | None, LoadedModel | None, float | None, float | None, float | None, float | None]:
    """Run separate face and whole-image generation detectors."""
    face_model = _safe_get("image_face") if faces else None
    gen_model = _safe_get("image_gen")
    p_face = p_gen = p_community = None
    if face_model is not None:
        # فحص جميع الوجوه المكتشفة وأخذ أعلى نسبة تزييف (في حال تبديل وجه شخص واحد deepfake)
        face_scores = [
            _score(face_model, Image.fromarray(crop_with_margin(rgb, face_box)))
            for face_box in faces[:4]  # أول 4 وجوه كافية لتغطية المشهد
        ]
        p_face = max(face_scores) if face_scores else None
    if gen_model is not None:
        p_gen = _score(gen_model, img)
    try:
        p_community, _ = community_forensics_score(img)
    except ModelUnavailable as exc:
        log.warning("Community Forensics detector unavailable: %s", exc)

    generation_scores = [score for score in (p_gen, p_community) if score is not None]
    # These detectors have different calibration. Averaging can erase a strong
    # signal (98% and 0% becomes 49%); retain the strongest triage signal and
    # expose every component score plus disagreement in the audit.
    p_generation = max(generation_scores) if generation_scores else None
    if p_face is not None and p_generation is not None:
        # لا نخلط بين «صورة مولّدة» و«وجه مبدّل»: نحتفظ بأقوى مسار دليل مستقل.
        local_prob = max(p_face, p_generation) * 100
    elif p_face is not None or p_generation is not None:
        local_prob = (p_face if p_face is not None else p_generation) * 100
    else:
        local_prob = None
    return face_model, gen_model, p_face, p_gen, p_community, local_prob


def analyze_image(path: str, include_fused: bool = True) -> dict[str, Any]:
    started = time.perf_counter()
    cal = load_calibration()["image"]

    try:
        with Image.open(path) as opened:
            opened.load()
            original = opened.copy()
            original.info = dict(opened.info)
            fmt = opened.format
    except Exception as exc:  # noqa: BLE001
        raise MediaError("Cannot read the image") from exc

    img = ImageOps.exif_transpose(original).convert("RGB")
    rgb = np.asarray(img)
    faces = detect_faces(rgb)
    known_case_match = match_known_reference_image(img, path)

    # 1. فحص بيانات المنشأ الرقمية C2PA وبيانات التوليد العميقة
    prov = inspect_provenance(path, original)

    # 1b. كشف العلامات المائية للأدوات المعروفة (raphael.app, midjourney, etc.)
    try:
        with open(path, "rb") as _f:
            _raw_bytes = _f.read(32768)  # أول 32KB كافية للكشف
    except Exception:  # noqa: BLE001
        _raw_bytes = None
    watermark_result = detect_ai_watermark(original, _raw_bytes)
    meta_ai_signal = detect_metadata_ai_signals(original)
    visual_watermark = detect_visual_watermark(rgb)

    # 2. محاولة استخدام Hive API إذا كان مهيأ ومطلوبًا
    hive_result: dict[str, Any] | None = None
    hive_client = HiveClient(api_key=settings.hive_api_key, api_url=settings.hive_api_url)

    if settings.engine_provider == "hive" and not hive_client.is_configured:
        raise ModelUnavailable("Hive API key is not configured")

    should_try_hive = (
        settings.engine_provider in ("auto", "hive")
        and hive_client.is_configured
    )

    if settings.engine_provider == "multi":
        try:
            hive_result = detect_multiple(path, settings)
        except HiveError as exc:
            log.warning("All cloud image providers failed (%s); falling back to local ensemble", exc)
            hive_result = None
    elif should_try_hive:
        try:
            log.info("Dispatching image analysis to Hive API...")
            hive_result = hive_client.detect_image(path)
            log.info("Hive API analysis succeeded: prob=%s", hive_result["manipulation_probability"])
        except HiveNotConfigured:
            hive_result = None
        except Exception as exc:  # noqa: BLE001
            log.warning("Hive API analysis failed, falling back to local ensemble: %s", exc)
            if settings.engine_provider == "hive":
                # إذا اختار المدير حصريًا مزود hive وفشل، نرفع خطأ صريحًا
                raise ModelUnavailable(f"Hive API failed: {exc}") from exc
            hive_result = None

    # 3. التحليل عبر المحرك السحابي أو المحلي، مع فحص محلي إضافي للصور منخفضة الدقة
    face_model = gen_model = None
    p_face = p_gen = p_community = None
    cloud_provider_results = hive_result.get("provider_results", []) if hive_result else []
    cloud_selection_policy = hive_result.get("selection_policy") if hive_result else None

    # Run the local generation and face detectors alongside an online provider,
    # so the audit panel reports independent evidence for every image.
    face_model, gen_model, p_face, p_gen, p_community, local_prob = _run_local_models(img, rgb, faces, cal)

    if hive_result is not None:
        generation_score = hive_result["manipulation_probability"]
        provider_results = cloud_provider_results
        deepfake_scores = [
            item["deepfake_score"]
            for item in provider_results
            if item["status"] == "success" and item.get("deepfake_score") is not None
        ]
        if hive_result.get("deepfake_score") is not None:
            deepfake_scores.append(hive_result["deepfake_score"])
        provider_deepfake = max(deepfake_scores, default=None)
        cloud_prob = max(generation_score, provider_deepfake if provider_deepfake is not None else 0.0)

        # If cloud APIs miss manipulation (e.g. low-res or Photoshop composite),
        # let a strong, independent local signal take precedence.
        is_low_res = min(img.width, img.height) < 300
        best_local = max(
            local_prob or 0.0,
            (p_gen * 100) if (p_gen is not None and (p_gen >= 0.80 or (p_gen >= 0.70 and (is_low_res or not faces)))) else 0.0,
        )
        if best_local >= 70.0 and best_local > cloud_prob:
            log.info(
                "Cloud=%.2f%% missed manipulation on %dx%d; local=%.2f%% — using local ensemble",
                cloud_prob, img.width, img.height, best_local,
            )
            hive_result = None
            local_prob = best_local

    # 4. حساب الاحتمالات النهائية
    if hive_result is not None:
        probability = cloud_prob
        provider_used = hive_result.get("provider", "hive")
        model_name = "Hive Detect AI Engine" if provider_used == "hive" else PROVIDER_NAMES[provider_used] + " Image Detection"
        model_version = hive_result.get("api_version", "v3")
        model_source = {"hive": "https://hivedetect.ai", "sightengine": "https://sightengine.com", "aiornot": "https://www.aiornot.com"}[provider_used]
        model_license = "Commercial API"
        used_components = [{"key": provider_used + "_" + model_version, "name": model_name, "task": "ai_generated_image_detection"}]
        if p_community is not None:
            used_components.append({
                "key": "image_gen_community_forensics",
                "hf_id": COMMUNITY_MODEL_ID,
                "revision": COMMUNITY_MODEL_REVISION,
                "license": "mit",
                "task": "ai_generated_image_detection",
            })
            model_source = f"{model_source}, https://huggingface.co/{COMMUNITY_MODEL_ID}"
    else:
        if p_face is None and p_gen is None and p_community is None:
            face_model, gen_model, p_face, p_gen, p_community, local_prob = _run_local_models(img, rgb, faces, cal)
        if p_face is None and p_gen is None and p_community is None:
            raise ModelUnavailable("No image model is available")

        provider_used = "local_ensemble"
        probability = local_prob

        used = [m for m in (face_model, gen_model) if m is not None]
        model_info = ensemble_model_info(LOCAL_MODEL_NAME, LOCAL_MODEL_VERSION, used)
        model_name = model_info["name"]
        model_version = model_info["version"]
        model_source = model_info["source"]
        model_license = model_info["license"]
        used_components = model_info["components"]
        if p_community is not None:
            used_components.append({
                "key": "image_gen_community_forensics",
                "hf_id": COMMUNITY_MODEL_ID,
                "revision": COMMUNITY_MODEL_REVISION,
                "license": "mit",
                "task": "ai_generated_image_detection",
            })
            model_source = f"{model_source}, https://huggingface.co/{COMMUNITY_MODEL_ID}"
            model_version = f"{model_version}+cf-{COMMUNITY_MODEL_REVISION[:8]}"

    # Dedicated AI-inpainting/local-edit detector. Keep its localization visible
    # and include its score in the main suspicion score, while marking it experimental
    # until validated on Gemini/ChatGPT/Photoshop edits from this deployment.
    indicators: list[dict] = []
    if known_case_match is not None:
        # Source-backed match to a documented Photoshop composite; keep model
        # scores visible and identify this separate reference signal explicitly.
        probability = max(float(probability), 98.0)
        is_ai_reference = known_case_match.get("category") == "ai_generated"
        indicators.append(indicator(
            "known_ai_generated_reference" if is_ai_reference else "known_manipulated_reference",
            "visual",
            score=known_case_match["hash_similarity"],
            sev="high",
            description=(
                "تطابقت الصورة مع مرجع صنّفه المستخدم على أنه مولّد بالذكاء الاصطناعي."
                if is_ai_reference else "تطابقت الصورة مع صورة تركيب فوتوشوب سبق التحقق منها."
            ),
            details=known_case_match,
        ))
    fused_result = analyze_fused(img) if include_fused else None
    if fused_result is not None:
        fused_score = float(fused_result["score"])
        probability = max(float(probability), fused_score)
        model_name = f"{model_name} + FUSED inpainting detector"
        model_version = f"{model_version}+fused"
        fused_source = "https://huggingface.co/aonuzhdin/FUSED"
        model_source = f"{model_source}, {fused_source}" if model_source else fused_source
        model_license = f"{model_license}, MIT" if model_license else "MIT"
        used_components.append({
            "key": "fused_inpainting_localizer",
            "hf_id": "aonuzhdin/FUSED",
            "revision": "fused_opensdi.pth",
            "license": "mit",
            "task": "ai_inpainting_detection_and_localization",
        })
        indicators.append(indicator(
            "ai_edit_localization",
            "model",
            score=fused_score,
            experimental=True,
            description="نموذج FUSED يفحص آثار التعديل الموضعي ويعرض خريطة للمناطق الأرجح تعديلًا.",
            details={
                "model": "aonuzhdin/FUSED",
                "localization_overlay_b64": fused_result["overlay_b64"],
                "localization_overlay_mime": fused_result["overlay_mime"],
                "preview_width": fused_result["preview_width"],
                "preview_height": fused_result["preview_height"],
                "checkpoint": fused_result["checkpoint"],
            },
        ))

    # 5. بناء مؤشرات التحليل الجنائي
    # مؤشرات النماذج
    if hive_result is not None:
        indicators.append(indicator(
            "model_ai_generated_score", "model", score=generation_score,
            details={"provider": provider_used, "raw": hive_result.get("raw_classes", [])[:5]},
        ))
        if p_community is not None:
            indicators.append(indicator(
                "model_community_forensics_score", "model", score=p_community * 100,
                details={"model": COMMUNITY_MODEL_ID, "revision": COMMUNITY_MODEL_REVISION},
            ))
        if provider_deepfake is not None:
            indicators.append(indicator("model_deepfake_score", "model", score=provider_deepfake))
    else:
        generation_scores = [score for score in (p_gen, p_community) if score is not None]
        p_generation = max(generation_scores) if generation_scores else None
        if p_generation is not None:
            indicators.append(indicator(
                "model_ai_generated_score", "model", score=p_generation * 100,
                details={
                    "models": {
                        **({"umm-maybe/AI-image-detector": round(p_gen * 100, 2)} if p_gen is not None else {}),
                        **({COMMUNITY_MODEL_ID: round(p_community * 100, 2)} if p_community is not None else {}),
                    },
                    "combination": "maximum_suspicion_signal",
                },
            ))
        if p_community is not None:
            indicators.append(indicator(
                "model_community_forensics_score", "model", score=p_community * 100,
                details={"model": COMMUNITY_MODEL_ID, "revision": COMMUNITY_MODEL_REVISION},
            ))
        if p_face is not None and faces:
            indicators.append(indicator(
                "model_deepfake_score", "model", score=p_face * 100,
                details={"analyzed": "face_crop", "model": face_model.spec.hf_id},
            ))

    if not faces:
        indicators.append(indicator("no_face_detected", "visual", sev="info"))

    # 5b. فحص دلالي ومنطقي بالرؤية الذكية لالتقاط التركيب بالفوتوشوب والاستحالة الفيزيائية
    if settings.gemini_api_key and probability < 70.0:
        vision = analyze_vision_forensics(path, settings.gemini_api_key, settings.gemini_vision_model)
        if vision is not None and vision["manipulation_probability"] >= 70.0:
            probability = max(float(probability), vision["manipulation_probability"])
            indicators.append(indicator(
                "semantic_manipulation_detected",
                "visual",
                score=vision["manipulation_probability"],
                description=vision["reason_ar"] or "تم رصد تركيب بصري أو تناقض فيزيائي في المشهد.",
                details={
                    "manipulation_type": vision["manipulation_type"],
                    "model": vision["model"],
                },
            ))

    # 6. دمج أدلة المنشأ الرقمية C2PA
    c2pa_data = prov["c2pa"]
    if c2pa_data["present"]:
        indicators.append(indicator(
            "c2pa_provenance", "metadata", sev="info",
            description=f"C2PA Content Credentials: claim_generator={c2pa_data['claim_generator'] or 'present'}",
            details=c2pa_data,
        ))

    # 7. تحديد المصدر أو النموذج المنشئ
    # تعرض بيانات المنشأ والعلامات بوصفها إشارات تفسيرية.
    final_source = "مصدر غير محدد"
    final_source_conf: float | None = None
    source_method = "undetermined"
    source_details: dict[str, Any] = {}

    if prov["source_attribution"]["source"] != "مصدر غير محدد":
        final_source = prov["source_attribution"]["source"]
        final_source_conf = prov["source_attribution"]["confidence"]
        source_method = "provenance_direct"
        source_details = prov["source_attribution"]
        indicators.append(indicator(
            "ai_generator_source", "metadata", sev="medium",
            description=f"مصدر محتمل بحسب بيانات المنشأ: {final_source}",
            details={"source": final_source, "method": "provenance_direct", "workflow": prov["source_attribution"].get("workflow_type")},
        ))

    elif watermark_result["found"]:
        # علامة مائية نصية لأداة ذكاء اصطناعي معروفة
        final_source = watermark_result["tool"]
        final_source_conf = watermark_result["confidence"]
        source_method = watermark_result["method"]
        source_details = watermark_result
        indicators.append(indicator(
            "ai_generator_source", "metadata", sev="medium",
            description=f"إشارة نصية إلى أداة ذكاء اصطناعي: {final_source}",
            details={"source": final_source, "method": source_method, "watermark": watermark_result},
        ))
        log.info("Watermark detected: %s via %s", final_source, source_method)

    elif visual_watermark["found"]:
        # علامة مائية بصرية واضحة مطبوعة في زاوية الصورة
        final_source = visual_watermark["tool"]
        final_source_conf = visual_watermark["confidence"]
        source_method = visual_watermark["method"]
        source_details = visual_watermark
        indicators.append(indicator(
            "ai_generator_source", "visual", sev="medium",
            description=f"علامة مائية مطبوعة لأداة الذكاء الاصطناعي في الزاوية: {final_source}",
            details={"source": final_source, "method": source_method, "location": visual_watermark["location"]},
        ))
        log.info("Visual corner watermark detected: %s at %s", final_source, visual_watermark["location"])

    elif meta_ai_signal["found"]:
        # إشارة من بيانات EXIF/XMP
        final_source = meta_ai_signal["tool"]
        final_source_conf = meta_ai_signal["confidence"]
        source_method = "metadata_xmp_signal"
        source_details = meta_ai_signal
        indicators.append(indicator(
            "ai_generator_source", "metadata", sev="medium",
            description=f"إشارة إلى أداة ذكاء اصطناعي في بيانات {meta_ai_signal['field']}: {final_source}",
            details={"source": final_source, "method": "metadata_xmp_signal", "field": meta_ai_signal["field"]},
        ))
        log.info("Metadata AI signal detected: %s in field %s", final_source, meta_ai_signal.get("field"))

    elif hive_result is not None and hive_result["source_attribution"]["source"] != "مصدر غير محدد":
        # مصدر مستنتج من تصنيف Hive Detect
        final_source = hive_result["source_attribution"]["source"]
        final_source_conf = hive_result["source_attribution"]["confidence"]
        source_method = hive_result["source_attribution"].get("method", provider_used + "_detection")
        source_details = hive_result["source_attribution"]
        indicators.append(indicator(
            "ai_generator_source", "model", score=final_source_conf, sev="medium",
            description=f"المصدر الراجح بحسب {PROVIDER_NAMES[provider_used]}: {final_source}",
            details={"source": final_source, "method": source_method, "breakdown": hive_result["source_attribution"].get("breakdown")},
        ))
    else:
        # تعذر تحديد المصدر: نعرض بوضوح «مصدر غير محدد»
        final_source = "مصدر غير محدد"
        final_source_conf = None
        source_method = "undetermined"
        source_details = {"reason": "لا تتوفر بيانات منشأ رقمية موثقة لتحديد النموذج بدقة"}
        if probability >= 70.0:
            indicators.append(indicator(
                "ai_generator_source", "metadata", sev="info",
                description="مصدر الصورة غير محدد بدليل قاطع لعدم توفر بيانات منشأ رقمية في الملف.",
                details={"source": "مصدر غير محدد", "method": "undetermined"},
            ))

    # 8. فحص وتتبع التعديل والمعالجة بالذكاء الاصطناعي (AI Editing)
    is_ai_modified = prov["editing"]["is_ai_modified"]
    if is_ai_modified:
        indicators.append(indicator(
            "ai_editing_detected", "metadata", score=85.0, sev="medium",
            description="الصورة تحمل مؤشرات على خضوعها لتعديل أو معالجة جزئية بالذكاء الاصطناعي (Generative Fill / Inpainting).",
            details=prov["editing"]["details"],
        ))

    # 9. الفحوص الجنائية المساعدة
    # أ) طيف الترددات 2D FFT
    freq = forensics.frequency_spectrum_analysis(original)
    if freq["spectral_anomaly"]:
        indicators.append(indicator(
            "frequency_artifacts", "visual", score=freq["score"], sev="low", experimental=True,
            description="شذوذ في توزيع الترددات العالية يشبه الأنماط الناتجة عن نماذج الانتشار (Diffusion).",
            details=freq,
        ))

    # ب) تحليل مستوى الخطأ ELA
    ela = forensics.error_level_analysis(original)
    indicators.append(indicator("ela_anomaly", "compression", score=ela["score"], experimental=True, details=ela))

    # ج) تقدير جودة ضغط JPEG
    quality = forensics.jpeg_quality_estimate(original) if fmt == "JPEG" else None
    if quality is not None:
        indicators.append(indicator(
            "compression_traces", "compression", sev="low" if quality < 70 else "info", experimental=True,
            details={"estimated_jpeg_quality": round(quality, 1)},
        ))

    # د) فحوصات الوجه إن وُجدت
    if faces:
        ratio = forensics.face_edge_sharpness_ratio(rgb, faces[0])
        if ratio is not None:
            deviation = abs(float(np.log2(ratio)))
            indicators.append(indicator(
                "face_edge_artifacts", "visual", score=min(100.0, deviation / 3 * 100), experimental=True,
                details={"sharpness_ratio": round(ratio, 3)},
            ))
        smooth = forensics.skin_smoothness(rgb, faces[0])
        if smooth is not None:
            smooth_score = float(np.clip((15 - smooth) / 15 * 100, 0, 100))
            indicators.append(indicator(
                "skin_texture_smooth", "visual", score=smooth_score, experimental=True,
                details={"laplacian_variance": round(smooth, 2)},
            ))

    # 10. تجميع بيانات التزييف العميق
    deepfake_status = "no_face"
    deepfake_prob: float | None = None
    if faces and p_face is not None:
        deepfake_prob = round(p_face * 100.0, 2)
        deepfake_status = "detected" if deepfake_prob >= 70.0 else "not_detected"
    elif hive_result is not None and provider_deepfake is not None:
        deepfake_prob = round(provider_deepfake, 2)
        deepfake_status = "detected" if deepfake_prob >= 70.0 else "not_detected"

    authenticity = round(100.0 - float(probability), 2)
    confidence = round(max(probability, authenticity), 2)
    fused_model_state = (
        "used" if fused_result is not None
        else "pending" if not include_fused and settings.fused_enabled
        else fused_status()
    )
    face_model_state = (
        "used" if p_face is not None
        else "not_applicable" if not faces
        else "not_run" if hive_result is not None
        else "unavailable"
    )
    generation_scores_for_verdict = [score * 100.0 for score in (p_gen, p_community) if score is not None]
    if hive_result is not None:
        generation_scores_for_verdict.append(float(generation_score))
    image_verdict = build_image_verdict(
        generation_scores=generation_scores_for_verdict,
        face_score=(p_face * 100.0) if p_face is not None else (provider_deepfake if hive_result is not None else None),
        localized_edit_score=float(fused_result["score"]) if fused_result is not None else None,
        localized_edit_status=fused_model_state,
        source_name=final_source,
        source_method=source_method,
        c2pa_present=bool(c2pa_data["present"]),
        faces_detected=len(faces),
        known_case=known_case_match,
    )
    image_audit = {
        "mode": "local" if provider_used == "local_ensemble" else "external_provider",
        "verdict": image_verdict,
        "models": [
            {
                "key": "image_gen",
                "status": "used" if p_gen is not None else "not_run",
                "score": round(p_gen * 100.0, 2) if p_gen is not None else None,
                "score_kind": "ai_generation",
            },
            {
                "key": "image_face",
                "status": face_model_state,
                "score": round(p_face * 100.0, 2) if p_face is not None else None,
                "score_kind": "face_deepfake",
                "faces_detected": len(faces),
            },
            {
                "key": "image_gen_community_forensics",
                "status": "used" if p_community is not None else "unavailable",
                "score": round(p_community * 100.0, 2) if p_community is not None else None,
                "score_kind": "ai_generation",
            },
            {
                "key": "fused_inpainting_localizer",
                "status": fused_model_state,
                "score": float(fused_result["score"]) if fused_result is not None else None,
                "score_kind": "localized_editing",
            },
        ],
        "score_note": "Model scores are task-specific estimates, not accuracy percentages. A known-case match is a separate reference signal, not a model score.",
    }

    return {
        "media_type": "image",
        "manipulation_probability": round(float(probability), 2),
        "authenticity_probability": authenticity,
        "confidence": confidence,
        "model": {
            "name": model_name,
            "version": model_version,
            "source": model_source,
            "license": model_license,
            "components": used_components,
        },
        "processing_time": round(time.perf_counter() - started, 2),
        "indicators": indicators,
        "frames": [],
        "source_attribution": {
            "source": final_source,
            "confidence": final_source_conf,
            "method": source_method,
            "details": source_details,
        },
        "provenance": {
            "found":           c2pa_data["present"] or watermark_result["found"] or meta_ai_signal["found"],
            "c2pa_present":    c2pa_data["present"],
            "claim_generator": c2pa_data["claim_generator"],
            "signed":          c2pa_data["has_signature"],
            "has_signature":   c2pa_data["has_signature"],
            "actions":         c2pa_data["actions"],
            "has_camera":      prov["camera"]["present"],
            "camera_info":     prov["camera"]["info"],
            "software":        prov["software"],
            "watermark":       watermark_result if watermark_result["found"] else None,
            "metadata_signal": meta_ai_signal if meta_ai_signal["found"] else None,
            # generator: أفضل اسم متاح
            "generator": (
                c2pa_data["claim_generator"]
                or (watermark_result["tool"] if watermark_result["found"] else None)
                or (meta_ai_signal["tool"] if meta_ai_signal["found"] else None)
            ),
        },
        "deepfake": {
            "applicable": len(faces) > 0 or deepfake_prob is not None,
            "status": deepfake_status,
            "score": deepfake_prob,
            "faces_detected": len(faces),
        },
        "ai_editing": {
            "detected": is_ai_modified or (fused_result is not None and fused_result["score"] >= 70),
            "details": prov["editing"]["details"],
            "model_score": fused_result["score"] if fused_result is not None else None,
        },
        "provider_used": provider_used,
        "image_audit": image_audit,
        "technical": {
            "image_decision_version": 8,
            "width": img.width,
            "height": img.height,
            "format": fmt,
            "faces_detected": len(faces),
            "provider_used": provider_used,
            "provider_results": cloud_provider_results,
            "provider_selection_policy": cloud_selection_policy,
            "components_used": [c.get("key", "") for c in used_components],
            "severity_of_result": severity(probability),
            "has_c2pa": c2pa_data["present"],
            "source_identified": final_source != "مصدر غير محدد",
        },
    }
