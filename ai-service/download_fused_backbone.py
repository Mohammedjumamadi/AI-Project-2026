"""Download FUSED's frozen ConvNeXt backbone into the standard HF cache.

Uses parallel, resumable HTTP byte ranges because the backbone is about 3.39 GB.
"""

from __future__ import annotations

import os
import re
import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

REPO_ID = "timm/convnext_xxlarge.clip_laion2b_soup"
REVISION = "f25f8c3fd36fa4dc604e47abbd204d815e50a0b9"
URL = f"https://huggingface.co/{REPO_ID}/resolve/{REVISION}/model.safetensors"
CHUNK_SIZE = 384 * 1024 * 1024
WORKERS = 8


def main() -> None:
    cache = Path.home() / ".cache" / "huggingface" / "hub" / "models--timm--convnext_xxlarge.clip_laion2b_soup"
    snapshot = cache / "snapshots" / REVISION
    snapshot.mkdir(parents=True, exist_ok=True)
    destination = snapshot / "model.safetensors"

    with requests.get(URL, stream=True, timeout=(30, 120)) as probe:
        probe.raise_for_status()
        size = int(probe.headers["Content-Length"])
        source_url = probe.url
    if size < 3_000_000_000:
        raise RuntimeError(f"Unexpected backbone size: {size} bytes")
    print(f"Backbone size: {size:,} bytes; using {WORKERS} resumable ranges.", flush=True)

    parts = snapshot / ".download-parts"
    parts.mkdir(exist_ok=True)
    ranges = [(start, min(start + CHUNK_SIZE, size) - 1) for start in range(0, size, CHUNK_SIZE)]

    def fetch(index: int, first: int, last: int) -> tuple[int, int]:
        part = parts / f"part-{index:02d}"
        expected = last - first + 1
        for attempt in range(5):
            current_size = part.stat().st_size if part.exists() else 0
            if current_size > expected:
                part.unlink()
                current_size = 0
            if current_size == expected:
                return index, current_size
            current = first + current_size
            headers = {"Range": f"bytes={current}-{last}"}
            try:
                with requests.get(source_url, headers=headers, stream=True, timeout=(30, 120)) as response:
                    if response.status_code != 206:
                        raise RuntimeError(f"Range request returned HTTP {response.status_code}")
                    content_range = response.headers.get("Content-Range", "")
                    if not re.match(rf"bytes {current}-\d+/{size}$", content_range):
                        raise RuntimeError(f"Unexpected Content-Range: {content_range}")
                    with part.open("ab") as stream:
                        for block in response.iter_content(chunk_size=1024 * 1024):
                            if block:
                                stream.write(block)
                if part.stat().st_size != expected:
                    raise RuntimeError(f"Range {index} is incomplete")
                return index, expected
            except Exception:
                if attempt == 4:
                    raise
        raise RuntimeError(f"Could not download range {index}")

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        jobs = [pool.submit(fetch, index, first, last) for index, (first, last) in enumerate(ranges)]
        completed = 0
        for job in as_completed(jobs):
            index, _ = job.result()
            completed += 1
            print(f"Completed range {index + 1}/{len(ranges)} ({completed}/{len(ranges)} ranges ready).", flush=True)

    assembling = snapshot / "model.safetensors.assembling"
    with assembling.open("wb") as output:
        for index in range(len(ranges)):
            with (parts / f"part-{index:02d}").open("rb") as block:
                shutil.copyfileobj(block, output, length=8 * 1024 * 1024)
    if assembling.stat().st_size != size:
        raise RuntimeError("Assembled backbone size does not match the server response")
    os.replace(assembling, destination)
    (cache / "refs").mkdir(exist_ok=True)
    (cache / "refs" / "main").write_text(REVISION, encoding="utf-8")
    shutil.rmtree(parts)
    print(f"Cached backbone at {destination} ({size:,} bytes).", flush=True)


if __name__ == "__main__":
    main()
