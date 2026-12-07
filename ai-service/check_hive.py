"""Check configured Hive access with a generated test image; never print keys."""
import json
import tempfile
from pathlib import Path

from PIL import Image

from app.config import settings
from app.engine.hive import HiveClient, HiveError


def main():
    client = HiveClient(api_key=settings.hive_api_key, api_url=settings.hive_api_url)
    with tempfile.TemporaryDirectory(prefix="aimv_hive_check_") as directory:
        path = Path(directory) / "test.png"
        image = Image.new("RGB", (128, 128))
        image.putdata([(x * 2, y * 2, (x + y) % 256) for y in range(128) for x in range(128)])
        image.save(path)
        try:
            result = client.detect_image(path)
        except HiveError as exc:
            print(json.dumps({"status": "failed", "error": str(exc)}))
            raise SystemExit(1)
        print(json.dumps({"status": "connected", "provider": result["provider"],
                          "ai_generated_score": result["manipulation_probability"],
                          "deepfake_score": result["deepfake_score"]}))


if __name__ == "__main__":
    main()
