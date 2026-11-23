"""Conservative text extraction; no translation, summarization or correction."""

from __future__ import annotations

import json
import math
from html.parser import HTMLParser
from io import BytesIO

from .errors import ConfigurationError

TXT_INPUT_SUFFIXES = {".txt", ".html", ".vtt", ".srt", ".json", ".pdf"}


class _VisibleText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"head", "script", "style", "audio", "video"}:
            self.hidden.append(tag)
        if not self.hidden and tag in {"p", "div", "br", "li", "tr"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
        elif tag in {"p", "div", "li", "tr"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)


def _time(value: object) -> str:
    if (
        isinstance(value, bool)
        or not isinstance(value, int | float)
        or not math.isfinite(value)
        or value < 0
    ):
        raise ConfigurationError("segmentos JSON exigem tempos numéricos não negativos")
    milliseconds = round(value * 1000)
    seconds, ms = divmod(milliseconds, 1000)
    minutes, sec = divmod(seconds, 60)
    hours, minute = divmod(minutes, 60)
    return f"{hours:02d}:{minute:02d}:{sec:02d}.{ms:03d}"


def _segments_to_text(content: str) -> str:
    try:
        payload = json.loads(content)
    except ValueError as exc:
        raise ConfigurationError("JSON de transcrição inválido") from exc
    segments = payload.get("segments") if isinstance(payload, dict) else None
    if not isinstance(segments, list) or not segments:
        raise ConfigurationError("JSON deve conter uma lista não vazia de segments")
    lines = []
    for segment in segments:
        if not isinstance(segment, dict) or not isinstance(segment.get("text"), str):
            raise ConfigurationError("cada segmento deve conter text textual")
        start, end = _time(segment.get("start")), _time(segment.get("end"))
        if segment["end"] < segment["start"]:
            raise ConfigurationError("segmento com fim anterior ao início")
        speaker = segment.get("speaker")
        if speaker is not None and not isinstance(speaker, str | int):
            raise ConfigurationError("speaker deve ser texto ou inteiro")
        # Preserve speaker labels for explicit identity rules; never infer P1–P9.
        label = f"{speaker}: " if speaker is not None else ""
        lines.append(f"[{start} --> {end}] {label}{segment['text']}")
    return "\n\n".join(lines)


def extract_txt(raw: bytes, suffix: str) -> str:
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise ConfigurationError("PDF exige o extra transcripts (pypdf)") from exc
        try:
            reader = PdfReader(BytesIO(raw))
            pages = [page.extract_text() or "" for page in reader.pages]
        except Exception as exc:
            raise ConfigurationError("não foi possível extrair o PDF local") from exc
        if not pages or any(not page.strip() for page in pages):
            raise ConfigurationError("PDF com página sem texto extraível; revisar ou usar OCR")
        content = "\n\n".join(f"[PAGE {index}]\n{page}" for index, page in enumerate(pages, 1))
    else:
        if b"\0" in raw:
            raise ConfigurationError("o arquivo parece binário, não uma transcrição")
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ConfigurationError("a transcrição deve estar em UTF-8") from exc
        if suffix == ".html":
            parser = _VisibleText()
            parser.feed(content)
            parser.close()
            content = "".join(parser.parts)
        elif suffix == ".json":
            content = _segments_to_text(content)
        # SRT/VTT retain cue IDs, times and markup: no loss of speaker/context.
    content = content.replace("\r\n", "\n").replace("\r", "\n")
    content = "\n".join(line.rstrip() for line in content.split("\n")).strip()
    if not content:
        raise ConfigurationError("transcrição sem texto extraível")
    return content + "\n"
