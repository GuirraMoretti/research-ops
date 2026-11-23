"""Core CLI commands: init, doctor, search, inbox, and system."""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict
from pathlib import Path

from ..config import ProjectPaths, query_from_context
from ..errors import ResearchOpsError
from . import add_mutation_flags


def register_core_commands(subcommands: argparse._SubParsersAction) -> None:
    init_cmd = subcommands.add_parser(
        "init", help="assistente de configuração inicial do workspace"
    )
    init_cmd.add_argument("--topic", help="tema da pesquisa")
    init_cmd.add_argument("--objective", help="objetivo científico")
    init_cmd.add_argument(
        "--brief",
        help="breve descrição do que o pesquisador pretende investigar",
    )
    init_cmd.add_argument("--conference", help="conferência alvo (ex: 'ICSOB 2026')")
    init_cmd.add_argument("--conference-url", help="URL da call for papers / landing page")
    init_cmd.add_argument(
        "--draft-title",
        help="título preliminar para registrar submissão com status=draft na conferência",
    )
    init_cmd.add_argument(
        "--keywords",
        nargs="+",
        help="palavras-chave iniciais para contexto_pesquisa.md",
    )
    init_cmd.add_argument("--period", help="período de busca (ex: 2021 - 2026)")
    init_cmd.add_argument("--languages", help="idiomas de busca")
    init_cmd.add_argument("--unpaywall-email", default="", help="e-mail para PDFs Open Access")
    init_cmd.add_argument("--enable-overleaf", action="store_true")
    init_cmd.add_argument("--whisper-model", default="small")
    init_cmd.add_argument("--overwrite", action="store_true")
    init_cmd.add_argument("--non-interactive", action="store_true")
    init_cmd.add_argument("--json", action="store_true")
    add_mutation_flags(init_cmd)

    doctor = subcommands.add_parser("doctor", help="diagnóstico offline do ambiente")
    doctor.add_argument("--json", action="store_true")
    doctor.add_argument(
        "--strict", action="store_true", help="inclui testes de rede somente leitura"
    )

    search = subcommands.add_parser("search", help="busca literatura científica")
    search.add_argument("query", nargs="?")
    search.add_argument("--context", type=Path)
    search.add_argument("--exact", action=argparse.BooleanOptionalAction, default=None)
    search.add_argument("--limit", type=int, default=20)
    search.add_argument("--fetch-limit", type=int, default=100)
    add_mutation_flags(search)

    inbox = subcommands.add_parser("inbox", help="consulta determinística do inbox de descobertas")
    inbox_commands = inbox.add_subparsers(dest="inbox_command", required=True)
    inbox_list = inbox_commands.add_parser("list", help="lista itens ativos do inbox")
    inbox_list.add_argument(
        "--all", dest="include_history", action="store_true", help="inclui histórico"
    )
    inbox_list.add_argument("--json", action="store_true")

    system = subcommands.add_parser("system", help="integridade e atualização do sistema")
    system_commands = system.add_subparsers(dest="system_command", required=True)
    check = system_commands.add_parser("check")
    check.add_argument("--source")
    check.add_argument("--json", action="store_true")
    update = system_commands.add_parser("update")
    update.add_argument("--source")
    update.add_argument("--version")
    update.add_argument("--release-url")
    update.add_argument("--allow-downgrade", action="store_true")
    add_mutation_flags(update)
    rollback = system_commands.add_parser("rollback")
    add_mutation_flags(rollback)


def _release_source(args: argparse.Namespace) -> str:
    if args.source:
        return args.source
    if not args.version:
        raise ResearchOpsError("informe --source ou --version para selecionar a release")
    template = (
        args.release_url
        or os.environ.get("RESEARCH_OPS_RELEASE_URL")
        or (
            "https://github.com/GuirraMoretti/research-ops/releases/download/"
            "v{version}/research-ops-{version}.zip"
        )
    )
    return template.format(version=args.version)


def _format_system_check(report: dict[str, object]) -> str:
    local = report["local"]
    assert isinstance(local, dict)
    lines = [
        f"Sistema local {local['version']}",
        f"- ausentes: {', '.join(local['missing']) if local['missing'] else 'nenhum'}",
        f"- modificados: {', '.join(local['modified']) if local['modified'] else 'nenhum'}",
    ]
    update = report.get("update")
    if isinstance(update, dict):
        lines.append(f"Release disponível: {update['target_version']}")
        for field in ("added", "changed", "removed", "locally_modified"):
            values = update[field]
            lines.append(f"- {field}: {', '.join(values) if values else 'nenhum'}")
    return "\n".join(lines)


def _format_inbox(payload: dict[str, object]) -> str:
    items = payload["items"]
    assert isinstance(items, list)
    header = (
        f"Inbox: {payload['active_count']} ativo(s), "
        f"{payload['history_count']} no histórico"
    )
    if not items:
        return header
    lines = [header]
    for item in items:
        score = f"{item['score']:.2f}" if item["score"] is not None else "N/A"
        tag = "[histórico] " if item["section"] == "history" else ""
        ident = f" — {item['identifier']}" if item["identifier"] else ""
        lines.append(
            f"{item['number']}. {tag}[{item['year']}] {item['title']} (score={score}){ident}"
        )
    return "\n".join(lines)


def handle_core_command(args: argparse.Namespace, paths: ProjectPaths) -> int | None:
    if args.command == "init":
        from ..onboarding import format_init_plan, init_plan_dict, run_init

        plan = run_init(
            paths,
            topic=args.topic,
            objective=args.objective,
            brief=args.brief,
            conference=args.conference,
            conference_url=args.conference_url,
            draft_title=args.draft_title,
            keywords=args.keywords,
            period=args.period,
            languages=args.languages,
            unpaywall_email=args.unpaywall_email,
            enable_overleaf=args.enable_overleaf,
            whisper_model=args.whisper_model,
            overwrite=args.overwrite,
            non_interactive=args.non_interactive,
            apply=args.apply,
        )
        print(
            json.dumps(init_plan_dict(plan), indent=2, ensure_ascii=False)
            if args.json
            else format_init_plan(plan)
        )
        return 0

    if args.command == "doctor":
        from ..doctor import Doctor, format_doctor, report_json

        report = Doctor(paths).run(strict=args.strict)
        print(report_json(report) if args.json else format_doctor(report))
        return 1 if report["summary"]["error"] else 0

    if args.command == "search":
        from ..search import run_search

        context = args.context or paths.context
        if args.query:
            query = args.query
            exact = bool(args.exact)
        else:
            query, inferred = query_from_context(context)
            exact = inferred if args.exact is None else args.exact
        engine, ranked, count, preview = run_search(
            query,
            exact=exact,
            limit=args.limit,
            fetch_limit=args.fetch_limit,
            paths=paths,
            apply=args.apply,
            context_path=str(context),
        )
        if preview:
            print(preview, end="")
        print(engine.report(len(ranked), count, apply=args.apply))
        return 0

    if args.command == "inbox":
        from ..inbox import list_inbox_items

        payload = list_inbox_items(paths, include_history=args.include_history)
        print(
            json.dumps(payload, indent=2, ensure_ascii=False)
            if args.json
            else _format_inbox(payload)
        )
        return 0

    if args.command == "system":
        from ..system_update import SystemUpdater

        updater = SystemUpdater(paths)
        if args.system_command == "check":
            report = updater.check(args.source)
            print(
                json.dumps(report, indent=2, ensure_ascii=False)
                if args.json
                else _format_system_check(report)
            )
        elif args.system_command == "update":
            plan, backup = updater.update(
                _release_source(args),
                apply=args.apply,
                allow_downgrade=args.allow_downgrade,
            )
            print(json.dumps(asdict(plan), indent=2, ensure_ascii=False))
            print(
                f"Backup: {backup}" if backup else "Prévia apenas; use --apply para atualizar."
            )
        else:
            backup = updater.rollback(apply=args.apply)
            print(
                f"Rollback restaurado de {backup}"
                if args.apply
                else f"Prévia: restauraria o backup {backup}; use --apply."
            )
        return 0

    return None
