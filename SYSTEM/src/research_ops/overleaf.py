"""Defensive Git-subtree synchronization for the protected LaTeX layer."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .config import ProjectPaths
from .errors import ConfigurationError, ResearchOpsError, SafetyError
from .storage import FileLock, atomic_write_bytes

Runner = Callable[..., subprocess.CompletedProcess[str]]


@dataclass(frozen=True)
class OverleafStatus:
    repository: bool
    remote: bool
    latex_directory: bool
    clean: bool
    compiler: bool
    recent_pull: bool


class OverleafService:
    def __init__(
        self,
        paths: ProjectPaths | None = None,
        *,
        remote: str = "overleaf",
        branch: str = "master",
        prefix: str = "WORKSPACE/latex",
        max_pull_age_hours: float = 24,
        runner: Runner | None = None,
    ) -> None:
        self.paths = paths or ProjectPaths()
        self.remote = remote
        self.branch = branch
        self.prefix = prefix
        self.max_pull_age = timedelta(hours=max_pull_age_hours)
        self.runner = runner or subprocess.run

    @property
    def state_path(self) -> Path:
        return self.paths.state / "overleaf-pull.json"

    def _run(
        self, command: Sequence[str], *, check: bool = False, cwd: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        return self.runner(
            list(command),
            cwd=str(cwd or self.paths.root),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=check,
        )

    def _git(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return self._run(("git", *arguments))

    def _is_repository(self) -> bool:
        return self._git("rev-parse", "--is-inside-work-tree").returncode == 0

    def _has_remote(self) -> bool:
        result = self._git("remote")
        return result.returncode == 0 and self.remote in result.stdout.split()

    def _is_clean(self) -> bool:
        result = self._git("status", "--porcelain", "--untracked-files=all")
        return result.returncode == 0 and not result.stdout.strip()

    def _state(self) -> dict[str, Any]:
        if not self.state_path.is_file():
            return {}
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _recent_pull(self) -> bool:
        state = self._state()
        if (
            state.get("remote") != self.remote
            or state.get("branch") != self.branch
            or state.get("prefix") != self.prefix
        ):
            return False
        try:
            pulled_at = datetime.fromisoformat(state["pulled_at"])
        except (KeyError, TypeError, ValueError):
            return False
        if pulled_at.tzinfo is None:
            pulled_at = pulled_at.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) - pulled_at <= self.max_pull_age

    def status(self) -> OverleafStatus:
        repository = self._is_repository()
        return OverleafStatus(
            repository=repository,
            remote=repository and self._has_remote(),
            latex_directory=(self.paths.root / self.prefix).is_dir(),
            clean=repository and self._is_clean(),
            compiler=shutil.which("latexmk") is not None,
            recent_pull=self._recent_pull(),
        )

    def _preflight(self, *, require_clean: bool = True) -> None:
        status = self.status()
        if not status.repository:
            raise ConfigurationError("o diretório raiz não é um repositório Git")
        if not status.remote:
            raise ConfigurationError(f"remoto Git '{self.remote}' não configurado")
        if not status.latex_directory:
            raise ConfigurationError(f"prefixo '{self.prefix}' não existe")
        if require_clean and not status.clean:
            raise SafetyError(
                "árvore Git suja; revise e registre as alterações antes de sincronizar"
            )

    def _compile(self) -> None:
        if shutil.which("latexmk") is None:
            raise ConfigurationError("latexmk não instalado; compilação prévia indisponível")
        main = self.paths.root / self.prefix / "main.tex"
        if not main.is_file():
            raise ConfigurationError(f"manuscrito principal ausente: {main}")
        with tempfile.TemporaryDirectory(prefix="research-ops-latex-") as temp:
            result = self._run(
                (
                    "latexmk",
                    "-pdf",
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    f"-outdir={temp}",
                    str(main),
                )
            )
        if result.returncode != 0:
            tail = "\n".join(result.stdout.splitlines()[-20:])
            raise ResearchOpsError(f"compilação LaTeX falhou:\n{tail}")

    def pull(self, *, apply: bool) -> str:
        self._preflight()
        command = (
            "git",
            "subtree",
            "pull",
            f"--prefix={self.prefix}",
            self.remote,
            self.branch,
            "--squash",
        )
        if not apply:
            return "Prévia: " + " ".join(command)
        result = self._run(command)
        if result.returncode != 0:
            conflict = "conflict" in result.stdout.casefold()
            message = (
                "conflito detectado; resolução automática proibida"
                if conflict
                else "pull falhou"
            )
            raise ResearchOpsError(f"{message}:\n{result.stdout.strip()}")
        self._compile()
        head = self._git("rev-parse", "HEAD")
        state = {
            "pulled_at": datetime.now(timezone.utc).isoformat(),
            "remote": self.remote,
            "branch": self.branch,
            "prefix": self.prefix,
            "head": head.stdout.strip() if head.returncode == 0 else "",
        }
        with FileLock(self.state_path, self.paths):
            atomic_write_bytes(
                self.state_path,
                (json.dumps(state, indent=2, sort_keys=True) + "\n").encode("utf-8"),
            )
        return f"Pull concluído de {self.remote}/{self.branch} para {self.prefix}"

    def push(self, *, apply: bool) -> str:
        self._preflight()
        if not self._recent_pull():
            raise SafetyError(
                "push bloqueado: execute um pull bem-sucedido e recente primeiro"
            )
        command = (
            "git",
            "subtree",
            "push",
            f"--prefix={self.prefix}",
            self.remote,
            self.branch,
        )
        if not apply:
            return "Prévia: compilaria e executaria " + " ".join(command)
        self._compile()
        result = self._run(command)
        if result.returncode != 0:
            raise ResearchOpsError(f"push falhou:\n{result.stdout.strip()}")
        return f"Push concluído de {self.prefix} para {self.remote}/{self.branch}"


def status_dict(status: OverleafStatus) -> dict[str, bool]:
    return asdict(status)
