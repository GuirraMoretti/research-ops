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
from .transcript_formats import TXT_INPUT_SUFFIXES, extract_txt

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
            raise ConfigurationError("regra de substituição sem efeito")
        rules[source] = replacement
    return rules


class _Sanitizer:
    def __init__(
        self, literals: dict[str, str], *, redact_dates: bool, speaker_prefix: str = "P"
    ) -> None:
        self.literals = sorted(literals.items(), key=lambda item: len(item[0]), reverse=True)
        self.speaker_prefix = speaker_prefix
        self.redact_dates = redact_dates
        self.replacements: Counter[str] = Counter()
        self.review_flags: Counter[str] = Counter()
        self.speakers: dict[str, str] = {}

    def sanitize(self, value: str) -> str:
        text = value
        if self.literals:
            alternatives = "|".join(re.escape(literal) for literal, _ in self.literals)
            pattern = re.compile(rf"(?<!\w)(?:{alternatives})(?!\w)", re.I)
            text, count = pattern.subn(
                lambda match: next(
                    replacement for literal, replacement in self.literals
                    if re.fullmatch(re.escape(literal), match.group(), re.I)
                ),
                text,
            )
            self.replacements["literal"] += count

        def speaker_replacement(match: re.Match[str]) -> str:
            original = match.group("number")
            label = self.speakers.setdefault(
                original, f"[{self.speaker_prefix}{len(self.speakers) + 1:02d}]"
            )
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
    output_format: str | None = None,
    literal_rules: dict[str, str] | None = None,
    apply: bool,
) -> SanitizationResult:
    source = source.resolve()
    if not source.is_file():
        raise ConfigurationError(f"transcrição não encontrada: {source}")
    suffix = source.suffix.lower()
    if output_format not in {None, "txt"}:
        raise ConfigurationError("formato de saída inválido")
    supported_suffixes = TXT_INPUT_SUFFIXES if output_format == "txt" else SUPPORTED_SUFFIXES
    if suffix not in supported_suffixes:
        supported = ", ".join(sorted(supported_suffixes))
        raise ConfigurationError(f"formato não suportado; use {supported}")
    size = source.stat().st_size
    if size > MAX_TRANSCRIPT_BYTES:
        raise SafetyError("transcrição excede o limite local de 50 MiB")
    raw = source.read_bytes()
    if output_format == "txt":
        content = extract_txt(raw, suffix)
    elif b"\0" in raw:
        raise ConfigurationError("o arquivo parece binário, não uma transcrição")
    else:
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ConfigurationError("a transcrição deve estar em UTF-8") from exc

    default = default_output_path(source, paths)
    if output_format == "txt":
        # No source names in new output filenames, even without an identity map.
        default = default.parent / "pendentes" / f"T_{sha256(raw).hexdigest()[:16]}.txt"
    destination = _ensure_workspace_output(
        output or default, paths
    )
    if destination == source:
        raise SafetyError("a saída não pode sobrescrever a transcrição original")
    target_suffix = ".txt" if output_format == "txt" else suffix
    if destination.suffix.lower() != target_suffix:
        raise ConfigurationError("a saída deve preservar o formato da transcrição")
    originals = (paths.workspace / "transcricoes" / "originais").resolve()
    if destination.is_relative_to(originals):
        raise SafetyError("a saída não pode ser gravada na pasta de originais")
    if destination.exists() and not overwrite:
        raise SafetyError(
            f"a saída já existe: {destination}; use --overwrite para substituí-la"
        )
    if rules is not None:
        rules = rules.resolve()
        if not rules.is_file():
            raise ConfigurationError(f"arquivo de regras não encontrado: {rules}")

    if rules is not None and literal_rules is not None:
        raise ConfigurationError("use apenas uma origem de regras")
    literals = _load_rules(rules) if literal_rules is None else dict(literal_rules)
    if output_format == "txt" and apply and (not literals or literals == DEFAULT_RULES["literals"]):
        raise ConfigurationError("configure regras reais de nomes antes de gravar o TXT")
    sanitizer = _Sanitizer(
        literals, redact_dates=redact_dates,
        speaker_prefix="FALANTE_" if output_format == "txt" else "P",
    )
    if output_format == "txt":
        if not literals or literals == DEFAULT_RULES["literals"]:
            sanitizer.review_flags["regras_de_nomes_ausentes"] += 1
        if suffix == ".pdf":
            sanitizer.review_flags["extracao_pdf_a_conferir"] += 1
    sanitized = _sanitize_content(content, target_suffix, sanitizer)
    if apply:
        locked_atomic_write_text(destination, sanitized, paths)

    return SanitizationResult(
        status="completed" if apply else "preview",
        input=f"sha256:{sha256(raw).hexdigest()}" if output_format == "txt" else str(source),
        output=str(destination),
        source_sha256=sha256(raw).hexdigest(),
        replacements=dict(sorted(sanitizer.replacements.items())),
        review_flags=dict(sorted(sanitizer.review_flags.items())),
    )
