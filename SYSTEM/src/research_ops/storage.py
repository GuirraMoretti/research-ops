"""Cross-platform locks, atomic writes, and protected-data sentinels."""

from __future__ import annotations

import hashlib
import os
import tempfile
from contextlib import AbstractContextManager
from pathlib import Path
from typing import BinaryIO

from .config import ProjectPaths

try:  # pragma: no cover - selected by platform
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

try:  # pragma: no cover - selected by platform
    import msvcrt
except ImportError:  # pragma: no cover
    msvcrt = None


class FileLock(AbstractContextManager["FileLock"]):
    """An advisory exclusive lock stored outside protected research directories."""

    def __init__(self, target: Path, paths: ProjectPaths | None = None) -> None:
        resolved = Path(target).resolve()
        project = paths or ProjectPaths()
        digest = hashlib.sha256(str(resolved).encode("utf-8")).hexdigest()
        self.path = project.state / "locks" / f"{digest}.lock"
        self._handle: BinaryIO | None = None

    def __enter__(self) -> FileLock:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = self.path.open("a+b")
        self._handle.seek(0)
        if self._handle.read(1) == b"":
            self._handle.write(b"\0")
            self._handle.flush()
        self._handle.seek(0)
        if fcntl is not None:
            fcntl.flock(self._handle.fileno(), fcntl.LOCK_EX)
        elif msvcrt is not None:  # pragma: no cover - Windows
            msvcrt.locking(self._handle.fileno(), msvcrt.LK_LOCK, 1)
        return self

    def __exit__(self, *_args: object) -> None:
        if self._handle is None:
            return
        if fcntl is not None:
            fcntl.flock(self._handle.fileno(), fcntl.LOCK_UN)
        elif msvcrt is not None:  # pragma: no cover - Windows
            self._handle.seek(0)
            msvcrt.locking(self._handle.fileno(), msvcrt.LK_UNLCK, 1)
        self._handle.close()
        self._handle = None


def atomic_write_bytes(path: Path, content: bytes) -> None:
    """Replace a file atomically while preserving its existing permissions."""

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    existing_mode = destination.stat().st_mode if destination.exists() else None
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "wb", dir=destination.parent, delete=False
        ) as handle:
            temporary = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if existing_mode is not None:
            os.chmod(temporary, existing_mode)
        os.replace(temporary, destination)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def locked_atomic_write_text(
    path: Path, content: str, paths: ProjectPaths | None = None
) -> None:
    with FileLock(path, paths):
        atomic_write_bytes(Path(path), content.encode("utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def protected_snapshot(root: Path) -> dict[str, str]:
    """Hash every protected user file without following symlinks."""

    root = Path(root).resolve()
    result: dict[str, str] = {}
    candidates: list[Path] = []
    for directory in (
        root / "WORKSPACE",
        root / "workspace",  # Compatibility sentinels for pre-0.2 installations.
        root / "latex",
    ):
        if directory.is_dir():
            candidates.extend(path for path in directory.rglob("*") if path.is_file())
    for env_file in (root / "WORKSPACE" / ".env", root / ".env"):
        if env_file.is_file():
            candidates.append(env_file)
    for path in sorted(candidates):
        result[path.relative_to(root).as_posix()] = sha256_file(path)
    return result
