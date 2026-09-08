from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from research_ops.config import ProjectPaths
from research_ops.errors import ResearchOpsError, SafetyError
from research_ops.overleaf import SYNC_STRATEGY, OverleafService


def run_git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=True,
        text=True,
    )
    return result.stdout.strip()


def make_repository(base: Path) -> tuple[ProjectPaths, Path, Path]:
    root = base / "project"
    root.mkdir()
    paths = ProjectPaths(root)
    paths.latex.mkdir(parents=True)
    (paths.latex / "prodops.tex").write_text(
        "\\documentclass{article}\\begin{document}LOCAL\\end{document}\n",
        encoding="utf-8",
    )
    paths.diary.write_text("initial diary\n", encoding="utf-8")
    (root / ".gitignore").write_text("SYSTEM/.state/\n", encoding="utf-8")
    run_git(root, "init", "--initial-branch=main")
    run_git(root, "config", "user.email", "test@example.org")
    run_git(root, "config", "user.name", "Test")
    run_git(root, "add", ".")
    run_git(root, "commit", "-m", "initial")

    remote = base / "overleaf.git"
    remote.mkdir()
    run_git(remote, "init", "--bare", "--initial-branch=main")

    seed = base / "overleaf-seed"
    seed.mkdir()
    run_git(seed, "init", "--initial-branch=main")
    run_git(seed, "config", "user.email", "test@example.org")
    run_git(seed, "config", "user.name", "Test")
    (seed / "prodops.tex").write_text(
        "\\documentclass{article}\\begin{document}REMOTE\\end{document}\n",
        encoding="utf-8",
    )
    (seed / "remote-only.txt").write_text("remote\n", encoding="utf-8")
    run_git(seed, "add", ".")
    run_git(seed, "commit", "-m", "remote initial")
    run_git(seed, "remote", "add", "origin", str(remote))
    run_git(seed, "push", "-u", "origin", "main")

    run_git(root, "remote", "add", "overleaf", str(remote))
    return paths, remote, seed


class OverleafTests(unittest.TestCase):
    def test_compile_runs_from_latex_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = ProjectPaths(Path(temp))
            paths.latex.mkdir(parents=True)
            (paths.latex / "prodops.tex").write_text("test", encoding="utf-8")
            calls: list[tuple[list[str], str]] = []

            def runner(command, **kwargs):
                calls.append((list(command), kwargs["cwd"]))
                return subprocess.CompletedProcess(command, 0, "", "")

            service = OverleafService(paths, runner=runner)
            with patch(
                "research_ops.overleaf.shutil.which", return_value="/bin/latexmk"
            ):
                service._compile_directory(paths.latex)

            command, cwd = calls[-1]
            self.assertEqual(command[-1], "prodops.tex")
            self.assertEqual(cwd, str(paths.latex))

    def test_status_ignores_changes_outside_latex_and_pull_preview(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths, _remote, _seed = make_repository(Path(temp))
            paths.diary.write_text("outside change\n", encoding="utf-8")
            service = OverleafService(paths)

            status = service.status()
            self.assertTrue(status.repository)
            self.assertTrue(status.remote)
            self.assertTrue(status.clean)
            preview = service.pull(apply=False)
            self.assertIn("diretório temporário", preview)
            self.assertIn("somente WORKSPACE/latex", preview)
            self.assertNotIn("subtree", preview)
            self.assertFalse(paths.state.exists())

            (paths.latex / "prodops.tex").write_text("dirty", encoding="utf-8")
            with self.assertRaises(SafetyError):
                service.pull(apply=False)

    def test_pull_replaces_only_latex_and_records_remote_head(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths, remote, _seed = make_repository(Path(temp))
            paths.diary.write_text("preserve this change\n", encoding="utf-8")
            head_before = run_git(paths.root, "rev-parse", "HEAD")
            service = OverleafService(paths)

            with patch.object(service, "_compile_directory"):
                message = service.pull(apply=True)

            self.assertIn("Pull concluído", message)
            self.assertIn("REMOTE", (paths.latex / "prodops.tex").read_text())
            self.assertTrue((paths.latex / "remote-only.txt").is_file())
            self.assertEqual(paths.diary.read_text(), "preserve this change\n")
            self.assertEqual(run_git(paths.root, "rev-parse", "HEAD"), head_before)
            state = json.loads(service.state_path.read_text(encoding="utf-8"))
            self.assertEqual(state["strategy"], SYNC_STRATEGY)
            self.assertEqual(state["remote_head"], run_git(remote, "rev-parse", "main"))

    def test_push_requires_recent_isolated_pull(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths, remote, _seed = make_repository(Path(temp))
            service = OverleafService(paths)
            with self.assertRaises(SafetyError):
                service.push(apply=False)

            paths.state.mkdir(parents=True)
            service.state_path.write_text(
                json.dumps(
                    {
                        "strategy": SYNC_STRATEGY,
                        "pulled_at": datetime.now(timezone.utc).isoformat(),
                        "remote": "overleaf",
                        "branch": "main",
                        "prefix": "WORKSPACE/latex",
                        "remote_head": run_git(remote, "rev-parse", "main"),
                    }
                ),
                encoding="utf-8",
            )
            preview = service.push(apply=False)
            self.assertIn("diretório temporário", preview)
            self.assertNotIn("subtree", preview)

    def test_push_updates_overleaf_without_mutating_root_history(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            paths, remote, _seed = make_repository(base)
            service = OverleafService(paths)
            with patch.object(service, "_compile_directory"):
                service.pull(apply=True)

            run_git(paths.root, "add", "WORKSPACE/latex")
            run_git(paths.root, "commit", "-m", "record pull")
            (paths.latex / "prodops.tex").write_text(
                "\\documentclass{article}\\begin{document}LOCAL NEW\\end{document}\n",
                encoding="utf-8",
            )
            run_git(paths.root, "add", "WORKSPACE/latex/prodops.tex")
            run_git(paths.root, "commit", "-m", "local research")
            root_head = run_git(paths.root, "rev-parse", "HEAD")

            with patch.object(service, "_compile_directory"):
                message = service.push(apply=True)

            self.assertIn("Push concluído", message)
            self.assertEqual(run_git(paths.root, "rev-parse", "HEAD"), root_head)
            verification = base / "verification"
            run_git(base, "clone", str(remote), str(verification))
            self.assertIn("LOCAL NEW", (verification / "prodops.tex").read_text())
            self.assertTrue((verification / "remote-only.txt").is_file())
            state = json.loads(service.state_path.read_text(encoding="utf-8"))
            self.assertEqual(state["remote_head"], run_git(remote, "rev-parse", "main"))

    def test_remote_change_after_pull_blocks_push(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths, _remote, seed = make_repository(Path(temp))
            service = OverleafService(paths)
            with patch.object(service, "_compile_directory"):
                service.pull(apply=True)

            run_git(paths.root, "add", "WORKSPACE/latex")
            run_git(paths.root, "commit", "-m", "record pull")
            (seed / "collaborator.txt").write_text("new remote work\n", encoding="utf-8")
            run_git(seed, "add", ".")
            run_git(seed, "commit", "-m", "collaborator change")
            run_git(seed, "push", "origin", "main")

            with (
                patch.object(service, "_compile_directory"),
                self.assertRaisesRegex(SafetyError, "mudou desde o último pull"),
            ):
                service.push(apply=True)

    def test_compile_failure_blocks_push_before_clone(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths, remote, _seed = make_repository(Path(temp))
            service = OverleafService(paths)
            paths.state.mkdir(parents=True)
            service.state_path.write_text(
                json.dumps(
                    {
                        "strategy": SYNC_STRATEGY,
                        "pulled_at": datetime.now(timezone.utc).isoformat(),
                        "remote": "overleaf",
                        "branch": "main",
                        "prefix": "WORKSPACE/latex",
                        "remote_head": run_git(remote, "rev-parse", "main"),
                    }
                ),
                encoding="utf-8",
            )

            with (
                patch.object(
                    service,
                    "_compile_directory",
                    side_effect=ResearchOpsError("compilação LaTeX falhou"),
                ),
                patch.object(service, "_clone_remote") as clone,
                self.assertRaisesRegex(ResearchOpsError, "compilação LaTeX falhou"),
            ):
                service.push(apply=True)
            clone.assert_not_called()


if __name__ == "__main__":
    unittest.main()
