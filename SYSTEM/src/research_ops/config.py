"""Project paths, environment loading, and identifier normalization."""

from __future__ import annotations

import os
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class ProjectPaths:
    """All mutable research paths, rooted independently of the current directory."""

    root: Path = DEFAULT_ROOT

    def __post_init__(self) -> None:
        object.__setattr__(self, "root", Path(self.root).resolve())

    @property
    def workspace(self) -> Path:
        return self.root / "WORKSPACE"

    @property
    def latex(self) -> Path:
        return self.workspace / "latex"

    @property
    def context(self) -> Path:
        return self.workspace / "contexto_pesquisa.md"

    @property
    def inbox(self) -> Path:
        return self.workspace / "inbox_pesquisa.md"

    @property
    def blacklist(self) -> Path:
        return self.workspace / "blacklist.md"

    @property
    def diary(self) -> Path:
        return self.workspace / "diario_pesquisa.md"

    @property
    def pdfs(self) -> Path:
        return self.workspace / "pdfs"

    @property
    def transcripts(self) -> Path:
        return self.workspace / "transcricoes"

    @property
    def sanitized_transcripts(self) -> Path:
        return self.transcripts / "sanitizadas"

    @property
    def state(self) -> Path:
        return self.root / "SYSTEM" / ".state"

    @property
    def bibliography(self) -> Path:
        nested = self.latex / "Referencias" / "referencias.bib"
        legacy = self.latex / "referencias.bib"
        return nested if nested.parent.exists() else legacy

    @property
    def conferences(self) -> Path:
        return self.workspace / "conferencias"

    @property
    def addons_dir(self) -> Path:
        return self.root / "SYSTEM" / "addons"


def normalize_doi(value: object | None) -> str:
    """Return a lowercase bare DOI with common URL and punctuation wrappers removed."""

    text = str(value or "").strip()
    text = re.sub(r"^doi\s*:\s*", "", text, flags=re.I)
    text = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", text, flags=re.I)
    return text.rstrip(".,;)]}").lower()


def normalize_title(value: object | None) -> str:
    """Normalize a title for deterministic global deduplication."""

    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", "", text.casefold())


def normalize_phrase(value: object | None) -> str:
    """Normalize text while retaining token boundaries."""

    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def unique(values: Iterable[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def project_env_path(paths: ProjectPaths) -> Path:
    """Return the optional per-project credential file."""

    config_home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return config_home / ".env" / f".env-{paths.root.name}"


def _parse_env_file(path: Path) -> dict[str, str]:
    """Parse the small dotenv subset needed for configuration checks."""

    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key:
            values[key] = value
    return values


def load_project_env(
    paths: ProjectPaths, environ: Mapping[str, str] | None = None
) -> dict[str, str]:
    """Load project configuration without modifying process-global environment."""

    values: dict[str, str] = {}
    for candidate in (
        paths.workspace / ".env",
        paths.root / ".env",  # Compatibility with the pre-0.2 layout.
        project_env_path(paths),
    ):
        values.update(_parse_env_file(candidate))
    values.update(dict(environ or os.environ))
    return values


def query_from_context(path: str | Path) -> tuple[str, bool]:
    """Build an OR query from the context's configured keyword section."""

    content = Path(path).read_text(encoding="utf-8")
    section = re.search(
        r"##\s*Palavras-Chave\s*(.*?)(?=\n##\s|\Z)", content, re.I | re.S
    )
    if not section:
        raise ValueError("seção '## Palavras-Chave' não encontrada no contexto")

    quoted_values: list[str] = []
    plain_values: list[str] = []
    for line in section.group(1).splitlines():
        value = re.sub(r"^\s*[-*]\s*", "", line).strip()
        if not value or value.startswith("["):
            continue
        quoted = re.fullmatch(r'["“”](.+?)["“”]', value)
        if quoted:
            quoted_values.append(quoted.group(1).strip())
        else:
            plain_values.append(value.strip("\"'“”"))
    selected = quoted_values or plain_values
    if not selected:
        raise ValueError("nenhuma palavra-chave configurada no contexto")
    return " OR ".join(f'"{value}"' for value in selected), bool(quoted_values)


def active_addons(
    paths: ProjectPaths,
    environ: Mapping[str, str] | None = None,
) -> dict[str, bool]:
    """Return a mapping of addon_id -> is_active for each registered addon.

    Logic per addon:
    - zotero:       ZOTERO_API_KEY and ZOTERO_GROUP_ID present in env.
    - overleaf:     OVERLEAF_ENABLED=true in env AND git remote 'overleaf' exists.
    - conferences:  WORKSPACE/conferencias/ directory exists.
    """
    import json
    import subprocess

    env = load_project_env(paths, environ)
    result: dict[str, bool] = {}

    # Zotero: requires API key + group
    result["zotero"] = bool(
        env.get("ZOTERO_API_KEY", "").strip()
        and env.get("ZOTERO_GROUP_ID", "").strip()
    )

    # Overleaf: requires flag in .env AND git remote
    overleaf_flag = env.get("OVERLEAF_ENABLED", "").strip().lower() == "true"
    if overleaf_flag:
        try:
            proc = subprocess.run(
                ["git", "remote"],
                cwd=paths.root,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            result["overleaf"] = "overleaf" in proc.stdout.split()
        except OSError:
            result["overleaf"] = False
    else:
        result["overleaf"] = False

    # Conferences: directory presence
    result["conferences"] = paths.conferences.is_dir()

    # Whisper: optional faster-whisper package installed
    import importlib.util

    result["whisper"] = importlib.util.find_spec("faster_whisper") is not None

    # Load any extra addons declared in registry.json not handled above
    registry_path = paths.addons_dir / "registry.json"
    if registry_path.is_file():
        try:
            registry = json.loads(registry_path.read_text(encoding="utf-8"))
            for addon in registry.get("addons", []):
                addon_id = addon.get("id", "")
                if addon_id not in result:
                    required = addon.get("required_env", [])
                    result[addon_id] = all(env.get(k, "").strip() for k in required)
        except (json.JSONDecodeError, KeyError):
            pass

    return result
