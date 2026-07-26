#!/usr/bin/env python3
"""Generate the positive manifest for the tracked SYSTEM layer."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "SYSTEM" / "src"))
PATH_LIST = ROOT / "SYSTEM" / "system-files.txt"
MANIFEST = ROOT / "SYSTEM" / "manifest.json"


def main() -> None:
    from research_ops.system_update import validate_system_path

    paths = [
        validate_system_path(line.strip())
        for line in PATH_LIST.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    if len(paths) != len(set(paths)):
        raise SystemExit("SYSTEM/system-files.txt contém caminhos duplicados")
    files: dict[str, str] = {}
    for relative in paths:
        path = ROOT / relative
        if not path.is_file():
            raise SystemExit(f"arquivo de sistema ausente: {relative}")
        files[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    payload = {
        "schema_version": 1,
        "version": (ROOT / "SYSTEM" / "VERSION").read_text(encoding="utf-8").strip(),
        "files": dict(sorted(files.items())),
    }
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=ROOT, delete=False
        ) as handle:
            temporary = Path(handle.name)
            json.dump(payload, handle, indent=2, ensure_ascii=False, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, MANIFEST)
        temporary = None
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


if __name__ == "__main__":
    main()
