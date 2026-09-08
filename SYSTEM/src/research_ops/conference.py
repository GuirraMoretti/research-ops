"""Conference addon: track submissions, reviews, and calls for papers."""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import ProjectPaths
from .errors import ResearchOpsError, SafetyError
from .storage import atomic_write_bytes

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _slugify(text: str) -> str:
    """Convert a name to a filesystem-safe slug."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "", text)
    return text[:40]


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d")


def _conf_dir(paths: ProjectPaths, conf_id: str) -> Path:
    return paths.conferences / conf_id


def _require_conf(paths: ProjectPaths, conf_id: str) -> Path:
    directory = _conf_dir(paths, conf_id)
    if not directory.is_dir():
        raise ResearchOpsError(
            f"conferência '{conf_id}' não encontrada em {paths.conferences}; "
            "use 'conference add' para criá-la"
        )
    return directory


def _safe_copy(src: Path, dest: Path, *, apply: bool) -> dict[str, str]:
    """Copy src to dest (preview-first). Raises SafetyError if dest exists."""
    if dest.exists():
        raise SafetyError(
            f"arquivo já existe: {dest}; renomeie o arquivo de origem ou use um nome diferente"
        )
    if not apply:
        return {"status": "would-copy", "src": str(src), "dest": str(dest)}
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    return {"status": "copied", "src": str(src), "dest": str(dest)}


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass
class ConferenceResult:
    status: str
    conf_id: str
    detail: str
    files: list[str]


# ---------------------------------------------------------------------------
# add
# ---------------------------------------------------------------------------

def add_conference(
    name: str,
    paths: ProjectPaths,
    *,
    url: str | None = None,
    apply: bool = False,
) -> ConferenceResult:
    """Create a conference directory and optionally fetch its landing page."""
    conf_id = _slugify(name)
    conf_dir = _conf_dir(paths, conf_id)

    if conf_dir.exists():
        raise ResearchOpsError(
            f"conferência '{conf_id}' já existe em {conf_dir}; "
            "use 'conference import' para adicionar arquivos"
        )

    files_to_create = [
        conf_dir / "submissoes",
        conf_dir / "reviews",
        conf_dir / "lp",
    ]
    metadata = {
        "id": conf_id,
        "name": name,
        "url": url or "",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    if not apply:
        return ConferenceResult(
            status="preview",
            conf_id=conf_id,
            detail=f"criaria {conf_dir} com subdiretórios e metadata.json",
            files=[str(p.relative_to(paths.root)) for p in files_to_create],
        )

    conf_dir.mkdir(parents=True)
    for subdir in files_to_create:
        subdir.mkdir(parents=True)
    (conf_dir / "metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (conf_dir / "diario_conferencia.md").write_text(
        f"# Diário — {name}\n\n", encoding="utf-8"
    )

    created = [str((conf_dir / "metadata.json").relative_to(paths.root))]

    # Optionally fetch landing page
    if url:
        fetch_result = fetch_landing_page(conf_id, url, paths, apply=True)
        created.extend(fetch_result.files)

    return ConferenceResult(
        status="completed",
        conf_id=conf_id,
        detail=f"conferência '{name}' criada",
        files=created,
    )


# ---------------------------------------------------------------------------
# fetch
# ---------------------------------------------------------------------------

def fetch_landing_page(
    conf_id: str,
    url: str,
    paths: ProjectPaths,
    *,
    apply: bool = False,
) -> ConferenceResult:
    """Download the landing page HTML and extract text to call.md."""
    conf_dir = _require_conf(paths, conf_id)
    lp_dir = conf_dir / "lp"
    html_dest = lp_dir / "index.html"
    call_dest = conf_dir / "call.md"

    if not apply:
        return ConferenceResult(
            status="preview",
            conf_id=conf_id,
            detail=f"baixaria {url} → lp/index.html e call.md",
            files=[
                str(html_dest.relative_to(paths.root)),
                str(call_dest.relative_to(paths.root)),
            ],
        )

    try:
        import requests
    except ImportError as exc:
        raise ResearchOpsError("requests não instalado; não é possível baixar a LP") from exc

    resp = requests.get(url, timeout=20, headers={"User-Agent": "Research-Ops/1.0"})
    if resp.status_code != 200:
        raise ResearchOpsError(f"HTTP {resp.status_code} ao acessar {url}")

    html_content = resp.text
    lp_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(html_dest, html_content.encode("utf-8"))

    # Extract readable text for call.md
    text = _html_to_text(html_content)
    header = (
        f"# Call for Papers — (extraído de {url})\n"
        f"*Data de extração: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}*\n"
        f"*Fonte: {url}*\n\n"
    )
    atomic_write_bytes(call_dest, (header + text).encode("utf-8"))

    return ConferenceResult(
        status="completed",
        conf_id=conf_id,
        detail=f"landing page baixada de {url}",
        files=[
            str(html_dest.relative_to(paths.root)),
            str(call_dest.relative_to(paths.root)),
        ],
    )


def _html_to_text(html: str) -> str:
    """Strip HTML tags and collapse whitespace for a readable text output."""
    # Remove script/style blocks
    html = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", html, flags=re.I | re.S)
    # Replace block-level tags with newlines
    html = re.sub(r"<(br|p|h[1-6]|li|tr|div)[^>]*>", "\n", html, flags=re.I)
    # Strip remaining tags
    html = re.sub(r"<[^>]+>", "", html)
    # Decode common HTML entities
    for entity, char in (
        ("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"),
        ("&quot;", '"'), ("&#39;", "'"), ("&nbsp;", " "),
    ):
        html = html.replace(entity, char)
    # Collapse whitespace
    lines = [line.strip() for line in html.splitlines()]
    lines = [line for line in lines if line]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# import_file
# ---------------------------------------------------------------------------

_VALID_TYPES = {"call", "guidelines", "review"}


def import_file(
    conf_id: str,
    file_path: Path,
    as_type: str,
    paths: ProjectPaths,
    *,
    submission: str | None = None,
    apply: bool = False,
) -> ConferenceResult:
    """Import a PDF or text file into the conference directory."""
    if as_type not in _VALID_TYPES:
        raise ResearchOpsError(
            f"tipo inválido '{as_type}'; use: {', '.join(sorted(_VALID_TYPES))}"
        )
    if not file_path.is_file():
        raise ResearchOpsError(f"arquivo não encontrado: {file_path}")
    if as_type == "review" and not submission:
        raise ResearchOpsError("--submission é obrigatório ao importar um review")

    conf_dir = _require_conf(paths, conf_id)
    suffix = file_path.suffix.lower() or ".pdf"

    if as_type in ("call", "guidelines"):
        dest_name = f"{as_type}{suffix}"
        dest = conf_dir / dest_name
        if dest.exists():
            raise SafetyError(
                f"{dest_name} já existe; remova ou renomeie antes de importar novamente"
            )
    else:
        # reviews: append-only with date suffix
        sub_slug = _slugify(submission or "submission")
        dest_name = f"review_{sub_slug}_{_today()}{suffix}"
        dest = conf_dir / "reviews" / dest_name

    if not apply:
        return ConferenceResult(
            status="preview",
            conf_id=conf_id,
            detail=f"copiaria {file_path.name} → {dest.relative_to(paths.root)}",
            files=[str(dest.relative_to(paths.root))],
        )

    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(file_path, dest)

    return ConferenceResult(
        status="completed",
        conf_id=conf_id,
        detail=f"arquivo importado como {as_type}",
        files=[str(dest.relative_to(paths.root))],
    )


# ---------------------------------------------------------------------------
# submit
# ---------------------------------------------------------------------------

_VALID_STATUSES = {"draft", "submitted", "accepted", "rejected", "withdrawn", "revised"}


def register_submission(
    conf_id: str,
    title: str,
    paths: ProjectPaths,
    *,
    submission_type: str = "paper",
    deadline: str | None = None,
    status: str = "submitted",
    apply: bool = False,
) -> ConferenceResult:
    """Register or update a submission for a conference."""
    if status not in _VALID_STATUSES:
        raise ResearchOpsError(
            f"status inválido '{status}'; use: {', '.join(sorted(_VALID_STATUSES))}"
        )
    conf_dir = _require_conf(paths, conf_id)
    sub_dir = conf_dir / "submissoes"
    slug = _slugify(title)
    dest = sub_dir / f"{slug}.md"

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    content = (
        f"# {title}\n\n"
        f"- **Tipo:** {submission_type}\n"
        f"- **Status:** {status}\n"
        + (f"- **Prazo:** {deadline}\n" if deadline else "")
        + f"- **Última atualização:** {now}\n"
    )

    if not apply:
        return ConferenceResult(
            status="preview",
            conf_id=conf_id,
            detail=(
                f"{'atualizaria' if dest.exists() else 'criaria'} {dest.name} "
                f"com status={status}"
            ),
            files=[str(dest.relative_to(paths.root))],
        )

    sub_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(dest, content.encode("utf-8"))

    return ConferenceResult(
        status="completed",
        conf_id=conf_id,
        detail=f"submissão '{title}' registrada com status={status}",
        files=[str(dest.relative_to(paths.root))],
    )


# ---------------------------------------------------------------------------
# list / status
# ---------------------------------------------------------------------------

def list_conferences(paths: ProjectPaths) -> list[dict[str, Any]]:
    """Return a list of known conferences with basic metadata."""
    if not paths.conferences.is_dir():
        return []
    result = []
    for entry in sorted(paths.conferences.iterdir()):
        if not entry.is_dir():
            continue
        meta_path = entry / "metadata.json"
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                meta = {}
        else:
            meta = {}
        sub_dir = entry / "submissoes"
        submissions = list(sub_dir.glob("*.md")) if sub_dir.is_dir() else []
        reviews = list((entry / "reviews").glob("*")) if (entry / "reviews").is_dir() else []
        result.append({
            "id": entry.name,
            "name": meta.get("name", entry.name),
            "url": meta.get("url", ""),
            "submissions": len(submissions),
            "reviews": len(reviews),
        })
    return result


def conference_status(conf_id: str, paths: ProjectPaths) -> dict[str, Any]:
    """Return detailed status for a single conference."""
    conf_dir = _require_conf(paths, conf_id)

    meta_path = conf_dir / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}

    sub_dir = conf_dir / "submissoes"
    submissions = []
    if sub_dir.is_dir():
        for sub in sorted(sub_dir.glob("*.md")):
            text = sub.read_text(encoding="utf-8")
            status_match = re.search(r"\*\*Status:\*\*\s*(.+)", text)
            submissions.append({
                "file": sub.name,
                "status": status_match.group(1).strip() if status_match else "unknown",
            })

    reviews_dir = conf_dir / "reviews"
    reviews = sorted(p.name for p in reviews_dir.iterdir()) if reviews_dir.is_dir() else []

    files = {
        "call.md": (conf_dir / "call.md").exists(),
        "call.pdf": (conf_dir / "call.pdf").exists(),
        "guidelines.md": (conf_dir / "guidelines.md").exists(),
        "guidelines.pdf": (conf_dir / "guidelines.pdf").exists(),
        "lp/index.html": (conf_dir / "lp" / "index.html").exists(),
    }

    return {
        "id": conf_id,
        "name": meta.get("name", conf_id),
        "url": meta.get("url", ""),
        "files": files,
        "submissions": submissions,
        "reviews": reviews,
    }
