"""Transcript CLI commands: init, transcribe (faster-whisper), sanitize, organize."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..config import ProjectPaths
from . import add_mutation_flags


def register_transcript_commands(subcommands: argparse._SubParsersAction) -> None:
    transcript = subcommands.add_parser(
        "transcript", help="transcrições locais (faster-whisper, noScribe e anonimização)"
    )
    transcript_commands = transcript.add_subparsers(dest="transcript_command", required=True)

    initialize = transcript_commands.add_parser(
        "init", help="cria um modelo local de regras de anonimização"
    )
    add_mutation_flags(initialize)

    transcribe = transcript_commands.add_parser(
        "transcribe", help="transcreve áudio/vídeo localmente usando faster-whisper (opcional)"
    )
    transcribe.add_argument("input", type=Path, help="arquivo de áudio ou vídeo local")
    transcribe.add_argument("--model", default=None, help="modelo Whisper (tiny, base, small, medium, large-v3, turbo)")
    transcribe.add_argument("--language", default=None, help="código ISO do idioma (ex: pt, en)")
    transcribe.add_argument("--device", default=None, choices=["auto", "cpu", "cuda"])
    transcribe.add_argument("--compute-type", default="default")
    transcribe.add_argument(
        "--no-vad", action="store_true", help="desativa o filtro VAD (ativo por padrão)"
    )
    transcribe.add_argument(
        "--formats",
        default="json",
        help="formatos separados por vírgula: json, txt, vtt (padrão: json)",
    )
    transcribe.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="diretório de saída dentro de WORKSPACE/ (padrão: WORKSPACE/transcricoes/originais)",
    )
    transcribe.add_argument("--overwrite", action="store_true")
    add_mutation_flags(transcribe)

    sanitize = transcript_commands.add_parser(
        "sanitize", help="gera uma cópia anonimizada de HTML, TXT, VTT, SRT, JSON ou PDF"
    )
    sanitize.add_argument("input", type=Path)
    sanitize.add_argument("--rules", type=Path)
    sanitize.add_argument("--output", type=Path)
    sanitize.add_argument(
        "--format",
        dest="output_format",
        choices=["txt"],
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
    add_mutation_flags(sanitize)

    organize = transcript_commands.add_parser(
        "organize",
        help="organiza o corpus numerado em TXT por participante, sem mover originais",
    )
    organize.add_argument(
        "--interviewer", help="nome do entrevistador a pseudonimizar localmente"
    )
    add_mutation_flags(organize)


def handle_transcript_command(args: argparse.Namespace, paths: ProjectPaths) -> int | None:
    if args.command != "transcript":
        return None

    if args.transcript_command == "init":
        from ..transcript import initialize_rules

        print(initialize_rules(paths, apply=args.apply))
        return 0

    if args.transcript_command == "transcribe":
        from ..transcript_whisper import transcribe_media

        formats = [item.strip() for item in args.formats.split(",") if item.strip()]
        result = transcribe_media(
            args.input,
            paths,
            model=args.model,
            language=args.language,
            device=args.device,
            compute_type=args.compute_type,
            vad_filter=not args.no_vad,
            formats=formats,
            output_dir=args.output_dir,
            overwrite=args.overwrite,
            apply=args.apply,
        )
        print(result.to_json())
        if not args.apply:
            print("Prévia apenas; use --apply para executar a transcrição local.")
        return 0

    if args.transcript_command == "organize":
        from ..transcript_batch import organize_transcripts

        print(
            json.dumps(
                organize_transcripts(paths, interviewer=args.interviewer, apply=args.apply),
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    from ..transcript import sanitize_transcript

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
