"""Guided onboarding wizard for configuring a fresh Research-Ops workspace."""

from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from .conference import (
    _slugify,
    add_conference,
    fetch_landing_page,
    register_submission,
)
from .config import ProjectPaths
from .storage import locked_atomic_write_text

_PLACEHOLDER_MARKERS = ("[Tema da Pesquisa]", "[Termo 1]", "[Ano de Início]")


@dataclass(frozen=True)
class InitPlan:
    status: str
    context_path: str
    context_action: str
    env_path: str
    env_action: str
    conference_id: str | None
    conference_action: str
    conference_files: list[str]
    draft_submission_action: str
    diary_action: str
    directories_created: list[str]
    next_steps: list[str]


def _has_placeholders(path: Path) -> bool:
    if not path.is_file():
        return True
    text = path.read_text(encoding="utf-8")
    return any(marker in text for marker in _PLACEHOLDER_MARKERS)


def _render_context(
    *,
    topic: str,
    objective: str,
    languages: str,
    period: str,
    keywords: Sequence[str],
    conference: str | None = None,
    conference_id: str | None = None,
    conference_url: str | None = None,
) -> str:
    keyword_lines = "\n".join(f"- {kw}" for kw in keywords if kw.strip())
    conf_block = ""
    if conference:
        url_part = f" — {conference_url}" if conference_url else ""
        slug_part = f" (`WORKSPACE/conferencias/{conference_id}/`)" if conference_id else ""
        conf_block = f"\n- **Conferência Alvo:** {conference}{slug_part}{url_part}\n"
    return (
        f"# Contexto de Pesquisa: {topic}\n\n"
        f"## Objetivo\n{objective}\n"
        f"{conf_block}\n"
        "## Filtros de Busca\n"
        f"- **Idiomas:** {languages}\n"
        f"- **Período:** {period}\n"
        "- **Score Mínimo:** 0\n\n"
        "## Palavras-Chave\n"
        f"{keyword_lines}\n\n"
        "## Notas de Direcionamento\n"
        "- Adicione aqui questões científicas ou critérios qualitativos.\n"
    )


def _render_env(
    *,
    unpaywall_email: str,
    enable_overleaf: bool,
    whisper_model: str,
    zotero_api_key: str,
    zotero_group_id: str,
) -> str:
    lines = [
        "# Research-Ops local configuration (never commit this file)",
        "",
        "# Zotero addon (optional)",
        f"ZOTERO_API_KEY={zotero_api_key}",
        f"ZOTERO_GROUP_ID={zotero_group_id}",
        "ZOTERO_PRODUCTION_COLLECTION_ID=",
        "",
        "# Open Access PDFs via Unpaywall (optional)",
        f"UNPAYWALL_EMAIL={unpaywall_email}",
        "",
        "# Overleaf Git sync addon (optional)",
        f"OVERLEAF_ENABLED={'true' if enable_overleaf else 'false'}",
        "",
        "# Local transcription via faster-whisper addon (optional)",
        f"WHISPER_MODEL={whisper_model}",
        "WHISPER_LANGUAGE=",
        "WHISPER_DEVICE=auto",
        "",
    ]
    return "\n".join(lines)


def _append_diary_brief(
    paths: ProjectPaths,
    *,
    topic: str,
    brief: str,
    conference: str | None,
    conference_url: str | None,
    apply: bool,
) -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    conf_line = ""
    if conference:
        url_suffix = f" ({conference_url})" if conference_url else ""
        conf_line = f"* **Conferência Alvo:** {conference}{url_suffix}\n"
    entry = (
        f"\n### [{timestamp}] - Início de Projeto: {topic}\n"
        f"{conf_line}"
        f"* **Brief inicial:** {brief.strip()}\n"
    )
    if not apply:
        return "would_append"
    existing = (
        paths.diary.read_text(encoding="utf-8").rstrip()
        if paths.diary.is_file()
        else "# 📓 Diário de Bordo & Conjecturas de Pesquisa"
    )
    locked_atomic_write_text(paths.diary, existing + "\n" + entry, paths)
    return "append"


def _prompt(label: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    try:
        answer = input(f"{label}{suffix}: ").strip()
    except EOFError:
        return default
    return answer or default


def run_init(
    paths: ProjectPaths,
    *,
    topic: str | None = None,
    objective: str | None = None,
    brief: str | None = None,
    conference: str | None = None,
    conference_url: str | None = None,
    draft_title: str | None = None,
    keywords: Sequence[str] | None = None,
    period: str | None = None,
    languages: str | None = None,
    unpaywall_email: str = "",
    enable_overleaf: bool = False,
    whisper_model: str = "small",
    zotero_api_key: str = "",
    zotero_group_id: str = "",
    overwrite: bool = False,
    non_interactive: bool = False,
    apply: bool = False,
) -> InitPlan:
    """Preview or apply initial workspace configuration for a researcher."""
    interactive = (
        not non_interactive
        and sys.stdin.isatty()
        and topic is None
        and keywords is None
        and brief is None
        and conference is None
    )

    if interactive:
        conference = _prompt("Target conference (optional) / Conferência alvo (opcional)", "") or None
        if conference:
            conference_url = _prompt("Conference CFP/LP URL (optional)", "") or None
        brief = _prompt("Short research brief / Breve descrição do que quer pesquisar", "") or None
        topic = _prompt("Research topic / Tema da pesquisa", "My Research Topic")
        objective = _prompt(
            "Research objective / Objetivo científico",
            brief or f"Systematic exploration of {topic}.",
        )
        raw_keywords = _prompt(
            "Keywords (comma-separated) / Palavras-chave (separadas por vírgula)",
            f'"{topic}"',
        )
        keywords_list = [item.strip() for item in raw_keywords.split(",") if item.strip()]
        period = _prompt("Year range / Período", "2021 - 2026")
        languages = _prompt("Languages / Idiomas", "English (en), Português (pt)")
        unpaywall_email = _prompt(
            "Unpaywall contact email (optional, for OA PDFs)", unpaywall_email
        )
        overleaf_ans = _prompt("Enable Overleaf addon? (y/N)", "N").lower()
        enable_overleaf = overleaf_ans in {"y", "yes", "s", "sim"}
        whisper_model = _prompt("Default faster-whisper model (optional)", whisper_model)
    else:
        topic = topic or (brief[:80].strip() if brief else "My Research Topic")
        objective = objective or brief or f"Systematic exploration of {topic}."
        keywords_list = [kw.strip() for kw in (keywords or []) if kw.strip()] or [f'"{topic}"']
        period = period or "2021 - 2026"
        languages = languages or "English (en), Português (pt)"

    # Handle optional conference linking (idempotent if conference already exists)
    conference_id: str | None = None
    conference_action = "skip"
    conference_files: list[str] = []
    draft_submission_action = "skip"

    if conference:
        conference_id = _slugify(conference)
        conf_dir = paths.conferences / conference_id
        if conf_dir.is_dir():
            conference_action = "reuse_existing"
            if conference_url and not (conf_dir / "call.md").exists():
                fetch_res = fetch_landing_page(
                    conference_id, conference_url, paths, apply=apply
                )
                conference_files.extend(fetch_res.files)
        else:
            add_res = add_conference(
                conference, paths, url=conference_url, apply=apply
            )
            conference_action = "create" if apply else "would_create"
            conference_files.extend(add_res.files)
            if not apply and conference_url:
                conference_files.extend(
                    [
                        f"WORKSPACE/conferencias/{conference_id}/lp/index.html",
                        f"WORKSPACE/conferencias/{conference_id}/call.md",
                    ]
                )

        if draft_title:
            if apply or conf_dir.is_dir():
                sub_res = register_submission(
                    conference_id,
                    draft_title,
                    paths,
                    status="draft",
                    apply=apply,
                )
                conference_files.extend(sub_res.files)
            else:
                sub_slug = _slugify(draft_title)
                conference_files.append(
                    f"WORKSPACE/conferencias/{conference_id}/submissoes/{sub_slug}.md"
                )
            draft_submission_action = "create" if apply else "would_create"

    context_path = paths.context
    should_write_context = overwrite or _has_placeholders(context_path)
    context_action = (
        ("write" if apply else "would_write")
        if should_write_context
        else "keep_existing"
    )

    env_path = paths.workspace / ".env"
    should_write_env = overwrite or not env_path.exists()
    env_action = (
        ("write" if apply else "would_write")
        if should_write_env
        else "keep_existing"
    )

    target_dirs = [
        paths.pdfs,
        paths.transcripts / "originais",
        paths.sanitized_transcripts,
    ]
    missing_dirs = [str(d.relative_to(paths.root)) for d in target_dirs if not d.exists()]

    if apply:
        for directory in target_dirs:
            directory.mkdir(parents=True, exist_ok=True)
        if should_write_context:
            content = _render_context(
                topic=topic,
                objective=objective,
                languages=languages,
                period=period,
                keywords=keywords_list,
                conference=conference,
                conference_id=conference_id,
                conference_url=conference_url,
            )
            locked_atomic_write_text(context_path, content, paths)
        if should_write_env:
            env_content = _render_env(
                unpaywall_email=unpaywall_email,
                enable_overleaf=enable_overleaf,
                whisper_model=whisper_model,
                zotero_api_key=zotero_api_key,
                zotero_group_id=zotero_group_id,
            )
            locked_atomic_write_text(env_path, env_content, paths)
            if os.name != "nt":
                os.chmod(env_path, 0o600)

    diary_action = (
        _append_diary_brief(
            paths,
            topic=topic,
            brief=brief,
            conference=conference,
            conference_url=conference_url,
            apply=apply,
        )
        if brief
        else "skip"
    )

    next_steps = ["python3 research.py doctor", "python3 research.py search"]
    if conference_id:
        next_steps.insert(1, f"python3 research.py conference status {conference_id}")

    return InitPlan(
        status="completed" if apply else "preview",
        context_path=str(context_path.relative_to(paths.root)),
        context_action=context_action,
        env_path=str(env_path.relative_to(paths.root)),
        env_action=env_action,
        conference_id=conference_id,
        conference_action=conference_action,
        conference_files=conference_files,
        draft_submission_action=draft_submission_action,
        diary_action=diary_action,
        directories_created=missing_dirs,
        next_steps=next_steps,
    )


def format_init_plan(plan: InitPlan) -> str:
    lines = [
        f"Research-Ops init ({plan.status})",
        f"- context: {plan.context_path} ({plan.context_action})",
        f"- env: {plan.env_path} ({plan.env_action})",
    ]
    if plan.conference_id:
        lines.append(
            f"- conference: {plan.conference_id} ({plan.conference_action}; "
            f"draft={plan.draft_submission_action})"
        )
    if plan.diary_action != "skip":
        lines.append(f"- diary: WORKSPACE/diario_pesquisa.md ({plan.diary_action})")
    lines.append(
        "- directories: "
        + (", ".join(plan.directories_created) if plan.directories_created else "already exist")
    )
    if plan.status == "preview":
        lines.append("Preview only; re-run with --apply to write files.")
    else:
        lines.append("Next steps:")
        lines.extend(f"  {step}" for step in plan.next_steps)
    return "\n".join(lines)


def init_plan_dict(plan: InitPlan) -> dict[str, object]:
    return asdict(plan)
