# Positioning — Research-Ops

> 🇧🇷 Resumo em Português abaixo.

## What Research-Ops IS

**Research-Ops** is an **AI-agent-first, deterministic, provider-neutral academic operations hub**. Researchers drive their workflow in natural language through **Antigravity**, **Codex**, or **Claude Code** (all standardized on a single `AGENTS.md`), while a local Python CLI (`research.py`) runs under the hood to **save tokens, prevent hallucinations, and guarantee repeatable execution**:

- Starting new research projects from a target conference + short brief (`init` + `conference` + `diario_pesquisa.md`).
- Multi-source literature retrieval, deduplication, and append-only inbox triage (`OpenAlex`, `Semantic Scholar`, `Crossref`, `DBLP`).
- Reference and BibTeX synchronization with Zotero and Open Access PDF downloads via Unpaywall.
- Isolated LaTeX/Overleaf Git synchronization guarded by `latexmk` compilation checks.
- Conference CFP, deadline, submission, and review-artifact tracking.
- Local, offline-capable interview transcription (`faster-whisper`) and deterministic PII anonymization.

Every capability is designed for **natural-language agent orchestration first**, with direct terminal execution (`python3 research.py` / `research-ops`) always available as a deterministic engine and fallback.

## What Research-Ops is NOT

- **Not an autonomous paper writer or ghostwriter.** Research-Ops does not write manuscripts on your behalf or claim authorship.
- **Not a simulated peer-review panel.** It tracks real conference calls, deadlines, and reviewer documents—it does not replace human peer review with synthetic reviewer personas.
- **Not locked to a single AI provider.** Core logic lives in standard Python (`SYSTEM/src/research_ops/`), with zero vendor-specific runtime hooks.

## Non-Negotiable Operational Boundaries

1. **Preview by default:** Every mutating command shows a dry-run preview first and only persists changes with explicit `--apply`.
2. **Human responsibility:** Automated PII sanitization always flags `manual_review_required: true`; researchers remain accountable for indirect identifiers, claims, and submissions.
3. **Protected `WORKSPACE/`:** System updates and rollbacks validate SHA-256 manifests and never create, overwrite, move, or delete user research data under `WORKSPACE/`.

---

## Posicionamento (Português)

**Research-Ops** é uma **central local, determinística e neutra de operações de pesquisa acadêmica**. Ela cuida da infraestrutura operacional (busca multi-fonte, inbox cumulativo, Zotero/BibTeX, PDFs Open Access, Overleaf isolado com `latexmk`, conferências e transcrição/anonimização local) para que o pesquisador foque na ciência.

- **Não é** um gerador autônomo de artigos nem um painel simulado de revisores.
- **Não depende** de um único provedor de IA — funciona direto no terminal ou com qualquer agente compatível com `AGENTS.md`.
- **Toda mutação exige `--apply`**, toda cópia anonimizada exige revisão humana e `WORKSPACE/` é protegido contra qualquer atualização do sistema.
