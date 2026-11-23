from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from research_ops.config import ProjectPaths
from research_ops.errors import ConfigurationError, SafetyError
from research_ops.transcript_batch import organize_transcripts


class TranscriptBatchTests(unittest.TestCase):
    def setup_corpus(self, root: Path) -> ProjectPaths:
        paths = ProjectPaths(root)
        originals = paths.transcripts / "originais"
        originals.mkdir(parents=True)
        (paths.transcripts / "mapeamento_participantes.json").write_text(
            json.dumps({"00": "P1", "07": "P7"}), encoding="utf-8"
        )
        (originals / "00 - Ana Souza.txt").write_text(
            "Ana Souza: Oi, Bruno.\r\nBruno: Oi, Ana.\r\n", encoding="utf-8"
        )
        folder = originals / "07 - João Silva"
        folder.mkdir()
        (folder / "segments.json").write_text(
            json.dumps(
                {
                    "segments": [
                        {
                            "start": 0,
                            "end": 1,
                            "text": "Joao Silva conversou com Ana.",
                            "speaker": "S00",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        (folder / "alternate.txt").write_text("Alternate version", encoding="utf-8")
        media = originals / "media"
        media.mkdir()
        (media / "00 - Ana Souza.mp4").write_bytes(b"unchanged media")
        return paths

    def snapshot(self, paths):
        return {
            str(p): p.read_bytes()
            for p in (paths.transcripts / "originais").rglob("*")
            if p.is_file()
        }

    def test_preview_is_private_and_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            paths = self.setup_corpus(Path(temp))
            before = self.snapshot(paths)
            report = organize_transcripts(paths, interviewer="Bruno Lima", apply=False)
            self.assertEqual(report["status"], "preview")
            self.assertEqual([r["participant"] for r in report["items"]], ["P1", "P7"])
            for name in ("Ana", "Souza", "Bruno", "João", "Silva"):
                self.assertNotIn(name, json.dumps(report))
            self.assertEqual(before, self.snapshot(paths))
            self.assertFalse(paths.sanitized_transcripts.exists())
            self.assertFalse(paths.state.exists())
            self.assertFalse((paths.transcripts / "regras_anonimizacao.json").exists())

    def test_apply_preserves_all_originals_and_records_hashes(self):
        with tempfile.TemporaryDirectory() as temp:
            paths = self.setup_corpus(Path(temp))
            before = self.snapshot(paths)
            report = organize_transcripts(paths, interviewer="Bruno Lima", apply=True)
            self.assertEqual(report["status"], "completed")
            self.assertEqual(before, self.snapshot(paths))
            output = paths.sanitized_transcripts / "pendentes"
            self.assertEqual(
                (output / "P1.txt").read_text(),
                "[P1]: Oi, [ENTREVISTADOR].\n[ENTREVISTADOR]: Oi, [P1].\n",
            )
            self.assertIn("[P7] conversou com [P1].", (output / "P7.txt").read_text())
            self.assertEqual(len(report["items"][0]["output_sha256"]), 64)
            self.assertTrue((output / "relatorio_processamento.json").is_file())
            with self.assertRaises(SafetyError):
                organize_transcripts(paths, apply=True)

    def test_preflight_checks_all_targets_before_writing(self):
        with tempfile.TemporaryDirectory() as temp:
            paths = self.setup_corpus(Path(temp))
            output = paths.sanitized_transcripts / "pendentes"
            output.mkdir(parents=True)
            (output / "P7.txt").write_text("user-owned", encoding="utf-8")
            with self.assertRaises(SafetyError):
                organize_transcripts(paths, apply=True)
            self.assertFalse((output / "P1.txt").exists())
            self.assertEqual((output / "P7.txt").read_text(), "user-owned")
            self.assertFalse((paths.transcripts / "regras_anonimizacao.json").exists())

    def test_ambiguous_sources_stop_without_writes(self):
        with tempfile.TemporaryDirectory() as temp:
            paths = self.setup_corpus(Path(temp))
            folder = paths.transcripts / "originais" / "07 - João Silva"
            (folder / "another.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(ConfigurationError):
                organize_transcripts(paths, apply=True)
            self.assertFalse(paths.sanitized_transcripts.exists())

    def test_existing_private_rules_are_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            paths = self.setup_corpus(Path(temp))
            private = paths.transcripts / "regras_anonimizacao.json"
            content = json.dumps({"schema_version": 1, "literals": {"Oi": "Olá"}})
            private.write_text(content, encoding="utf-8")
            organize_transcripts(paths, apply=True)
            self.assertEqual(private.read_text(), content)
            self.assertIn("Olá", (paths.sanitized_transcripts / "pendentes" / "P1.txt").read_text())


if __name__ == "__main__":
    unittest.main()
