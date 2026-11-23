#!/usr/bin/env python3
"""Single supported entrypoint for Research-Ops."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _maybe_reexec_venv() -> None:
    """Re-exec inside the local .venv when invoked with a global Python."""
    if sys.flags.no_site or os.environ.get("RESEARCH_OPS_NO_VENV_REEXEC"):
        return
    venv_dir = ROOT / ".venv"
    if not venv_dir.is_dir():
        return
    if Path(sys.prefix).resolve() == venv_dir.resolve():
        return
    candidate = (
        venv_dir / "Scripts" / "python.exe"
        if os.name == "nt"
        else venv_dir / "bin" / "python"
    )
    if candidate.is_file():
        env = dict(os.environ)
        env["RESEARCH_OPS_NO_VENV_REEXEC"] = "1"
        os.execve(str(candidate), [str(candidate), *sys.argv], env)


_maybe_reexec_venv()

SYSTEM_SOURCE = ROOT / "SYSTEM" / "src"
sys.path.insert(0, str(SYSTEM_SOURCE))

from research_ops.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
