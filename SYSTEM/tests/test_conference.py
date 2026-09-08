"""Tests for the conference addon: add, import_file, register_submission, list, status."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from research_ops.conference import (
    add_conference,
    conference_status,
    import_file,
    list_conferences,
    register_submission,
)
from research_ops.config import ProjectPaths
from research_ops.errors import ResearchOpsError, SafetyError


def make_paths(root: Path) -> ProjectPaths:
    paths = ProjectPaths(root)
    paths.workspace.mkdir()
    return paths


class AddConferenceTests(unittest.TestCase):
    def test_preview_creates_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            result = add_conference("ICSOB 2026", paths, url="https://example.test/", apply=False)
            self.assertEqual(result.status, "preview")
            self.assertEqual(result.conf_id, "icsob2026")
            self.assertFalse(paths.conferences.exists())

    def test_apply_creates_structure(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            # Mock fetch to avoid network call
            with patch("research_ops.conference.fetch_landing_page") as mock_fetch:
                mock_fetch.return_value = type(
                    "R", (), {"files": ["WORKSPACE/conferencias/icsob2026/lp/index.html"]}
                )()
                result = add_conference(
                    "ICSOB 2026", paths, url="https://example.test/", apply=True
                )
            self.assertEqual(result.status, "completed")
            conf_dir = paths.conferences / "icsob2026"
            self.assertTrue(conf_dir.is_dir())
            self.assertTrue((conf_dir / "submissoes").is_dir())
            self.assertTrue((conf_dir / "reviews").is_dir())
            self.assertTrue((conf_dir / "metadata.json").is_file())
            meta = json.loads((conf_dir / "metadata.json").read_text())
            self.assertEqual(meta["name"], "ICSOB 2026")
            self.assertEqual(meta["url"], "https://example.test/")

    def test_duplicate_add_raises(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            paths.conferences.mkdir()
            (paths.conferences / "icsob2026").mkdir()
            with self.assertRaises(ResearchOpsError):
                add_conference("ICSOB 2026", paths, apply=True)

    def test_slugify_handles_special_chars(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            result = add_conference("ICSOB 2026", paths, apply=False)
            self.assertEqual(result.conf_id, "icsob2026")


class ImportFileTests(unittest.TestCase):
    def _make_conference(self, paths: ProjectPaths) -> None:
        conf_dir = paths.conferences / "icsob2026"
        conf_dir.mkdir(parents=True)
        (conf_dir / "submissoes").mkdir()
        (conf_dir / "reviews").mkdir()

    def test_import_call_pdf_preview(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            self._make_conference(paths)
            src = Path(temp) / "call.pdf"
            src.write_bytes(b"%PDF-test")
            result = import_file("icsob2026", src, "call", paths, apply=False)
            self.assertEqual(result.status, "preview")
            self.assertFalse((paths.conferences / "icsob2026" / "call.pdf").exists())

    def test_import_call_pdf_apply(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            self._make_conference(paths)
            src = Path(temp) / "call.pdf"
            src.write_bytes(b"%PDF-test")
            result = import_file("icsob2026", src, "call", paths, apply=True)
            self.assertEqual(result.status, "completed")
            dest = paths.conferences / "icsob2026" / "call.pdf"
            self.assertTrue(dest.exists())
            self.assertEqual(dest.read_bytes(), b"%PDF-test")

    def test_import_review_requires_submission(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            self._make_conference(paths)
            src = Path(temp) / "review.pdf"
            src.write_bytes(b"%PDF-review")
            with self.assertRaises(ResearchOpsError):
                import_file("icsob2026", src, "review", paths, apply=True)

    def test_import_review_is_append_only_with_date_suffix(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            self._make_conference(paths)
            src = Path(temp) / "review.pdf"
            src.write_bytes(b"%PDF-review")
            result = import_file(
                "icsob2026", src, "review", paths,
                submission="Emergence of Product Ops", apply=True
            )
            dest = Path(result.files[0])
            self.assertTrue(dest.name.startswith("review_emergenceofproductops_"))
            self.assertTrue(dest.name.endswith(".pdf"))

    def test_import_existing_call_raises_safety_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            self._make_conference(paths)
            src = Path(temp) / "call.pdf"
            src.write_bytes(b"%PDF-test")
            import_file("icsob2026", src, "call", paths, apply=True)
            src2 = Path(temp) / "call2.pdf"
            src2.write_bytes(b"%PDF-test2")
            with self.assertRaises(SafetyError):
                import_file("icsob2026", src2, "call", paths, apply=True)

    def test_import_nonexistent_conference_raises(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            src = Path(temp) / "call.pdf"
            src.write_bytes(b"%PDF")
            with self.assertRaises(ResearchOpsError):
                import_file("nonexistent", src, "call", paths, apply=True)

    def test_import_nonexistent_file_raises(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            self._make_conference(paths)
            with self.assertRaises(ResearchOpsError):
                import_file(
                    "icsob2026", Path("/does/not/exist.pdf"), "call", paths, apply=True
                )


class RegisterSubmissionTests(unittest.TestCase):
    def _make_conference(self, paths: ProjectPaths) -> None:
        conf_dir = paths.conferences / "icsob2026"
        conf_dir.mkdir(parents=True)
        (conf_dir / "submissoes").mkdir()
        (conf_dir / "reviews").mkdir()

    def test_preview_creates_no_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            self._make_conference(paths)
            result = register_submission(
                "icsob2026", "Emergence of Product Ops", paths,
                submission_type="poster", status="submitted", apply=False,
            )
            self.assertEqual(result.status, "preview")
            submission_file = (
                paths.conferences / "icsob2026" / "submissoes" / "emergenceofproductops.md"
            )
            self.assertFalse(submission_file.exists())

    def test_apply_writes_submission_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            self._make_conference(paths)
            result = register_submission(
                "icsob2026", "Emergence of Product Ops", paths,
                submission_type="poster", status="submitted", apply=True,
            )
            self.assertEqual(result.status, "completed")
            sub_path = paths.conferences / "icsob2026" / "submissoes" / "emergenceofproductops.md"
            self.assertTrue(sub_path.exists())
            content = sub_path.read_text()
            self.assertIn("poster", content)
            self.assertIn("submitted", content)

    def test_invalid_status_raises(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            self._make_conference(paths)
            with self.assertRaises(ResearchOpsError):
                register_submission("icsob2026", "Title", paths, status="invalid", apply=True)


class ListAndStatusTests(unittest.TestCase):
    def test_list_empty_when_no_conferences(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            self.assertEqual(list_conferences(paths), [])

    def test_list_returns_conferences_with_counts(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            conf_dir = paths.conferences / "icsob2026"
            conf_dir.mkdir(parents=True)
            (conf_dir / "metadata.json").write_text(
                json.dumps({"id": "icsob2026", "name": "ICSOB 2026", "url": "https://test/"}),
                encoding="utf-8",
            )
            (conf_dir / "submissoes").mkdir()
            (conf_dir / "submissoes" / "poster.md").write_text("# Poster\n", encoding="utf-8")
            (conf_dir / "reviews").mkdir()
            result = list_conferences(paths)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["name"], "ICSOB 2026")
            self.assertEqual(result[0]["submissions"], 1)
            self.assertEqual(result[0]["reviews"], 0)

    def test_status_reports_all_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            conf_dir = paths.conferences / "icsob2026"
            conf_dir.mkdir(parents=True)
            (conf_dir / "metadata.json").write_text(
                json.dumps({"id": "icsob2026", "name": "ICSOB 2026", "url": "https://test/"}),
                encoding="utf-8",
            )
            (conf_dir / "submissoes").mkdir()
            (conf_dir / "submissoes" / "poster.md").write_text(
                "# Poster\n- **Status:** submitted\n", encoding="utf-8"
            )
            (conf_dir / "reviews").mkdir()
            (conf_dir / "call.md").write_text("# Call\n", encoding="utf-8")
            status = conference_status("icsob2026", paths)
            self.assertEqual(status["name"], "ICSOB 2026")
            self.assertTrue(status["files"]["call.md"])
            self.assertFalse(status["files"]["call.pdf"])
            self.assertEqual(status["submissions"][0]["status"], "submitted")


if __name__ == "__main__":
    unittest.main()
