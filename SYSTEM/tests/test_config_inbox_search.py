from __future__ import annotations

import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from research_ops.config import (
    ProjectPaths,
    normalize_doi,
    normalize_title,
    query_from_context,
)
from research_ops.inbox import add_discoveries, known_identifiers
from research_ops.search import (
    CROSSREF_API,
    DBLP_API,
    OPENALEX_API,
    SEMANTIC_SCHOLAR_API,
    AcademicRetrieval,
    split_query_phrases,
)


class FakeResponse:
    def __init__(self, status_code: int, payload: dict | None = None) -> None:
        self.status_code = status_code
        self.payload = payload or {}
        self.headers: dict[str, str] = {}

    def json(self) -> dict:
        return self.payload


def make_paths(root: Path) -> ProjectPaths:
    paths = ProjectPaths(root)
    paths.workspace.mkdir()
    paths.latex.mkdir()
    paths.context.write_text(
        "## Filtros de Busca\n"
        "- **Idiomas:** Qualquer idioma\n"
        "- **Período:** 2022 - 2026\n\n"
        "## Palavras-Chave\n"
        '- "Product Ops"\n'
        "- Software\n\n"
        "## Notas\n"
        "- **Período:** 1900 - 1901\n",
        encoding="utf-8",
    )
    paths.blacklist.write_text("10.9999/blocked\n", encoding="utf-8")
    return paths


class ConfigTests(unittest.TestCase):
    def test_normalization_and_context_query(self) -> None:
        self.assertEqual(normalize_doi("https://doi.org/10.1234/ABC."), "10.1234/abc")
        self.assertEqual(normalize_title("A Study: Déjà Vu!"), "astudydejavu")
        self.assertEqual(
            split_query_phrases('"Product Ops" OR "Product Operations"'),
            ["Product Ops", "Product Operations"],
        )
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            self.assertEqual(
                query_from_context(paths.context), ('"Product Ops"', True)
            )

    def test_context_parser_ignores_notes_and_applies_blacklist(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            engine = AcademicRetrieval("Product Ops", paths=paths)
            self.assertEqual((engine.min_year, engine.max_year), (2022, 2026))
            self.assertIn("Software", engine.context_keywords)
            self.assertFalse(
                engine.add_result(
                    {
                        "source": "OpenAlex",
                        "title": "Blocked",
                        "doi": "10.9999/BLOCKED",
                        "year": 2025,
                    }
                )
            )


class InboxTests(unittest.TestCase):
    def test_global_dedup_and_insertion_before_history(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            original_history = (
                "# 📥 Inbox de Pesquisa\n\n"
                "# Histórico de Descobertas\n\n"
                "1. **[2024] Archived Study**\n"
                "  - *Link/DOI:* https://doi.org/10.1234/archive\n"
            )
            paths.inbox.write_text(original_history, encoding="utf-8")
            items = [
                {
                    "title": "Archived Study",
                    "doi": "10.1234/archive",
                    "year": 2024,
                },
                {
                    "title": "Fresh Product Ops",
                    "doi": "10.1234/fresh",
                    "year": 2025,
                    "authors": ["A. Author"],
                    "sources": ["DBLP"],
                    "final_score": 10,
                },
            ]
            count, preview = add_discoveries(
                items, paths, apply=False, mode="CONTEXT"
            )
            self.assertEqual(count, 1)
            self.assertIn("Fresh Product Ops", preview)
            self.assertEqual(paths.inbox.read_text(encoding="utf-8"), original_history)
            self.assertFalse(paths.state.exists(), "preview must not create lock state")

            count, _ = add_discoveries(items, paths, apply=True, mode="CONTEXT")
            self.assertEqual(count, 1)
            content = paths.inbox.read_text(encoding="utf-8")
            self.assertLess(
                content.index("Fresh Product Ops"),
                content.index("# Histórico de Descobertas"),
            )
            dois, titles = known_identifiers(content)
            self.assertIn("10.1234/fresh", dois)
            self.assertIn(normalize_title("Archived Study"), titles)

    def test_lock_prevents_concurrent_duplicate_append(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            paths.inbox.write_text("# 📥 Inbox de Pesquisa\n", encoding="utf-8")
            item = [
                {
                    "title": "Concurrent Study",
                    "doi": "10.1234/concurrent",
                    "year": 2025,
                    "final_score": 1,
                }
            ]
            counts: list[int] = []

            def writer() -> None:
                counts.append(
                    add_discoveries(item, paths, apply=True, mode="CONTEXT")[0]
                )

            threads = [threading.Thread(target=writer) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(sorted(counts), [0, 1])
            self.assertEqual(
                paths.inbox.read_text(encoding="utf-8").count("Concurrent Study"), 1
            )


class SearchTests(unittest.TestCase):
    def test_exact_and_context_ranking_enforce_positive_score(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            engine = AcademicRetrieval(
                "Product Ops", exact_mode=True, paths=paths, limit=10
            )
            engine.add_result(
                {
                    "source": "DBLP",
                    "title": "Product Ops: An Emerging Discipline",
                    "year": 2025,
                }
            )
            engine.add_result(
                {"source": "OpenAlex", "title": "Unrelated Operations", "year": 2025}
            )
            ranked = engine.rank_and_filter()
            self.assertEqual(
                [item["title"] for item in ranked],
                ["Product Ops: An Emerging Discipline"],
            )
            self.assertGreater(ranked[0]["final_score"], 0)

    def test_duplicate_sources_merge_with_traceability(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            engine = AcademicRetrieval("Product Ops", paths=paths)
            engine.add_result(
                {
                    "source": "OpenAlex",
                    "title": "Product Ops Study",
                    "doi": "10.1234/MERGE",
                    "year": 2025,
                    "authors": ["First"],
                }
            )
            engine.add_result(
                {
                    "source": "SemanticScholar",
                    "title": "Product Ops Study",
                    "doi": "https://doi.org/10.1234/merge",
                    "year": 2025,
                    "authors": ["Second"],
                    "abstract": "Richer abstract",
                }
            )
            self.assertEqual(len(engine.results), 1)
            self.assertEqual(
                engine.results[0]["sources"], ["OpenAlex", "SemanticScholar"]
            )
            self.assertEqual(engine.results[0]["authors"], ["First", "Second"])

    def test_partial_api_failure_does_not_stop_other_sources(self) -> None:
        calls: list[str] = []

        def fake_get(url: str, **_kwargs: object) -> FakeResponse:
            calls.append(url)
            if url == SEMANTIC_SCHOLAR_API:
                raise RuntimeError("source unavailable")
            payloads = {
                OPENALEX_API: {"results": []},
                CROSSREF_API: {"message": {"items": []}},
                DBLP_API: {"result": {"hits": {"hit": []}}},
            }
            return FakeResponse(200, payloads[url])

        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            engine = AcademicRetrieval("Product Ops", paths=paths, http_get=fake_get)
            with patch("research_ops.search.time.sleep"):
                engine.search_all()
            self.assertEqual(
                set(calls),
                {OPENALEX_API, SEMANTIC_SCHOLAR_API, CROSSREF_API, DBLP_API},
            )
            self.assertIn("RuntimeError", engine.stats["SemanticScholar"]["errors"][0])


if __name__ == "__main__":
    unittest.main()
