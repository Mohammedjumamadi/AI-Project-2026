"""Check configured providers using a disposable generated image; never print keys."""
import json
import tempfile
import time
from pathlib import Path

from PIL import Image

from app.config import settings
from app.engine.providers import detect_multiple


def main():
    with tempfile.TemporaryDirectory(prefix="aimv_providers_") as directory:
        path = Path(directory) / "test.png"
        Image.new("RGB", (256, 256), (128, 128, 128)).save(path)
        started = time.monotonic()
        result = detect_multiple(str(path), settings)
        print(json.dumps({"seconds": round(time.monotonic() - started, 2),
                          "providers": result["provider_results"]}))


if __name__ == "__main__":
    main()
