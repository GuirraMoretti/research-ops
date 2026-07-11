"""Shared configuration and deterministic helpers for Research-Ops agents.

Scripts in the skills directories are intentionally executable as standalone
files.  This module centralizes project paths and normalization without making
the agents depend on the current working directory.
"""

from __future__ import annotations

import os
import re
import tempfile
import unicodedata
from pathlib import Path
from typing import Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_DIR = PROJECT_ROOT / "workspace"
PDF_DIR = WORKSPACE_DIR / "pdfs"
CONTEXT_PATH = WORKSPACE_DIR / "contexto_pesquisa.md"
INBOX_PATH = WORKSPACE_DIR / "inbox_pesquisa.md"
BLACKLIST_PATH = WORKSPACE_DIR / "blacklist.md"
DIARY_PATH = WORKSPACE_DIR / "diario_pesquisa.md"


def project_path(path: str | os.PathLike[str]) -> Path:
    """Resolve a project-relative path independently of the cwd."""

    candidate = Path(path)
    return candidate if candidate.is_absolute() else PROJECT_ROOT / candidate


def bibliography_path() -> Path:
    """Return the supported BibTeX location, preferring the nested layout."""

    nested = PROJECT_ROOT / "latex" / "Referencias" / "referencias.bib"
    legacy = PROJECT_ROOT / "latex" / "referencias.bib"
    return nested if nested.parent.exists() else legacy


def normalize_doi(value: str | None) -> str:
    if not value:
        return ""
    result = str(value).strip()
    result = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", result, flags=re.I)
    result = result.strip().rstrip(".,;)]}")
    return result.lower()


def normalize_title(value: str | None) -> str:
    if not value:
        return ""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def atomic_write_text(path: str | os.PathLike[str], content: str) -> None:
    """Write text atomically so interrupted agents do not corrupt state files."""

    destination = project_path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=destination.parent, delete=False
    ) as handle:
        handle.write(content)
        temporary = Path(handle.name)
    temporary.replace(destination)


def append_text(path: str | os.PathLike[str], content: str) -> None:
    destination = project_path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("a", encoding="utf-8") as handle:
        handle.write(content)


def unique_preserving_order(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result
