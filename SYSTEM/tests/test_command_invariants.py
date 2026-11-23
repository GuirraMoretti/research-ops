"""Self-contained invariants preventing CLI, docs, env, version, and privacy drift."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import unittest
from pathlib import Path

from research_ops.cli import build_parser

ROOT = Path(__file__).resolve().parents[2]


def _collect_cli_commands() -> list[str]:
    parser = build_parser()
    discovered: list[str] = []
    for action in parser._actions:
        if not isinstance(action, argparse._SubParsersAction):
            continue
        for cmd_name, cmd_parser in sorted(action.choices.items()):
            nested = [
                sub
                for sub in cmd_parser._actions
                if isinstance(sub, argparse._SubParsersAction)
            ]
            if nested:
                for sub_action in nested:
                    for sub_name in sorted(sub_action.choices):
                        discovered.append(f"{cmd_name} {sub_name}")
            else:
                discovered.append(cmd_name)
    return discovered


class CommandAndDocInvariantsTests(unittest.TestCase):
    def test_every_cli_subcommand_is_documented(self) -> None:
        cli_ref = (ROOT / "SYSTEM" / "docs" / "cli-reference.md").read_text(encoding="utf-8")
        commands = _collect_cli_commands()
        self.assertTrue(commands, "parser deve expor subcomandos")
        for command in commands:
            with self.subTest(command=command):
                self.assertIn(
                    f"research.py {command}",
                    cli_ref,
                    f"comando '{command}' ausente em SYSTEM/docs/cli-reference.md",
                )

    def test_addon_env_vars_exist_in_env_example(self) -> None:
        registry = json.loads(
            (ROOT / "SYSTEM" / "addons" / "registry.json").read_text(encoding="utf-8")
        )
        env_example = (ROOT / "SYSTEM" / "examples" / "env.example").read_text(encoding="utf-8")
        declared_keys = {
            line.split("=", 1)[0].strip()
            for line in env_example.splitlines()
            if line.strip() and not line.lstrip().startswith("#") and "=" in line
        }
        for addon in registry["addons"]:
            for key in (*addon.get("required_env", []), *addon.get("optional_env", [])):
                with self.subTest(addon=addon["id"], env_var=key):
                    self.assertIn(
                        key,
                        declared_keys,
                        f"variável '{key}' do addon '{addon['id']}' ausente em env.example",
                    )

    def test_versions_are_synchronized(self) -> None:
        system_version = (ROOT / "SYSTEM" / "VERSION").read_text(encoding="utf-8").strip()
        manifest = json.loads(
            (ROOT / "SYSTEM" / "manifest.json").read_text(encoding="utf-8")
        )
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        match = re.search(r'(?m)^version\s*=\s*"([^"]+)"', pyproject)
        self.assertIsNotNone(match, "campo version ausente em pyproject.toml")
        assert match is not None
        self.assertEqual(manifest["version"], system_version)
        self.assertEqual(match.group(1), system_version)

    def test_gitignore_protects_sensitive_workspace_files(self) -> None:
        gitignore_lines = {
            line.strip()
            for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        }
        required_ignores = {
            "WORKSPACE/.env",
            "WORKSPACE/pdfs/",
            "WORKSPACE/transcricoes/originais/",
            "WORKSPACE/transcricoes/regras_anonimizacao.json",
            "WORKSPACE/transcricoes/mapeamento_participantes.json",
            "WORKSPACE/transcricoes/sanitizadas/pendentes/",
        }
        for pattern in sorted(required_ignores):
            with self.subTest(pattern=pattern):
                self.assertIn(
                    pattern,
                    gitignore_lines,
                    f"regra de privacidade '{pattern}' ausente em .gitignore",
                )

    def test_no_sensitive_files_tracked_in_workspace(self) -> None:
        proc = subprocess.run(
            ["git", "ls-files", "WORKSPACE/"],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            self.skipTest("diretório não é um repositório Git")
        tracked = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
        forbidden_prefixes = (
            "WORKSPACE/.env",
            "WORKSPACE/pdfs/",
            "WORKSPACE/transcricoes/originais/",
            "WORKSPACE/transcricoes/sanitizadas/pendentes/",
        )
        forbidden_exact = {
            "WORKSPACE/transcricoes/regras_anonimizacao.json",
            "WORKSPACE/transcricoes/mapeamento_participantes.json",
        }
        for rel in tracked:
            with self.subTest(tracked_file=rel):
                self.assertNotIn(rel, forbidden_exact)
                self.assertFalse(rel.startswith(forbidden_prefixes))

    def test_claude_md_is_thin_agents_pointer(self) -> None:
        claude_md = ROOT / "CLAUDE.md"
        self.assertTrue(claude_md.is_file(), "CLAUDE.md deve existir como ponteiro para AGENTS.md")
        lines = [line.strip() for line in claude_md.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertIn("@AGENTS.md", lines, "CLAUDE.md deve importar @AGENTS.md")
        self.assertLessEqual(
            len(lines),
            10,
            "CLAUDE.md deve permanecer um ponteiro mínimo sem duplicar regras de AGENTS.md",
        )


if __name__ == "__main__":
    unittest.main()
