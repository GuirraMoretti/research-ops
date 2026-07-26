"""Local, deterministic sanitization of noScribe transcripts."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import asdict, dataclass
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from .config import ProjectPaths
from .errors import ConfigurationError, SafetyError
from .storage import locked_atomic_write_text

SUPPORTED_SUFFIXES = {".html", ".txt", ".vtt"}
MAX_TRANSCRIPT_BYTES = 50 * 1024 * 1024

DEFAULT_RULES = {
    "schema_version": 1,
    "literals": {
        "Nome real do participante": "[PESSOA_01]",
        "Nome real da empresa": "[EMPRESA_01]",
    },
}

BUILTIN_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "email",
        re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+(?![\w.-])", re.I),
        "[EMAIL]",
    ),
    (
        "url",
        re.compile(r"\b(?:https?://|www\.)[^\s<>'\"]+", re.I),
        "[URL]",
    ),
    (
        "cpf",
        re.compile(r"(?<!\d)\d{3}[.\s]?\d{3}[.\s]?\d{3}[-\s]?\d{2}(?!\d)"),
        "[CPF]",
    ),
    (
        "cnpj",
        re.compile(
            r"(?<!\d)\d{2}[.\s]?\d{3}[.\s]?\d{3}[/\s]?\d{4}[-\s]?\d{2}(?!\d)"
        ),
        "[CNPJ]",
    ),
    (
        "ip",
        re.compile(
            r"(?<!\d)(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}"
            r"(?:25[0-5]|2[0-4]\d|1?\d?\d)(?!\d)"
        ),
        "[IP]",
    ),
    (
        "telefone",
        re.compile(
            r"(?<!\d)(?:\+?55[\s.-]*)?(?:\(?\d{2}\)?[\s.-]*)?"
            r"(?:9[\s.-]?)?\d{4}[\s.-]?\d{4}(?!\d)"
        ),
        "[TELEFONE]",
    ),
    (
        "caminho_local",
        re.compile(
            r"(?:"
            r"file:///[^\s<>'\"]+|"
            r"[A-Z]:\\(?:[^\\\s<>:\"|?*]+\\?)+|"
            r"(?<![\w:])/(?:[^/\s<>'\"]+/)+[^/\s<>'\"]+"
            r")",
            re.I,
        ),
        "[CAMINHO_LOCAL]",
    ),
)

DATE_PATTERN = re.compile(
    r"(?<!\d)(?:"
    r"\d{4}-\d{2}-\d{2}|"
    r"\d{1,2}[/-]\d{1,2}[/-](?:\d{2}|\d{4})"
    r")(?!\d)"
)

SPEAKER_PATTERN = re.compile(
    r"(?im)^(?P<indent>[ \t]*)(?:speaker|falante)\s*(?P<number>\d+)(?P<colon>[ \t]*:)"
)


@dataclass(frozen=True)
class SanitizationResult:
    status: str
    input: str
    output: str
    source_sha256: str
    replacements: dict[str, int]
    review_flags: dict[str, int]
    manual_review_required: bool = True

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=2, sort_keys=True)


def _ensure_workspace_output(path: Path, paths: ProjectPaths) -> Path:
    output = path.resolve()
    workspace = paths.workspace.resolve()
    if not output.is_relative_to(workspace):
        raise SafetyError("a saída anonimizada deve permanecer dentro de WORKSPACE/")
    return output


def default_output_path(source: Path, paths: ProjectPaths) -> Path:
    return paths.workspace / "transcricoes" / "sanitizadas" / (
        f"{source.stem}.anon{source.suffix.lower()}"
    )


def default_rules_path(paths: ProjectPaths) -> Path:
    return paths.workspace / "transcricoes" / "regras_anonimizacao.json"


def initialize_rules(paths: ProjectPaths, *, apply: bool) -> str:
    destination = default_rules_path(paths)
    content = json.dumps(DEFAULT_RULES, ensure_ascii=False, indent=2) + "\n"
    if destination.exists():
        raise SafetyError(f"arquivo de regras já existe: {destination}")
    if apply:
        locked_atomic_write_text(destination, content, paths)
        return f"Regras iniciais criadas em {destination}"
    return (
        f"Prévia: criaria {destination} com exemplos de pessoa e empresa; "
        "use --apply para gravar."
    )


def _load_rules(path: Path | None) -> dict[str, str]:
    if path is None:
        return {}
    try:
        payload: Any = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigurationError(f"JSON de regras inválido: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise ConfigurationError("regras devem usar schema_version 1")
    literals = payload.get("literals", {})
    if not isinstance(literals, dict):
        raise ConfigurationError("'literals' deve ser um objeto JSON")
    rules: dict[str, str] = {}
    for source, replacement in literals.items():
        if not isinstance(source, str) or not source.strip():
            raise ConfigurationError("cada literal deve ser uma string não vazia")
        if not isinstance(replacement, str) or not replacement.strip():
            raise ConfigurationError("cada substituição deve ser uma string não vazia")
        if source == replacement:
            raise ConfigurationError(f"regra sem efeito para {source!r}")
        rules[source] = replacement
    return rules


class _Sanitizer:
    def __init__(self, literals: dict[str, str], *, redact_dates: bool) -> None:
        self.literals = sorted(literals.items(), key=lambda item: len(item[0]), reverse=True)
        self.redact_dates = redact_dates
        self.replacements: Counter[str] = Counter()
        self.review_flags: Counter[str] = Counter()
        self.speakers: dict[str, str] = {}

    def sanitize(self, value: str) -> str:
        text = value
        for literal, replacement in self.literals:
            pattern = re.compile(
                rf"(?<!\w){re.escape(literal)}(?!\w)",
                re.I,
            )
            text, count = pattern.subn(
                lambda _match, value=replacement: value,
                text,
            )
            self.replacements["literal"] += count

        def speaker_replacement(match: re.Match[str]) -> str:
            original = match.group("number")
            label = self.speakers.setdefault(original, f"[P{len(self.speakers) + 1:02d}]")
            self.replacements["falante"] += 1
            return f"{match.group('indent')}{label}{match.group('colon')}"

        text = SPEAKER_PATTERN.sub(speaker_replacement, text)

        for name, pattern, replacement in BUILTIN_PATTERNS:
            text, count = pattern.subn(
                lambda _match, value=replacement: value,
                text,
            )
            self.replacements[name] += count

        if self.redact_dates:
            text, count = DATE_PATTERN.subn("[DATA]", text)
            self.replacements["data"] += count
        else:
            self.review_flags["datas_exatas"] += len(DATE_PATTERN.findall(text))
        return text


class _SanitizingHTMLParser(HTMLParser):
    """Rebuild simple noScribe HTML while sanitizing text and attribute values."""

    def __init__(self, sanitizer: _Sanitizer) -> None:
        super().__init__(convert_charrefs=False)
        self.sanitizer = sanitizer
        self.parts: list[str] = []

    def _attributes(self, attrs: list[tuple[str, str | None]]) -> str:
        values: list[str] = []
        for name, value in attrs:
            if value is None:
                values.append(f" {name}")
                continue
            sanitized = self.sanitizer.sanitize(value)
            values.append(f' {name}="{escape(sanitized, quote=True)}"')
        return "".join(values)

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        self.parts.append(f"<{tag}{self._attributes(attrs)}>")

    def handle_startendtag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        self.parts.append(f"<{tag}{self._attributes(attrs)}/>")

    def handle_endtag(self, tag: str) -> None:
        self.parts.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        self.parts.append(self.sanitizer.sanitize(data))

    def handle_entityref(self, name: str) -> None:
        self.parts.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self.parts.append(f"&#{name};")

    def handle_comment(self, data: str) -> None:
        self.parts.append(f"<!--{self.sanitizer.sanitize(data)}-->")

    def handle_decl(self, decl: str) -> None:
        self.parts.append(f"<!{decl}>")

    def unknown_decl(self, data: str) -> None:
        self.parts.append(f"<![{data}]>")

    def result(self) -> str:
        return "".join(self.parts)


def _sanitize_content(content: str, suffix: str, sanitizer: _Sanitizer) -> str:
    if suffix == ".html":
        parser = _SanitizingHTMLParser(sanitizer)
        parser.feed(content)
        parser.close()
        return parser.result()
    return sanitizer.sanitize(content)


def sanitize_transcript(
    source: Path,
    paths: ProjectPaths,
    *,
    output: Path | None = None,
    rules: Path | None = None,
    redact_dates: bool = False,
    overwrite: bool = False,
    apply: bool,
) -> SanitizationResult:
    source = source.resolve()
    if not source.is_file():
        raise ConfigurationError(f"transcrição não encontrada: {source}")
    suffix = source.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        supported = ", ".join(sorted(SUPPORTED_SUFFIXES))
        raise ConfigurationError(f"formato não suportado; use {supported}")
    size = source.stat().st_size
    if size > MAX_TRANSCRIPT_BYTES:
        raise SafetyError("transcrição excede o limite local de 50 MiB")
    raw = source.read_bytes()
    if b"\0" in raw:
        raise ConfigurationError("o arquivo parece binário, não uma transcrição")
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ConfigurationError("a transcrição deve estar em UTF-8") from exc

    destination = _ensure_workspace_output(
        output or default_output_path(source, paths), paths
    )
    if destination == source:
        raise SafetyError("a saída não pode sobrescrever a transcrição original")
    if destination.suffix.lower() != suffix:
        raise ConfigurationError("a saída deve preservar o formato da transcrição")
    if apply and destination.exists() and not overwrite:
        raise SafetyError(
            f"a saída já existe: {destination}; use --overwrite para substituí-la"
        )
    if rules is not None:
        rules = rules.resolve()
        if not rules.is_file():
            raise ConfigurationError(f"arquivo de regras não encontrado: {rules}")

    sanitizer = _Sanitizer(_load_rules(rules), redact_dates=redact_dates)
    sanitized = _sanitize_content(content, suffix, sanitizer)
    if apply:
        locked_atomic_write_text(destination, sanitized, paths)

    return SanitizationResult(
        status="completed" if apply else "preview",
        input=str(source),
        output=str(destination),
        source_sha256=sha256(raw).hexdigest(),
        replacements=dict(sorted(sanitizer.replacements.items())),
        review_flags=dict(sorted(sanitizer.review_flags.items())),
    )
