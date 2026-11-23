"""Tests for the addon registry and active_addons() function."""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from research_ops.config import ProjectPaths, active_addons

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "SYSTEM" / "addons" / "registry.json"


class RegistrySchemaTests(unittest.TestCase):
    def test_registry_is_valid_json(self) -> None:
        self.assertTrue(REGISTRY.is_file(), "registry.json deve existir em SYSTEM/addons/")
        data = json.loads(REGISTRY.read_text(encoding="utf-8"))
        self.assertIn("schema_version", data)
        self.assertIn("addons", data)
        self.assertIsInstance(data["addons"], list)

    def test_each_addon_has_required_fields(self) -> None:
        data = json.loads(REGISTRY.read_text(encoding="utf-8"))
        required_fields = {"id", "name", "description", "affects_modes"}
        for addon in data["addons"]:
            with self.subTest(addon=addon.get("id")):
                for field in required_fields:
                    self.assertIn(field, addon, f"campo '{field}' ausente no addon")

    def test_addon_ids_are_unique(self) -> None:
        data = json.loads(REGISTRY.read_text(encoding="utf-8"))
        ids = [a["id"] for a in data["addons"]]
        self.assertEqual(len(ids), len(set(ids)), "ids de addons devem ser únicos")

    def test_registered_addons_have_documentation(self) -> None:
        data = json.loads(REGISTRY.read_text(encoding="utf-8"))
        addons_dir = ROOT / "SYSTEM" / "addons"
        for addon in data["addons"]:
            doc_path = addons_dir / f"{addon['id']}.md"
            with self.subTest(addon=addon["id"]):
                self.assertTrue(doc_path.is_file(), f"{doc_path.name} ausente em SYSTEM/addons/")


class ActiveAddonsTests(unittest.TestCase):
    def _make_paths(self, root: Path) -> ProjectPaths:
        paths = ProjectPaths(root)
        paths.workspace.mkdir()
        return paths

    def test_all_inactive_with_empty_env(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = self._make_paths(Path(temp))
            addons = active_addons(paths, environ={})
            self.assertFalse(addons["zotero"])
            self.assertFalse(addons["overleaf"])
            self.assertFalse(addons["conferences"])

    def test_zotero_active_when_credentials_present(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = self._make_paths(Path(temp))
            addons = active_addons(
                paths,
                environ={
                    "ZOTERO_API_KEY": "somekey",
                    "ZOTERO_GROUP_ID": "12345",
                },
            )
            self.assertTrue(addons["zotero"])

    def test_zotero_inactive_with_partial_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = self._make_paths(Path(temp))
            addons = active_addons(paths, environ={"ZOTERO_API_KEY": "key"})
            self.assertFalse(addons["zotero"])

    def test_overleaf_inactive_without_env_flag(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = self._make_paths(Path(temp))
            addons = active_addons(paths, environ={"OVERLEAF_ENABLED": "false"})
            self.assertFalse(addons["overleaf"])

    def test_conferences_active_when_directory_exists(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = self._make_paths(Path(temp))
            paths.conferences.mkdir(parents=True)
            addons = active_addons(paths, environ={})
            self.assertTrue(addons["conferences"])

    def test_conferences_inactive_without_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = self._make_paths(Path(temp))
            addons = active_addons(paths, environ={})
            self.assertFalse(addons["conferences"])

    def test_active_addons_returns_all_known_ids(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = self._make_paths(Path(temp))
            addons = active_addons(paths, environ={})
            for addon_id in ("zotero", "overleaf", "conferences", "whisper"):
                with self.subTest(addon=addon_id):
                    self.assertIn(addon_id, addons)


class DoctorAddonChecksTests(unittest.TestCase):
    """Verify that doctor --json includes addon checks."""

    def test_doctor_reports_addon_checks(self) -> None:
        import sys

        result = subprocess.run(
            [sys.executable, "research.py", "doctor", "--json"],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        report = json.loads(result.stdout)
        check_names = {c["name"] for c in report["checks"]}
        self.assertIn("addon:zotero", check_names)
        self.assertIn("addon:overleaf", check_names)
        self.assertIn("addon:conferences", check_names)
        self.assertIn("addon:whisper", check_names)
        self.assertIn("privacy-tracking", check_names)


if __name__ == "__main__":
    unittest.main()
