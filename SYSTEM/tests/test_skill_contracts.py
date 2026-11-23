from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL_ROOT = ROOT / ".agents" / "skills" / "research-ops"
MODES = {
    "init.md",
    "search.md",
    "inbox.md",
    "library.md",
    "pdf.md",
    "overleaf.md",
    "transcript.md",
    "doctor.md",
    "system.md",
    "conference.md",
}


class ResearchOpsSkillTests(unittest.TestCase):
    def test_single_skill_router_references_every_mode(self) -> None:
        router = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(router.startswith("---\nname: research-ops\n"))
        self.assertIn("modes/_shared.md", router)
        for mode in MODES:
            self.assertIn(f"`modes/{mode}`", router)

        legacy = {"buscador", "bibliotecario", "sincronizador"}
        discovered = {
            path.parent.name
            for path in (ROOT / ".agents" / "skills").glob("*/SKILL.md")
        }
        self.assertEqual(discovered, {"research-ops"})
        self.assertTrue(discovered.isdisjoint(legacy))

    def test_mode_contracts_are_complete(self) -> None:
        required_headings = {
            "## Contrato",
            "## Entrada",
            "## Execução",
            "## Resultado",
            "## Paradas obrigatórias",
        }
        discovered = {
            path.name
            for path in (SKILL_ROOT / "modes").glob("*.md")
            if not path.name.startswith("_")
        }
        self.assertEqual(discovered, MODES)
        for mode in sorted(MODES):
            content = (SKILL_ROOT / "modes" / mode).read_text(encoding="utf-8")
            with self.subTest(mode=mode):
                for heading in required_headings:
                    self.assertIn(heading, content)

    def test_shared_contract_and_interface_metadata(self) -> None:
        shared = (SKILL_ROOT / "modes" / "_shared.md").read_text(encoding="utf-8")
        self.assertIn("python3 research.py", shared)
        self.assertIn("aguardar confirmação explícita", shared)
        self.assertIn("Não delegar", shared)

        metadata = (SKILL_ROOT / "agents" / "openai.yaml").read_text(
            encoding="utf-8"
        )
        self.assertIn('display_name: "Research-Ops"', metadata)
        self.assertIn("$research-ops", metadata)


if __name__ == "__main__":
    unittest.main()
