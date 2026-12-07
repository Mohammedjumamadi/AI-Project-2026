"""Local Community Forensics image-generation detector (MIT, pinned weights)."""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from PIL import Image

from ..config import BASE_DIR, settings
from ..registry import ModelUnavailable

log = logging.getLogger("aimv.analyzer.community_forensics")

MODEL_ID = "OwensLab/commfor-model-384"
MODEL_REVISION = "6076002bf0d9dd37537f965ee2f06f826c333b61"
MODEL_LICENSE = "MIT"
MODEL_PATH = BASE_DIR / "models" / "community_forensics" / "model.safetensors"

_load_lock = threading.Lock()
_infer_lock = threading.Lock()
_model = None
_transform = None
_load_error: str | None = None


def _load_model():
    global _model, _transform, _load_error

    if _model is not None:
        return _model

    with _load_lock:
        if _model is not None:
            return _model
        if not MODEL_PATH.is_file():
            _load_error = f"Checkpoint missing: {MODEL_PATH}"
            raise ModelUnavailable("Community Forensics checkpoint is not installed")

        try:
            import timm
            from safetensors.torch import load_file
            from torchvision import transforms

            model = timm.create_model(
                "vit_small_patch16_384.augreg_in21k_ft_in1k",
                pretrained=False,
                num_classes=1,
            )
            state = load_file(str(MODEL_PATH), device="cpu")
            state = {key.removeprefix("vit."): value for key, value in state.items()}
            model.load_state_dict(state, strict=True)
            model.to(settings.device).eval()

            _transform = transforms.Compose([
                transforms.Resize(440),
                transforms.CenterCrop(384),
                transforms.ToTensor(),
                transforms.Normalize(mean=(0.485, 0.456, 0.406), std=(0.229, 0.224, 0.225)),
            ])
            _model = model
            _load_error = None
            log.info("Loaded %s revision %s on %s", MODEL_ID, MODEL_REVISION, settings.device)
            return _model
        except ModelUnavailable:
            raise
        except Exception as exc:  # noqa: BLE001
            _load_error = f"{type(exc).__name__}: {exc}"[:300]
            log.exception("Failed to load %s", MODEL_ID)
            raise ModelUnavailable("Community Forensics model failed to load") from exc


def preload() -> bool:
    """Load weights during service startup so the first upload avoids cold-start delay."""
    try:
        _load_model()
        return True
    except ModelUnavailable:
        return False


def score(image: Image.Image) -> tuple[float, float]:
    """Return AI-generation probability (0..1) and inference time in seconds."""
    import torch

    started = time.perf_counter()
    model = _load_model()
    pixels = _transform(image.convert("RGB")).unsqueeze(0).to(settings.device)
    with _infer_lock, torch.inference_mode():
        logits = model(pixels).reshape(-1)
        probability = float(torch.sigmoid(logits[0]).item())
    return probability, time.perf_counter() - started


def status() -> dict:
    return {
        "key": "image_gen_community_forensics",
        "media_type": "image",
        "hf_id": MODEL_ID,
        "license": MODEL_LICENSE,
        "loaded": _model is not None,
        "error": _load_error or (None if MODEL_PATH.is_file() else "checkpoint_not_installed"),
        "version": MODEL_REVISION[:12] if _model is not None else None,
    }
