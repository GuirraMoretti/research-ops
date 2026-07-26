from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class CleanSubprocessTests(unittest.TestCase):
    def test_cli_imports_in_clean_subprocess(self) -> None:
        environment = dict(os.environ)
        environment.pop("PYTHONPATH", None)
        result = subprocess.run(
            [sys.executable, "research.py", "--help"],
            cwd=ROOT,
            env=environment,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("doctor", result.stdout)
        self.assertIn("system", result.stdout)

    def test_doctor_json_is_actionable_in_clean_subprocess(self) -> None:
        environment = dict(os.environ)
        environment.pop("PYTHONPATH", None)
        result = subprocess.run(
            [sys.executable, "research.py", "doctor", "--json"],
            cwd=ROOT,
            env=environment,
            text=True,
            capture_output=True,
            check=False,
        )
        report = json.loads(result.stdout)
        self.assertIn(report["status"], {"ok", "error"})
        self.assertTrue(report["checks"])
        skills = next(check for check in report["checks"] if check["name"] == "skills")
        self.assertEqual(skills["status"], "ok")
        self.assertIn(".agents/skills", skills["detail"])
        self.assertNotIn("ModuleNotFoundError", result.stderr)

    def test_doctor_starts_even_when_site_packages_are_unavailable(self) -> None:
        result = subprocess.run(
            [sys.executable, "-S", "research.py", "doctor", "--json"],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        report = json.loads(result.stdout)
        self.assertEqual(result.returncode, 1)
        self.assertGreater(report["summary"]["error"], 0)
        self.assertNotIn("ModuleNotFoundError", result.stderr)


if __name__ == "__main__":
    unittest.main()
