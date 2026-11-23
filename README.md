# Research-Ops

> 🇧🇷 **Português:** [Leia esta documentação em Português (README.pt-BR.md)](README.pt-BR.md)

**Research-Ops** is an **AI-agent-first operations hub** for academic research. Open this repository in **Antigravity**, **Codex**, or **Claude Code** and manage your entire study in natural language—from starting a new project for a target conference to searching literature, triaging papers, transcribing and anonymizing interviews locally, and syncing with Overleaf.

**Every mutating action previews first and waits for your confirmation (`--apply`).**

---

## Why an AI Agent + Deterministic CLI Under the Hood?

Research-Ops is designed to be used **primarily through your AI agent**, while delegating all heavy lifting to a single local Python CLI (`research.py`):

- **Saves tokens & context:** Instead of spending thousands of tokens having an LLM manually query APIs, parse BibTeX, regex-anonymize transcripts, or run Git commands, your agent loads one tiny mode contract and executes one deterministic command.
- **Zero-hallucination safety:** API calls, deduplication, file locks, atomic writes, and `--apply` previews are 100% deterministic Python.
- **One standard across agents:** **Antigravity**, **Codex**, and **Claude Code** all share the exact same canonical [AGENTS.md](AGENTS.md) and `.agents/skills/research-ops/` (with [CLAUDE.md](CLAUDE.md) acting solely as a 1-line `@AGENTS.md` pointer).
- **Normal chat stays lightweight:** Regular research discussion never loads skill overhead—it simply logs your hypotheses and insights to `WORKSPACE/diario_pesquisa.md`.

---

## Quickstart (3 Steps)

1. Click **"Use this template"** on GitHub and clone your new research repository.
2. Install dependencies once:
   ```bash
   # Recommended (uv)
   uv sync

   # Or classic venv + pip
   python3 -m venv .venv
   source .venv/bin/activate   # Windows: .\.venv\Scripts\Activate.ps1
   python -m pip install -e .
   ```
3. Open the repository in your AI agent and start talking:

| Agent Client | Entry File | How to Invoke |
|---|---|---|
| **Antigravity** | `AGENTS.md` | `/research-ops <your request>` or natural language |
| **Codex** | `AGENTS.md` | `$research-ops <your request>` or natural language |
| **Claude Code** | `CLAUDE.md` → `@AGENTS.md` | Natural language (*"Use research-ops to..."*) |

**Example first message:**
```text
/research-ops Start a new research project for ICSOB 2026 (https://icsob2026.github.io/). I want to explore how Product Operations impacts continuous delivery in software teams.
```

<details>
<summary>Prefer running commands directly in the terminal?</summary>

Every agent action maps 1:1 to `python3 research.py` (which auto-detects `.venv`):

```bash
python3 research.py init --conference "ICSOB 2026" --conference-url "https://icsob2026.github.io/" \
  --brief "Exploring Product Operations and continuous delivery" --non-interactive --apply
python3 research.py doctor
python3 research.py search "Product Operations" --apply
python3 research.py inbox list
```

See the full [CLI Reference](SYSTEM/docs/cli-reference.md).
</details>

---

## Research Lifecycle Phases

| Phase | What you tell your AI agent | Deterministic engine under the hood |
|---|---|---|
| **0. Start a Project** | *"Start a new research project for ICSOB 2026 (`URL`). I'm thinking of researching..."* | `init` + `conference add` → links CFP (`call.md`), configures `contexto_pesquisa.md`, logs brief in `diario_pesquisa.md` |
| **1. Discovery** | *"Search for papers on Product Operations"* | `search` → queries OpenAlex, Semantic Scholar, Crossref, DBLP; deduplicates, ranks (`score > 0`), previews, appends to `inbox_pesquisa.md` |
| **2. Triage & Library** | *"Show new papers"* → *"Send 1 and 2 to Zotero, discard 3 and blacklist it"* | `inbox list`, `library add`, `library promote`, `library discard --blacklist`, `pdf get` |
| **3. Interviews & Fieldwork** | *"Transcribe this interview locally and generate an anonymized copy"* | `transcript transcribe` (`faster-whisper` + VAD) → `transcript sanitize` / `transcript organize` |
| **4. Writing & Submission** | *"Sync BibTeX and check Overleaf status"* / *"Import this PDF as review for ICSOB 2026"* | `library sync`, `overleaf pull/push` (`latexmk`), `conference submit/import` |

---

## Core Capabilities & Optional Addons

The **core** works out of the box with zero API keys. Enable addons only when you need them:

| Module | Type | Activates when | What it enables |
|---|---|---|---|
| **Project Setup, Search & Inbox** | Core | Always active | Guided setup (`init`), 4-API search, deduplication, ranking, append-only inbox |
| **Transcript Anonymization** | Core | Always active | Local PII redaction (`init`, `sanitize`, `organize`) for HTML/TXT/VTT/SRT/JSON/PDF |
| **Whisper (`faster-whisper`)** | Optional extra | `uv sync --extra whisper` or `pip install -e ".[whisper]"` | Local CPU/GPU audio & video transcription with Silero VAD |
| **Zotero & BibTeX** | Optional addon | `ZOTERO_API_KEY` + `ZOTERO_GROUP_ID` in `WORKSPACE/.env` | Reference library triage and BibTeX sync to `WORKSPACE/latex/` |
| **Open Access PDFs** | Optional addon | `UNPAYWALL_EMAIL` in `WORKSPACE/.env` | Validated `%PDF` downloads via Unpaywall & arXiv |
| **Overleaf** | Optional addon | `OVERLEAF_ENABLED=true` + `git remote overleaf` | Isolated Git clone sync + `latexmk` compilation guard |
| **Conferences** | Optional addon | First `conference add` or `init --conference` | Submissions, CFPs, guidelines, and append-only review PDFs |

Ask your agent *"run doctor"* (or run `python3 research.py doctor`) anytime to inspect active addons and environment health.

---

## Documentation

- **Getting Started:** [English](SYSTEM/docs/getting-started.md) · [Português](SYSTEM/docs/pt-BR/getting-started.md)
- **End-to-End Workflows (Agent + CLI):** [SYSTEM/docs/workflows.md](SYSTEM/docs/workflows.md)
- **CLI Reference (Under the Hood):** [SYSTEM/docs/cli-reference.md](SYSTEM/docs/cli-reference.md)
- **Addons:** [Zotero](SYSTEM/addons/zotero.md) · [Overleaf](SYSTEM/addons/overleaf.md) · [Conferences](SYSTEM/addons/conferences.md) · [Whisper](SYSTEM/addons/whisper.md)
- **Architecture & Use Cases:** [architecture.md](SYSTEM/docs/architecture.md) · [data-contract.md](SYSTEM/docs/data-contract.md) · [use_cases.md](SYSTEM/docs/use_cases.md)
- **Positioning & Security:** [POSITIONING.md](POSITIONING.md) · [SECURITY.md](SECURITY.md)
- **Contributing & Changelog:** [CONTRIBUTING.md](CONTRIBUTING.md) · [CHANGELOG.md](CHANGELOG.md)

---

## Operational Safety

- **Preview by default:** Every mutating action previews first and waits for confirmation (`--apply`).
- **Protected `WORKSPACE/`:** `system update` and `system rollback` validate SHA-256 manifests and never modify user research data.
- **Privacy first:** Raw media, `originais/`, anonymization rules, participant mappings, and `WORKSPACE/.env` are git-ignored and audited by `doctor`.
- **Atomic writes & file locks:** Concurrent runs cannot corrupt your inbox or bibliography.

## License

MIT — see [LICENSE](LICENSE).
