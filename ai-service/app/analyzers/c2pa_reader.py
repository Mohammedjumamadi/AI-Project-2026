"""قارئ بيانات المنشأ الرقمية C2PA وبيانات التوليد الوصفية العميقة للصور.

يفحص هذا المكون:
1. حاويات C2PA / JUMBF (Content Credentials) والعلامات الرقمية الموثقة.
2. بيانات XMP وIPTC المدمجة.
3. كتل نصوص PNG (tEXt, zTXt, iTXt) الخاصة بأدوات التوليد مثل Automatic1111 وComfyUI وFLUX.
4. وسوم EXIF المتقدمة (UserComment, Software, ImageDescription).
5. بيانات الكاميرا الحقيقية للتمييز بين التصوير الفوتوغرافي والتوليد الرقمي.
"""

from __future__ import annotations

import io
import json
import re
import struct
import zlib
from pathlib import Path
from typing import Any
from PIL import ExifTags, Image

# أدوات التوليد المعروفة مع أنماط التعرف عليها
KNOWN_GENERATORS: list[dict[str, Any]] = [
    {
        "id": "dalle_gpt",
        "name": "DALL·E / GPT Image",
        "patterns": [r"dall[-·]?e", r"dalle", r"openai", r"gpt image", r"chatgpt"],
        "category": "ai_generator",
    },
    {
        "id": "midjourney",
        "name": "Midjourney",
        "patterns": [r"midjourney"],
        "category": "ai_generator",
    },
    {
        "id": "stable_diffusion",
        "name": "Stable Diffusion / SDXL",
        "patterns": [
            r"stable[-_ ]?diffusion",
            r"sdxl",
            r"automatic1111",
            r"stable diffusion xl",
            r"sd[-_ ]?v1",
            r"sd[-_ ]?v2",
            r"webui",
            r"novelai",
            r"invokeai",
            r"fooocus",
        ],
        "category": "ai_generator",
    },
    {
        "id": "flux",
        "name": "FLUX",
        "patterns": [r"\bflux\b", r"flux\.1", r"black forest labs", r"flux[-_]dev", r"flux[-_]schnell"],
        "category": "ai_generator",
    },
    {
        "id": "adobe_firefly",
        "name": "Adobe Firefly",
        "patterns": [r"adobe firefly", r"firefly", r"generative fill", r"photoshop generative"],
        "category": "ai_generator",
    },
    {
        "id": "google_imagen",
        "name": "Google Imagen / Gemini",
        "patterns": [r"imagen", r"google imagen", r"synthid", r"gemini"],
        "category": "ai_generator",
    },
    {
        "id": "sora",
        "name": "Sora",
        "patterns": [r"\bsora\b", r"openai sora"],
        "category": "ai_generator",
    },
]


def _match_generator(text: str) -> dict[str, str] | None:
    """يبحث عن تطابق مع أحد مولدات الصور المعروفة في النص."""
    if not text:
        return None
    lower = text.lower()
    for gen in KNOWN_GENERATORS:
        for pat in gen["patterns"]:
            if re.search(pat, lower):
                return {"id": gen["id"], "name": gen["name"]}
    return None


def extract_c2pa_from_bytes(data: bytes) -> dict[str, Any]:
    """فحص بايتات الملف للبحث عن حاويات C2PA / JUMBF وادعاءات المنشأ الرقمية."""
    result: dict[str, Any] = {
        "present": False,
        "claim_generator": None,
        "actions": [],
        "has_signature": False,
        "raw_matches": [],
    }

    # C2PA JUMBF Box signatures:
    # 'c2pa', 'c2ma', أو UUID: d8f1e566-4e60-4549-809f-b89d490b4c41
    c2pa_sig = b"c2pa"
    c2ma_sig = b"c2ma"
    c2pa_uuid = b"\xd8\xf1\xe5\x66\x4e\x60\x45\x49\x80\x9f\xb8\x9d\x49\x0b\x4c\x41"

    has_box = (c2pa_sig in data) or (c2ma_sig in data) or (c2pa_uuid in data)
    has_xmp_c2pa = (b"c2pa:" in data) or (b"contentcredentials" in data.lower())

    if not (has_box or has_xmp_c2pa):
        return result

    result["present"] = True

    # البحث عن ادعاء مولد المنشأ claim_generator
    # مثال في C2PA: "claim_generator": "OpenAI DALL·E 3" أو "Adobe Firefly"
    patterns = [
        rb'"claim_generator"\s*:\s*"([^"]+)"',
        rb'claim_generator="([^"]+)"',
        rb'c2pa:claim_generator="([^"]+)"',
        rb'<c2pa:claim_generator>([^<]+)</c2pa:claim_generator>',
        rb'"claimGenerator"\s*:\s*"([^"]+)"',
    ]

    for pat in patterns:
        m = re.search(pat, data)
        if m:
            try:
                gen_str = m.group(1).decode("utf-8", errors="replace").strip()
                if gen_str and len(gen_str) < 120:
                    result["claim_generator"] = gen_str
                    break
            except Exception:
                pass

    # OpenAI currently stores claim_generator_info as CBOR inside a JUMBF
    # assertion, not as JSON. Restrict this fallback to that named C2PA field
    # instead of searching arbitrary image bytes for the word "openai".
    if not result["claim_generator"]:
        claim_info = re.search(rb"claim_generator_info.{0,256}", data, flags=re.DOTALL)
        if claim_info:
            generator = re.search(rb"OpenAI Media Service API", claim_info.group(0), flags=re.IGNORECASE)
            if generator:
                result["claim_generator"] = generator.group(0).decode("ascii")

    # البحث عن إجراءات C2PA (Actions: created, edited, opened, etc.)
    action_patterns = [
        rb'"action"\s*:\s*"c2pa\.([^"]+)"',
        rb'c2pa:action="([^"]+)"',
        rb'"c2pa\.action"\s*:\s*"([^"]+)"',
        rb'action="c2pa\.([^"]+)"',
    ]
    actions_found = set()
    for pat in action_patterns:
        for match in re.finditer(pat, data):
            try:
                act = match.group(1).decode("utf-8", errors="replace").strip()
                if act and len(act) < 40:
                    actions_found.add(f"c2pa.{act}")
            except Exception:
                pass
    result["actions"] = sorted(actions_found)

    # التحقق من وجود توقيع رقمي (COSE_Sign1 أو PKCS7 / CMS / X.509)
    sig_patterns = [b"cose.signature", b"COSE_Sign1", b"c2pa.signature", b"\x30\x82"]
    result["has_signature"] = any(s in data for s in sig_patterns)

    return result


def extract_png_chunks_metadata(data: bytes) -> dict[str, Any]:
    """استخراج كتل نصوص PNG (tEXt, zTXt, iTXt) التي تستخدمها ComfyUI وAutomatic1111."""
    chunks_info: dict[str, Any] = {
        "parameters": None,
        "workflow": None,
        "prompt": None,
        "software": None,
        "comment": None,
        "raw_texts": {},
    }

    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return chunks_info

    offset = 8
    length_data = len(data)

    while offset + 8 <= length_data:
        try:
            chunk_len, chunk_type = struct.unpack(">I4s", data[offset : offset + 8])
            chunk_type_str = chunk_type.decode("latin1", errors="replace")
            content_start = offset + 8
            content_end = content_start + chunk_len
            if content_end > length_data:
                break
            chunk_bytes = data[content_start:content_end]

            if chunk_type_str == "tEXt":
                parts = chunk_bytes.split(b"\x00", 1)
                if len(parts) == 2:
                    keyword = parts[0].decode("latin1", errors="replace").lower()
                    text = parts[1].decode("utf-8", errors="replace")
                    chunks_info["raw_texts"][keyword] = text
                    if keyword in chunks_info:
                        chunks_info[keyword] = text

            elif chunk_type_str == "zTXt":
                parts = chunk_bytes.split(b"\x00", 2)
                if len(parts) >= 2:
                    keyword = parts[0].decode("latin1", errors="replace").lower()
                    comp_method = parts[1][0] if len(parts[1]) > 0 else 0
                    comp_data = parts[1][1:] if len(parts) == 2 else parts[2]
                    try:
                        decomp = zlib.decompress(comp_data).decode("utf-8", errors="replace")
                        chunks_info["raw_texts"][keyword] = decomp
                        if keyword in chunks_info:
                            chunks_info[keyword] = decomp
                    except Exception:
                        pass

            elif chunk_type_str == "iTXt":
                # RFC 2083 iTXt chunk structure
                parts = chunk_bytes.split(b"\x00", 1)
                if len(parts) == 2:
                    keyword = parts[0].decode("latin1", errors="replace").lower()
                    rest = parts[1]
                    if len(rest) >= 2:
                        comp_flag = rest[0]
                        null2 = rest.find(b"\x00", 2)
                        if null2 != -1:
                            null3 = rest.find(b"\x00", null2 + 1)
                            if null3 != -1:
                                text_data = rest[null3 + 1 :]
                                if comp_flag == 1:
                                    try:
                                        text_data = zlib.decompress(text_data)
                                    except Exception:
                                        pass
                                text = text_data.decode("utf-8", errors="replace")
                                chunks_info["raw_texts"][keyword] = text
                                if keyword in chunks_info:
                                    chunks_info[keyword] = text

            offset = content_end + 4  # +4 for CRC
            if chunk_type_str == "IEND":
                break
        except Exception:
            break

    return chunks_info


def inspect_provenance(file_path: str | Path, opened_img: Image.Image | None = None) -> dict[str, Any]:
    """فحص شامل لبيانات المنشأ الرقمية (C2PA، EXIF، XMP، وكتل PNG)."""
    path = Path(file_path)
    try:
        raw_bytes = path.read_bytes()
    except Exception:
        raw_bytes = b""

    # 1. فحص C2PA
    c2pa = extract_c2pa_from_bytes(raw_bytes)

    # 2. فحص كتل PNG
    png_chunks = extract_png_chunks_metadata(raw_bytes) if raw_bytes.startswith(b"\x89PNG") else {}

    # 3. فحص EXIF
    exif_data: dict[str, Any] = {}
    camera_make = None
    camera_model = None
    software_exif = None
    user_comment = None

    if opened_img is not None:
        try:
            raw_exif = opened_img.getexif()
            if raw_exif:
                for tag_id, val in raw_exif.items():
                    tag_name = ExifTags.TAGS.get(tag_id, str(tag_id))
                    if isinstance(val, (str, int, float)):
                        exif_data[tag_name] = str(val).strip()

                camera_make = exif_data.get("Make")
                camera_model = exif_data.get("Model")
                software_exif = exif_data.get("Software")
                user_comment = exif_data.get("UserComment")
        except Exception:
            pass

    # 4. تحليل النصوص لاستخراج المصدر ومحاولة التعرف على النموذج المنشئ
    all_texts: list[str] = []
    if c2pa["claim_generator"]:
        all_texts.append(c2pa["claim_generator"])
    if software_exif:
        all_texts.append(software_exif)
    if user_comment:
        all_texts.append(user_comment)
    for txt in png_chunks.get("raw_texts", {}).values():
        if isinstance(txt, str):
            all_texts.append(txt[:500])

    combined_text = " ".join(all_texts)

    # التحقق من وجود مصدر مؤكد
    matched = _match_generator(combined_text)
    detected_source = matched["name"] if matched else None
    source_method = "provenance_direct" if detected_source else "undetermined"

    # التحقق مما إذا كانت الصورة قد خضعت لتعديل أو معالجة توليدية (Inpainting/Generative Fill)
    is_edited = False
    if "c2pa.edited" in c2pa["actions"] or "c2pa.placed" in c2pa["actions"]:
        is_edited = True
    if "generative fill" in combined_text.lower():
        is_edited = True

    # ملخص الكاميرا
    camera_info = None
    if camera_make or camera_model:
        parts = [p for p in (camera_make, camera_model) if p]
        camera_info = " ".join(parts).strip()

    # نوع سير العمل (Workflow)
    workflow_type = None
    if png_chunks.get("workflow"):
        workflow_type = "ComfyUI Workflow"
    elif png_chunks.get("parameters"):
        workflow_type = "Automatic1111 / WebUI Parameters"
    elif c2pa["claim_generator"]:
        workflow_type = f"C2PA Manifest ({c2pa['claim_generator']})"

    # عينة من الأمر (Prompt) إن وُجد في البيانات
    prompt_sample = None
    params = png_chunks.get("parameters") or png_chunks.get("prompt")
    if params and isinstance(params, str):
        prompt_sample = params[:250].strip()

    return {
        "c2pa": {
            "present": c2pa["present"],
            "claim_generator": c2pa["claim_generator"],
            "actions": c2pa["actions"],
            "has_signature": c2pa["has_signature"],
        },
        "source_attribution": {
            "source": detected_source or "مصدر غير محدد",
            "source_id": matched["id"] if matched else None,
            "confidence": 98.0 if detected_source else None,
            "method": source_method,
            "workflow_type": workflow_type,
            "prompt_sample": prompt_sample,
        },
        "camera": {
            "present": camera_info is not None,
            "info": camera_info,
            "make": camera_make,
            "model": camera_model,
        },
        "editing": {
            "is_ai_modified": is_edited,
            "details": {"c2pa_actions": c2pa["actions"]},
        },
        "software": software_exif or c2pa["claim_generator"],
        "has_direct_provenance": detected_source is not None or c2pa["present"],
    }
