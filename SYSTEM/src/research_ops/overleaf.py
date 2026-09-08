"""Isolated Overleaf synchronization for the protected LaTeX layer."""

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
SYNC_STRATEGY = "isolated-clone-v1"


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
        branch: str = "main",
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

    @property
    def latex_path(self) -> Path:
        relative = Path(self.prefix)
        if relative.is_absolute() or ".." in relative.parts:
            raise ConfigurationError(
                f"prefixo Overleaf deve permanecer dentro do projeto: '{self.prefix}'"
            )
        destination = (self.paths.root / relative).resolve()
        try:
            destination.relative_to(self.paths.root)
        except ValueError as exc:
            raise ConfigurationError(
                f"prefixo Overleaf deve permanecer dentro do projeto: '{self.prefix}'"
            ) from exc
        return destination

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

    def _git(
        self, *arguments: str, cwd: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        return self._run(("git", *arguments), cwd=cwd)

    def _is_repository(self) -> bool:
        return self._git("rev-parse", "--is-inside-work-tree").returncode == 0

    def _remote_url(self) -> str | None:
        result = self._git("remote", "get-url", self.remote)
        if result.returncode != 0:
            return None
        return result.stdout.strip() or None

    def _is_clean(self) -> bool:
        result = self._git(
            "status",
            "--porcelain",
            "--untracked-files=all",
            "--",
            self.prefix,
        )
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
            state.get("strategy") != SYNC_STRATEGY
            or state.get("remote") != self.remote
            or state.get("branch") != self.branch
            or state.get("prefix") != self.prefix
            or not state.get("remote_head")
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
            remote=repository and self._remote_url() is not None,
            latex_directory=self.latex_path.is_dir(),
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
                f"diretório LaTeX '{self.prefix}' possui alterações pendentes; "
                "revise e registre as alterações antes de sincronizar"
            )

    def _compile_directory(self, directory: Path) -> None:
        if shutil.which("latexmk") is None:
            raise ConfigurationError("latexmk não instalado; compilação prévia indisponível")
        main = directory / "prodops.tex"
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
                    main.name,
                ),
                cwd=directory,
            )
        if result.returncode != 0:
            tail = "\n".join(result.stdout.splitlines()[-20:])
            raise ResearchOpsError(f"compilação LaTeX falhou:\n{tail}")

    def _clone_remote(self, temporary_root: Path) -> Path:
        remote_url = self._remote_url()
        if remote_url is None:
            raise ConfigurationError(f"remoto Git '{self.remote}' não configurado")
        destination = temporary_root / "repo"
        result = self._git(
            "clone",
            "--branch",
            self.branch,
            "--single-branch",
            "--no-tags",
            remote_url,
            str(destination),
            cwd=temporary_root,
        )
        if result.returncode != 0:
            output = result.stdout.strip()
            lowered = output.casefold()
            if any(
                marker in lowered
                for marker in (
                    "authentication failed",
                    "permission denied",
                    "could not read username",
                    "authorization failed",
                )
            ):
                raise ResearchOpsError(f"autenticação Overleaf falhou:\n{output}")
            raise ResearchOpsError(f"clone do Overleaf falhou:\n{output}")
        return destination

    def _remote_head(self, repository: Path) -> str:
        result = self._git("rev-parse", "HEAD", cwd=repository)
        if result.returncode != 0 or not result.stdout.strip():
            raise ResearchOpsError(
                f"não foi possível identificar {self.remote}/{self.branch}"
            )
        return result.stdout.strip()

    @staticmethod
    def _validate_tree(source: Path) -> None:
        symlinks = [path for path in source.rglob("*") if path.is_symlink()]
        if symlinks:
            names = ", ".join(path.relative_to(source).as_posix() for path in symlinks[:5])
            raise SafetyError(f"Overleaf contém links simbólicos não suportados: {names}")

    def _replace_latex(self, source: Path) -> None:
        self._validate_tree(source)
        destination = self.latex_path
        with tempfile.TemporaryDirectory(
            prefix=".research-ops-overleaf-", dir=destination.parent
        ) as temp:
            staging = Path(temp)
            incoming = staging / "incoming"
            previous = staging / "previous"
            shutil.copytree(
                source,
                incoming,
                ignore=shutil.ignore_patterns(".git"),
            )
            destination.rename(previous)
            try:
                incoming.rename(destination)
            except Exception:
                if not destination.exists() and previous.exists():
                    previous.rename(destination)
                raise

    def _write_pull_state(self, remote_head: str) -> None:
        state = {
            "strategy": SYNC_STRATEGY,
            "pulled_at": datetime.now(timezone.utc).isoformat(),
            "remote": self.remote,
            "branch": self.branch,
            "prefix": self.prefix,
            "remote_head": remote_head,
        }
        with FileLock(self.state_path, self.paths):
            atomic_write_bytes(
                self.state_path,
                (json.dumps(state, indent=2, sort_keys=True) + "\n").encode("utf-8"),
            )

    def pull(self, *, apply: bool) -> str:
        self._preflight()
        if not apply:
            return (
                f"Prévia: clonaria {self.remote}/{self.branch} em diretório temporário, "
                f"compilaria prodops.tex e substituiria somente {self.prefix}"
            )

        with tempfile.TemporaryDirectory(prefix="research-ops-overleaf-pull-") as temp:
            repository = self._clone_remote(Path(temp))
            self._compile_directory(repository)
            remote_head = self._remote_head(repository)
            with FileLock(self.latex_path, self.paths):
                if not self._is_clean():
                    raise SafetyError(
                        f"diretório LaTeX '{self.prefix}' mudou durante o pull; "
                        "nenhum arquivo foi substituído"
                    )
                self._replace_latex(repository)
                self._write_pull_state(remote_head)
        return f"Pull concluído de {self.remote}/{self.branch} para {self.prefix}"

    def _tracked_latex_files(self) -> list[tuple[Path, Path]]:
        result = self._git("ls-files", "-z", "--", self.prefix)
        if result.returncode != 0:
            raise ResearchOpsError("não foi possível listar os arquivos LaTeX do GitHub")
        files: list[tuple[Path, Path]] = []
        prefix_path = Path(self.prefix)
        for raw in result.stdout.split("\0"):
            if not raw:
                continue
            project_relative = Path(raw)
            try:
                latex_relative = project_relative.relative_to(prefix_path)
            except ValueError as exc:
                raise SafetyError(
                    f"arquivo rastreado fora do prefixo esperado: {project_relative}"
                ) from exc
            source = (self.paths.root / project_relative).resolve()
            if source.is_symlink():
                raise SafetyError(
                    f"arquivo LaTeX rastreado é link simbólico não suportado: "
                    f"{project_relative}"
                )
            if source.is_file():
                files.append((source, latex_relative))
        return files

    @staticmethod
    def _clear_clone(repository: Path) -> None:
        for child in repository.iterdir():
            if child.name == ".git":
                continue
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child)
            else:
                child.unlink()

    def _copy_local_into_clone(self, repository: Path) -> None:
        self._clear_clone(repository)
        for source, relative in self._tracked_latex_files():
            destination = repository / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)

    def push(self, *, apply: bool) -> str:
        self._preflight()
        if not self._recent_pull():
            raise SafetyError(
                "push bloqueado: execute um pull isolado bem-sucedido e recente primeiro"
            )
        if not apply:
            return (
                f"Prévia: compilaria {self.prefix}/prodops.tex, clonaria "
                f"{self.remote}/{self.branch} em diretório temporário e enviaria "
                "somente os arquivos LaTeX rastreados pelo GitHub"
            )

        self._compile_directory(self.latex_path)
        with tempfile.TemporaryDirectory(prefix="research-ops-overleaf-push-") as temp:
            repository = self._clone_remote(Path(temp))
            remote_head = self._remote_head(repository)
            expected_head = self._state().get("remote_head")
            if remote_head != expected_head:
                raise SafetyError(
                    "Overleaf mudou desde o último pull; execute pull novamente antes do push"
                )
            self._copy_local_into_clone(repository)
            add = self._git("add", "-A", cwd=repository)
            if add.returncode != 0:
                raise ResearchOpsError(f"preparação do push falhou:\n{add.stdout.strip()}")
            changed = self._git("diff", "--cached", "--quiet", cwd=repository).returncode
            if changed == 0:
                return "Overleaf já está sincronizado; nenhum push necessário"
            if changed != 1:
                raise ResearchOpsError("não foi possível comparar a cópia temporária")
            commit = self._git(
                "-c",
                "user.name=Research-Ops",
                "-c",
                "user.email=research-ops@localhost",
                "commit",
                "-m",
                "Sincroniza manuscrito via Research-Ops",
                cwd=repository,
            )
            if commit.returncode != 0:
                raise ResearchOpsError(f"commit temporário falhou:\n{commit.stdout.strip()}")
            result = self._git(
                "push",
                "origin",
                f"HEAD:refs/heads/{self.branch}",
                cwd=repository,
            )
            if result.returncode != 0:
                raise ResearchOpsError(f"push Overleaf falhou:\n{result.stdout.strip()}")
            self._write_pull_state(self._remote_head(repository))
        return f"Push concluído de {self.prefix} para {self.remote}/{self.branch}"


def status_dict(status: OverleafStatus) -> dict[str, bool]:
    return asdict(status)
