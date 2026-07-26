from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from research_ops.config import ProjectPaths
from research_ops.errors import AmbiguousResultError, ResearchOpsError, SafetyError
from research_ops.library import ZoteroService, discard_local
from research_ops.pdf import PdfService


class FakeResponse:
    def __init__(
        self,
        status_code: int = 200,
        payload: dict | None = None,
        content: bytes = b"",
        content_type: str = "application/pdf",
    ) -> None:
        self.status_code = status_code
        self.payload = payload or {}
        self.content = content
        self.headers = {"Content-Type": content_type}

    def json(self) -> dict:
        return self.payload

    def iter_content(self, chunk_size: int = 8192):
        del chunk_size
        yield self.content


class FakeZotero:
    def __init__(self, items: list[dict] | None = None) -> None:
        self.records = items or []
        self.created: list[dict] = []
        self.promoted: list[dict] = []
        self.deleted: list[dict] = []
        self.collection = list(self.records)
        self.create_response = {"successful": {"0": {"key": "NEW"}}}

    def items(self, q: str):
        del q
        return list(self.records)

    def everything(self, values):
        return list(values)

    def item_template(self, item_type: str):
        del item_type
        return {
            "title": "",
            "DOI": "",
            "url": "",
            "creators": [],
            "abstractNote": "",
            "publicationTitle": "",
            "date": "",
            "volume": "",
            "issue": "",
            "pages": "",
            "publisher": "",
        }

    def create_items(self, items):
        self.created.extend(items)
        return self.create_response

    def addto_collection(self, collection: str, item: dict):
        self.promoted.append({"collection": collection, "item": item})

    def collection_items(self, collection: str, format: str | None = None):
        del collection
        return "@article{test}\n" if format == "bibtex" else list(self.collection)

    def top(self):
        return list(self.records)

    def delete_item(self, item: dict):
        self.deleted.append(item)


class FakePdfService:
    def __init__(self) -> None:
        self.calls: list[tuple[str, bool]] = []

    def get(self, doi: str, *, apply: bool):
        self.calls.append((doi, apply))
        return {"status": "downloaded" if apply else "would-download"}


def make_paths(root: Path) -> ProjectPaths:
    paths = ProjectPaths(root)
    paths.workspace.mkdir()
    paths.latex.mkdir()
    paths.pdfs.mkdir()
    paths.inbox.write_text(
        "# 📥 Inbox de Pesquisa\n\n"
        "1. **[2025] Product Ops Study**\n"
        "  - *Link/DOI:* https://doi.org/10.1234/study\n",
        encoding="utf-8",
    )
    paths.blacklist.write_text("# Blacklist\n", encoding="utf-8")
    return paths


def metadata_get(url: str, **_kwargs: object) -> FakeResponse:
    if url.startswith("https://doi.org/"):
        return FakeResponse(
            payload={
                "title": "Product Ops Study",
                "issued": {"date-parts": [[2025]]},
                "author": [{"given": "Ada", "family": "Lovelace"}],
            }
        )
    return FakeResponse(payload={})


class ZoteroTests(unittest.TestCase):
    def test_add_preview_has_zero_mutations_and_apply_archives_after_success(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            zotero = FakeZotero()
            service = ZoteroService(
                paths,
                client=zotero,
                http_get=metadata_get,
                environ={"UNPAYWALL_EMAIL": "test@example.org"},
            )
            original = paths.inbox.read_bytes()
            result = service.add("10.1234/study", apply=False)
            self.assertEqual(result.status, "preview")
            self.assertEqual(zotero.created, [])
            self.assertEqual(paths.inbox.read_bytes(), original)
            self.assertFalse(paths.state.exists())

            result = service.add("10.1234/study", apply=True)
            self.assertEqual(result.status, "completed")
            self.assertEqual(len(zotero.created), 1)
            content = paths.inbox.read_text(encoding="utf-8")
            self.assertIn("# Histórico de Descobertas", content)
            self.assertIn("Product Ops Study", content)

    def test_duplicate_and_ambiguous_promotion_stop_safely(self) -> None:
        duplicate = {
            "data": {
                "key": "A",
                "itemType": "journalArticle",
                "title": "Product Ops Study",
                "DOI": "10.1234/study",
            }
        }
        second = {
            "data": {
                "key": "B",
                "itemType": "journalArticle",
                "title": "Another Product Ops Study",
                "DOI": "10.1234/other",
            }
        }
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            service = ZoteroService(
                paths,
                client=FakeZotero([duplicate]),
                http_get=metadata_get,
                environ={"UNPAYWALL_EMAIL": "test@example.org"},
            )
            self.assertEqual(service.add("10.1234/study", apply=True).status, "duplicate")
            self.assertEqual(service.client().created, [])

            ambiguous = ZoteroService(
                paths,
                client=FakeZotero([duplicate, second]),
                http_get=metadata_get,
                environ={
                    "UNPAYWALL_EMAIL": "test@example.org",
                    "ZOTERO_PRODUCTION_COLLECTION_ID": "PROD",
                },
            )
            with self.assertRaises(AmbiguousResultError):
                ambiguous.promote("Product Ops", apply=True)
            self.assertEqual(ambiguous.client().promoted, [])

    def test_failed_zotero_creation_preserves_inbox(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            zotero = FakeZotero()
            zotero.create_response = {"failed": {"0": {"message": "API failure"}}}
            service = ZoteroService(
                paths,
                client=zotero,
                http_get=metadata_get,
                environ={"UNPAYWALL_EMAIL": "test@example.org"},
            )
            original = paths.inbox.read_bytes()
            with self.assertRaisesRegex(ResearchOpsError, "inbox preservado"):
                service.add("10.1234/study", apply=True)
            self.assertEqual(paths.inbox.read_bytes(), original)

    def test_sync_preview_and_dedupe_confirmation(self) -> None:
        item = {
            "data": {
                "key": "A",
                "itemType": "journalArticle",
                "title": "Same",
                "DOI": "10.1234/a",
            }
        }
        duplicate = {
            "data": {
                "key": "B",
                "itemType": "journalArticle",
                "title": "Same",
                "DOI": "10.1234/b",
            }
        }
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            zotero = FakeZotero([item, duplicate])
            service = ZoteroService(
                paths,
                client=zotero,
                environ={
                    "UNPAYWALL_EMAIL": "test@example.org",
                    "ZOTERO_PRODUCTION_COLLECTION_ID": "PROD",
                },
            )
            service.sync(apply=False)
            self.assertFalse(paths.state.exists())
            self.assertFalse(paths.bibliography.exists())
            with self.assertRaises(SafetyError):
                service.dedupe(apply=True, confirm_delete=False)
            self.assertEqual(zotero.deleted, [])
            service.dedupe(apply=True, confirm_delete=True)
            self.assertEqual(len(zotero.deleted), 1)
            service.sync(apply=True)
            self.assertTrue((paths.state / "zotero-state.json").is_file())
            self.assertEqual(paths.bibliography.read_text(), "@article{test}\n")

    def test_promotion_preview_and_apply_are_unambiguous(self) -> None:
        item = {
            "data": {
                "key": "A",
                "itemType": "journalArticle",
                "title": "Product Ops Study",
                "DOI": "10.1234/study",
            }
        }
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            zotero = FakeZotero([item])
            pdf = FakePdfService()
            service = ZoteroService(
                paths,
                client=zotero,
                pdf_service=pdf,
                environ={"ZOTERO_PRODUCTION_COLLECTION_ID": "PROD"},
            )
            self.assertEqual(
                service.promote("10.1234/study", apply=False).status, "preview"
            )
            self.assertEqual(zotero.promoted, [])
            self.assertEqual(pdf.calls, [])
            self.assertEqual(
                service.promote("10.1234/study", apply=True).status, "completed"
            )
            self.assertEqual(len(zotero.promoted), 1)
            self.assertEqual(pdf.calls, [("10.1234/study", True)])


class PdfAndDiscardTests(unittest.TestCase):
    def test_pdf_preview_and_validated_apply(self) -> None:
        calls = 0

        def http_get(url: str, **_kwargs: object) -> FakeResponse:
            nonlocal calls
            calls += 1
            if "unpaywall" in url:
                return FakeResponse(
                    payload={
                        "best_oa_location": {
                            "url_for_pdf": "https://example.test/paper.pdf"
                        }
                    }
                )
            return FakeResponse(content=b"%PDF-test")

        with tempfile.TemporaryDirectory() as temp:
            paths = ProjectPaths(Path(temp))
            service = PdfService(
                paths,
                http_get=http_get,
                environ={"UNPAYWALL_EMAIL": "contact@example.org"},
            )
            preview = service.get("10.1234/test", apply=False)
            self.assertEqual(preview["status"], "would-download")
            self.assertFalse(paths.pdfs.exists())
            applied = service.get("10.1234/test", apply=True)
            self.assertEqual(applied["status"], "downloaded")
            self.assertEqual(
                (paths.pdfs / "10.1234_test.pdf").read_bytes(), b"%PDF-test"
            )
            self.assertEqual(calls, 3)

    def test_discard_preserves_history_and_requires_independent_flags(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            pdf = paths.pdfs / "10.1234_study.pdf"
            pdf.write_bytes(b"%PDF-test")
            sentinels = {
                "inbox": hashlib.sha256(paths.inbox.read_bytes()).hexdigest(),
                "blacklist": hashlib.sha256(paths.blacklist.read_bytes()).hexdigest(),
                "pdf": hashlib.sha256(pdf.read_bytes()).hexdigest(),
            }
            discard_local(
                "10.1234/study",
                paths,
                apply=False,
                add_blacklist=True,
                remove_pdf=True,
            )
            self.assertEqual(
                hashlib.sha256(paths.inbox.read_bytes()).hexdigest(), sentinels["inbox"]
            )
            self.assertEqual(
                hashlib.sha256(paths.blacklist.read_bytes()).hexdigest(),
                sentinels["blacklist"],
            )
            self.assertEqual(hashlib.sha256(pdf.read_bytes()).hexdigest(), sentinels["pdf"])
            self.assertFalse(paths.state.exists())

            discard_local(
                "10.1234/study",
                paths,
                apply=True,
                add_blacklist=True,
                remove_pdf=True,
            )
            self.assertIn("# Histórico de Descartes", paths.inbox.read_text())
            self.assertIn("10.1234/study", paths.blacklist.read_text())
            self.assertFalse(pdf.exists())

    def test_discard_without_active_item_still_leaves_audit_record(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            paths = make_paths(Path(temp))
            discard_local(
                "10.9999/missing",
                paths,
                apply=True,
                add_blacklist=False,
                remove_pdf=False,
            )
            content = paths.inbox.read_text(encoding="utf-8")
            self.assertIn("# Histórico de Descartes", content)
            self.assertIn("10.9999/missing", content)


if __name__ == "__main__":
    unittest.main()
