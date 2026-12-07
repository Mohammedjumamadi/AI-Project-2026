"""Run an isolated, sequential training campaign without changing production.

Progress: training/runs/<timestamp>/status.json and one log per task.
Run with the training virtual environment; all downloads are disabled so the
campaign uses the prepared data and cached base models already on this device.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def audit_manifest(task: str, destination: Path) -> dict:
    """Validate local files and reject repeated sources across data partitions."""
    source = ROOT / "data" / "prepared" / task / "manifest.csv"
    with source.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    seen: dict[str, str] = {}
    counts = Counter()
    for row in rows:
        path = (ROOT / row["path"]).resolve()
        if not path.is_relative_to(ROOT / "data" / "prepared" / task) or not path.is_file():
            raise ValueError(f"Missing or invalid training file: {path}")
        if row["label"] not in {"0", "1"} or row["split"] not in {"train", "val", "test_arad"}:
            raise ValueError(f"Invalid label or partition: {row}")
        if row["source"] in seen and seen[row["source"]] != row["split"]:
            raise ValueError(f"Source occurs in multiple partitions: {row['source']}")
        seen[row["source"]] = row["split"]
        counts[row["split"] + ":" + row["label"]] += 1
    for split in ("train", "val") + (("test_arad",) if task == "audio" else ()):
        if any(counts[split + ":" + label] == 0 for label in ("0", "1")):
            raise ValueError(f"Both classes are required in {task}/{split}")
    with destination.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["path", "label", "source", "split"])
        writer.writeheader()
        writer.writerows(rows)
    return {"samples": len(rows), "counts": dict(counts), "manifest": str(source)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--tasks", nargs="+", choices=["ai_images", "faces", "audio"], default=["ai_images"])
    args = parser.parse_args()
    if args.epochs < 1:
        parser.error("epochs must be positive")
    run = args.run_dir.resolve()
    run.mkdir(parents=True, exist_ok=False)
    (run / "models").mkdir()
    state = {"started_at": datetime.now(timezone.utc).isoformat(), "pid": os.getpid(), "status": "preflight", "tasks": {}}

    def save():
        state["updated_at"] = datetime.now(timezone.utc).isoformat()
        temporary = run / "status.tmp"
        temporary.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        temporary.replace(run / "status.json")

    save()
    env = {**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "PYTHONUNBUFFERED": "1"}
    try:
        import torch
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA is unavailable; refusing to silently start a multi-day CPU run")
        state["gpu"] = torch.cuda.get_device_name(0)
        for task in args.tasks:
            state["tasks"][task] = {"status": "queued", "data": audit_manifest(task, run / f"{task}.csv")}
            save()
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
        for task in args.tasks:
            key = {"ai_images": "image_gen", "faces": "image_face", "audio": "audio_voice"}[task]
            base = {"ai_images": "umm-maybe/AI-image-detector", "faces": "prithivMLmods/Deep-Fake-Detector-v2-Model", "audio": "mo-thecreator/Deepfake-audio-detection"}[task]
            command = [sys.executable, "-u", str(ROOT / ("train_audio.py" if task == "audio" else "train_image.py")),
                       "--base", base, "--fake-labels", {"ai_images": "artificial", "faces": "deepfake", "audio": "fake"}[task],
                       "--out", str(run / "models" / key), "--manifest", str(run / f"{task}.csv"),
                       "--epochs", str(args.epochs), "--batch", "4" if task == "audio" else "8",
                       "--accum", "8", "--workers", "0"]
            if task == "audio":
                command += ["--balance-sources", "--lr", "0.00001"]
            else:
                command += ["--task", task]
            item = state["tasks"][task]
            item.update(status="training", command=command, log=str(run / f"{task}.log"))
            state["status"] = "training"
            save()
            with (run / f"{task}.log").open("w", encoding="utf-8") as log:
                result = subprocess.run(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
            item["exit_code"] = result.returncode
            if result.returncode:
                raise RuntimeError(f"{task} training failed; see {item['log']}")
            item["status"] = "evaluating"
            state["status"] = "evaluating"
            save()
            with (run / f"{task}_comparison.log").open("w", encoding="utf-8") as log:
                result = subprocess.run([sys.executable, "-u", str(ROOT / "compare.py"), "--only", key,
                                         "--models-dir", str(run / "models"), "--report", str(run / f"{task}_comparison.json")],
                                        cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
            if result.returncode:
                raise RuntimeError(f"{task} comparison failed; see {task}_comparison.log")
            item["status"] = "completed"
            save()
        state["status"] = "completed"
    except BaseException as exc:
        state.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        for item in state["tasks"].values():
            if item["status"] in {"training", "evaluating"}:
                item["status"] = "failed"
        raise
    finally:
        save()


if __name__ == "__main__":
    main()
