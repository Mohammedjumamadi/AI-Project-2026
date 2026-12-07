"""فحوص جنائية رقمية مساعدة للصور (ELA، البيانات الوصفية، الضغط، حواف الوجه).

هذه مؤشرات مساعدة تُعرض للمستخدم مع شرحها، ولا تدخل في احتمال التلاعب النهائي الذي يصدره النموذج.
تُوسَم قياساتها غير المُتحقَّق منها بعلامة experimental حتى لا تُقرأ كأدلة قاطعة.
"""

from __future__ import annotations

import io
from typing import Any

import cv2
import numpy as np
from PIL import ExifTags, Image

from .faces import Box, crop_with_margin

#: كلمات في وسم Software أو نصوص PNG تدل على برنامج تحرير أو مولّد صور
EDITING_SOFTWARE = ("photoshop", "lightroom", "gimp", "canva", "snapseed", "pixlr", "facetune", "affinity", "paint.net", "capture one")
AI_TOOLS = ("stable diffusion", "midjourney", "dall-e", "dalle", "firefly", "comfyui", "automatic1111", "novelai", "leonardo", "sdxl", "invokeai", "flux")


def error_level_analysis(img: Image.Image, quality: int = 90) -> dict[str, float]:
    """ELA: نعيد ضغط الصورة JPEG بجودة معروفة ونقيس الفرق. تفاوت الفرق بين المناطق قد يدل على تحرير موضعي.

    نعيد درجة تباين الخطأ بين كتل الصورة (0..100). القيمة العالية = تفاوت أكبر في مستوى الضغط بين المناطق.
    """
    rgb = img.convert("RGB")
    if max(rgb.size) > 1024:
        rgb.thumbnail((1024, 1024))
    buffer = io.BytesIO()
    rgb.save(buffer, "JPEG", quality=quality)
    buffer.seek(0)
    resaved = Image.open(buffer).convert("RGB")

    diff = np.abs(np.asarray(rgb, dtype=np.int16) - np.asarray(resaved, dtype=np.int16)).astype(np.float32).mean(axis=2)
    height, width = diff.shape
    block = 32
    blocks = [
        diff[y:y + block, x:x + block].mean()
        for y in range(0, height - block + 1, block)
        for x in range(0, width - block + 1, block)
    ]
    if len(blocks) < 4:
        return {"mean_error": float(diff.mean()), "score": 0.0}

    blocks_arr = np.asarray(blocks)
    mean = float(blocks_arr.mean())
    cv = float(blocks_arr.std() / mean) if mean > 1e-6 else 0.0
    # cv ≈ 0.5 يعني تفاوتًا طبيعيًا في الصور العادية، وقيم أعلى بكثير تعني مناطق مختلفة الضغط
    score = float(np.clip((cv - 0.4) / 1.6 * 100, 0, 100))
    return {"mean_error": mean, "block_cv": cv, "score": score}


def jpeg_quality_estimate(img: Image.Image) -> float | None:
    """تقدير جودة JPEG من جداول التكميم المخزنة في الملف (None لغير JPEG)."""
    tables = getattr(img, "quantization", None)
    if not tables or 0 not in tables:
        return None
    table = np.asarray(tables[0], dtype=np.float64)
    # جدول لومينانس القياسي عند الجودة 50 مجموعه ≈ 5400؛ نقدّر الجودة من نسبة المجموع
    ratio = table.sum() / 5400.0
    quality = 50.0 / ratio if ratio > 1 else 100.0 - 50.0 * ratio
    return float(np.clip(quality, 1, 100))


def metadata_findings(img: Image.Image) -> dict[str, Any]:
    """يستخرج ما يهم من البيانات الوصفية دون أي إحداثيات GPS."""
    exif = {}
    try:
        for tag_id, value in img.getexif().items():
            name = ExifTags.TAGS.get(tag_id, str(tag_id))
            if isinstance(value, (str, int, float)):
                exif[name] = value
    except Exception:  # noqa: BLE001 - EXIF تالف لا يمنع التحليل
        exif = {}

    text_chunks = {str(k).lower(): str(v)[:400] for k, v in (img.info or {}).items() if isinstance(v, (str, bytes)) and str(k).lower() in ("parameters", "software", "comment", "description", "prompt", "workflow")}

    software = str(exif.get("Software", "")).lower()
    combined = " ".join([software, *[v.lower() for v in text_chunks.values()]])

    return {
        "has_camera_data": bool(exif.get("Make") or exif.get("Model")),
        "software": exif.get("Software"),
        "editing_software": next((s for s in EDITING_SOFTWARE if s in software), None),
        "ai_tool": next((t for t in AI_TOOLS if t in combined), None),
        "exif_present": bool(exif),
    }


def face_edge_sharpness_ratio(rgb: np.ndarray, box: Box) -> float | None:
    """نسبة حدة الوجه إلى حدة ما حوله (تباين لابلاسيان). نسبة بعيدة عن 1 قد تدل على لصق وجه في صورة أخرى."""
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    face = gray[box.y:box.y + box.h, box.x:box.x + box.w]
    if face.size < 900:
        return None
    ring = crop_with_margin(gray, box, margin=0.6)
    if ring.size <= face.size * 1.2:
        return None

    face_var = cv2.Laplacian(face, cv2.CV_64F).var()
    ring_var = (cv2.Laplacian(ring, cv2.CV_64F).var() * ring.size - face_var * face.size) / max(1, ring.size - face.size)
    if ring_var <= 1e-6 or face_var <= 1e-6:
        return None
    return float(face_var / ring_var)


def skin_smoothness(rgb: np.ndarray, box: Box) -> float | None:
    """تباين لابلاسيان في وسط الوجه (الخد والجبهة). القيم المنخفضة جدًا تعني بشرة ناعمة بصورة غير معتادة."""
    x1, y1 = box.x + int(box.w * 0.25), box.y + int(box.h * 0.3)
    x2, y2 = box.x + int(box.w * 0.75), box.y + int(box.h * 0.75)
    patch = cv2.cvtColor(rgb[y1:y2, x1:x2], cv2.COLOR_RGB2GRAY)
    if patch.size < 400:
        return None
    # توحيد الحجم يجعل القياس مستقلًا عن دقة الصورة
    patch = cv2.resize(patch, (96, 96), interpolation=cv2.INTER_AREA)
    return float(cv2.Laplacian(patch, cv2.CV_64F).var())


def frequency_spectrum_analysis(img: Image.Image) -> dict[str, Any]:
    """تحليل طيف الترددات عبر تحويل فورييه ثنائي الأبعاد (2D FFT).

    الصور الفوتوغرافية الطبيعية تتبع توزيع 1/f^α مع تدرج متوازن، بينما تتميز
    الصور المُولّدة بنماذج الانتشار (Diffusion) والشبكات التوليدية بأنماط ترددية وشبكات اصطناعية شاذة.
    """
    gray = np.asarray(img.convert("L"), dtype=np.float32)
    h, w = gray.shape
    if h < 64 or w < 64:
        return {"score": 0.0, "hf_ratio": 0.0, "spectral_anomaly": False}

    # توحيد الحجم إلى 512x512 لتثبيت المعايرة
    resized = cv2.resize(gray, (512, 512), interpolation=cv2.INTER_AREA)
    f = np.fft.fft2(resized)
    fshift = np.fft.fftshift(f)
    magnitude_spectrum = np.log1p(np.abs(fshift))

    center_y, center_x = 256, 256
    y, x = np.ogrid[:512, :512]
    dist_from_center = np.sqrt((x - center_x) ** 2 + (y - center_y) ** 2)

    # نطاقات الترددات المنخفضة والمتوسطة والعالية
    low_mask = dist_from_center < 40
    high_mask = (dist_from_center > 140) & (dist_from_center < 250)

    low_energy = float(magnitude_spectrum[low_mask].mean()) if low_mask.any() else 1.0
    high_energy = float(magnitude_spectrum[high_mask].mean()) if high_mask.any() else 0.0

    hf_ratio = float(high_energy / max(1e-4, low_energy))
    # تفاوت الطاقة الترددية في النطاق العالي
    hf_std = float(magnitude_spectrum[high_mask].std()) if high_mask.any() else 0.0

    # مؤشر الشذوذ الترددي (0..100)
    score = float(np.clip((hf_ratio - 0.35) / 0.45 * 100, 0, 100))
    return {
        "score": round(score, 2),
        "hf_ratio": round(hf_ratio, 4),
        "hf_std": round(hf_std, 4),
        "spectral_anomaly": score > 60.0,
    }


# --- ????? ???????? ??????? ?????? ????? ????? ???????? ---
KNOWN_AI_WATERMARKS = {
    'raphael.app': 'Raphael AI', 'midjourney.com': 'Midjourney', 'ideogram.ai': 'Ideogram',
    'udio.com': 'Udio', 'playground.ai': 'Playground AI', 'leonardo.ai': 'Leonardo AI',
    'tensor.art': 'Tensor Art', 'gencraft.com': 'Gencraft', 'nightcafe': 'NightCafe',
    'artbreeder': 'Artbreeder', 'canva ai': 'Canva AI', 'adobe firefly': 'Adobe Firefly',
    'dall-e': 'DALL-E', 'dalle': 'DALL-E', 'gpt-4o': 'GPT Image', 'openai': 'OpenAI',
    'stability.ai': 'Stable Diffusion', 'stable diffusion': 'Stable Diffusion',
    'dreamstudio': 'DreamStudio', 'flux.1': 'FLUX', 'flux lora': 'FLUX',
    'google imagen': 'Google Imagen', 'deepai': 'DeepAI', 'fotor': 'Fotor AI',
    'getimg.ai': 'GetImg AI', 'starryai': 'StarryAI', 'wombo': 'Wombo Dream',
    'clipdrop': 'ClipDrop', 'seaart.ai': 'SeaArt AI', 'invoke ai': 'InvokeAI',
    'comfyui': 'ComfyUI', 'automatic1111': 'Automatic1111', 'novelai': 'NovelAI',
}

AI_XMP_TOOLS = (
    'stable diffusion', 'midjourney', 'dall-e', 'dalle', 'firefly', 'comfyui',
    'automatic1111', 'novelai', 'leonardo', 'sdxl', 'invokeai', 'flux', 'ideogram',
    'raphael', 'playground', 'nightcafe', 'canva ai', 'imagen', 'gpt-4o', 'openai',
    'seaart', 'dreamstudio', 'stability.ai', 'getimg', 'wombo', 'clipdrop',
)


def detect_ai_watermark(img, raw_bytes=None):
    """???? ?? ?????? ????? ???? ?????? ?????? ????????? ?? ?????? ??????."""
    info = img.info or {}
    combined_meta = ' '.join(
        (v.decode('utf-8', errors='ignore') if isinstance(v, bytes) else str(v))[:500]
        for v in info.values() if isinstance(v, (str, bytes))
    ).lower()
    for pattern, tool_name in KNOWN_AI_WATERMARKS.items():
        if pattern in combined_meta:
            return {'found': True, 'tool': tool_name, 'confidence': 0.97, 'method': 'metadata_watermark'}
    if raw_bytes:
        raw_text = raw_bytes[:16384].lower() if isinstance(raw_bytes, bytes) else b''
        # A tool name can occur in arbitrary compressed image payload. Only
        # accept raw-byte matches when they are attached to a provenance or
        # software metadata field.
        for field in (b'claim_generator_info', b'claim_generator', b'xmp:creator', b'xmp:producer', b'software'):
            offset = 0
            while True:
                field_offset = raw_text.find(field, offset)
                if field_offset < 0:
                    break
                metadata_value = raw_text[field_offset : field_offset + 512]
                for pattern, tool_name in KNOWN_AI_WATERMARKS.items():
                    if pattern.encode('utf-8', errors='ignore') in metadata_value:
                        return {'found': True, 'tool': tool_name, 'confidence': 0.95, 'method': 'raw_bytes_watermark'}
                offset = field_offset + len(field)
    return {'found': False, 'tool': None, 'confidence': 0.0, 'method': 'none'}


def detect_metadata_ai_signals(img):
    info = img.info or {}
    exif_data = {}
    try:
        for tag_id, value in img.getexif().items():
            name = ExifTags.TAGS.get(tag_id, str(tag_id))
            if isinstance(value, (str, int, float)):
                exif_data[name] = str(value)
    except Exception:
        pass
    search_fields = {
        'Software': str(exif_data.get('Software', '')),
        'Artist': str(exif_data.get('Artist', '')),
        'ImageDescription': str(exif_data.get('ImageDescription', '')),
        'Comment': str(info.get('Comment', '')),
        'Parameters': str(info.get('parameters', '')),
        'Description': str(info.get('description', '')),
        'Prompt': str(info.get('prompt', '')),
        'Workflow': str(info.get('workflow', ''))[:500],
    }
    for field_name, field_value in search_fields.items():
        val_lower = field_value.lower()
        for pattern in AI_XMP_TOOLS:
            if pattern in val_lower:
                tool_name = KNOWN_AI_WATERMARKS.get(pattern, pattern.title())
                return {'found': True, 'tool': tool_name, 'field': field_name, 'raw_value': field_value[:200], 'confidence': 0.92}
    return {'found': False, 'tool': None, 'field': None, 'confidence': 0.0}


def detect_visual_watermark(image_rgb: np.ndarray) -> dict[str, Any]:
    """Do not infer a generator from generic high-contrast text in a corner.

    The former edge/glyph heuristic mislabeled captions and unrelated watermarks
    as Raphael AI. Keep visual attribution disabled until validated OCR exists.
    """
    return {'found': False, 'tool': None, 'confidence': 0.0, 'method': 'unsupported_visual_watermark'}
