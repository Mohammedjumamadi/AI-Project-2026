"""Small regression checks for training data validation and evaluation integrity."""
import csv
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run_training


class TrainingSafetyTests(unittest.TestCase):
    def make_manifest(self, root, rows):
        directory = root / "data" / "prepared" / "ai_images"
        directory.mkdir(parents=True)
        for row in rows:
            path = root / row["path"]
            path.write_bytes(b"sample")
        with (directory / "manifest.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=["path", "label", "source", "split"])
            writer.writeheader()
            writer.writerows(rows)

    def rows(self):
        return [dict(path=f"data/prepared/ai_images/{split}{label}.jpg", label=str(label),
                     source=f"dataset:{split}{label}", split=split)
                for split in ("train", "val") for label in (0, 1)]

    def test_manifest_requires_existing_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rows = self.rows()
            self.make_manifest(root, rows)
            with patch.object(run_training, "ROOT", root):
                report = run_training.audit_manifest("ai_images", root / "audited.csv")
                self.assertEqual(report["samples"], 4)
                (root / rows[0]["path"]).unlink()
                with self.assertRaises(ValueError):
                    run_training.audit_manifest("ai_images", root / "audited.csv")

    def test_rejects_source_overlap(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rows = self.rows()
            rows[2]["source"] = rows[0]["source"]
            self.make_manifest(root, rows)
            with patch.object(run_training, "ROOT", root), self.assertRaises(ValueError):
                run_training.audit_manifest("ai_images", root / "audited.csv")

    def test_rejects_partition_with_only_one_class(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rows = self.rows()[:-1]
            self.make_manifest(root, rows)
            with patch.object(run_training, "ROOT", root), self.assertRaises(ValueError):
                run_training.audit_manifest("ai_images", root / "audited.csv")

    def test_comparison_rejects_partial_scores(self):
        import compare
        with patch.object(compare, "load_manifest", return_value=([{"path": "missing", "label": 0, "source": "sample"}], "image")), \
             patch.object(compare, "load_candidate_image", return_value=lambda path: (_ for _ in ()).throw(OSError("missing"))), \
             self.assertRaises(RuntimeError):
            compare.score_all("image_gen", "unused")

    def test_evaluation_paths_follow_backup_and_missing_files_fail(self):
        source = Path(__file__).resolve().parents[1] / "evaluation" / "bench_candidate.py"
        spec = importlib.util.spec_from_file_location("candidate_test", source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            (data / "dataset").mkdir()
            sample = data / "dataset" / "sample.jpg"
            sample.write_bytes(b"sample")
            manifest = {"media_type": "image", "items": [{"path": "C:/old/evaluation/data/dataset/sample.jpg", "label": 0}]}
            (data / "dataset" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            with patch.object(module, "DATA_DIR", data):
                items, _ = module.load_manifest("dataset", None)
                self.assertEqual(Path(items[0]["path"]), sample)
                sample.unlink()
                with self.assertRaises(FileNotFoundError):
                    module.load_manifest("dataset", None)


if __name__ == "__main__":
    unittest.main()
