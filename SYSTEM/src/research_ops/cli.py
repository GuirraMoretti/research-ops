"""Unified command-line interface for every Research-Ops workflow."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from .commands.core import handle_core_command, register_core_commands
from .commands.integrations import (
    handle_integration_command,
    register_integration_commands,
)
from .commands.transcript import handle_transcript_command, register_transcript_commands
from .config import DEFAULT_ROOT, ProjectPaths
from .errors import ResearchOpsError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="research.py", description="Research-Ops")
    subcommands = parser.add_subparsers(dest="command", required=True)
    register_core_commands(subcommands)
    register_integration_commands(subcommands)
    register_transcript_commands(subcommands)
    return parser


def main(argv: Sequence[str] | None = None, *, root: Path | None = None) -> int:
    args = build_parser().parse_args(argv)
    paths = ProjectPaths(root or DEFAULT_ROOT)
    try:
        for handler in (
            handle_core_command,
            handle_integration_command,
            handle_transcript_command,
        ):
            code = handler(args, paths)
            if code is not None:
                return code
        raise ResearchOpsError(f"comando desconhecido: {args.command}")
    except (ResearchOpsError, OSError, ValueError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2
