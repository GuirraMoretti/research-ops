"""Tests for guided onboarding (init) and deterministic inbox list."""

from __future__ import annotations

import os
import stat
import tempfile
import unittest
from pathlib import Path

from research_ops.cli import main
from research_ops.config import ProjectPaths, query_from_context
from research_ops.inbox import add_discoveries, archive_item, list_inbox_items
from research_ops.onboarding import run_init


class OnboardingTests(unittest.TestCase):
    def _make_workspace(self, root: Path) -> ProjectPaths:
        paths = ProjectPaths(root)
        paths.workspace.mkdir(parents=True)
        paths.context.write_text(
            "# Contexto de Pesquisa: [Tema da Pesquisa]\n\n## Palavras-Chave\n- [Termo 1]\n",
            encoding="utf-8",
        )
        return paths

    def test_init_preview_does_not_write_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = self._make_workspace(Path(temp))
            plan = run_init(
                paths,
                topic="Product Operations",
                keywords=['"Product Operations"'],
                non_interactive=True,
                apply=False,
            )
            self.assertEqual(plan.status, "preview")
            self.assertEqual(plan.context_action, "would_write")
            self.assertEqual(plan.env_action, "would_write")
            self.assertFalse((paths.workspace / ".env").exists())
            self.assertIn("[Tema da Pesquisa]", paths.context.read_text(encoding="utf-8"))

    def test_init_apply_writes_context_env_and_dirs(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = self._make_workspace(Path(temp))
            plan = run_init(
                paths,
                topic="Product Operations",
                objective="Study product ops practices.",
                keywords=['"Product Operations"', "Software Engineering"],
                period="2022 - 2026",
                unpaywall_email="user@example.org",
                enable_overleaf=True,
                whisper_model="medium",
                non_interactive=True,
                apply=True,
            )
            self.assertEqual(plan.status, "completed")
            self.assertEqual(plan.context_action, "write")
            self.assertEqual(plan.env_action, "write")
            context = paths.context.read_text(encoding="utf-8")
            self.assertIn("Product Operations", context)
            self.assertIn("2022 - 2026", context)

            env_path = paths.workspace / ".env"
            self.assertTrue(env_path.is_file())
            env_text = env_path.read_text(encoding="utf-8")
            self.assertIn("OVERLEAF_ENABLED=true", env_text)
            self.assertIn("UNPAYWALL_EMAIL=user@example.org", env_text)
            self.assertIn("WHISPER_MODEL=medium", env_text)
            if os.name != "nt":
                self.assertEqual(stat.S_IMODE(env_path.stat().st_mode), 0o600)

            self.assertTrue((paths.transcripts / "originais").is_dir())
            self.assertTrue(paths.pdfs.is_dir())

    def test_init_preserves_existing_custom_context_and_env(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = ProjectPaths(Path(temp))
            paths.workspace.mkdir(parents=True)
            paths.context.write_text("# Custom Context\n\n## Palavras-Chave\n- Custom\n", encoding="utf-8")
            (paths.workspace / ".env").write_text("UNPAYWALL_EMAIL=keep@example.org\n", encoding="utf-8")
            plan = run_init(paths, topic="Other", non_interactive=True, apply=True)
            self.assertEqual(plan.context_action, "keep_existing")
            self.assertEqual(plan.env_action, "keep_existing")
            self.assertIn("Custom Context", paths.context.read_text(encoding="utf-8"))

    def test_init_new_project_with_conference_and_brief_preview_then_apply(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = self._make_workspace(Path(temp))
            paths.diary.write_text("# Diário\n\n## Notas existentes\n", encoding="utf-8")

            preview = run_init(
                paths,
                conference="ICSOB 2026",
                brief="Exploring how Product Operations impacts continuous delivery.",
                topic="Product Operations & CD",
                keywords=['"Product Operations"', "Continuous Delivery"],
                draft_title="Product Ops in Practice",
                non_interactive=True,
                apply=False,
            )
            self.assertEqual(preview.status, "preview")
            self.assertEqual(preview.conference_id, "icsob2026")
            self.assertEqual(preview.conference_action, "would_create")
            self.assertEqual(preview.draft_submission_action, "would_create")
            self.assertEqual(preview.diary_action, "would_append")
            self.assertFalse((paths.conferences / "icsob2026").exists())
            self.assertNotIn("Product Operations", paths.diary.read_text(encoding="utf-8"))

            applied = run_init(
                paths,
                conference="ICSOB 2026",
                brief="Exploring how Product Operations impacts continuous delivery.",
                topic="Product Operations & CD",
                keywords=['"Product Operations"', "Continuous Delivery"],
                draft_title="Product Ops in Practice",
                non_interactive=True,
                apply=True,
            )
            self.assertEqual(applied.status, "completed")
            self.assertEqual(applied.conference_action, "create")
            self.assertEqual(applied.draft_submission_action, "create")
            self.assertEqual(applied.diary_action, "append")
            self.assertTrue((paths.conferences / "icsob2026" / "metadata.json").is_file())
            self.assertTrue(
                (paths.conferences / "icsob2026" / "submissoes" / "productopsinpractice.md").is_file()
            )

            # Context must include target conference and stay valid for query_from_context()
            context_text = paths.context.read_text(encoding="utf-8")
            self.assertIn("ICSOB 2026", context_text)
            query, exact = query_from_context(paths.context)
            self.assertIn("Product Operations", query)
            self.assertTrue(exact)

            # Diary preserves prior notes and appends brief
            diary_text = paths.diary.read_text(encoding="utf-8")
            self.assertIn("## Notas existentes", diary_text)
            self.assertIn("Exploring how Product Operations impacts continuous delivery.", diary_text)

            # Re-running with existing conference reuses it cleanly
            rerun = run_init(
                paths,
                conference="ICSOB 2026",
                brief="Follow-up note.",
                non_interactive=True,
                apply=True,
            )
            self.assertEqual(rerun.conference_action, "reuse_existing")
            self.assertEqual(rerun.context_action, "keep_existing")


class InboxListTests(unittest.TestCase):
    def test_list_inbox_items_separates_active_and_history(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = ProjectPaths(Path(temp))
            paths.workspace.mkdir(parents=True)
            add_discoveries(
                [
                    {
                        "title": "Active Paper",
                        "year": 2025,
                        "doi": "10.1000/active",
                        "final_score": 4.5,
                        "sources": ["OpenAlex"],
                    },
                    {
                        "title": "Archived Paper",
                        "year": 2024,
                        "doi": "10.1000/archived",
                        "final_score": 3.0,
                        "sources": ["Crossref"],
                    },
                ],
                paths,
                apply=True,
                mode="Contextual",
            )
            archive_item("10.1000/archived", paths, apply=True)

            active_only = list_inbox_items(paths, include_history=False)
            self.assertEqual(active_only["active_count"], 1)
            self.assertEqual(active_only["history_count"], 1)
            self.assertEqual(len(active_only["items"]), 1)
            self.assertEqual(active_only["items"][0]["identifier"], "10.1000/active")

            all_items = list_inbox_items(paths, include_history=True)
            self.assertEqual(len(all_items["items"]), 2)

            # Verify CLI dispatch works end-to-end
            code = main(["inbox", "list", "--json"], root=Path(temp))
            self.assertEqual(code, 0)

    def test_init_cli_non_interactive_json(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "WORKSPACE").mkdir()
            code = main(
                ["init", "--topic", "AI Ops", "--non-interactive", "--json"],
                root=root,
            )
            self.assertEqual(code, 0)
            self.assertFalse((root / "WORKSPACE" / ".env").exists())


if __name__ == "__main__":
    unittest.main()
