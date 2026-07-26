"""Multi-source academic retrieval with deterministic ranking and persistence."""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any

import requests

from .config import (
    ProjectPaths,
    normalize_doi,
    normalize_phrase,
    normalize_title,
    unique,
)
from .inbox import add_discoveries

SEMANTIC_SCHOLAR_API = "https://api.semanticscholar.org/graph/v1/paper/search"
OPENALEX_API = "https://api.openalex.org/works"
CROSSREF_API = "https://api.crossref.org/works"
DBLP_API = "https://dblp.org/search/publ/api"
SOURCE_NAMES = ("OpenAlex", "SemanticScholar", "Crossref", "DBLP")


def split_query_phrases(query: object) -> list[str]:
    text = str(query or "").strip()
    quoted = re.findall(r'["“”]([^"“”]+)["“”]', text)
    if quoted:
        return unique(part.strip() for part in quoted)
    return unique(
        part.strip(" \t\"'“”")
        for part in re.split(r"\s+(?:OR|OU)\s+|\s*\|\s*", text, flags=re.I)
    )


class AcademicRetrieval:
    """Collect, merge, filter, and rank papers from independent public APIs."""

    def __init__(
        self,
        query: str,
        *,
        exact_mode: bool = False,
        limit: int = 10,
        fetch_limit: int = 100,
        paths: ProjectPaths | None = None,
        context_path: str | None = None,
        blacklist_path: str | None = None,
        http_get: Callable[..., Any] | None = None,
    ) -> None:
        self.paths = paths or ProjectPaths()
        self.query_original = str(query or "").strip()
        self.query_phrases = split_query_phrases(query)
        self.exact_mode = exact_mode
        self.limit = max(1, int(limit))
        self.fetch_limit = max(self.limit, int(fetch_limit))
        self.min_year = datetime.now().year - 2
        self.max_year = datetime.now().year
        self.languages: list[str] = []
        self.context_keywords: list[str] = []
        self.blacklist_dois: set[str] = set()
        self.blacklist_titles: set[str] = set()
        self.results: list[dict[str, Any]] = []
        self._result_index: dict[str, int] = {}
        self.filtered_out = 0
        self.http_get = http_get or requests.get
        self.stats: dict[str, dict[str, Any]] = {
            source: {"received": 0, "accepted": 0, "pages": 0, "errors": []}
            for source in SOURCE_NAMES
        }
        self._load_blacklist(
            self.paths.root / blacklist_path if blacklist_path else self.paths.blacklist
        )
        self._load_context(
            self.paths.root / context_path if context_path else self.paths.context
        )

    def _load_blacklist(self, path: Any) -> None:
        if not path.is_file():
            return
        for line in path.read_text(encoding="utf-8").splitlines():
            value = line.strip()
            if not value or value.startswith("#"):
                continue
            if re.match(r"^10\.\d{4,9}/", value, re.I):
                self.blacklist_dois.add(normalize_doi(value))
            else:
                self.blacklist_titles.add(normalize_title(value))

    def _load_context(self, path: Any) -> None:
        if not path.is_file():
            return
        content = path.read_text(encoding="utf-8")
        technical = re.split(r"^##\s*Notas\b", content, maxsplit=1, flags=re.I | re.M)[0]
        period = re.search(
            r"Per[ií]odo\s*:\**\s*(\d{4})(?:\s*[-–—]\s*(\d{4}))?",
            technical,
            re.I,
        )
        if period:
            self.min_year = int(period.group(1))
            self.max_year = int(period.group(2) or datetime.now().year)
        language = re.search(r"Idiomas?\s*:\**\s*([^\n]+)", technical, re.I)
        if language:
            value = language.group(1).casefold()
            if not any(marker in value for marker in ("qualquer", "todos", "any")):
                if "português" in value or re.search(r"\bpt\b", value):
                    self.languages.append("pt")
                if "inglês" in value or re.search(r"\ben\b", value):
                    self.languages.append("en")
        keywords = re.search(
            r"##\s*Palavras-Chave\s*(.*?)(?=\n##\s|\Z)", technical, re.I | re.S
        )
        if keywords:
            for line in keywords.group(1).splitlines():
                value = re.sub(r"^\s*[-*]\s*", "", line).strip().strip("\"'“”")
                if value and not value.startswith("["):
                    self.context_keywords.append(value)

    def _candidate_keys(self, item: Mapping[str, Any]) -> list[str]:
        doi = normalize_doi(item.get("doi"))
        title = normalize_title(item.get("title"))
        return ([f"doi:{doi}"] if doi else []) + ([f"title:{title}"] if title else [])

    def _is_eligible(self, item: Mapping[str, Any]) -> bool:
        try:
            year = int(item.get("year"))
        except (TypeError, ValueError):
            year = None
        if year is not None and not self.min_year <= year <= self.max_year:
            return False
        language = str(item.get("language") or "").casefold().split("-")[0]
        if self.languages and language and language not in self.languages:
            return False
        doi = normalize_doi(item.get("doi"))
        title = normalize_title(item.get("title"))
        return not (
            (doi and doi in self.blacklist_dois)
            or (title and title in self.blacklist_titles)
        )

    def _merge(self, target: dict[str, Any], incoming: Mapping[str, Any]) -> None:
        target["sources"] = unique(
            list(target.get("sources") or [target.get("source")])
            + list(incoming.get("sources") or [incoming.get("source")])
        )
        target["source"] = ", ".join(target["sources"])
        target["matched_queries"] = unique(
            list(target.get("matched_queries") or [])
            + list(incoming.get("matched_queries") or [])
        )
        for field in ("doi", "title", "year", "venue", "language", "url"):
            if not target.get(field) and incoming.get(field):
                target[field] = incoming[field]
        if len(str(incoming.get("abstract") or "")) > len(
            str(target.get("abstract") or "")
        ):
            target["abstract"] = incoming["abstract"]
        for field in ("authors", "keywords"):
            target[field] = unique(
                list(target.get(field) or []) + list(incoming.get(field) or [])
            )
        target["citations"] = max(
            float(target.get("citations") or 0), float(incoming.get("citations") or 0)
        )
        target["relevance"] = max(
            float(target.get("relevance") or 0), float(incoming.get("relevance") or 0)
        )

    def add_result(self, raw_item: Mapping[str, Any]) -> bool:
        item = dict(raw_item)
        if not self._is_eligible(item):
            return False
        source = str(item.get("source") or "Unknown")
        item["doi"] = normalize_doi(item.get("doi"))
        item["sources"] = unique(item.get("sources") or [source])
        item["matched_queries"] = unique(item.get("matched_queries") or [])
        for field in ("authors", "keywords"):
            values = item.get(field) or []
            item[field] = [values] if isinstance(values, str) else list(values)
        keys = self._candidate_keys(item)
        index = next((self._result_index[key] for key in keys if key in self._result_index), None)
        if index is None:
            index = len(self.results)
            self.results.append(item)
        else:
            self._merge(self.results[index], item)
        for key in self._candidate_keys(self.results[index]):
            self._result_index[key] = index
        if source in self.stats:
            self.stats[source]["accepted"] += 1
        return True

    def _error(self, source: str, message: str) -> None:
        errors = self.stats[source]["errors"]
        if message not in errors:
            errors.append(message)

    def _get(self, source: str, url: str, **kwargs: Any) -> Any | None:
        kwargs.setdefault("timeout", 20)
        retryable = {429, 500, 502, 503, 504}
        last_error = "resposta ausente"
        for attempt in range(4):
            try:
                response = self.http_get(url, **kwargs)
                if response.status_code == 200:
                    return response
                last_error = f"HTTP {response.status_code}"
                if response.status_code not in retryable:
                    break
                if attempt < 3:
                    retry_after = response.headers.get("Retry-After")
                    try:
                        delay = min(float(retry_after), 10.0) if retry_after else 0.5 * 2**attempt
                    except ValueError:
                        delay = 0.5 * 2**attempt
                    time.sleep(delay)
            except requests.RequestException as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt < 3:
                    time.sleep(0.5 * 2**attempt)
            except Exception as exc:  # adapters must degrade independently
                last_error = f"{type(exc).__name__}: {exc}"
                break
        self._error(source, last_error)
        return None

    @staticmethod
    def _openalex_abstract(index: Mapping[str, list[int]] | None) -> str:
        words: dict[int, str] = {}
        for word, positions in (index or {}).items():
            for position in positions:
                words[position] = word
        return " ".join(words[position] for position in sorted(words))

    def search_openalex(self, query: str) -> None:
        source = "OpenAlex"
        remaining = self.fetch_limit
        cursor: str | None = "*"
        filters = [
            f"from_publication_date:{self.min_year}-01-01",
            f"to_publication_date:{self.max_year}-12-31",
        ]
        if self.languages:
            filters.append(f"language:{'|'.join(self.languages)}")
        while remaining > 0 and cursor:
            page_size = min(remaining, 200)
            response = self._get(
                source,
                OPENALEX_API,
                params={
                    "search": query,
                    "filter": ",".join(filters),
                    "per_page": page_size,
                    "cursor": cursor,
                },
            )
            if response is None:
                return
            payload = response.json()
            works = payload.get("results", [])
            self.stats[source]["pages"] += 1
            self.stats[source]["received"] += len(works)
            for work in works:
                location = work.get("primary_location") or {}
                self.add_result(
                    {
                        "source": source,
                        "title": work.get("display_name") or work.get("title"),
                        "year": work.get("publication_year"),
                        "authors": [
                            entry.get("author", {}).get("display_name")
                            for entry in work.get("authorships", [])
                            if entry.get("author", {}).get("display_name")
                        ],
                        "venue": (location.get("source") or {}).get("display_name"),
                        "doi": work.get("doi"),
                        "abstract": self._openalex_abstract(
                            work.get("abstract_inverted_index")
                        ),
                        "language": work.get("language"),
                        "url": work.get("id"),
                        "matched_queries": [query],
                    }
                )
            remaining -= len(works)
            cursor = (
                payload.get("meta", {}).get("next_cursor")
                if len(works) == page_size
                else None
            )

    def search_semantic_scholar(self, query: str) -> None:
        source = "SemanticScholar"
        remaining = self.fetch_limit
        offset = 0
        while remaining > 0:
            page_size = min(remaining, 100)
            response = self._get(
                source,
                SEMANTIC_SCHOLAR_API,
                params={
                    "query": query,
                    "year": f"{self.min_year}-{self.max_year}",
                    "offset": offset,
                    "limit": page_size,
                    "fields": (
                        "title,authors,year,abstract,venue,externalIds,"
                        "citationCount,relevanceScore,url"
                    ),
                },
            )
            if response is None:
                return
            payload = response.json()
            papers = payload.get("data", [])
            self.stats[source]["pages"] += 1
            self.stats[source]["received"] += len(papers)
            for paper in papers:
                self.add_result(
                    {
                        "source": source,
                        "title": paper.get("title"),
                        "year": paper.get("year"),
                        "authors": [
                            author.get("name")
                            for author in paper.get("authors", [])
                            if author.get("name")
                        ],
                        "venue": paper.get("venue"),
                        "doi": (paper.get("externalIds") or {}).get("DOI"),
                        "abstract": paper.get("abstract") or "",
                        "citations": paper.get("citationCount") or 0,
                        "relevance": paper.get("relevanceScore") or 0,
                        "url": paper.get("url"),
                        "matched_queries": [query],
                    }
                )
            remaining -= len(papers)
            if (
                not papers
                or len(papers) < page_size
                or payload.get("next") is None
            ):
                break
            offset = int(payload["next"])

    @staticmethod
    def _crossref_year(item: Mapping[str, Any]) -> int | None:
        for key in ("published-online", "published-print", "issued", "created"):
            parts = (item.get(key) or {}).get("date-parts")
            if parts and parts[0]:
                return int(parts[0][0])
        return None

    def search_crossref(self, query: str) -> None:
        source = "Crossref"
        response = self._get(
            source,
            CROSSREF_API,
            params={
                "query.bibliographic": query,
                "filter": (
                    f"from-pub-date:{self.min_year}-01-01,"
                    f"until-pub-date:{self.max_year}-12-31"
                ),
                "rows": min(self.fetch_limit, 1000),
            },
        )
        if response is None:
            return
        items = response.json().get("message", {}).get("items", [])
        self.stats[source]["pages"] += 1
        self.stats[source]["received"] += len(items)
        for item in items[: self.fetch_limit]:
            titles = item.get("title") or []
            authors = [
                author.get("name")
                or " ".join(
                    value
                    for value in (author.get("given"), author.get("family"))
                    if value
                )
                for author in item.get("author", [])
            ]
            venues = item.get("container-title") or []
            if titles:
                self.add_result(
                    {
                        "source": source,
                        "title": titles[0],
                        "year": self._crossref_year(item),
                        "authors": [value for value in authors if value],
                        "venue": venues[0] if venues else item.get("publisher"),
                        "doi": item.get("DOI"),
                        "abstract": re.sub(
                            r"<[^>]+>", "", item.get("abstract") or ""
                        ),
                        "language": item.get("language"),
                        "keywords": item.get("subject") or [],
                        "url": item.get("URL"),
                        "matched_queries": [query],
                    }
                )

    def search_dblp(self, query: str) -> None:
        source = "DBLP"
        response = self._get(
            source,
            DBLP_API,
            params={"q": query, "h": min(self.fetch_limit, 1000), "format": "json"},
        )
        if response is None:
            return
        hits = response.json().get("result", {}).get("hits", {}).get("hit", [])
        self.stats[source]["pages"] += 1
        self.stats[source]["received"] += len(hits)
        for hit in hits[: self.fetch_limit]:
            info = hit.get("info") or {}
            raw_authors = (info.get("authors") or {}).get("author") or []
            if isinstance(raw_authors, str | dict):
                raw_authors = [raw_authors]
            urls = info.get("ee") or info.get("url") or ""
            match = re.search(r"(?:doi\.org/)?(10\.\d{4,9}/[^\s]+)", str(urls), re.I)
            self.add_result(
                {
                    "source": source,
                    "title": re.sub(r"<[^>]+>", "", str(info.get("title") or "")).rstrip(
                        "."
                    ),
                    "year": info.get("year"),
                    "authors": [
                        value.get("text") if isinstance(value, dict) else value
                        for value in raw_authors
                    ],
                    "venue": info.get("venue"),
                    "doi": match.group(1) if match else "",
                    "url": urls,
                    "matched_queries": [query],
                }
            )

    def search_all(self) -> list[dict[str, Any]]:
        for phrase in self.query_phrases or [self.query_original]:
            for method in (
                self.search_openalex,
                self.search_semantic_scholar,
                self.search_crossref,
                self.search_dblp,
            ):
                try:
                    method(phrase)
                except Exception as exc:  # malformed upstream payload is isolated
                    source = {
                        self.search_openalex: "OpenAlex",
                        self.search_semantic_scholar: "SemanticScholar",
                        self.search_crossref: "Crossref",
                        self.search_dblp: "DBLP",
                    }[method]
                    self._error(source, f"{type(exc).__name__}: {exc}")
        return self.results

    @staticmethod
    def _tokens(value: object) -> set[str]:
        return set(normalize_phrase(value).split())

    def rank_and_filter(self) -> list[dict[str, Any]]:
        context_tokens = self._tokens(" ".join(self.context_keywords))
        phrases = self.query_phrases or [self.query_original]
        ranked: list[dict[str, Any]] = []
        self.filtered_out = 0
        for item in self.results:
            keywords = item.get("keywords") or []
            fields = {
                "title": normalize_phrase(item.get("title")),
                "abstract": normalize_phrase(item.get("abstract")),
                "keywords": normalize_phrase(" ".join(keywords)),
            }
            score = 0.0
            matched: list[str] = []
            if self.exact_mode:
                for phrase in phrases:
                    normalized = normalize_phrase(phrase)
                    matches = [name for name, value in fields.items() if normalized in value]
                    if matches:
                        matched.append(phrase)
                        score += 300 if "title" in matches else 0
                        score += 180 if "keywords" in matches else 0
                        score += 120 if "abstract" in matches else 0
            else:
                query_tokens = self._tokens(" ".join(phrases))
                score += len(query_tokens & self._tokens(item.get("title"))) * 40
                score += len(query_tokens & self._tokens(" ".join(keywords))) * 25
                score += len(query_tokens & self._tokens(item.get("abstract"))) * 12
                score += float(item.get("relevance") or 0) * 15
                score += min(float(item.get("citations") or 0) / 5, 25)
            if score <= 0:  # Mandatory anti-drift invariant.
                self.filtered_out += 1
                continue
            all_tokens = self._tokens(" ".join(fields.values()))
            score += len(context_tokens & all_tokens) * 5
            item["matched_phrases"] = unique(matched)
            item["final_score"] = score
            ranked.append(item)
        ranked.sort(key=lambda item: float(item["final_score"]), reverse=True)
        return ranked[: self.limit]

    def report(self, ranked: int, new: int, *, apply: bool) -> str:
        lines = ["Relatório de execução:"]
        for source in SOURCE_NAMES:
            stat = self.stats[source]
            errors = "; ".join(stat["errors"]) if stat["errors"] else "nenhum"
            lines.append(
                f"- {source}: recebidos={stat['received']}, "
                f"aceitos={stat['accepted']}, páginas={stat['pages']}, erros={errors}"
            )
        lines.extend(
            [
                f"- Candidatos únicos: {len(self.results)}",
                f"- Descartados pelo ranking/filtro: {self.filtered_out}",
                f"- Selecionados: {ranked}",
                f"- Itens novos {'adicionados' if apply else 'na prévia'}: {new}",
            ]
        )
        return "\n".join(lines)


def run_search(
    query: str,
    *,
    exact: bool,
    limit: int,
    fetch_limit: int,
    paths: ProjectPaths,
    apply: bool,
    context_path: str | None = None,
) -> tuple[AcademicRetrieval, list[dict[str, Any]], int, str]:
    engine = AcademicRetrieval(
        query,
        exact_mode=exact,
        limit=limit,
        fetch_limit=fetch_limit,
        paths=paths,
        context_path=context_path,
    )
    engine.search_all()
    ranked = engine.rank_and_filter()
    count, preview = add_discoveries(
        ranked, paths, apply=apply, mode="EXACT" if exact else "CONTEXT"
    )
    return engine, ranked, count, preview
