from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from research_ops.config import ProjectPaths
from research_ops.errors import ConfigurationError, SafetyError
from research_ops.transcript import _Sanitizer, sanitize_transcript
from research_ops.transcript_formats import extract_txt


class TranscriptFormatTests(unittest.TestCase):
    def test_txt_preserves_language_and_paragraphs(self):
        self.assertEqual(
            extract_txt(b"\xef\xbb\xbfEnglish.  \r\n\r\nPortuguese.\r\n", ".txt"),
            "English.\n\nPortuguese.\n",
        )

    def test_html_decodes_entities_and_omits_metadata(self):
        source = b"<head><title>Private</title></head><p>Ana <b>Souza</b> &amp; B.</p>"
        self.assertEqual(extract_txt(source, ".html"), "Ana Souza & B.\n")

    def test_subtitles_preserve_cue_times_and_voice(self):
        source = b"WEBVTT\r\n\r\n00:00:01.000 --> 00:00:02.000\r\n<v Ana>Hello\r\n"
        text = extract_txt(source, ".vtt")
        self.assertIn("00:00:01.000 --> 00:00:02.000", text)
        self.assertIn("<v Ana>Hello", text)
        self.assertNotIn("\r", text)
        self.assertIn("00:00:01,000", extract_txt(b"1\n00:00:01,000 --> 00:00:02,000\nOi", ".srt"))

    def test_json_keeps_each_segment_and_omits_processing_metadata(self):
        source = json.dumps(
            {
                "segments": [
                    {"start": 1.25, "end": 2, "text": "Hello.", "speaker": "S01", "tokens": [123]},
                    {"start": 2, "end": 3.123, "text": "Oi."},
                ],
                "private_metadata": "not speech",
            }
        ).encode()
        self.assertEqual(
            extract_txt(source, ".json"),
            "[00:00:01.250 --> 00:00:02.000] S01: Hello.\n\n[00:00:02.000 --> 00:00:03.123] Oi.\n",
        )

    def test_invalid_content_fails_without_echoing_it(self):
        for raw, suffix in [
            (b"\x00", ".txt"),
            (b"\xff", ".txt"),
            (b"", ".txt"),
            (b'{"secret":', ".json"),
            (b"{}", ".json"),
        ]:
            with self.subTest(suffix=suffix, raw=raw), self.assertRaises(ConfigurationError):
                extract_txt(raw, suffix)
        for segment in [
            {"start": 2, "end": 1, "text": "x"},
            {"start": True, "end": 1, "text": "x"},
            {"start": 1, "end": float("nan"), "text": "x"},
            {"start": 1, "end": 2, "text": None},
            {"start": 1, "end": 2, "text": "x", "speaker": []},
        ]:
            with self.subTest(segment=segment), self.assertRaises(ConfigurationError):
                extract_txt(json.dumps({"segments": [segment]}).encode(), ".json")

    def test_pdf_extraction_and_missing_text(self):
        module = Mock()
        with patch.dict("sys.modules", {"pypdf": module}):
            reader = module.PdfReader
            page = Mock()
            page.extract_text.return_value = "Hello."
            reader.return_value.pages = [page]
            self.assertEqual(extract_txt(b"pdf", ".pdf"), "[PAGE 1]\nHello.\n")
            page.extract_text.return_value = ""
            with self.assertRaises(ConfigurationError):
                extract_txt(b"pdf", ".pdf")

    def test_rules_do_not_cascade_or_replace_substrings(self):
        sanitizer = _Sanitizer({"Ana": "[Pessoa]", "Pessoa": "[Outro]"}, redact_dates=False)
        self.assertEqual(
            sanitizer.sanitize("Ana e Anabela e Pessoa."), "[Pessoa] e Anabela e [Outro]."
        )

    def test_txt_speakers_do_not_claim_study_participant_ids(self):
        sanitizer = _Sanitizer({}, redact_dates=False, speaker_prefix="FALANTE_")
        self.assertEqual(sanitizer.sanitize("Speaker 0: Hi."), "[FALANTE_01]: Hi.")

    def test_preview_then_apply_requires_names_and_preserves_source(self):
        with tempfile.TemporaryDirectory() as temp:
            paths = ProjectPaths(Path(temp))
            paths.workspace.mkdir()
            source = paths.workspace / "private-name.html"
            original = b"<p>Ana <b>Souza</b>: Hello.</p>"
            source.write_bytes(original)
            result = sanitize_transcript(source, paths, output_format="txt", apply=False)
            self.assertFalse(Path(result.output).exists())
            self.assertNotIn("private-name", result.to_json())
            self.assertEqual(result.review_flags["regras_de_nomes_ausentes"], 1)
            with self.assertRaises(ConfigurationError):
                sanitize_transcript(source, paths, output_format="txt", apply=True)
            rules = paths.workspace / "rules.json"
            rules.write_text(
                json.dumps({"schema_version": 1, "literals": {"Ana Souza": "[PARTICIPANTE]"}})
            )
            result = sanitize_transcript(
                source, paths, output_format="txt", rules=rules, apply=True
            )
            self.assertEqual(Path(result.output).read_text(), "[PARTICIPANTE]: Hello.\n")
            self.assertEqual(source.read_bytes(), original)
            with self.assertRaises(SafetyError):
                sanitize_transcript(source, paths, output_format="txt", rules=rules, apply=False)
            with self.assertRaises(SafetyError):
                sanitize_transcript(
                    source,
                    paths,
                    output_format="txt",
                    rules=rules,
                    output=paths.transcripts / "originais" / "new.txt",
                    apply=True,
                )


if __name__ == "__main__":
    unittest.main()
