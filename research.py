#!/usr/bin/env python3
"""Single supported entrypoint for Research-Ops."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SYSTEM_SOURCE = ROOT / "SYSTEM" / "src"
sys.path.insert(0, str(SYSTEM_SOURCE))

from research_ops.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
