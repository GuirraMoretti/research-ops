import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


SKILLS_DIR = Path(__file__).resolve().parents[1] / "skills"
sys.path.insert(0, str(SKILLS_DIR))
sys.path.insert(0, str(SKILLS_DIR / "buscador" / "scripts"))
sys.path.insert(0, str(SKILLS_DIR / "bibliotecario" / "scripts"))

from common import normalize_doi, normalize_title
from academic_retrieval import AcademicRetrieval
import pdf_downloader
from discard_manager import discard_article


class CommonHelpersTests(unittest.TestCase):
    def test_normalize_identifiers(self):
        self.assertEqual(normalize_doi("https://doi.org/10.1234/ABC."), "10.1234/abc")
        self.assertEqual(normalize_title("A Study: Déjà Vu!"), "astudydejavu")


class RetrievalTests(unittest.TestCase):
    def test_blacklist_and_append_only_inbox(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            context = root / "contexto.md"
            blacklist = root / "blacklist.md"
            inbox = root / "inbox.md"
            context.write_text("## Filtros de Busca\n- **Período:** 2024\n", encoding="utf-8")
            blacklist.write_text("10.9999/blocked\n", encoding="utf-8")

            engine = AcademicRetrieval(
                "research",
                context_path=context,
                blacklist_path=blacklist,
            )
            engine._add_result({"title": "Blocked", "doi": "10.9999/BLOCKED"})
            engine._add_result({"title": "Useful Study", "doi": "10.1111/useful", "authors": []})
            self.assertEqual(len(engine.results), 1)

            item = {"title": "Useful Study", "doi": "10.1111/useful", "authors": [], "year": 2025}
            self.assertEqual(engine.write_to_inbox([item], path=inbox), 1)
            first = inbox.read_text(encoding="utf-8")
            self.assertEqual(engine.write_to_inbox([item], path=inbox), 0)
            self.assertEqual(inbox.read_text(encoding="utf-8"), first)


class PdfTests(unittest.TestCase):
    def test_dry_run_does_not_write_pdf(self):
        with tempfile.TemporaryDirectory() as temp:
            response = Mock(status_code=200)
            response.json.return_value = {
                "best_oa_location": {"url_for_pdf": "https://example.org/paper.pdf"}
            }
            with patch.object(pdf_downloader.requests, "get", return_value=response):
                self.assertTrue(pdf_downloader.download_pdf("10.1234/test", temp, dry_run=True))
            self.assertEqual(list(Path(temp).iterdir()), [])


class DiscardTests(unittest.TestCase):
    def test_dry_run_preserves_state(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            inbox = root / "inbox.md"
            blacklist = root / "blacklist.md"
            pdf_dir = root / "pdfs"
            pdf_dir.mkdir()
            inbox.write_text(
                "# Inbox de Pesquisa\n\n1. **[2025] Study**\n  - *Link/DOI:* https://doi.org/10.1234/study\n\n",
                encoding="utf-8",
            )
            blacklist.write_text("", encoding="utf-8")
            discard_article("10.1234/study", inbox, pdf_dir, blacklist, dry_run=True)
            self.assertEqual(
                inbox.read_text(encoding="utf-8"),
                "# Inbox de Pesquisa\n\n1. **[2025] Study**\n  - *Link/DOI:* https://doi.org/10.1234/study\n\n",
            )
            self.assertEqual(blacklist.read_text(encoding="utf-8"), "")


if __name__ == "__main__":
    unittest.main()
