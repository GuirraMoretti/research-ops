"""Unified command-line interface for every Research-Ops workflow."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from .config import DEFAULT_ROOT, ProjectPaths, query_from_context
from .errors import ResearchOpsError


def _mutation_flags(parser: argparse.ArgumentParser) -> None:
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--apply", action="store_true", help="aplica as alterações mostradas na prévia"
    )
    group.add_argument(
        "--dry-run",
        action="store_true",
        help="alias temporário para o modo de prévia, que já é o padrão",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="research.py", description="Research-Ops")
    subcommands = parser.add_subparsers(dest="command", required=True)

    doctor = subcommands.add_parser("doctor", help="diagnóstico offline do ambiente")
    doctor.add_argument("--json", action="store_true")
    doctor.add_argument(
        "--strict", action="store_true", help="inclui testes de rede somente leitura"
    )

    search = subcommands.add_parser("search", help="busca literatura científica")
    search.add_argument("query", nargs="?")
    search.add_argument("--context", type=Path)
    search.add_argument(
        "--exact", action=argparse.BooleanOptionalAction, default=None
    )
    search.add_argument("--limit", type=int, default=20)
    search.add_argument("--fetch-limit", type=int, default=100)
    _mutation_flags(search)

    library = subcommands.add_parser("library", help="operações Zotero e triagem")
    library_commands = library.add_subparsers(dest="library_command", required=True)
    add = library_commands.add_parser("add")
    add.add_argument("identifier")
    _mutation_flags(add)
    promote = library_commands.add_parser("promote")
    promote.add_argument("query")
    _mutation_flags(promote)
    sync = library_commands.add_parser("sync")
    _mutation_flags(sync)
    dedupe = library_commands.add_parser("dedupe")
    dedupe.add_argument("--confirm-delete", action="store_true")
    _mutation_flags(dedupe)
    discard = library_commands.add_parser("discard")
    discard.add_argument("identifier")
    discard.add_argument(
        "--blacklist", action="store_true", help="também impede novas descobertas"
    )
    discard.add_argument(
        "--remove-pdf", action="store_true", help="também remove PDFs correspondentes"
    )
    _mutation_flags(discard)

    pdf = subcommands.add_parser("pdf", help="downloads Open Access")
    pdf_commands = pdf.add_subparsers(dest="pdf_command", required=True)
    get_pdf = pdf_commands.add_parser("get")
    get_pdf.add_argument("doi")
    _mutation_flags(get_pdf)
    all_pdfs = pdf_commands.add_parser("all")
    _mutation_flags(all_pdfs)

    overleaf = subcommands.add_parser(
        "overleaf", help="sincronização LaTeX via clone Git isolado"
    )
    overleaf_commands = overleaf.add_subparsers(
        dest="overleaf_command", required=True
    )
    for name in ("status", "pull", "push"):
        command = overleaf_commands.add_parser(name)
        command.add_argument("--remote", default="overleaf")
        command.add_argument("--branch", default="main")
        command.add_argument("--prefix", default="WORKSPACE/latex")
        command.add_argument("--pull-max-age-hours", type=float, default=24)
        if name != "status":
            _mutation_flags(command)

    transcript = subcommands.add_parser(
        "transcript", help="transcrições locais do noScribe"
    )
    transcript_commands = transcript.add_subparsers(
        dest="transcript_command", required=True
    )
    initialize = transcript_commands.add_parser(
        "init", help="cria um modelo local de regras de anonimização"
    )
    _mutation_flags(initialize)
    sanitize = transcript_commands.add_parser(
        "sanitize", help="gera uma cópia anonimizada de HTML, TXT ou VTT"
    )
    sanitize.add_argument("input", type=Path)
    sanitize.add_argument("--rules", type=Path)
    sanitize.add_argument("--output", type=Path)
    sanitize.add_argument(
        "--format", dest="output_format", choices=["txt"],
        help="converte TXT, HTML, VTT, SRT, JSON segments ou PDF em TXT UTF-8",
    )
    sanitize.add_argument(
        "--redact-dates",
        action="store_true",
        help="substitui datas exatas por [DATA]; por padrão apenas sinaliza",
    )
    sanitize.add_argument(
        "--overwrite",
        action="store_true",
        help="autoriza substituir uma cópia sanitizada já existente",
    )
    _mutation_flags(sanitize)
    organize = transcript_commands.add_parser(
        "organize", help="organiza o corpus numerado em TXT por participante, sem mover originais"
    )
    organize.add_argument("--interviewer", help="nome do entrevistador a pseudonimizar localmente")
    _mutation_flags(organize)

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
    _mutation_flags(update)
    rollback = system_commands.add_parser("rollback")
    _mutation_flags(rollback)

    conference = subcommands.add_parser(
        "conference", help="conferências: submissões, reviews e calls for papers"
    )
    conference_commands = conference.add_subparsers(dest="conference_command", required=True)

    conf_add = conference_commands.add_parser("add", help="cria uma conferência")
    conf_add.add_argument("name", help="nome da conferência")
    conf_add.add_argument("--url", default=None, help="URL da call for papers / landing page")
    _mutation_flags(conf_add)

    conf_fetch = conference_commands.add_parser("fetch", help="baixa a landing page")
    conf_fetch.add_argument("conf_id", help="id da conferência (slug)")
    conf_fetch.add_argument("--url", required=True)
    _mutation_flags(conf_fetch)

    conf_import = conference_commands.add_parser(
        "import", help="importa PDF como call, guidelines ou review"
    )
    conf_import.add_argument("conf_id")
    conf_import.add_argument("--file", type=Path, required=True)
    conf_import.add_argument(
        "--as", dest="as_type", required=True, choices=["call", "guidelines", "review"]
    )
    conf_import.add_argument(
        "--submission", default=None, help="título da submissão (obrigatório para review)"
    )
    _mutation_flags(conf_import)

    conf_submit = conference_commands.add_parser("submit", help="registra ou atualiza submissão")
    conf_submit.add_argument("conf_id")
    conf_submit.add_argument("--title", required=True)
    conf_submit.add_argument("--type", dest="submission_type", default="paper")
    conf_submit.add_argument("--deadline", default=None)
    conf_submit.add_argument(
        "--status",
        default="submitted",
        choices=["draft", "submitted", "accepted", "rejected", "withdrawn", "revised"],
    )
    _mutation_flags(conf_submit)

    conference_commands.add_parser("list", help="lista conferências")
    conf_status = conference_commands.add_parser("status", help="detalha uma conferência")
    conf_status.add_argument("conf_id")

    return parser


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


def _print_result(result: object) -> None:
    if hasattr(result, "__dataclass_fields__"):
        values = asdict(result)  # type: ignore[arg-type]
        print(f"{values['status']}: {values['identifier']} — {values['detail']}")
    else:
        print(result)


def main(argv: Sequence[str] | None = None, *, root: Path | None = None) -> int:
    args = build_parser().parse_args(argv)
    paths = ProjectPaths(root or DEFAULT_ROOT)
    try:
        if args.command == "doctor":
            from .doctor import Doctor, format_doctor, report_json

            report = Doctor(paths).run(strict=args.strict)
            print(report_json(report) if args.json else format_doctor(report))
            return 1 if report["summary"]["error"] else 0

        if args.command == "search":
            from .search import run_search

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

        if args.command == "library":
            from .library import ZoteroService, discard_local

            if args.library_command == "discard":
                result = discard_local(
                    args.identifier,
                    paths,
                    apply=args.apply,
                    add_blacklist=args.blacklist,
                    remove_pdf=args.remove_pdf,
                )
            else:
                service = ZoteroService(paths)
                if args.library_command == "add":
                    result = service.add(args.identifier, apply=args.apply)
                elif args.library_command == "promote":
                    result = service.promote(args.query, apply=args.apply)
                elif args.library_command == "sync":
                    result = service.sync(apply=args.apply)
                else:
                    result = service.dedupe(
                        apply=args.apply, confirm_delete=args.confirm_delete
                    )
            _print_result(result)
            return 0

        if args.command == "pdf":
            from .library import ZoteroService
            from .pdf import PdfService

            if args.pdf_command == "get":
                print(
                    json.dumps(
                        PdfService(paths).get(args.doi, apply=args.apply),
                        ensure_ascii=False,
                        indent=2,
                    )
                )
            else:
                _print_result(ZoteroService(paths).all_pdfs(apply=args.apply))
            return 0

        if args.command == "overleaf":
            from .overleaf import OverleafService, status_dict

            service = OverleafService(
                paths,
                remote=args.remote,
                branch=args.branch,
                prefix=args.prefix,
                max_pull_age_hours=args.pull_max_age_hours,
            )
            if args.overleaf_command == "status":
                print(json.dumps(status_dict(service.status()), indent=2))
            elif args.overleaf_command == "pull":
                print(service.pull(apply=args.apply))
            else:
                print(service.push(apply=args.apply))
            return 0

        if args.command == "transcript":
            from .transcript import initialize_rules, sanitize_transcript

            if args.transcript_command == "init":
                print(initialize_rules(paths, apply=args.apply))
            elif args.transcript_command == "organize":
                from .transcript_batch import organize_transcripts

                print(json.dumps(organize_transcripts(
                    paths, interviewer=args.interviewer, apply=args.apply,
                ), ensure_ascii=False, indent=2))
            else:
                result = sanitize_transcript(
                    args.input,
                    paths,
                    output=args.output,
                    rules=args.rules,
                    redact_dates=args.redact_dates,
                    overwrite=args.overwrite,
                    output_format=args.output_format,
                    apply=args.apply,
                )
                print(result.to_json())
                if not args.apply:
                    print("Prévia apenas; use --apply para gravar a cópia sanitizada.")
                print(
                    "Revisão humana obrigatória: nomes, empresas, lugares e "
                    "identificadores indiretos podem permanecer."
                )
            return 0

        if args.command == "conference":
            from .conference import (
                add_conference,
                conference_status,
                fetch_landing_page,
                import_file,
                list_conferences,
                register_submission,
            )

            if args.conference_command == "add":
                result = add_conference(
                    args.name, paths, url=args.url, apply=args.apply
                )
                print(json.dumps(
                    {"status": result.status, "id": result.conf_id,
                     "detail": result.detail, "files": result.files},
                    indent=2, ensure_ascii=False,
                ))
            elif args.conference_command == "fetch":
                result = fetch_landing_page(
                    args.conf_id, args.url, paths, apply=args.apply
                )
                print(json.dumps(
                    {"status": result.status, "id": result.conf_id,
                     "detail": result.detail, "files": result.files},
                    indent=2, ensure_ascii=False,
                ))
            elif args.conference_command == "import":
                result = import_file(
                    args.conf_id,
                    Path(args.file),
                    args.as_type,
                    paths,
                    submission=args.submission,
                    apply=args.apply,
                )
                print(json.dumps(
                    {"status": result.status, "id": result.conf_id,
                     "detail": result.detail, "files": result.files},
                    indent=2, ensure_ascii=False,
                ))
            elif args.conference_command == "submit":
                result = register_submission(
                    args.conf_id,
                    args.title,
                    paths,
                    submission_type=args.submission_type,
                    deadline=args.deadline,
                    status=args.status,
                    apply=args.apply,
                )
                print(json.dumps(
                    {"status": result.status, "id": result.conf_id,
                     "detail": result.detail, "files": result.files},
                    indent=2, ensure_ascii=False,
                ))
            elif args.conference_command == "list":
                print(json.dumps(list_conferences(paths), indent=2, ensure_ascii=False))
            else:
                print(json.dumps(
                    conference_status(args.conf_id, paths), indent=2, ensure_ascii=False
                ))
            return 0

        from .system_update import SystemUpdater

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
    except (ResearchOpsError, OSError, ValueError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2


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
