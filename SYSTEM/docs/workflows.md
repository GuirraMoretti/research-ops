# Researcher Workflows (Agent-First + CLI Under the Hood)

Every phase below is meant to be triggered **in natural language with your AI agent** (Antigravity `/research-ops`, Codex `$research-ops`, or Claude Code via `AGENTS.md`). The deterministic `research.py` command runs under the hood to save tokens and guarantee preview-before-apply safety.

---

## Phase 0. Start a New Research Project (Conference + Brief)

**Tell your AI agent:**
> *"/research-ops Start a new research project for ICSOB 2026 (https://icsob2026.github.io/). I want to explore how Product Operations impacts continuous software delivery."*

**Under the hood (`research.py`):**
```bash
python3 research.py init \
  --conference "ICSOB 2026" \
  --conference-url "https://icsob2026.github.io/" \
  --topic "Product Operations and Continuous Delivery" \
  --brief "Investigating how Product Operations practices impact continuous delivery in software teams." \
  --keywords '"Product Operations"' '"Continuous Delivery"' "Software Engineering" \
  --non-interactive --apply
```

---

## Phase 1. Literature Discovery

**Tell your AI agent:**
> *"/research-ops Search for papers using my research context"* (or *"Search exact phrase 'Product Operations'"*)

**Under the hood (`research.py`):**
```bash
python3 research.py search          # preview from WORKSPACE/contexto_pesquisa.md
python3 research.py search --apply  # append ranked, deduplicated results to inbox_pesquisa.md
```

---

## Phase 2. Inbox Triage, Zotero & Open Access PDFs

**Tell your AI agent:**
> *"/research-ops Show my active inbox papers"*
> *"/research-ops Send papers 1 and 2 to Zotero, discard 3 and blacklist it, then sync BibTeX"*

**Under the hood (`research.py`):**
```bash
python3 research.py inbox list
python3 research.py library add "10.xxxx/xxxx" --apply
python3 research.py library discard "10.xxxx/yyyy" --blacklist --apply
python3 research.py pdf get "10.xxxx/xxxx" --apply
python3 research.py library sync --apply
```

---

## Phase 3. Interviews: Local `faster-whisper` & Anonymization

**Tell your AI agent:**
> *"/research-ops Transcribe WORKSPACE/transcricoes/originais/01 - Interview.mp3 locally in Portuguese and create an anonymized copy"*

**Under the hood (`research.py`):**
```bash
python3 research.py transcript transcribe "WORKSPACE/transcricoes/originais/01 - Interview.mp3" \
  --model small --language pt --apply
python3 research.py transcript init --apply
python3 research.py transcript sanitize "WORKSPACE/transcricoes/originais/01 - Interview.json" \
  --format txt --rules WORKSPACE/transcricoes/regras_anonimizacao.json --apply
# Or batch-organize a numbered corpus:
python3 research.py transcript organize --interviewer "Your Name" --apply
```

Manually review files in `WORKSPACE/transcricoes/sanitizadas/pendentes/` before moving them into `WORKSPACE/transcricoes/sanitizadas/`.

---

## Phase 4. Writing, Overleaf & Conference Submissions

**Tell your AI agent:**
> *"/research-ops Check Overleaf status and pull collaborator edits"*
> *"/research-ops Push my LaTeX changes to Overleaf"*
> *"/research-ops Import review.pdf as a review for ICSOB 2026"*

**Under the hood (`research.py`):**
```bash
python3 research.py overleaf status
python3 research.py overleaf pull --apply
python3 research.py overleaf push --apply
python3 research.py conference submit icsob2026 --title "..." --type poster --deadline 2026-06-15 --apply
python3 research.py conference import icsob2026 --file review.pdf --as review --submission "..." --apply
```
