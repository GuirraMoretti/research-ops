"""Integration CLI commands: library (Zotero), pdf, overleaf, and conference."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..config import ProjectPaths
from . import add_mutation_flags, print_result


def register_integration_commands(subcommands: argparse._SubParsersAction) -> None:
    library = subcommands.add_parser("library", help="operações Zotero e triagem")
    library_commands = library.add_subparsers(dest="library_command", required=True)
    add = library_commands.add_parser("add")
    add.add_argument("identifier")
    add_mutation_flags(add)
    promote = library_commands.add_parser("promote")
    promote.add_argument("query")
    add_mutation_flags(promote)
    sync = library_commands.add_parser("sync")
    add_mutation_flags(sync)
    dedupe = library_commands.add_parser("dedupe")
    dedupe.add_argument("--confirm-delete", action="store_true")
    add_mutation_flags(dedupe)
    discard = library_commands.add_parser("discard")
    discard.add_argument("identifier")
    discard.add_argument(
        "--blacklist", action="store_true", help="também impede novas descobertas"
    )
    discard.add_argument(
        "--remove-pdf", action="store_true", help="também remove PDFs correspondentes"
    )
    add_mutation_flags(discard)

    pdf = subcommands.add_parser("pdf", help="downloads Open Access")
    pdf_commands = pdf.add_subparsers(dest="pdf_command", required=True)
    get_pdf = pdf_commands.add_parser("get")
    get_pdf.add_argument("doi")
    add_mutation_flags(get_pdf)
    all_pdfs = pdf_commands.add_parser("all")
    add_mutation_flags(all_pdfs)

    overleaf = subcommands.add_parser(
        "overleaf", help="sincronização LaTeX via clone Git isolado"
    )
    overleaf_commands = overleaf.add_subparsers(dest="overleaf_command", required=True)
    for name in ("status", "pull", "push"):
        command = overleaf_commands.add_parser(name)
        command.add_argument("--remote", default="overleaf")
        command.add_argument("--branch", default="main")
        command.add_argument("--prefix", default="WORKSPACE/latex")
        command.add_argument("--pull-max-age-hours", type=float, default=24)
        if name != "status":
            add_mutation_flags(command)

    conference = subcommands.add_parser(
        "conference", help="conferências: submissões, reviews e calls for papers"
    )
    conference_commands = conference.add_subparsers(dest="conference_command", required=True)

    conf_add = conference_commands.add_parser("add", help="cria uma conferência")
    conf_add.add_argument("name", help="nome da conferência")
    conf_add.add_argument("--url", default=None, help="URL da call for papers / landing page")
    add_mutation_flags(conf_add)

    conf_fetch = conference_commands.add_parser("fetch", help="baixa a landing page")
    conf_fetch.add_argument("conf_id", help="id da conferência (slug)")
    conf_fetch.add_argument("--url", required=True)
    add_mutation_flags(conf_fetch)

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
    add_mutation_flags(conf_import)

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
    add_mutation_flags(conf_submit)

    conference_commands.add_parser("list", help="lista conferências")
    conf_status = conference_commands.add_parser("status", help="detalha uma conferência")
    conf_status.add_argument("conf_id")


def handle_integration_command(args: argparse.Namespace, paths: ProjectPaths) -> int | None:
    if args.command == "library":
        from ..library import ZoteroService, discard_local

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
                result = service.dedupe(apply=args.apply, confirm_delete=args.confirm_delete)
        print_result(result)
        return 0

    if args.command == "pdf":
        from ..library import ZoteroService
        from ..pdf import PdfService

        if args.pdf_command == "get":
            print(
                json.dumps(
                    PdfService(paths).get(args.doi, apply=args.apply),
                    ensure_ascii=False,
                    indent=2,
                )
            )
        else:
            print_result(ZoteroService(paths).all_pdfs(apply=args.apply))
        return 0

    if args.command == "overleaf":
        from ..overleaf import OverleafService, status_dict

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

    if args.command == "conference":
        from ..conference import (
            add_conference,
            conference_status,
            fetch_landing_page,
            import_file,
            list_conferences,
            register_submission,
        )

        if args.conference_command == "add":
            result = add_conference(args.name, paths, url=args.url, apply=args.apply)
        elif args.conference_command == "fetch":
            result = fetch_landing_page(args.conf_id, args.url, paths, apply=args.apply)
        elif args.conference_command == "import":
            result = import_file(
                args.conf_id,
                Path(args.file),
                args.as_type,
                paths,
                submission=args.submission,
                apply=args.apply,
            )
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
        elif args.conference_command == "list":
            print(json.dumps(list_conferences(paths), indent=2, ensure_ascii=False))
            return 0
        else:
            print(json.dumps(conference_status(args.conf_id, paths), indent=2, ensure_ascii=False))
            return 0

        print(
            json.dumps(
                {
                    "status": result.status,
                    "id": result.conf_id,
                    "detail": result.detail,
                    "files": result.files,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    return None
