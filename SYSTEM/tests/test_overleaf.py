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
from research_ops.overleaf import OverleafService


def run_git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=True,
        text=True,
    )


def make_repository(root: Path) -> ProjectPaths:
    paths = ProjectPaths(root)
    paths.latex.mkdir(parents=True)
    (paths.latex / "main.tex").write_text(
        "\\documentclass{article}\\begin{document}OK\\end{document}\n",
        encoding="utf-8",
    )
    (root / ".gitignore").write_text("SYSTEM/.state/\n", encoding="utf-8")
    run_git(root, "init")
    run_git(root, "config", "user.email", "test@example.org")
    run_git(root, "config", "user.name", "Test")
    run_git(root, "add", ".")
    run_git(root, "commit", "-m", "initial")
    remote = root.parent / f"{root.name}-overleaf.git"
    run_git(root, "remote", "add", "overleaf", str(remote))
    return paths


class OverleafTests(unittest.TestCase):
    def test_status_dirty_tree_and_pull_preview(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            paths = make_repository(root)
            service = OverleafService(paths)
            status = service.status()
            self.assertTrue(status.repository)
            self.assertTrue(status.remote)
            self.assertTrue(status.clean)
            preview = service.pull(apply=False)
            self.assertIn("git subtree pull", preview)
            self.assertFalse(paths.state.exists())

            (paths.latex / "main.tex").write_text("dirty", encoding="utf-8")
            with self.assertRaises(SafetyError):
                service.pull(apply=False)

    def test_push_requires_recent_pull(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_repository(Path(temp))
            service = OverleafService(paths)
            with self.assertRaises(SafetyError):
                service.push(apply=False)
            paths.state.mkdir(parents=True)
            service.state_path.write_text(
                json.dumps(
                    {
                        "pulled_at": datetime.now(timezone.utc).isoformat(),
                        "remote": "overleaf",
                        "branch": "master",
                        "prefix": "WORKSPACE/latex",
                    }
                ),
                encoding="utf-8",
            )
            self.assertIn("git subtree push", service.push(apply=False))

    def test_conflict_stops_without_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = ProjectPaths(Path(temp))
            paths.latex.mkdir(parents=True)
            (paths.latex / "main.tex").write_text("test", encoding="utf-8")
            commands: list[list[str]] = []

            def runner(command, **_kwargs):
                command = list(command)
                commands.append(command)
                if command[:2] == ["git", "rev-parse"]:
                    return subprocess.CompletedProcess(command, 0, "true\n", "")
                if command == ["git", "remote"]:
                    return subprocess.CompletedProcess(command, 0, "overleaf\n", "")
                if command[:2] == ["git", "status"]:
                    return subprocess.CompletedProcess(command, 0, "", "")
                return subprocess.CompletedProcess(command, 1, "CONFLICT (content)", "")

            service = OverleafService(paths, runner=runner)
            with self.assertRaisesRegex(ResearchOpsError, "resolução automática proibida"):
                service.pull(apply=True)
            self.assertFalse(
                any(command[:2] == ["git", "checkout"] for command in commands)
            )
            self.assertFalse(paths.state.exists())

    def test_compile_failure_blocks_push(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = ProjectPaths(Path(temp))
            paths.latex.mkdir(parents=True)
            (paths.latex / "main.tex").write_text("broken", encoding="utf-8")
            paths.state.mkdir(parents=True)
            state = {
                "pulled_at": datetime.now(timezone.utc).isoformat(),
                "remote": "overleaf",
                "branch": "master",
                "prefix": "WORKSPACE/latex",
            }
            (paths.state / "overleaf-pull.json").write_text(
                json.dumps(state), encoding="utf-8"
            )
            commands: list[list[str]] = []

            def runner(command, **_kwargs):
                command = list(command)
                commands.append(command)
                if command[:2] == ["git", "rev-parse"]:
                    return subprocess.CompletedProcess(command, 0, "true\n", "")
                if command == ["git", "remote"]:
                    return subprocess.CompletedProcess(command, 0, "overleaf\n", "")
                if command[:2] == ["git", "status"]:
                    return subprocess.CompletedProcess(command, 0, "", "")
                if command[0] == "latexmk":
                    return subprocess.CompletedProcess(command, 1, "LaTeX Error", "")
                return subprocess.CompletedProcess(command, 0, "", "")

            service = OverleafService(paths, runner=runner)
            with (
                patch(
                    "research_ops.overleaf.shutil.which", return_value="/bin/latexmk"
                ),
                self.assertRaisesRegex(
                    ResearchOpsError, "compilação LaTeX falhou"
                ),
            ):
                service.push(apply=True)
            subtree_pushes = [
                command
                for command in commands
                if command[:3] == ["git", "subtree", "push"]
            ]
            self.assertEqual(subtree_pushes, [])


if __name__ == "__main__":
    unittest.main()
