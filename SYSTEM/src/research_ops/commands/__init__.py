"""Shared CLI helpers for modular Research-Ops command handlers."""

from __future__ import annotations

import argparse
from dataclasses import asdict


def add_mutation_flags(parser: argparse.ArgumentParser) -> None:
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--apply", action="store_true", help="aplica as alterações mostradas na prévia"
    )
    group.add_argument(
        "--dry-run",
        action="store_true",
        help="alias temporário para o modo de prévia, que já é o padrão",
    )


def print_result(result: object) -> None:
    if hasattr(result, "__dataclass_fields__"):
        values = asdict(result)  # type: ignore[arg-type]
        print(f"{values['status']}: {values['identifier']} — {values['detail']}")
    else:
        print(result)
