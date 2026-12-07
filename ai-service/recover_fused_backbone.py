"""Safely recover a complete safetensors backbone with trailing transfer bytes."""

from __future__ import annotations

import json
import os
import struct
from pathlib import Path

from safetensors import safe_open

EXPECTED_SIZE = 3_386_218_152
REVISION = "f25f8c3fd36fa4dc604e47abbd204d815e50a0b9"


def recover(path: Path) -> bool:
    size = path.stat().st_size
    if size == EXPECTED_SIZE:
        with safe_open(str(path), framework="np", device="cpu") as model:
            if model.keys():
                (path.parents[2] / "refs").mkdir(exist_ok=True)
                (path.parents[2] / "refs" / "main").write_text(REVISION, encoding="utf-8")
                print(f"Backbone is already valid: {size:,} bytes")
                return True
        raise RuntimeError("Backbone has the expected size but an invalid safetensors header")
    if size < EXPECTED_SIZE:
        raise RuntimeError(f"Backbone is incomplete: {size:,} / {EXPECTED_SIZE:,} bytes")

    with path.open("rb") as source:
        raw_length = source.read(8)
        if len(raw_length) != 8:
            raise RuntimeError("Safetensors header is truncated")
        header_length = struct.unpack("<Q", raw_length)[0]
        if header_length > EXPECTED_SIZE - 8:
            raise RuntimeError("Safetensors header length is invalid")
        header = json.loads(source.read(header_length))

    tensor_entries = [entry for key, entry in header.items() if key != "__metadata__"]
    if not tensor_entries:
        raise RuntimeError("Safetensors file contains no tensors")
    data_end = max(entry["data_offsets"][1] for entry in tensor_entries)
    declared_size = 8 + header_length + data_end
    if declared_size != EXPECTED_SIZE:
        raise RuntimeError(
            f"Header declares {declared_size:,} bytes, expected {EXPECTED_SIZE:,}; refusing recovery"
        )

    candidate = path.with_name(path.name + ".recovered")
    backup = path.with_name(path.name + ".overlong.bak")
    if candidate.exists() or backup.exists():
        raise RuntimeError(f"Recovery file already exists: {candidate if candidate.exists() else backup}")

    remaining = EXPECTED_SIZE
    with path.open("rb") as source, candidate.open("wb") as target:
        while remaining:
            block = source.read(min(8 * 1024 * 1024, remaining))
            if not block:
                raise RuntimeError("Source ended before the declared safetensors length")
            target.write(block)
            remaining -= len(block)
        target.flush()
        os.fsync(target.fileno())

    try:
        with safe_open(str(candidate), framework="np", device="cpu") as model:
            keys = list(model.keys())
            if len(keys) != len(tensor_entries):
                raise RuntimeError("Recovered tensor count does not match the header")
            last_key = max(
                (key for key in keys),
                key=lambda name: next(
                    entry["data_offsets"][1] for tensor_name, entry in header.items()
                    if tensor_name == name
                ),
            )
            last_tensor = model.get_tensor(last_key)
            if last_tensor.size == 0:
                raise RuntimeError("Recovered final tensor is empty")
    except Exception:
        candidate.unlink(missing_ok=True)
        raise

    os.replace(path, backup)
    try:
        os.replace(candidate, path)
    except Exception:
        os.replace(backup, path)
        raise

    # Confirm the installed path still opens; retain the original overlong file as a backup.
    with safe_open(str(path), framework="np", device="cpu") as model:
        if len(list(model.keys())) != len(tensor_entries):
            os.replace(path, candidate)
            os.replace(backup, path)
            raise RuntimeError("Post-recovery validation failed; original file restored")
    (path.parents[2] / "refs").mkdir(exist_ok=True)
    (path.parents[2] / "refs" / "main").write_text(REVISION, encoding="utf-8")
    print(
        f"Recovered valid backbone: {path} ({EXPECTED_SIZE:,} bytes); "
        f"kept original at {backup}"
    )
    return True


if __name__ == "__main__":
    cache = Path.home() / ".cache" / "huggingface" / "hub" / "models--timm--convnext_xxlarge.clip_laion2b_soup"
    checkpoint = cache / "snapshots" / REVISION / "model.safetensors"
    recover(checkpoint)
