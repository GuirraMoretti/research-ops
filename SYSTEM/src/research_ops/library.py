"""Zotero workflows with preview-first semantics and local-history preservation."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

import requests

from .config import (
    ProjectPaths,
    load_project_env,
    normalize_doi,
    normalize_title,
)
from .errors import AmbiguousResultError, ConfigurationError, ResearchOpsError, SafetyError
from .inbox import archive_item, record_discard_event
from .pdf import PdfService
from .storage import FileLock, atomic_write_bytes


@dataclass(frozen=True)
class OperationResult:
    status: str
    identifier: str
    detail: str


class ZoteroService:
    """A narrow adapter around PyZotero; clients are injectable for offline tests."""

    def __init__(
        self,
        paths: ProjectPaths | None = None,
        *,
        client: Any | None = None,
        http_get: Callable[..., Any] | None = None,
        environ: dict[str, str] | None = None,
        pdf_service: PdfService | None = None,
    ) -> None:
        self.paths = paths or ProjectPaths()
        self.env = load_project_env(self.paths, environ)
        self.http_get = http_get or requests.get
        self._provided_client = client
        self.pdf_service = pdf_service or PdfService(
            self.paths, http_get=self.http_get, environ=self.env
        )

    @property
    def production_collection(self) -> str:
        return self.env.get("ZOTERO_PRODUCTION_COLLECTION_ID", "").strip()

    def client(self) -> Any:
        if self._provided_client is not None:
            return self._provided_client
        api_key = self.env.get("ZOTERO_API_KEY", "").strip()
        group_id = self.env.get("ZOTERO_GROUP_ID", "").strip()
        if not api_key or not group_id:
            raise ConfigurationError(
                "Zotero não configurado; defina ZOTERO_API_KEY e ZOTERO_GROUP_ID"
            )
        try:
            from pyzotero import zotero
        except ImportError as exc:
            raise ConfigurationError("dependência pyzotero não instalada") from exc
        self._provided_client = zotero.Zotero(group_id, "group", api_key)
        return self._provided_client

    @staticmethod
    def _data(item: Mapping[str, Any]) -> Mapping[str, Any]:
        return item.get("data", item)

    def _metadata(self, identifier: str) -> dict[str, Any]:
        doi_match = re.search(r"10\.\d{4,9}/[-._;()/:A-Z0-9]+", identifier, re.I)
        doi = normalize_doi(doi_match.group(0)) if doi_match else ""
        metadata: dict[str, Any] = {
            "title": "Sem título",
            "DOI": doi,
            "url": f"https://doi.org/{doi}" if doi else identifier,
            "creators": [],
            "abstractNote": "",
            "publicationTitle": "",
            "date": "",
            "volume": "",
            "issue": "",
            "pages": "",
            "publisher": "",
        }
        if not doi:
            return metadata
        try:
            response = self.http_get(
                f"https://doi.org/{doi}",
                headers={"Accept": "application/vnd.citationstyles.csl+json"},
                timeout=15,
            )
            if response.status_code == 200:
                csl = response.json()
                metadata.update(
                    {
                        "title": csl.get("title") or metadata["title"],
                        "publicationTitle": csl.get("container-title") or "",
                        "date": str(
                            ((csl.get("issued") or {}).get("date-parts") or [[""]])[0][0]
                        ),
                        "volume": str(csl.get("volume") or ""),
                        "issue": str(csl.get("issue") or csl.get("number") or ""),
                        "pages": str(csl.get("page") or ""),
                        "publisher": csl.get("publisher") or "",
                        "abstractNote": re.sub(
                            r"<[^>]+>", "", csl.get("abstract") or ""
                        ),
                        "creators": [
                            {
                                "creatorType": "author",
                                "firstName": author.get("given") or "",
                                "lastName": author.get("family") or "",
                            }
                            for author in csl.get("author", [])
                        ],
                    }
                )
        except requests.RequestException:
            pass
        if metadata["title"] == "Sem título" or not metadata["abstractNote"]:
            try:
                response = self.http_get(
                    f"https://api.semanticscholar.org/graph/v1/paper/DOI:{doi}",
                    params={"fields": "title,authors,year,abstract,venue"},
                    timeout=15,
                )
                if response.status_code == 200:
                    paper = response.json()
                    metadata["title"] = paper.get("title") or metadata["title"]
                    metadata["abstractNote"] = (
                        metadata["abstractNote"] or paper.get("abstract") or ""
                    )
                    metadata["publicationTitle"] = (
                        metadata["publicationTitle"] or paper.get("venue") or ""
                    )
                    metadata["date"] = metadata["date"] or str(paper.get("year") or "")
                    if not metadata["creators"]:
                        metadata["creators"] = [
                            split_creator(author.get("name") or "")
                            for author in paper.get("authors", [])
                            if author.get("name")
                        ]
            except requests.RequestException:
                pass
        return metadata

    def _matches_existing(
        self, items: Iterable[Mapping[str, Any]], identifier: str, title: str = ""
    ) -> list[Mapping[str, Any]]:
        doi = normalize_doi(identifier)
        url = identifier.strip().casefold()
        normalized_title = normalize_title(title)
        matches: list[Mapping[str, Any]] = []
        for item in items:
            data = self._data(item)
            item_doi = normalize_doi(data.get("DOI"))
            item_url = str(data.get("url") or "").strip().casefold()
            item_title = normalize_title(data.get("title"))
            if (
                (doi and item_doi == doi)
                or (url and item_url == url)
                or (normalized_title and item_title == normalized_title)
            ):
                matches.append(item)
        return matches

    def add(self, identifier: str, *, apply: bool) -> OperationResult:
        zot = self.client()
        preliminary = list(zot.items(q=normalize_doi(identifier) or identifier))
        existing = self._matches_existing(preliminary, identifier)
        if existing:
            return OperationResult("duplicate", identifier, "item já existe no Zotero")
        metadata = self._metadata(identifier)
        by_title = list(zot.items(q=metadata["title"])) if metadata["title"] else []
        if self._matches_existing(by_title, identifier, metadata["title"]):
            return OperationResult(
                "duplicate", identifier, "título equivalente já existe no Zotero"
            )
        if not apply:
            return OperationResult(
                "preview", identifier, f"criaria '{metadata['title']}' no Zotero"
            )
        template = zot.item_template("journalArticle")
        for key, value in metadata.items():
            if key in template:
                template[key] = value
        template["libraryCatalog"] = "Crossref+SemanticScholar"
        response = zot.create_items([template])
        confirmed = bool(response)
        if isinstance(response, dict):
            confirmed = bool(response.get("successful"))
        if not confirmed:
            raise ResearchOpsError("Zotero não confirmou a criação; inbox preservado")
        archive_item(identifier, self.paths, apply=True)
        return OperationResult("completed", identifier, f"adicionado: {metadata['title']}")

    def _unique_item(self, query: str) -> Mapping[str, Any]:
        zot = self.client()
        items = list(zot.everything(zot.items(q=query)))
        candidates = [
            item
            for item in items
            if self._data(item).get("itemType") not in {"attachment", "note"}
        ]
        query_doi = normalize_doi(query)
        exact = [
            item
            for item in candidates
            if (query_doi and normalize_doi(self._data(item).get("DOI")) == query_doi)
            or normalize_title(self._data(item).get("title")) == normalize_title(query)
        ]
        selected = exact or candidates
        if not selected:
            raise ResearchOpsError("nenhum item Zotero corresponde à consulta")
        if len(selected) != 1:
            raise AmbiguousResultError(
                f"consulta ambígua: {len(selected)} itens Zotero correspondentes"
            )
        return selected[0]

    def promote(self, query: str, *, apply: bool) -> OperationResult:
        item = self._unique_item(query)
        data = self._data(item)
        title = str(data.get("title") or "Sem título")
        if not self.production_collection:
            raise ConfigurationError("ZOTERO_PRODUCTION_COLLECTION_ID não configurado")
        if not apply:
            return OperationResult(
                "preview", query, f"promoveria '{title}' e tentaria obter seu PDF"
            )
        self.client().addto_collection(self.production_collection, item)
        doi = normalize_doi(data.get("DOI"))
        detail = f"'{title}' promovido"
        if doi:
            pdf_result = self.pdf_service.get(doi, apply=True)
            detail += f"; PDF={pdf_result['status']}"
        return OperationResult("completed", query, detail)

    def sync(self, *, apply: bool) -> OperationResult:
        if not self.production_collection:
            raise ConfigurationError("ZOTERO_PRODUCTION_COLLECTION_ID não configurado")
        zot = self.client()
        items = list(zot.collection_items(self.production_collection))
        keys = [
            str(self._data(item).get("key"))
            for item in items
            if self._data(item).get("key")
        ]
        bib = zot.collection_items(self.production_collection, format="bibtex")
        if not isinstance(bib, str):
            try:
                import bibtexparser
            except ImportError as exc:
                raise ConfigurationError("dependência bibtexparser não instalada") from exc
            bib = bibtexparser.dumps(bib)
        if not apply:
            return OperationResult(
                "preview",
                self.production_collection,
                f"atualizaria estado ({len(keys)} chaves) e BibTeX ({len(bib)} bytes)",
            )
        state_path = self.paths.state / "zotero-state.json"
        with FileLock(state_path, self.paths):
            atomic_write_bytes(
                state_path,
                (json.dumps(keys, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
            )
        with FileLock(self.paths.bibliography, self.paths):
            atomic_write_bytes(self.paths.bibliography, bib.encode("utf-8"))
        return OperationResult(
            "completed",
            self.production_collection,
            f"estado e {self.paths.bibliography} atualizados",
        )

    def dedupe(self, *, apply: bool, confirm_delete: bool) -> OperationResult:
        zot = self.client()
        items = list(zot.everything(zot.top()))
        seen: dict[str, Mapping[str, Any]] = {}
        duplicates: list[Mapping[str, Any]] = []
        for item in items:
            data = self._data(item)
            if data.get("itemType") in {"attachment", "note"}:
                continue
            title = normalize_title(data.get("title"))
            if not title:
                continue
            if title in seen:
                duplicates.append(item)
            else:
                seen[title] = item
        if apply and duplicates and not confirm_delete:
            raise SafetyError(
                "exclusão Zotero exige --apply e --confirm-delete após revisar a prévia"
            )
        if apply:
            for item in duplicates:
                zot.delete_item(item)
        action = "removidas" if apply else "identificadas"
        return OperationResult(
            "completed" if apply else "preview",
            "dedupe",
            f"{len(duplicates)} duplicatas {action}",
        )

    def all_pdfs(self, *, apply: bool) -> OperationResult:
        zot = self.client()
        successes = 0
        unavailable = 0
        for item in zot.everything(zot.top()):
            data = self._data(item)
            if data.get("itemType") in {"attachment", "note"}:
                continue
            doi = normalize_doi(data.get("DOI"))
            if not doi:
                url = str(data.get("url") or "")
                doi = normalize_doi(url) if "doi.org/" in url else ""
            if not doi:
                unavailable += 1
                continue
            result = self.pdf_service.get(doi, apply=apply)
            if result["status"] == "unavailable":
                unavailable += 1
            else:
                successes += 1
        return OperationResult(
            "completed" if apply else "preview",
            "all",
            f"{successes} PDFs disponíveis; {unavailable} indisponíveis/sem DOI",
        )


def split_creator(name: str) -> dict[str, str]:
    parts = name.split()
    return {
        "creatorType": "author",
        "firstName": " ".join(parts[:-1]),
        "lastName": parts[-1] if parts else "",
    }


def discard_local(
    identifier: str,
    paths: ProjectPaths,
    *,
    apply: bool,
    add_blacklist: bool,
    remove_pdf: bool,
) -> OperationResult:
    """Archive a rejection; blacklist and physical PDF deletion are independent opt-ins."""

    archived = archive_item(
        identifier,
        paths,
        apply=apply,
        destination="Histórico de Descartes",
        annotation="Descartado em",
    )
    if not archived:
        record_discard_event(identifier, paths, apply=apply)
    changes = ["registro preservado no histórico" if archived else "item ativo não encontrado"]
    if add_blacklist:
        content = paths.blacklist.read_text(encoding="utf-8") if paths.blacklist.exists() else ""
        if identifier.casefold() not in content.casefold():
            changes.append("identificador adicionado à blacklist")
            if apply:
                with FileLock(paths.blacklist, paths):
                    current = (
                        paths.blacklist.read_text(encoding="utf-8")
                        if paths.blacklist.exists()
                        else ""
                    )
                    if identifier.casefold() not in current.casefold():
                        updated = (
                            current.rstrip()
                            + ("\n" if current.strip() else "")
                            + identifier
                            + "\n"
                        )
                        atomic_write_bytes(paths.blacklist, updated.encode("utf-8"))
    if remove_pdf:
        needle = normalize_title(identifier)
        matches = [
            path
            for path in paths.pdfs.glob("*.pdf")
            if needle and needle in normalize_title(path.name)
        ] if paths.pdfs.is_dir() else []
        changes.append(f"{len(matches)} PDF(s) removido(s)")
        if apply:
            for path in matches:
                with FileLock(path, paths):
                    if path.exists():
                        path.unlink()
    return OperationResult(
        "completed" if apply else "preview", identifier, "; ".join(changes)
    )
