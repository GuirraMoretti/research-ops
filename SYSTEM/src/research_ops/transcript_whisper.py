"""Optional local audio/video transcription powered by faster-whisper."""

from __future__ import annotations

import importlib
import json
import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .config import ProjectPaths, load_project_env
from .errors import ConfigurationError, SafetyError
from .storage import locked_atomic_write_text, sha256_file

SUPPORTED_MEDIA_SUFFIXES = {
    ".mp3",
    ".wav",
    ".m4a",
    ".flac",
    ".ogg",
    ".mp4",
    ".mov",
    ".mkv",
    ".webm",
}
SUPPORTED_OUTPUT_FORMATS = {"json", "txt", "vtt"}
VALID_DEVICES = {"auto", "cpu", "cuda"}


@dataclass(frozen=True)
class TranscriptionResult:
    status: str
    engine: str
    model: str
    device: str
    compute_type: str
    vad_filter: bool
    input: str
    source_sha256: str
    outputs: dict[str, str]
    output_sha256: dict[str, str]
    language: str | None
    duration_seconds: float | None
    segment_count: int | None

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=2, sort_keys=True)


def _format_vtt_time(seconds: float) -> str:
    if not math.isfinite(seconds) or seconds < 0:
        seconds = 0.0
    ms_total = round(seconds * 1000)
    sec_total, ms = divmod(ms_total, 1000)
    minutes, sec = divmod(sec_total, 60)
    hours, minute = divmod(minutes, 60)
    return f"{hours:02d}:{minute:02d}:{sec:02d}.{ms:03d}"


def _segments_to_vtt(segments: Sequence[dict[str, Any]]) -> str:
    lines = ["WEBVTT", ""]
    for segment in segments:
        start = _format_vtt_time(float(segment["start"]))
        end = _format_vtt_time(float(segment["end"]))
        text = str(segment["text"]).strip()
        lines.append(f"{start} --> {end}")
        lines.append(text)
        lines.append("")
    return "\n".join(lines)


def _segments_to_txt(segments: Sequence[dict[str, Any]]) -> str:
    lines = []
    for segment in segments:
        start = _format_vtt_time(float(segment["start"]))
        end = _format_vtt_time(float(segment["end"]))
        text = str(segment["text"]).strip()
        lines.append(f"[{start} --> {end}] {text}")
    return "\n\n".join(lines) + ("\n" if lines else "")


def _load_faster_whisper() -> Any:
    try:
        return importlib.import_module("faster_whisper")
    except ImportError as exc:
        raise ConfigurationError(
            "faster-whisper não instalado; instale o extra opcional com "
            "'pip install -e \".[whisper]\"' ou 'uv sync --extra whisper'"
        ) from exc


def _resolve_output_dir(output_dir: Path | None, paths: ProjectPaths) -> Path:
    target = (output_dir or (paths.transcripts / "originais")).resolve()
    workspace = paths.workspace.resolve()
    if not target.is_relative_to(workspace):
        raise SafetyError("a saída da transcrição deve permanecer dentro de WORKSPACE/")
    return target


def transcribe_media(
    source: Path,
    paths: ProjectPaths,
    *,
    model: str | None = None,
    language: str | None = None,
    device: str | None = None,
    compute_type: str = "default",
    vad_filter: bool = True,
    formats: Sequence[str] = ("json",),
    output_dir: Path | None = None,
    overwrite: bool = False,
    apply: bool = False,
) -> TranscriptionResult:
    """Transcribe local audio/video into WORKSPACE/transcricoes/originais/."""
    source = source.resolve()
    if not source.is_file():
        raise ConfigurationError(f"arquivo de mídia não encontrado: {source}")
    if source.suffix.lower() not in SUPPORTED_MEDIA_SUFFIXES:
        supported = ", ".join(sorted(SUPPORTED_MEDIA_SUFFIXES))
        raise ConfigurationError(f"formato de mídia não suportado; use {supported}")

    env = load_project_env(paths)
    chosen_model = (model or env.get("WHISPER_MODEL", "").strip() or "small").strip()
    chosen_language = (language or env.get("WHISPER_LANGUAGE", "").strip() or None)
    chosen_device = (device or env.get("WHISPER_DEVICE", "").strip() or "auto").strip().lower()
    if chosen_device not in VALID_DEVICES:
        raise ConfigurationError("device inválido; use auto, cpu ou cuda")

    chosen_formats = [fmt.strip().lower() for fmt in formats if fmt.strip()]
    if not chosen_formats or any(fmt not in SUPPORTED_OUTPUT_FORMATS for fmt in chosen_formats):
        raise ConfigurationError("formatos de saída suportados: json, txt, vtt")

    # Validate optional dependency even during preview so issues surface early.
    fw_module = _load_faster_whisper()

    destination_dir = _resolve_output_dir(output_dir, paths)
    outputs: dict[str, Path] = {
        fmt: destination_dir / f"{source.stem}.{fmt}" for fmt in dict.fromkeys(chosen_formats)
    }
    for out_path in outputs.values():
        if out_path.resolve() == source:
            raise SafetyError("a saída não pode sobrescrever o arquivo de mídia original")
        if out_path.exists() and not overwrite:
            raise SafetyError(
                f"a saída já existe: {out_path}; use --overwrite para substituí-la"
            )

    source_hash = sha256_file(source)
    if not apply:
        return TranscriptionResult(
            status="preview",
            engine="faster-whisper",
            model=chosen_model,
            device=chosen_device,
            compute_type=compute_type,
            vad_filter=vad_filter,
            input=f"sha256:{source_hash}",
            source_sha256=source_hash,
            outputs={fmt: str(path) for fmt, path in outputs.items()},
            output_sha256={},
            language=chosen_language,
            duration_seconds=None,
            segment_count=None,
        )

    whisper_model = fw_module.WhisperModel(
        chosen_model,
        device=chosen_device,
        compute_type=compute_type,
    )
    raw_segments, info = whisper_model.transcribe(
        str(source),
        language=chosen_language,
        vad_filter=vad_filter,
    )
    segments = [
        {
            "start": round(float(seg.start), 3),
            "end": round(float(seg.end), 3),
            "text": str(seg.text).strip(),
        }
        for seg in raw_segments
        if str(seg.text).strip()
    ]
    if not segments:
        raise ConfigurationError("nenhum segmento de fala detectado na mídia")

    detected_language = getattr(info, "language", chosen_language)
    duration = getattr(info, "duration", None)
    duration_seconds = round(float(duration), 3) if duration is not None else None

    output_hashes: dict[str, str] = {}
    for fmt, out_path in outputs.items():
        if fmt == "json":
            payload = {
                "schema_version": 1,
                "engine": "faster-whisper",
                "model": chosen_model,
                "language": detected_language,
                "duration": duration_seconds,
                "source_sha256": source_hash,
                "segments": segments,
            }
            text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        elif fmt == "txt":
            text = _segments_to_txt(segments)
        else:
            text = _segments_to_vtt(segments)
        locked_atomic_write_text(out_path, text, paths)
        output_hashes[fmt] = sha256_file(out_path)

    return TranscriptionResult(
        status="completed",
        engine="faster-whisper",
        model=chosen_model,
        device=chosen_device,
        compute_type=compute_type,
        vad_filter=vad_filter,
        input=f"sha256:{source_hash}",
        source_sha256=source_hash,
        outputs={fmt: str(path) for fmt, path in outputs.items()},
        output_sha256=output_hashes,
        language=detected_language,
        duration_seconds=duration_seconds,
        segment_count=len(segments),
    )
