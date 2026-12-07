"""Run a quick local-model smoke check on public, fact-checked Libya image examples."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "ai-service"))

from app.analyzers.image import analyze_image  # noqa: E402


def main() -> None:
    sample_dir = ROOT / "public_samples" / "libya"
    for path in sorted(sample_dir.glob("*.png")):
        started = time.perf_counter()
        try:
            result = analyze_image(str(path), include_fused=False)
            audit = result.get("image_audit", {})
            print(json.dumps({
                "file": path.name,
                "probability": result.get("manipulation_probability"),
                "model": result.get("model"),
                "verdict": audit.get("verdict"),
                "generation_scores": audit.get("generation_scores"),
                "localized_edit_status": audit.get("localized_edit_status"),
                "seconds": round(time.perf_counter() - started, 2),
            }, ensure_ascii=False))
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({
                "file": path.name,
                "error": f"{type(exc).__name__}: {exc}"[:240],
                "seconds": round(time.perf_counter() - started, 2),
            }, ensure_ascii=False))


if __name__ == "__main__":
    main()
