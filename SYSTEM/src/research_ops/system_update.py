"""Manifest-constrained system updates and recoverable rollback."""

from __future__ import annotations

import json
import re
import shutil
import stat
import tempfile
import urllib.request
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from .config import ProjectPaths
from .errors import ConfigurationError, ResearchOpsError, SafetyError
from .storage import FileLock, atomic_write_bytes, protected_snapshot, sha256_file

MANIFEST_NAME = "SYSTEM/manifest.json"
VERSION_NAME = "SYSTEM/VERSION"
PROTECTED_ROOTS = {
    "WORKSPACE",
    "workspace",
    "latex",
    ".git",
    ".research-ops",
}
PROTECTED_SUFFIXES = {".pdf", ".bib", ".tex", ".key", ".pem", ".p12", ".pfx"}


@dataclass(frozen=True)
class Manifest:
    version: str
    files: dict[str, str]


@dataclass(frozen=True)
class UpdatePlan:
    current_version: str
    target_version: str
    added: list[str]
    changed: list[str]
    removed: list[str]
    locally_modified: list[str]


def validate_system_path(raw_path: str) -> str:
    """Validate one positive-manifest path against all user-data boundaries."""

    if not isinstance(raw_path, str) or not raw_path or "\\" in raw_path:
        raise SafetyError(f"caminho inválido no manifesto: {raw_path!r}")
    path = PurePosixPath(raw_path)
    if path.is_absolute() or ".." in path.parts or "." in path.parts:
        raise SafetyError(f"caminho inseguro no manifesto: {raw_path}")
    normalized = path.as_posix()
    if normalized != raw_path or path.parts[0] in PROTECTED_ROOTS:
        raise SafetyError(f"caminho protegido no manifesto: {raw_path}")
    if path.parts[:2] == ("SYSTEM", ".state"):
        raise SafetyError(f"estado operacional protegido no manifesto: {raw_path}")
    if normalized == ".env" or (
        path.name.startswith(".env") and normalized != ".env.example"
    ):
        raise SafetyError(f"credencial protegida no manifesto: {raw_path}")
    if path.suffix.casefold() in PROTECTED_SUFFIXES:
        raise SafetyError(f"artefato de pesquisa proibido no manifesto: {raw_path}")
    lowered = path.name.casefold()
    if any(marker in lowered for marker in ("credential", "secret", "private_key")):
        raise SafetyError(f"possível credencial proibida no manifesto: {raw_path}")
    return normalized


def safe_system_destination(root: Path, relative: str) -> Path:
    """Reject installed symlinks that could redirect a system write into user data."""

    validate_system_path(relative)
    root = Path(root).resolve()
    destination = root / relative
    current = root
    for part in PurePosixPath(relative).parts:
        current /= part
        if current.is_symlink():
            raise SafetyError(f"link simbólico instalado bloqueia atualização: {relative}")
    return destination


def load_manifest(root: Path) -> Manifest:
    path = Path(root) / MANIFEST_NAME
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigurationError(f"manifesto ausente: {path}") from exc
    except (OSError, ValueError) as exc:
        raise ConfigurationError(f"manifesto inválido: {path}") from exc
    if payload.get("schema_version") != 1:
        raise ConfigurationError("schema_version do manifesto deve ser 1")
    version = payload.get("version")
    files = payload.get("files")
    if not isinstance(version, str) or not isinstance(files, dict):
        raise ConfigurationError("manifesto deve declarar version e files")
    checked: dict[str, str] = {}
    for raw_path, digest in files.items():
        path_value = validate_system_path(raw_path)
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ConfigurationError(f"hash SHA-256 inválido para {raw_path}")
        checked[path_value] = digest
    if VERSION_NAME not in checked:
        raise ConfigurationError("o manifesto deve incluir VERSION")
    return Manifest(version=version, files=checked)


def _version_tuple(value: str) -> tuple[int, int, int]:
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", value.strip())
    if not match:
        raise ConfigurationError(f"versão semântica inválida: {value}")
    return tuple(int(part) for part in match.groups())  # type: ignore[return-value]


def verify_release(root: Path) -> Manifest:
    root = Path(root)
    manifest = load_manifest(root)
    expected = set(manifest.files)
    actual = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and path.relative_to(root).as_posix() != MANIFEST_NAME
    }
    extras = sorted(actual - expected)
    if extras:
        raise SafetyError(f"release contém arquivos não declarados: {', '.join(extras)}")
    missing = sorted(expected - actual)
    if missing:
        raise SafetyError(f"release incompleta: {', '.join(missing)}")
    for relative, expected_hash in manifest.files.items():
        path = root / relative
        has_symlink_parent = any(
            parent.is_symlink() for parent in path.parents if parent != root
        )
        if path.is_symlink() or has_symlink_parent:
            raise SafetyError(f"links simbólicos são proibidos em releases: {relative}")
        if sha256_file(path) != expected_hash:
            raise SafetyError(f"hash divergente na release: {relative}")
    version_file = (root / VERSION_NAME).read_text(encoding="utf-8").strip()
    if version_file != manifest.version:
        raise SafetyError("VERSION e manifesto declaram versões diferentes")
    _version_tuple(manifest.version)
    return manifest


def verify_installed(root: Path, manifest: Manifest) -> None:
    """Verify declared installed files while ignoring protected and local state."""

    for relative, expected_hash in manifest.files.items():
        path = safe_system_destination(root, relative)
        if not path.is_file() or sha256_file(path) != expected_hash:
            raise SafetyError(f"instalação divergente após atualização: {relative}")
    if (Path(root) / VERSION_NAME).read_text(encoding="utf-8").strip() != manifest.version:
        raise SafetyError("VERSION instalado diverge do manifesto")


def _safe_extract(archive: Path, destination: Path) -> None:
    with zipfile.ZipFile(archive) as bundle:
        for member in bundle.infolist():
            relative = PurePosixPath(member.filename)
            if relative.is_absolute() or ".." in relative.parts:
                raise SafetyError(f"entrada insegura no ZIP: {member.filename}")
            mode = member.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise SafetyError(f"link simbólico proibido no ZIP: {member.filename}")
        bundle.extractall(destination)


def _release_root(extracted: Path) -> Path:
    if (extracted / MANIFEST_NAME).is_file():
        return extracted
    candidates = [
        child
        for child in extracted.iterdir()
        if child.is_dir() and (child / MANIFEST_NAME).is_file()
    ]
    if len(candidates) != 1:
        raise ConfigurationError("não foi possível localizar a raiz da release")
    return candidates[0]


@contextmanager
def materialize_release(source: str | Path) -> Iterator[Path]:
    """Yield a validated-layout release directory from a directory, ZIP, or URL."""

    source_text = str(source)
    local = Path(source_text)
    if local.is_dir():
        yield local.resolve()
        return
    with tempfile.TemporaryDirectory(prefix="research-ops-release-") as temp:
        temp_path = Path(temp)
        archive = local if local.is_file() else temp_path / "release.zip"
        if not local.is_file():
            try:
                with urllib.request.urlopen(source_text, timeout=30) as response:
                    archive.write_bytes(response.read())
            except OSError as exc:
                raise ResearchOpsError(f"falha ao baixar release: {exc}") from exc
        _safe_extract(archive, temp_path / "extracted")
        yield _release_root(temp_path / "extracted")


class SystemUpdater:
    def __init__(self, paths: ProjectPaths | None = None) -> None:
        self.paths = paths or ProjectPaths()

    @property
    def backup_root(self) -> Path:
        return self.paths.state / "backups"

    @property
    def lock_target(self) -> Path:
        return self.paths.state / "system-update"

    def local_status(self) -> dict[str, list[str] | str]:
        manifest = load_manifest(self.paths.root)
        missing: list[str] = []
        modified: list[str] = []
        for relative, expected in manifest.files.items():
            path = safe_system_destination(self.paths.root, relative)
            if not path.is_file():
                missing.append(relative)
            elif sha256_file(path) != expected:
                modified.append(relative)
        return {
            "version": manifest.version,
            "missing": missing,
            "modified": modified,
        }

    def plan(self, release_root: Path) -> UpdatePlan:
        current = load_manifest(self.paths.root)
        target = verify_release(release_root)
        current_paths = set(current.files)
        target_paths = set(target.files)
        locally_modified = [
            relative
            for relative, expected in current.files.items()
            if not safe_system_destination(self.paths.root, relative).is_file()
            or sha256_file(safe_system_destination(self.paths.root, relative)) != expected
        ]
        return UpdatePlan(
            current_version=current.version,
            target_version=target.version,
            added=sorted(target_paths - current_paths),
            changed=sorted(
                relative
                for relative in current_paths & target_paths
                if current.files[relative] != target.files[relative]
            ),
            removed=sorted(current_paths - target_paths),
            locally_modified=sorted(locally_modified),
        )

    def check(self, source: str | Path | None = None) -> dict[str, Any]:
        result: dict[str, Any] = {"local": self.local_status()}
        if source is not None:
            with materialize_release(source) as release:
                result["update"] = asdict(self.plan(release))
        return result

    def _backup(
        self, current: Manifest, target: Manifest, protected_before: dict[str, str]
    ) -> Path:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        backup = self.backup_root / stamp
        files_root = backup / "files"
        all_paths = sorted(
            set(current.files)
            | set(target.files)
            | {MANIFEST_NAME}
        )
        existing: list[str] = []
        file_modes: dict[str, int] = {}
        for relative in all_paths:
            validate_system_path(relative) if relative != MANIFEST_NAME else None
            source = (
                self.paths.root / relative
                if relative == MANIFEST_NAME
                else safe_system_destination(self.paths.root, relative)
            )
            if source.is_file():
                destination = files_root / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
                existing.append(relative)
                file_modes[relative] = stat.S_IMODE(source.stat().st_mode)
        metadata = {
            "schema_version": 1,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "rolled_back": False,
            "existing_files": existing,
            "file_modes": file_modes,
            "applied_files": sorted(set(target.files) | {MANIFEST_NAME}),
            "protected_snapshot": protected_before,
        }
        atomic_write_bytes(
            backup / "backup.json",
            (json.dumps(metadata, indent=2, sort_keys=True) + "\n").encode("utf-8"),
        )
        return backup

    def _restore(self, backup: Path, *, mark_rolled_back: bool) -> None:
        metadata_path = backup / "backup.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        existing = set(metadata["existing_files"])
        applied = set(metadata["applied_files"])
        for relative in sorted(applied - existing, reverse=True):
            if relative != MANIFEST_NAME:
                validate_system_path(relative)
            destination = (
                self.paths.root / relative
                if relative == MANIFEST_NAME
                else safe_system_destination(self.paths.root, relative)
            )
            if destination.is_file() or destination.is_symlink():
                destination.unlink()
        for relative in sorted(existing):
            if relative != MANIFEST_NAME:
                validate_system_path(relative)
            source = backup / "files" / relative
            destination = (
                self.paths.root / relative
                if relative == MANIFEST_NAME
                else safe_system_destination(self.paths.root, relative)
            )
            destination.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_bytes(destination, source.read_bytes())
            mode = metadata.get("file_modes", {}).get(relative)
            if isinstance(mode, int):
                destination.chmod(mode)
        if mark_rolled_back:
            metadata["rolled_back"] = True
            metadata["rolled_back_at"] = datetime.now(timezone.utc).isoformat()
            atomic_write_bytes(
                metadata_path,
                (json.dumps(metadata, indent=2, sort_keys=True) + "\n").encode("utf-8"),
            )

    def update(
        self,
        source: str | Path,
        *,
        apply: bool,
        allow_downgrade: bool = False,
    ) -> tuple[UpdatePlan, Path | None]:
        with materialize_release(source) as release:
            plan = self.plan(release)
            if (
                _version_tuple(plan.target_version) < _version_tuple(plan.current_version)
                and not allow_downgrade
            ):
                raise SafetyError("downgrade bloqueado; use --allow-downgrade explicitamente")
            if not apply:
                return plan, None
            with FileLock(self.lock_target, self.paths):
                current = load_manifest(self.paths.root)
                target = verify_release(release)
                protected_before = protected_snapshot(self.paths.root)
                backup = self._backup(current, target, protected_before)
                try:
                    for relative in sorted(set(current.files) - set(target.files)):
                        destination = safe_system_destination(
                            self.paths.root, relative
                        )
                        if destination.is_file() or destination.is_symlink():
                            destination.unlink()
                    for relative in sorted(target.files):
                        source_path = release / relative
                        destination = safe_system_destination(
                            self.paths.root, relative
                        )
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        atomic_write_bytes(destination, source_path.read_bytes())
                    atomic_write_bytes(
                        self.paths.root / MANIFEST_NAME,
                        (release / MANIFEST_NAME).read_bytes(),
                    )
                    if protected_snapshot(self.paths.root) != protected_before:
                        raise SafetyError("sentinelas protegidas mudaram durante a atualização")
                    verify_installed(self.paths.root, target)
                except Exception:
                    self._restore(backup, mark_rolled_back=False)
                    raise
                return plan, backup

    def _latest_backup(self) -> Path:
        if not self.backup_root.is_dir():
            raise ConfigurationError("nenhum backup de sistema disponível")
        candidates: list[Path] = []
        for child in self.backup_root.iterdir():
            metadata_path = child / "backup.json"
            if not metadata_path.is_file():
                continue
            try:
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not metadata.get("rolled_back"):
                candidates.append(child)
        if not candidates:
            raise ConfigurationError("nenhum backup pendente de rollback")
        return sorted(candidates)[-1]

    def rollback(self, *, apply: bool) -> Path:
        backup = self._latest_backup()
        if not apply:
            return backup
        with FileLock(self.lock_target, self.paths):
            protected_before = protected_snapshot(self.paths.root)
            self._restore(backup, mark_rolled_back=True)
            if protected_snapshot(self.paths.root) != protected_before:
                raise SafetyError("sentinelas protegidas mudaram durante o rollback")
        return backup
