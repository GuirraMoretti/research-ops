"""Safe, globally deduplicated operations on the cumulative research inbox."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime

from .config import ProjectPaths, normalize_doi, normalize_title
from .storage import FileLock, atomic_write_bytes

HISTORY_RE = re.compile(r"^#\s+Hist[oó]rico\b.*$", re.I | re.M)
ITEM_RE = re.compile(
    r"(?ms)^(\d+)\.\s+\*\*\[[^\]]*\]\s+(.*?)\*\*\s*\n"
    r"(.*?)(?=^\d+\.\s+\*\*\[|^#\s|\Z)"
)


@dataclass(frozen=True)
class InboxItem:
    number: int
    title: str
    block: str

    @property
    def dois(self) -> set[str]:
        values = re.findall(
            r"(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*)(10\.\d{4,9}/[^\s)]+)",
            self.block,
            re.I,
        )
        return {normalize_doi(value) for value in values}


def _history_offset(content: str) -> int:
    match = HISTORY_RE.search(content)
    return match.start() if match else len(content)


def parse_items(content: str) -> list[InboxItem]:
    return [
        InboxItem(int(match.group(1)), match.group(2).strip(), match.group(0))
        for match in ITEM_RE.finditer(content)
    ]


def _item_summary(item: InboxItem, *, section: str) -> dict[str, object]:
    year_match = re.search(r"^\d+\.\s+\*\*\[([^\]]*)\]", item.block)
    score_match = re.search(r"\*Score:\*\s*([0-9.+-]+)", item.block, re.I)
    link_match = re.search(r"\*Link/DOI:\*\s*(\S+)", item.block, re.I)
    dois = sorted(item.dois)
    identifier = dois[0] if dois else (link_match.group(1) if link_match else "")
    return {
        "number": item.number,
        "year": year_match.group(1).strip() if year_match else "N/A",
        "title": item.title,
        "score": float(score_match.group(1)) if score_match else None,
        "identifier": identifier,
        "dois": dois,
        "section": section,
    }


def list_inbox_items(
    paths: ProjectPaths, *, include_history: bool = False
) -> dict[str, object]:
    """Return structured active (and optionally historical) items from the inbox."""
    if not paths.inbox.exists():
        return {"active_count": 0, "history_count": 0, "items": []}
    content = paths.inbox.read_text(encoding="utf-8")
    offset = _history_offset(content)
    active_items = [_item_summary(item, section="active") for item in parse_items(content[:offset])]
    history_items = [
        _item_summary(item, section="history") for item in parse_items(content[offset:])
    ]
    items = active_items + history_items if include_history else active_items
    return {
        "active_count": len(active_items),
        "history_count": len(history_items),
        "items": items,
    }


def known_identifiers(content: str) -> tuple[set[str], set[str]]:
    dois = {
        normalize_doi(value)
        for value in re.findall(
            r"https?://(?:dx\.)?doi\.org/(10\.\d{4,9}/[^\s)]+)", content, re.I
        )
    }
    titles = {normalize_title(item.title) for item in parse_items(content)}
    titles.update(
        normalize_title(value)
        for value in re.findall(
            r"(?m)^-\s*\[[ xX]\]\s+\*\*\[[^\]]*\]\s+(.*?)\*\*",
            content,
        )
    )
    return {value for value in dois if value}, {value for value in titles if value}


def _format_items(items: Iterable[Mapping[str, object]], start: int, mode: str) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    blocks: list[str] = []
    for number, item in enumerate(items, start):
        authors = [str(value) for value in item.get("authors", []) if value]
        author_text = ", ".join(authors[:3])
        if len(authors) > 3:
            author_text += "..."
        doi = normalize_doi(item.get("doi"))
        link = f"https://doi.org/{doi}" if doi else str(item.get("url") or "N/A")
        sources = ", ".join(
            str(value)
            for value in (item.get("sources") or [item.get("source")])
            if value
        )
        queries = ", ".join(str(value) for value in item.get("matched_queries", []) if value)
        abstract = re.sub(r"\s+", " ", str(item.get("abstract") or "")).strip()
        lines = [
            f"{number}. **[{item.get('year') or 'N/A'}] {item.get('title') or 'Sem título'}**",
            f"  - *Adicionado em:* {now} (Modo: {mode})",
        ]
        if queries:
            lines.append(f"  - *Consulta:* {queries}")
        lines.extend(
            [
                f"  - *Autores:* {author_text or 'N/A'}",
                f"  - *Veículo:* {item.get('venue') or 'N/A'}",
                f"  - *Fontes de descoberta:* {sources or 'N/A'}",
                f"  - *Score:* {float(item.get('final_score') or 0):.2f}",
            ]
        )
        if abstract:
            suffix = "..." if len(abstract) > 300 else ""
            lines.append(f"  - *Resumo Rápido:* {abstract[:300]}{suffix}")
        lines.append(f"  - *Link/DOI:* {link}")
        blocks.append("\n".join(lines) + "\n")
    return "\n".join(blocks)


def add_discoveries(
    items: Iterable[Mapping[str, object]],
    paths: ProjectPaths,
    *,
    apply: bool,
    mode: str,
) -> tuple[int, str]:
    """Insert new discoveries before any history section, never after it."""

    candidates = list(items)
    lock = FileLock(paths.inbox, paths) if apply else nullcontext()
    with lock:
        content = paths.inbox.read_text(encoding="utf-8") if paths.inbox.exists() else ""
        existing_dois, existing_titles = known_identifiers(content)
        new_items: list[Mapping[str, object]] = []
        batch_dois: set[str] = set()
        batch_titles: set[str] = set()
        for item in candidates:
            doi = normalize_doi(item.get("doi"))
            title = normalize_title(item.get("title"))
            if (
                (doi and (doi in existing_dois or doi in batch_dois))
                or (title and (title in existing_titles or title in batch_titles))
            ):
                continue
            new_items.append(item)
            if doi:
                batch_dois.add(doi)
            if title:
                batch_titles.add(title)
        if not new_items:
            return 0, ""

        offset = _history_offset(content)
        active = content[:offset].rstrip()
        history = content[offset:].lstrip("\n")
        active_numbers = [item.number for item in parse_items(content[:offset])]
        report = _format_items(new_items, max(active_numbers, default=0) + 1, mode)
        if not active:
            active = "# 📥 Inbox de Pesquisa"
        updated = active + "\n\n" + report.rstrip() + "\n"
        if history:
            updated += "\n" + history
        if apply:
            atomic_write_bytes(paths.inbox, updated.encode("utf-8"))
        return len(new_items), report


def _matches(item: InboxItem, identifier: str) -> bool:
    normalized = normalize_doi(identifier)
    if normalized and normalized in item.dois:
        return True
    needle = normalize_title(identifier)
    return bool(needle and needle in normalize_title(item.title))


def archive_item(
    identifier: str,
    paths: ProjectPaths,
    *,
    apply: bool,
    destination: str = "Histórico de Descobertas",
    annotation: str = "Movido para o histórico em",
) -> bool:
    """Move one unambiguous active item to history while preserving its full record."""

    lock = FileLock(paths.inbox, paths) if apply else nullcontext()
    with lock:
        if not paths.inbox.exists():
            return False
        content = paths.inbox.read_text(encoding="utf-8")
        offset = _history_offset(content)
        active = content[:offset]
        matches = [item for item in parse_items(active) if _matches(item, identifier)]
        if not matches:
            return False
        if len(matches) > 1:
            from .errors import AmbiguousResultError

            raise AmbiguousResultError(
                f"o identificador corresponde a {len(matches)} itens ativos do inbox"
            )
        item = matches[0]
        item_offset = active.find(item.block)
        remaining = (
            active[:item_offset] + active[item_offset + len(item.block) :]
        ).rstrip()
        history = content[offset:].lstrip("\n")
        heading = f"# {destination}"
        if history and re.match(rf"^#\s+{re.escape(destination)}\s*$", history, re.I | re.M):
            updated_history = history.rstrip()
        elif history:
            updated_history = history.rstrip() + f"\n\n{heading}"
        else:
            updated_history = heading
        numbers = [
            int(value)
            for value in re.findall(
                rf"(?ms)^#\s+{re.escape(destination)}\s*$.*?(?=^#\s|\Z)",
                updated_history,
            )
            for value in re.findall(r"^(\d+)\.", value, re.M)
        ]
        block = re.sub(r"^\d+\.", f"{max(numbers, default=0) + 1}.", item.block, count=1)
        block = block.rstrip() + f"\n  - *{annotation}:* {datetime.now():%Y-%m-%d}\n"
        updated = remaining + "\n\n" + updated_history + "\n\n" + block
        if apply:
            atomic_write_bytes(paths.inbox, updated.encode("utf-8"))
        return True


def record_discard_event(
    identifier: str, paths: ProjectPaths, *, apply: bool
) -> bool:
    """Record a traceable rejection when no active inbox block can be archived."""

    lock = FileLock(paths.inbox, paths) if apply else nullcontext()
    with lock:
        content = paths.inbox.read_text(encoding="utf-8") if paths.inbox.exists() else ""
        heading_pattern = re.compile(
            r"(?ms)^#\s+Hist[oó]rico de Descartes\s*$.*?(?=^#\s|\Z)"
        )
        section = heading_pattern.search(content)
        if section and identifier.casefold() in section.group(0).casefold():
            return False
        entry = (
            f"- **Identificador:** {identifier}\n"
            f"  - *Descartado em:* {datetime.now():%Y-%m-%d}\n"
        )
        if section:
            replacement = section.group(0).rstrip() + "\n\n" + entry
            updated = (
                content[: section.start()] + replacement + content[section.end() :]
            )
        else:
            prefix = content.rstrip()
            updated = (
                prefix
                + ("\n\n" if prefix else "")
                + "# Histórico de Descartes\n\n"
                + entry
            )
        if apply:
            atomic_write_bytes(paths.inbox, updated.encode("utf-8"))
        return True
