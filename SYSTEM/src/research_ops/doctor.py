"""Offline-first environment diagnostics with optional read-only network probes."""

from __future__ import annotations

import importlib.metadata
import json
import os
import shutil
import stat
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .config import ProjectPaths, active_addons, load_project_env, project_env_path
from .system_update import SystemUpdater


@dataclass(frozen=True)
class Check:
    name: str
    status: str
    detail: str


CORE_DEPENDENCIES = {
    "requests": "2.34.2",
    "python-dotenv": "1.2.2",
    "pyzotero": "1.13.2",
    "bibtexparser": "1.4.4",
}


class Doctor:
    def __init__(self, paths: ProjectPaths | None = None) -> None:
        self.paths = paths or ProjectPaths()
        self.checks: list[Check] = []

    def add(self, name: str, status: str, detail: str) -> None:
        self.checks.append(Check(name, status, detail))

    def _python(self) -> None:
        version = sys.version_info
        status = "ok" if (3, 10) <= version[:2] <= (3, 12) else "error"
        self.add(
            "python",
            status,
            f"{version.major}.{version.minor}.{version.micro}; suportado: 3.10–3.12",
        )
        venv = self.paths.root / ".venv"
        if not venv.is_dir():
            self.add("venv", "warn", ".venv ausente; crie com python -m venv .venv")
        elif Path(sys.prefix).resolve() == venv.resolve():
            self.add("venv", "ok", f"ambiente ativo: {venv}")
        else:
            self.add("venv", "warn", ".venv existe, mas este Python não está dentro dele")

    def _dependencies(self) -> None:
        for package, expected in CORE_DEPENDENCIES.items():
            try:
                installed = importlib.metadata.version(package)
            except importlib.metadata.PackageNotFoundError:
                severity = "error" if package == "requests" else "warn"
                self.add(
                    f"dependency:{package}",
                    severity,
                    f"ausente; versão fixada esperada: {expected}",
                )
                continue
            status = "ok" if installed == expected else "warn"
            self.add(
                f"dependency:{package}",
                status,
                f"instalada={installed}; fixada={expected}",
            )

    def _credentials(self) -> dict[str, str]:
        env = load_project_env(self.paths)
        env_path = self.paths.workspace / ".env"
        if env_path.is_file() and os.name != "nt":
            mode = stat.S_IMODE(env_path.stat().st_mode)
            if mode & 0o077:
                self.add(
                    "env-permissions",
                    "warn",
                    f"{env_path} está {mode:o}; recomendado: chmod 600 WORKSPACE/.env",
                )
            else:
                self.add("env-permissions", "ok", f"{env_path} não é público")
        elif env_path.is_file():
            self.add("env-permissions", "ok", ".env presente; ACL não avaliada no Windows")
        else:
            self.add(
                "env-file",
                "info",
                (
                    "credenciais opcionais ausentes em WORKSPACE/.env ou "
                    f"{project_env_path(self.paths)}"
                ),
            )
        if env.get("UNPAYWALL_EMAIL", "").strip():
            self.add("unpaywall-config", "ok", "e-mail de contato configurado")
        else:
            self.add(
                "unpaywall-config",
                "info",
                "UNPAYWALL_EMAIL ausente; downloads de PDF ficarão bloqueados",
            )
        return env

    def _addons(self, env: dict[str, str]) -> None:
        """Report addon status grouped as active / inactive."""
        addons = active_addons(self.paths, env)

        _labels = {
            "zotero": "Zotero — biblioteca de referências",
            "overleaf": "Overleaf — sincronização LaTeX",
            "conferences": "Conferências — submissões e reviews",
            "whisper": "Whisper — transcrição local com faster-whisper",
        }
        _hints = {
            "zotero": "configure ZOTERO_API_KEY e ZOTERO_GROUP_ID em WORKSPACE/.env",
            "overleaf": (
                "configure OVERLEAF_ENABLED=true em WORKSPACE/.env "
                "e git remote add overleaf <URL>"
            ),
            "conferences": "addon ativado automaticamente com o primeiro 'conference add'",
            "whisper": "instale o extra opcional com 'pip install -e \".[whisper]\"'",
        }

        for addon_id, is_active in addons.items():
            label = _labels.get(addon_id, addon_id)
            if is_active:
                self.add(f"addon:{addon_id}", "ok", f"ativo — {label}")
            else:
                hint = _hints.get(addon_id, "configure para ativar")
                self.add(f"addon:{addon_id}", "info", f"inativo (opcional) — {hint}")


    def _structure(self) -> None:
        required = [
            self.paths.workspace,
            self.paths.latex,
            self.paths.context,
            self.paths.inbox,
            self.paths.blacklist,
        ]
        missing = [str(path.relative_to(self.paths.root)) for path in required if not path.exists()]
        self.add(
            "workspace-structure",
            "error" if missing else "ok",
            f"ausentes: {', '.join(missing)}" if missing else "estrutura protegida presente",
        )
        legacy_paths = [
            path
            for path in (
                self.paths.root / "workspace",
                self.paths.root / "latex",
                self.paths.root / ".env",
            )
            if path.exists()
        ]
        self.add(
            "layout",
            "error" if legacy_paths else "ok",
            (
                "layout anterior ainda presente: "
                + ", ".join(str(path.relative_to(self.paths.root)) for path in legacy_paths)
                if legacy_paths
                else "WORKSPACE e SYSTEM separados"
            ),
        )
        skill_root = self.paths.root / ".agents" / "skills"
        expected = {"research-ops"}
        discovered = {
            child.name
            for child in skill_root.iterdir()
            if child.is_dir() and (child / "SKILL.md").is_file()
        } if skill_root.is_dir() else set()
        missing_skills = sorted(expected - discovered)
        self.add(
            "skills",
            "error" if missing_skills else "ok",
            (
                f"não descobertas: {', '.join(missing_skills)}"
                if missing_skills
                else f"descobertas em {skill_root.relative_to(self.paths.root)}"
            ),
        )
        legacy = self.paths.root / ".agent"
        self.add(
            "canonical-skill-path",
            "error" if legacy.exists() else "ok",
            (
                "somente o diretório canônico está ativo"
                if not legacy.exists()
                else "diretório legado ainda existe"
            ),
        )
        try:
            status = SystemUpdater(self.paths).local_status()
            modified = list(status["modified"]) + list(status["missing"])
            self.add(
                "system-manifest",
                "warn" if modified else "ok",
                (
                    f"arquivos locais divergentes: {', '.join(modified)}"
                    if modified
                    else f"versão {status['version']} íntegra"
                ),
            )
        except Exception as exc:
            self.add("system-manifest", "error", str(exc))

    def _git(self) -> None:
        if shutil.which("git") is None:
            self.add("git", "error", "executável git não encontrado")
            return
        repository = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=self.paths.root,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        if repository.returncode != 0:
            self.add("git", "warn", "raiz não é um repositório Git")
            return
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=self.paths.root,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        self.add(
            "git",
            "warn" if status.stdout.strip() else "ok",
            "árvore possui alterações locais" if status.stdout.strip() else "árvore limpa",
        )
        tracked_env = subprocess.run(
            ["git", "ls-files", "--error-unmatch", "WORKSPACE/.env"],
            cwd=self.paths.root,
            text=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        self.add(
            "credential-tracking",
            "error" if tracked_env.returncode == 0 else "ok",
            (
                "WORKSPACE/.env está rastreado pelo Git"
                if tracked_env.returncode == 0
                else "WORKSPACE/.env não rastreado"
            ),
        )
        sensitive_transcript_files = [
            "WORKSPACE/transcricoes/mapeamento_participantes.json",
            "WORKSPACE/transcricoes/regras_anonimizacao.json",
        ]
        tracked_sensitive = [
            rel
            for rel in sensitive_transcript_files
            if subprocess.run(
                ["git", "ls-files", "--error-unmatch", rel],
                cwd=self.paths.root,
                text=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            ).returncode
            == 0
        ]
        self.add(
            "privacy-tracking",
            "error" if tracked_sensitive else "ok",
            (
                f"arquivos sensíveis rastreados pelo Git: {', '.join(tracked_sensitive)}"
                if tracked_sensitive
                else "mapas privados de transcrição não rastreados"
            ),
        )
        remotes = subprocess.run(
            ["git", "remote"],
            cwd=self.paths.root,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        configured = "overleaf" in remotes.stdout.split()
        self.add(
            "overleaf-config",
            "ok" if configured else "info",
            "remoto opcional configurado" if configured else "remoto opcional não configurado",
        )

    def _strict_network(self, env: dict[str, str]) -> None:
        try:
            import requests
        except ImportError:
            self.add(
                "network:http",
                "error",
                "requests não instalado; sondagens estritas indisponíveis",
            )
            return
        for name, url in (
            ("network:openalex", "https://api.openalex.org/works?per-page=1"),
            ("network:crossref", "https://api.crossref.org/works?rows=1"),
        ):
            try:
                response = requests.get(url, timeout=10)
                self.add(
                    name,
                    "ok" if response.status_code == 200 else "error",
                    f"HTTP {response.status_code}",
                )
            except requests.RequestException as exc:
                self.add(name, "error", f"{type(exc).__name__}: {exc}")
        if env.get("ZOTERO_API_KEY") and env.get("ZOTERO_GROUP_ID"):
            try:
                from pyzotero import zotero

                client = zotero.Zotero(
                    env["ZOTERO_GROUP_ID"], "group", env["ZOTERO_API_KEY"]
                )
                client.top(limit=1)
                self.add("network:zotero", "ok", "leitura autenticada concluída")
            except Exception as exc:
                self.add("network:zotero", "error", f"{type(exc).__name__}: {exc}")
        remotes = subprocess.run(
            ["git", "remote"],
            cwd=self.paths.root,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if "overleaf" in remotes.stdout.split():
            probe = subprocess.run(
                ["git", "ls-remote", "--heads", "overleaf"],
                cwd=self.paths.root,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                check=False,
            )
            self.add(
                "network:overleaf",
                "ok" if probe.returncode == 0 else "error",
                "leitura remota concluída" if probe.returncode == 0 else probe.stdout.strip(),
            )

    def run(self, *, strict: bool = False) -> dict[str, Any]:
        self.checks = []
        self._python()
        self._dependencies()
        env = self._credentials()
        self._addons(env)
        self._structure()
        self._git()
        if strict:
            self._strict_network(env)
        counts = {
            status: sum(check.status == status for check in self.checks)
            for status in ("ok", "info", "warn", "error")
        }
        return {
            "status": "error" if counts["error"] else "ok",
            "strict": strict,
            "summary": counts,
            "checks": [asdict(check) for check in self.checks],
        }


def format_doctor(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        f"Research-Ops doctor: {summary['ok']} ok, "
        f"{summary.get('info', 0)} opcionais, "
        f"{summary['warn']} avisos, {summary['error']} erros"
    ]
    icons = {"ok": "[ok]", "info": "[info]", "warn": "[aviso]", "error": "[erro]"}
    for check in report["checks"]:
        lines.append(f"{icons[check['status']]} {check['name']}: {check['detail']}")
    return "\n".join(lines)


def report_json(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True)
