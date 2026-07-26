from __future__ import annotations

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

from research_ops.config import ProjectPaths
from research_ops.errors import ConfigurationError, SafetyError
from research_ops.storage import protected_snapshot
from research_ops.system_update import (
    MANIFEST_NAME,
    VERSION_NAME,
    SystemUpdater,
    load_manifest,
    validate_system_path,
)


def write_release(root: Path, version: str, files: dict[str, bytes]) -> None:
    root.mkdir(parents=True, exist_ok=True)
    complete = dict(files)
    complete[VERSION_NAME] = (version + "\n").encode()
    for relative, content in complete.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    manifest = {
        "schema_version": 1,
        "version": version,
        "files": {
            relative: hashlib.sha256(content).hexdigest()
            for relative, content in sorted(complete.items())
        },
    }
    manifest_path = root / MANIFEST_NAME
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )


def prepare_install(root: Path) -> tuple[ProjectPaths, dict[str, str]]:
    write_release(
        root,
        "1.0.0",
        {"app.txt": b"expected-old\n", "obsolete.txt": b"obsolete\n"},
    )
    paths = ProjectPaths(root)
    paths.workspace.mkdir()
    paths.latex.mkdir()
    paths.context.write_text("scientific context", encoding="utf-8")
    (paths.latex / "main.tex").write_text("manuscript", encoding="utf-8")
    (paths.workspace / ".env").write_text("SECRET=preserve", encoding="utf-8")
    return paths, protected_snapshot(root)


class ManifestTests(unittest.TestCase):
    def test_rejects_malicious_and_research_paths(self) -> None:
        for path in (
            "/absolute",
            "../escape",
            "WORKSPACE/hack.txt",
            "workspace/hack.txt",
            "latex/main.txt",
            ".env",
            "docs/manuscript.tex",
            "secrets/credential.json",
        ):
            with self.subTest(path=path), self.assertRaises(SafetyError):
                validate_system_path(path)
        self.assertEqual(
            validate_system_path("SYSTEM/examples/env.example"),
            "SYSTEM/examples/env.example",
        )

    def test_manifest_hash_validation(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            write_release(root, "1.0.0", {"app.txt": b"content"})
            payload = json.loads((root / MANIFEST_NAME).read_text())
            payload["files"]["app.txt"] = "bad"
            (root / MANIFEST_NAME).write_text(json.dumps(payload))
            with self.assertRaises(ConfigurationError):
                load_manifest(root)


class UpdateTests(unittest.TestCase):
    def test_preview_update_rollback_and_protected_sentinels(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            install = base / "install"
            release = base / "release"
            paths, sentinels = prepare_install(install)
            # A local system customization must survive in the backup.
            (install / "app.txt").write_text("local-customization\n", encoding="utf-8")
            write_release(
                release,
                "1.1.0",
                {"app.txt": b"new-release\n", "added.txt": b"added\n"},
            )
            updater = SystemUpdater(paths)
            plan, backup = updater.update(release, apply=False)
            self.assertIsNone(backup)
            self.assertIn("app.txt", plan.locally_modified)
            self.assertEqual(plan.removed, ["obsolete.txt"])
            self.assertFalse(paths.state.exists(), "preview must not create update state")
            self.assertEqual(protected_snapshot(install), sentinels)

            plan, backup = updater.update(release, apply=True)
            self.assertIsNotNone(backup)
            self.assertEqual((install / "app.txt").read_bytes(), b"new-release\n")
            self.assertTrue((install / "added.txt").is_file())
            self.assertFalse((install / "obsolete.txt").exists())
            self.assertEqual(protected_snapshot(install), sentinels)
            self.assertEqual(updater.local_status()["modified"], [])

            preview_backup = updater.rollback(apply=False)
            self.assertEqual(preview_backup, backup)
            self.assertEqual((install / "app.txt").read_bytes(), b"new-release\n")
            updater.rollback(apply=True)
            self.assertEqual(
                (install / "app.txt").read_text(encoding="utf-8"),
                "local-customization\n",
            )
            self.assertTrue((install / "obsolete.txt").is_file())
            self.assertFalse((install / "added.txt").exists())
            self.assertEqual(protected_snapshot(install), sentinels)

    def test_downgrade_is_blocked_without_explicit_override(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            install = base / "install"
            release = base / "release"
            paths, sentinels = prepare_install(install)
            write_release(release, "0.9.0", {"app.txt": b"older\n"})
            with self.assertRaises(SafetyError):
                SystemUpdater(paths).update(release, apply=True)
            self.assertEqual(protected_snapshot(install), sentinels)
            self.assertEqual((install / "app.txt").read_bytes(), b"expected-old\n")

    def test_malicious_release_manifest_cannot_touch_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            install = base / "install"
            release = base / "release"
            paths, sentinels = prepare_install(install)
            write_release(release, "1.1.0", {"app.txt": b"new\n"})
            payload = json.loads((release / MANIFEST_NAME).read_text())
            payload["files"]["WORKSPACE/injected.txt"] = "0" * 64
            (release / MANIFEST_NAME).write_text(json.dumps(payload))
            with self.assertRaises(SafetyError):
                SystemUpdater(paths).update(release, apply=True)
            self.assertEqual(protected_snapshot(install), sentinels)
            self.assertFalse((paths.workspace / "injected.txt").exists())

    @unittest.skipIf(os.name == "nt", "symlink permissions vary on Windows")
    def test_installed_symlink_cannot_redirect_update_into_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            install = base / "install"
            release = base / "release"
            write_release(install, "1.0.0", {"redirect/app.txt": b"old\n"})
            paths = ProjectPaths(install)
            paths.workspace.mkdir()
            paths.latex.mkdir()
            sentinel = paths.workspace / "app.txt"
            sentinel.write_bytes(b"protected\n")
            (install / "redirect" / "app.txt").unlink()
            (install / "redirect").rmdir()
            (install / "redirect").symlink_to(paths.workspace, target_is_directory=True)
            write_release(release, "1.1.0", {"redirect/app.txt": b"malicious\n"})

            with self.assertRaisesRegex(SafetyError, "link simbólico instalado"):
                SystemUpdater(paths).update(release, apply=True)
            self.assertEqual(sentinel.read_bytes(), b"protected\n")
            self.assertFalse(paths.state.exists())


if __name__ == "__main__":
    unittest.main()
