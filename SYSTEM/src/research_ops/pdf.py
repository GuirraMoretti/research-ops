"""Open-access PDF discovery and validated atomic downloads."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

from .config import ProjectPaths, load_project_env, normalize_doi
from .errors import ConfigurationError, ResearchOpsError
from .storage import FileLock


class PdfService:
    def __init__(
        self,
        paths: ProjectPaths | None = None,
        *,
        http_get: Callable[..., Any] | None = None,
        environ: dict[str, str] | None = None,
    ) -> None:
        self.paths = paths or ProjectPaths()
        self.http_get = http_get or requests.get
        self.env = load_project_env(self.paths, environ)

    def get(self, doi: str, *, apply: bool) -> dict[str, Any]:
        normalized = normalize_doi(doi)
        if not re_valid_doi(normalized):
            raise ConfigurationError("informe um DOI válido")
        email = self.env.get("UNPAYWALL_EMAIL", "").strip()
        if not email:
            raise ConfigurationError(
                "UNPAYWALL_EMAIL não configurado; defina um e-mail de contato no .env"
        )
        filename = normalized.replace("/", "_") + ".pdf"
        destination = self.paths.pdfs / filename
        if valid_existing_pdf(destination):
            return {"status": "existing", "doi": normalized, "path": str(destination)}

        endpoint = (
            f"https://api.unpaywall.org/v2/{quote(normalized, safe='/')}"
            f"?email={quote(email)}"
        )
        response = self.http_get(endpoint, timeout=15)
        if response.status_code != 200:
            raise ResearchOpsError(f"Unpaywall respondeu HTTP {response.status_code}")
        location = response.json().get("best_oa_location") or {}
        url = location.get("url_for_pdf")
        if not url:
            return {"status": "unavailable", "doi": normalized, "path": None}
        if "arxiv.org/abs/" in url:
            url = url.replace("/abs/", "/pdf/")
            if not url.endswith(".pdf"):
                url += ".pdf"
        result = {
            "status": "would-download" if not apply else "downloaded",
            "doi": normalized,
            "url": url,
            "path": str(destination),
        }
        if not apply:
            return result

        with FileLock(destination, self.paths):
            if valid_existing_pdf(destination):
                result["status"] = "existing"
                return result
            self.paths.pdfs.mkdir(parents=True, exist_ok=True)
            download = self.http_get(
                url,
                stream=True,
                timeout=30,
                allow_redirects=True,
                headers={"User-Agent": "research-ops/0.1 (+open-access retrieval)"},
            )
            if download.status_code != 200:
                raise ResearchOpsError(
                    f"download do PDF respondeu HTTP {download.status_code}"
                )
            if "html" in download.headers.get("Content-Type", "").casefold():
                raise ResearchOpsError("a URL Open Access retornou HTML, não um PDF")
            temporary: Path | None = None
            try:
                with tempfile.NamedTemporaryFile(
                    "wb", dir=self.paths.pdfs, delete=False
                ) as handle:
                    temporary = Path(handle.name)
                    for chunk in download.iter_content(chunk_size=8192):
                        if chunk:
                            handle.write(chunk)
                    handle.flush()
                    os.fsync(handle.fileno())
                if not valid_existing_pdf(temporary):
                    raise ResearchOpsError(
                        "o arquivo recebido não possui assinatura PDF válida"
                    )
                os.replace(temporary, destination)
                temporary = None
            finally:
                if temporary is not None and temporary.exists():
                    temporary.unlink()
        return result


def re_valid_doi(value: str) -> bool:
    import re

    return bool(re.fullmatch(r"10\.\d{4,9}/\S+", value, re.I))


def valid_existing_pdf(path: Path) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as handle:
        return handle.read(4) == b"%PDF"
