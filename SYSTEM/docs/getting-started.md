# Getting Started with Research-Ops

> 🇧🇷 [Versão em Português](pt-BR/getting-started.md)

Research-Ops is designed to be driven **primarily by your AI coding agent** (Antigravity, Codex, or Claude Code), with `research.py` running deterministically under the hood to save tokens and keep every write safe.

## 1. Create Your Research Repository

Click **"Use this template"** on GitHub to create a repository for your study, then clone it locally.

## 2. Install Dependencies Once

```bash
# Option A: uv (recommended)
uv sync
# Optional extras:
uv sync --extra whisper       # local audio/video transcription (faster-whisper)
uv sync --extra transcripts   # PDF text extraction (pypdf)
uv sync --extra all           # both extras

# Option B: standard venv + pip
python3 -m venv .venv
source .venv/bin/activate     # Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

## 3. Open in Your AI Agent (Antigravity, Codex, or Claude Code)

All three clients load the same canonical `AGENTS.md` automatically (`CLAUDE.md` imports `@AGENTS.md` for Claude Code):

- **Antigravity:** `/research-ops ...`
- **Codex:** `$research-ops ...`
- **Claude Code:** natural language (*"Use research-ops to..."*)

## 4. Start Your New Research Project (Conference + Brief)

Tell your agent the conference (and CFP URL if you have it) plus a short brief of what you want to investigate:

```text
/research-ops Start a new research project for ICSOB 2026 (https://icsob2026.github.io/). I want to explore how Product Operations impacts continuous delivery.
```

Your agent will propose structured keywords, run a **preview** (`research.py init ...`), wait for your confirmation, and then apply it (`--apply`)—creating the conference folder, `WORKSPACE/contexto_pesquisa.md`, a timestamped brief in `WORKSPACE/diario_pesquisa.md`, and `WORKSPACE/.env`.

## 5. Run Your First Literature Search & Triage

```text
/research-ops Search papers using my research context
/research-ops Show the active papers in my inbox
/research-ops Send papers 1 and 2 to Zotero, discard 3 and add it to the blacklist
```

> **Terminal equivalent:** Every step above maps to `python3 research.py init`, `doctor`, `search`, `inbox list`, and `library`—see [cli-reference.md](cli-reference.md).

## 6. Enable Optional Addons When Needed

- **Whisper (`faster-whisper`):** [SYSTEM/addons/whisper.md](../addons/whisper.md)
- **Zotero & BibTeX:** [SYSTEM/addons/zotero.md](../addons/zotero.md)
- **Overleaf LaTeX sync:** [SYSTEM/addons/overleaf.md](../addons/overleaf.md)
- **Conferences & reviews:** [SYSTEM/addons/conferences.md](../addons/conferences.md)
