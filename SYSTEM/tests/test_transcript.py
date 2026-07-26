from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from research_ops.config import ProjectPaths
from research_ops.errors import SafetyError
from research_ops.transcript import initialize_rules, sanitize_transcript


class TranscriptSanitizationTests(unittest.TestCase):
    def make_paths(self, root: Path) -> ProjectPaths:
        paths = ProjectPaths(root)
        paths.workspace.mkdir()
        return paths

    def write_rules(self, paths: ProjectPaths) -> Path:
        rules = paths.workspace / "rules.json"
        rules.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "literals": {
                        "Ana Souza": "[PESSOA_01]",
                        "Acme Produto Digital": "[EMPRESA_01]",
                    },
                }
            ),
            encoding="utf-8",
        )
        return rules

    def test_preview_detects_without_writing_or_creating_state(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = self.make_paths(Path(temp))
            source = Path(temp) / "entrevista.txt"
            source.write_text(
                "Speaker 0: Ana Souza trabalha na Acme Produto Digital.\n"
                "Speaker 1: Contato ana@example.com em 17/07/2026.\n",
                encoding="utf-8",
            )
            result = sanitize_transcript(
                source,
                paths,
                rules=self.write_rules(paths),
                apply=False,
            )
            self.assertEqual(result.status, "preview")
            self.assertEqual(result.replacements["literal"], 2)
            self.assertEqual(result.replacements["falante"], 2)
            self.assertEqual(result.replacements["email"], 1)
            self.assertEqual(result.review_flags["datas_exatas"], 1)
            self.assertFalse(Path(result.output).exists())
            self.assertFalse(paths.state.exists())

    def test_apply_preserves_original_and_writes_sanitized_copy(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = self.make_paths(Path(temp))
            source = Path(temp) / "entrevista.vtt"
            original = (
                "WEBVTT\n\n00:00:00.000 --> 00:00:02.000\n"
                "Falante 7: Ligue (85) 99999-1234 em 2026-07-17.\n"
            )
            source.write_text(original, encoding="utf-8")
            result = sanitize_transcript(
                source,
                paths,
                redact_dates=True,
                apply=True,
            )
            output = Path(result.output)
            self.assertEqual(source.read_text(encoding="utf-8"), original)
            sanitized = output.read_text(encoding="utf-8")
            self.assertIn("[P01]: Ligue [TELEFONE] em [DATA].", sanitized)
            self.assertIn("00:00:00.000 --> 00:00:02.000", sanitized)
            self.assertNotIn("99999-1234", sanitized)

    def test_html_text_and_attributes_are_sanitized(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = self.make_paths(Path(temp))
            source = Path(temp) / "entrevista.html"
            source.write_text(
                '<!DOCTYPE html><html><body data-owner="Ana Souza" '
                'data-audio="/home/pesquisa/Ana Souza.mp4">'
                "<p>Speaker 0: Ana Souza — ana@example.com</p>"
                "</body></html>",
                encoding="utf-8",
            )
            result = sanitize_transcript(
                source,
                paths,
                rules=self.write_rules(paths),
                apply=True,
            )
            sanitized = Path(result.output).read_text(encoding="utf-8")
            self.assertIn('data-owner="[PESSOA_01]"', sanitized)
            self.assertIn('data-audio="[CAMINHO_LOCAL]"', sanitized)
            self.assertIn("<p>[P01]: [PESSOA_01] — [EMAIL]</p>", sanitized)
            self.assertNotIn("Ana Souza", sanitized)

    def test_output_cannot_escape_workspace_or_overwrite_source(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = self.make_paths(Path(temp))
            source = paths.workspace / "entrevista.txt"
            source.write_text("Speaker 0: teste", encoding="utf-8")
            with self.assertRaisesRegex(SafetyError, "dentro de WORKSPACE"):
                sanitize_transcript(
                    source,
                    paths,
                    output=Path(temp) / "outside.txt",
                    apply=True,
                )
            with self.assertRaisesRegex(SafetyError, "não pode sobrescrever"):
                sanitize_transcript(
                    source,
                    paths,
                    output=source,
                    apply=True,
                )

    def test_rules_template_is_preview_first_and_never_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = self.make_paths(Path(temp))
            preview = initialize_rules(paths, apply=False)
            self.assertIn("Prévia", preview)
            self.assertFalse(paths.transcripts.exists())
            initialize_rules(paths, apply=True)
            destination = paths.transcripts / "regras_anonimizacao.json"
            self.assertTrue(destination.is_file())
            with self.assertRaisesRegex(SafetyError, "já existe"):
                initialize_rules(paths, apply=True)

    def test_existing_sanitized_copy_requires_explicit_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = self.make_paths(Path(temp))
            source = Path(temp) / "entrevista.txt"
            source.write_text("Speaker 0: primeira versão", encoding="utf-8")
            first = sanitize_transcript(source, paths, apply=True)
            destination = Path(first.output)
            source.write_text("Speaker 0: segunda versão", encoding="utf-8")
            with self.assertRaisesRegex(SafetyError, "--overwrite"):
                sanitize_transcript(source, paths, apply=True)
            self.assertIn("primeira versão", destination.read_text(encoding="utf-8"))
            sanitize_transcript(source, paths, overwrite=True, apply=True)
            self.assertIn("segunda versão", destination.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
