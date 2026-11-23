"""Tests for optional local transcription powered by faster-whisper."""

from __future__ import annotations

import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from research_ops.config import ProjectPaths
from research_ops.errors import ConfigurationError, SafetyError
from research_ops.transcript_formats import extract_txt
from research_ops.transcript_whisper import transcribe_media


class _FakeSegment:
    def __init__(self, start: float, end: float, text: str) -> None:
        self.start = start
        self.end = end
        self.text = text


class _FakeInfo:
    def __init__(self, language: str = "pt", duration: float = 12.5) -> None:
        self.language = language
        self.duration = duration


class _FakeWhisperModel:
    def __init__(self, model_size: str, *, device: str, compute_type: str) -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type

    def transcribe(
        self, path: str, *, language: str | None = None, vad_filter: bool = True
    ) -> tuple[list[_FakeSegment], _FakeInfo]:
        return (
            [
                _FakeSegment(0.0, 2.5, " Olá, tudo bem? "),
                _FakeSegment(2.5, 6.0, "Vamos começar a entrevista."),
            ],
            _FakeInfo(language=language or "pt", duration=6.0),
        )


def _fake_module() -> types.SimpleNamespace:
    return types.SimpleNamespace(WhisperModel=_FakeWhisperModel)


class TranscriptWhisperTests(unittest.TestCase):
    def _make_audio(self, root: Path, name: str = "01 - Entrevista.mp3") -> tuple[ProjectPaths, Path]:
        paths = ProjectPaths(root)
        originais = paths.transcripts / "originais"
        originais.mkdir(parents=True)
        audio = originais / name
        audio.write_bytes(b"ID3fake-audio-bytes")
        return paths, audio

    def test_missing_faster_whisper_raises_actionable_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths, audio = self._make_audio(Path(temp))
            with (
                patch("research_ops.transcript_whisper.importlib.import_module", side_effect=ImportError),
                self.assertRaises(ConfigurationError) as ctx,
            ):
                transcribe_media(audio, paths, apply=False)
            self.assertIn("whisper", str(ctx.exception))

    def test_preview_validates_without_running_inference(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths, audio = self._make_audio(Path(temp))
            with patch(
                "research_ops.transcript_whisper._load_faster_whisper",
                return_value=_fake_module(),
            ):
                result = transcribe_media(
                    audio, paths, model="small", formats=("json", "txt"), apply=False
                )
            self.assertEqual(result.status, "preview")
            self.assertEqual(result.engine, "faster-whisper")
            self.assertEqual(result.model, "small")
            self.assertTrue(result.vad_filter)
            self.assertIn("json", result.outputs)
            self.assertIn("txt", result.outputs)
            self.assertFalse(Path(result.outputs["json"]).exists())

    def test_apply_writes_segments_json_compatible_with_extract_txt(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths, audio = self._make_audio(Path(temp))
            with patch(
                "research_ops.transcript_whisper._load_faster_whisper",
                return_value=_fake_module(),
            ):
                result = transcribe_media(
                    audio,
                    paths,
                    model="small",
                    language="pt",
                    formats=("json", "txt", "vtt"),
                    apply=True,
                )
            self.assertEqual(result.status, "completed")
            self.assertEqual(result.segment_count, 2)
            self.assertEqual(result.language, "pt")

            json_path = Path(result.outputs["json"])
            txt_path = Path(result.outputs["txt"])
            vtt_path = Path(result.outputs["vtt"])
            self.assertTrue(json_path.is_file())
            self.assertTrue(txt_path.is_file())
            self.assertTrue(vtt_path.is_file())

            # Output JSON must be directly consumable by transcript_formats.extract_txt
            extracted = extract_txt(json_path.read_bytes(), ".json")
            self.assertIn("[00:00:00.000 --> 00:00:02.500] Olá, tudo bem?", extracted)
            self.assertIn("WEBVTT", vtt_path.read_text(encoding="utf-8"))

            # Never include transcript content in JSON result summary
            summary = result.to_json()
            self.assertNotIn("olá, tudo bem", summary.lower())
            self.assertNotIn("vamos começar", summary.lower())

    def test_overwrite_and_workspace_boundary_guards(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths, audio = self._make_audio(Path(temp))
            existing = paths.transcripts / "originais" / "01 - Entrevista.json"
            existing.write_text("{}", encoding="utf-8")

            with (
                patch(
                    "research_ops.transcript_whisper._load_faster_whisper",
                    return_value=_fake_module(),
                ),
                self.assertRaises(SafetyError),
            ):
                transcribe_media(audio, paths, apply=False)

            with (
                patch(
                    "research_ops.transcript_whisper._load_faster_whisper",
                    return_value=_fake_module(),
                ),
                self.assertRaises(SafetyError),
            ):
                transcribe_media(
                    audio, paths, output_dir=Path(temp) / "outside", overwrite=True, apply=False
                )


if __name__ == "__main__":
    unittest.main()
