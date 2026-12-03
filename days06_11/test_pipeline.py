"""Проверка остановки и запрета устаревшей сводки на изолированной копии."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent


class PipelineFailureTests(unittest.TestCase):
    def prepare(self, folder):
        for path in BASE.glob("*.py"):
            shutil.copy2(path, folder / path.name)
        cfg = json.loads((BASE / "config.json").read_text(encoding="utf-8"))
        cfg["rows"] = 1000
        (folder / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
        (folder / "summary.json").write_text('{"status":"ok","revenue":999}', encoding="utf-8")
        return cfg

    def assert_failed_at(self, folder, stage):
        result = subprocess.run(
            [sys.executable, str(folder / "pipeline.py"), "--mode", "daily"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((folder / "summary.json").exists())
        error = json.loads((folder / "pipeline_error.json").read_text(encoding="utf-8"))
        self.assertEqual(error["stage"], stage)
        self.assertTrue(error["reason"])
        self.assertFalse((folder / "forecast_test.csv").exists())

    def test_config_error_invalidates_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            cfg = self.prepare(folder)
            cfg["seed"] = None
            (folder / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
            self.assert_failed_at(folder, "config")

    def test_conflicting_raw_stops_at_generator(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.prepare(folder)
            (folder / "data").mkdir()
            raw = folder / "data" / "sales_100k.csv"
            raw.write_text("existing raw file", encoding="utf-8")
            self.assert_failed_at(folder, "generate_sales.py")
            self.assertEqual(raw.read_text(encoding="utf-8"), "existing raw file")


if __name__ == "__main__":
    unittest.main(verbosity=2)
