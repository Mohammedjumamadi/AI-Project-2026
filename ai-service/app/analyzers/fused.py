"""Optional FUSED inpainting detector and pixel-level localization model."""

from __future__ import annotations

import base64
import io
import logging
import os
import sys
import threading
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from ..config import BASE_DIR, settings

log = logging.getLogger("aimv.analyzer.fused")
_lock = threading.Lock()
_model: Any = None
_device: Any = None
_load_error: str | None = None

_BACKBONE_REPO = "models--timm--convnext_xxlarge.clip_laion2b_soup"
_BACKBONE_SIZE = 3_386_218_152


def _backbone_ready() -> bool:
    """Avoid poisoning the lazy loader while the large local timm weight is downloading."""
    cache_root = Path(
        os.environ.get("HF_HUB_CACHE")
        or os.environ.get("HUGGINGFACE_HUB_CACHE")
        or (Path.home() / ".cache" / "huggingface" / "hub")
    )
    snapshots = cache_root / _BACKBONE_REPO / "snapshots"
    try:
        for candidate in snapshots.glob("*/model.safetensors"):
            if candidate.stat().st_size != _BACKBONE_SIZE:
                continue
            # File length alone is insufficient: an interrupted/resumed transfer can
            # leave extra or missing bytes while looking large enough to load.
            from safetensors import safe_open

            with safe_open(str(candidate), framework="np", device="cpu") as weights:
                if weights.keys():
                    return True
        return False
    except OSError:
        return False


def status() -> str:
    """State for the user-facing audit panel; do not confuse a missing weight with a failed image audit."""
    if not settings.fused_enabled:
        return "disabled"
    if _model is not None:
        return "used"
    if _load_error is not None:
        return "error"
    return "ready" if _backbone_ready() else "downloading"


def _load() -> tuple[Any, Any]:
    global _model, _device, _load_error
    if _model is not None:
        return _model, _device
    if _load_error is not None:
        raise RuntimeError(_load_error)
    with _lock:
        if _model is not None:
            return _model, _device
        if _load_error is not None:
            raise RuntimeError(_load_error)
        try:
            import torch
            from huggingface_hub import hf_hub_download

            repo = settings.fused_repo.resolve()
            if not (repo / "eval" / "opensdi.py").is_file():
                raise RuntimeError(f"FUSED source checkout is missing: {repo}")
            if str(repo) not in sys.path:
                sys.path.insert(0, str(repo))

            configured_checkpoint = Path(settings.fused_checkpoint)
            if not configured_checkpoint.is_absolute():
                configured_checkpoint = BASE_DIR / configured_checkpoint
            if configured_checkpoint.is_file():
                checkpoint = str(configured_checkpoint)
            elif ":" in settings.fused_checkpoint:
                repo_id, filename = settings.fused_checkpoint.split(":", 1)
                checkpoint = hf_hub_download(
                    repo_id=repo_id,
                    filename=filename,
                    cache_dir=str(settings.fused_cache_dir) if settings.fused_cache_dir else None,
                    local_files_only=True,
                )
            else:
                raise RuntimeError(f"FUSED checkpoint is missing: {configured_checkpoint}. Run ai-service/install-fused.ps1")
            from eval.opensdi import build_model

            # The upstream loader prints the checkpoint path; Arabic Windows paths
            # can otherwise raise UnicodeEncodeError under the legacy console codepage.
            reconfigure_stdout = getattr(sys.stdout, "reconfigure", None)
            if callable(reconfigure_stdout):
                reconfigure_stdout(encoding="utf-8", errors="backslashreplace")

            device = torch.device(settings.device if settings.device == "cuda" and torch.cuda.is_available() else "cpu")
            _model = build_model(checkpoint, device, from_checkpoint=True)
            _device = device
            return _model, _device
        except Exception as exc:  # noqa: BLE001 - optional model must not block other detectors
            _load_error = f"{type(exc).__name__}: {exc}"
            log.exception("Could not load optional FUSED image-edit model")
            raise RuntimeError(_load_error) from exc


def analyze(img: Image.Image) -> dict[str, Any] | None:
    """Return FUSED score and a compact overlay; failures degrade gracefully."""
    if not settings.fused_enabled:
        return None
    if not _backbone_ready():
        log.debug("FUSED skipped until ConvNeXt-XXLarge weights finish downloading")
        return None
    try:
        import torch
        from torchvision import transforms

        model, device = _load()
        source = img.convert("RGB")
        width, height = source.size
        transform = transforms.Compose([
            transforms.Resize([512, 512]),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ])
        tensor = transform(source).unsqueeze(0).to(device)
        with torch.no_grad():
            result = model(tensor)
            score = float(result["cls_logits"].softmax(-1)[0, 1].float().cpu().item())
            mask = result["logits"].sigmoid()[0, 0].float().cpu().numpy()

        mask_image = Image.fromarray(np.uint8(np.clip(mask, 0, 1) * 255), mode="L")
        mask_image = mask_image.resize((width, height), Image.Resampling.BILINEAR)
        # Bound payload size while preserving the location of the suspicious region.
        preview = source.copy()
        preview.thumbnail((900, 900), Image.Resampling.LANCZOS)
        mask_preview = mask_image.resize(preview.size, Image.Resampling.BILINEAR)
        alpha = np.asarray(mask_preview, dtype=np.float32)[..., None] / 255 * 0.48
        pixels = np.asarray(preview, dtype=np.float32)
        red = np.zeros_like(pixels)
        red[..., 0] = 255
        overlay = Image.fromarray(np.uint8(np.clip(pixels * (1 - alpha) + red * alpha, 0, 255)))
        buffer = io.BytesIO()
        overlay.save(buffer, format="JPEG", quality=72, optimize=True)
        image_data = base64.b64encode(buffer.getvalue()).decode("ascii")
        return {
            "score": round(score * 100, 2),
            "overlay_b64": image_data,
            "overlay_mime": "image/jpeg",
            "preview_width": preview.width,
            "preview_height": preview.height,
            "mask_threshold": 0.5,
            "checkpoint": settings.fused_checkpoint,
        }
    except Exception as exc:  # noqa: BLE001 - forensic ensemble remains available
        log.warning("FUSED analysis skipped: %s", exc)
        return None
