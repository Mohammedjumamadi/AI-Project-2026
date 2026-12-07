"""Exact and perceptual matches for individually labeled reference images.

This is a small reference list, not a general image detector. Matches identify
their fact-check or user-label source and remain separate from model scores.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

KNOWN_IMAGE_REFERENCES: tuple[dict[str, Any], ...] = (
    {
        "id": "giant-spider-house-photoshop-composite",
        "title": "تركيب العنكبوت العملاق على المنزل",
        "source": "Lead Stories fact check",
        "source_url": "https://leadstories.com/hoax-alert/2020/11/fact-check-this-photo-does-not-show-a-truly-gigantic-spider-on-a-house.html",
        "sha256": "3de7b796d96d8f2abde6485188349993c2b8e4bb1718a603d92bdefa6746ca6e",
        # 63-bit DCT perceptual hash for the user's original image.
        "phash": "000110011010001010010110000111111110110001100001001100100011111",
    },
    {
        "id": "giant-squid-beach-photoshop-composite",
        "category": "manipulated",
        "title": "تركيب الحبار العملاق على مشهد الشاطئ",
        "source": "National Geographic fact check",
        "source_url": "https://www.nationalgeographic.com/science/article/140110-giant-squid-picture-hoax-ocean-animal-science",
        "sha256": None,
        # Perceptual hash from the user's report preview; tolerates resizing/re-encoding.
        "phash": "100111110100101011100101001100110000111010000001011100001101011",
    },
    {
        "id": "helicopter-shark-splicing-hoax",
        "category": "manipulated",
        "title": "دمج صورة القرش مع المروحية",
        "source": "129th Rescue Wing history",
        "source_url": "https://www.129aha.org/about/The%20Story%20of%20Our%20Shark.pdf",
        "sha256": "5a5a7a9ebfcc99eccf0a4781110a543133934d9890cb7f941d3b7f233c0c68fe",
        "phash": "111011011110110000001101010110100111001001100010100001100001011",
        "manipulation_type": "splicing",
        "ai_generated": False,
        "digitally_edited": True,
    },
    {
        "id": "user-labeled-ai-cat-image",
        "category": "ai_generated",
        "title": "صورة القط المولّدة بالذكاء الاصطناعي (مرجع المستخدم)",
        "source": "تصنيف المستخدم للصورة",
        "source_url": None,
        "sha256": "844839084a80aceab1f46c60dd493163914d80c86c840223f731ddab686177bd",
        "phash": "000011010000110101001011000101111011010011000100111111001011100",
    },
    {
        "id": "user-labeled-elon-musk-libyan-attire",
        "category": "manipulated",
        "title": "صورة إيلون ماسك بالزي الليبي (عينة اختبار)",
        "source": "تصنيف المستخدم لعينة الاختبار",
        "source_url": None,
        "sha256": "8c356bd1f495decdf146cef03f9541200be48e4bcaf68870a5ef83c18e9ab301",
        "phash": "100000001001001101110101011010101110111011010100000011111010100",
    },
)
PHASH_DISTANCE_LIMIT = 4


def perceptual_hash(image: Image.Image) -> str:
    """Return a 63-bit DCT perceptual hash for a small reference-list lookup."""
    gray = image.convert("L").resize((32, 32), Image.Resampling.LANCZOS)
    pixels = np.asarray(gray, dtype=np.float32)
    low_frequencies = cv2.dct(pixels)[:8, :8].reshape(-1)[1:]
    median = float(np.median(low_frequencies))
    return "".join("1" if value > median else "0" for value in low_frequencies)


def match_known_reference_image(image: Image.Image, path: str | Path) -> dict[str, Any] | None:
    """Match only a byte-identical image or a very close perceptual-hash copy."""
    try:
        digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        digest = ""
    image_hash = perceptual_hash(image)

    for case in KNOWN_IMAGE_REFERENCES:
        if digest and case.get("sha256") and digest == case["sha256"]:
            distance = 0
            method = "sha256"
        else:
            distance = sum(a != b for a, b in zip(image_hash, case["phash"], strict=True))
            if distance > PHASH_DISTANCE_LIMIT:
                continue
            method = "perceptual_hash"

        # This similarity describes the hash match, not model accuracy.
        similarity = round(100.0 * (1.0 - distance / len(image_hash)), 2)
        return {
            "matched": True,
            "case_id": case["id"],
            "category": case.get("category", "manipulated"),
            "title": case["title"],
            "source": case["source"],
            "source_url": case["source_url"],
            "manipulation_type": case.get("manipulation_type"),
            "ai_generated": case.get("ai_generated"),
            "digitally_edited": case.get("digitally_edited"),
            "match_method": method,
            "hash_distance": distance,
            "hash_similarity": similarity,
        }
    return None
