# Research-Ops

> 🇺🇸 **English:** [Read this documentation in English (README.md)](README.md)

**Research-Ops** é uma **central de operações de pesquisa acadêmica pensada para agentes de IA**. Abra este repositório no **Antigravity**, **Codex** ou **Claude Code** e conduza sua pesquisa em linguagem natural — do início de um novo projeto para uma conferência alvo até busca de literatura, triagem, transcrição/anonimização local de entrevistas e sincronização com o Overleaf.

**Toda operação mutável mostra uma prévia primeiro e aguarda sua confirmação (`--apply`).**

---

## Por que Agente de IA + CLI Determinística nos Bastidores?

O Research-Ops foi desenhado para ser usado **principalmente via agente de IA**, delegando o trabalho pesado para uma CLI Python local (`research.py`):

- **Economiza tokens e contexto:** Em vez de gastar milhares de tokens fazendo o LLM consultar APIs manualmente, editar BibTeX, anonimizar transcrições ou rodar comandos Git, o agente carrega um único contrato enxuto e executa um comando determinístico.
- **Segurança sem alucinações:** Consultas a APIs, deduplicação, locks, escritas atômicas e prévias (`--apply`) rodam em Python determinístico e testado.
- **Um único padrão entre agentes:** **Antigravity**, **Codex** e **Claude Code** compartilham exatamente o mesmo [AGENTS.md](AGENTS.md) canônico e `.agents/skills/research-ops/` (com [CLAUDE.md](CLAUDE.md) servindo apenas como ponteiro `@AGENTS.md`).
- **Conversa leve:** Discussões normais de pesquisa não ativam skills — apenas registram suas hipóteses e insights no `WORKSPACE/diario_pesquisa.md`.

---

## Início Rápido (3 Passos)

1. Clique em **"Use this template"** no GitHub e clone o repositório da sua pesquisa.
2. Instale as dependências uma única vez:
   ```bash
   # Recomendado (uv)
   uv sync

   # Ou com venv + pip
   python3 -m venv .venv
   source .venv/bin/activate   # Windows: .\.venv\Scripts\Activate.ps1
   python -m pip install -e .
   ```
3. Abra o repositório no seu agente de IA e comece a conversar:

| Cliente de IA | Arquivo de entrada | Como acionar |
|---|---|---|
| **Antigravity** | `AGENTS.md` | `/research-ops <seu pedido>` ou linguagem natural |
| **Codex** | `AGENTS.md` | `$research-ops <seu pedido>` ou linguagem natural |
| **Claude Code** | `CLAUDE.md` → `@AGENTS.md` | Linguagem natural (*"Use research-ops para..."*) |

**Exemplo de primeira mensagem:**
```text
/research-ops Quero iniciar uma nova pesquisa para a conferência ICSOB 2026 (https://icsob2026.github.io/). Estou pensando em investigar como Product Operations impacta entrega contínua em times de software.
```

<details>
<summary>Prefere rodar os comandos diretamente no terminal?</summary>

Toda ação do agente corresponde 1:1 a `python3 research.py` (que detecta `.venv` automaticamente):

```bash
python3 research.py init --conference "ICSOB 2026" --conference-url "https://icsob2026.github.io/" \
  --brief "Investigando Product Operations e entrega contínua" --non-interactive --apply
python3 research.py doctor
python3 research.py search "Product Operations" --apply
python3 research.py inbox list
```

Veja a [Referência completa da CLI](SYSTEM/docs/cli-reference.md).
</details>

---

## Fases do Ciclo de Pesquisa

| Fase | O que você diz ao agente de IA | Motor determinístico nos bastidores |
|---|---|---|
| **0. Iniciar Projeto** | *"Quero iniciar uma pesquisa para a ICSOB 2026 (`URL`). Quero investigar..."* | `init` + `conference add` → baixa a CFP (`call.md`), configura `contexto_pesquisa.md`, anota o brief no `diario_pesquisa.md` |
| **1. Descoberta** | *"Pesquise artigos sobre Product Operations"* | `search` → varre OpenAlex, Semantic Scholar, Crossref, DBLP; deduplica, ranqueia (`score > 0`), mostra prévia e acrescenta ao `inbox_pesquisa.md` |
| **2. Triagem e Biblioteca** | *"Mostre os artigos novos"* → *"Leve 1 e 2 ao Zotero, descarte o 3 na blacklist"* | `inbox list`, `library add`, `library promote`, `library discard --blacklist`, `pdf get` |
| **3. Entrevistas e Campo** | *"Transcreva esta entrevista localmente e gere uma cópia anonimizada"* | `transcript transcribe` (`faster-whisper` + VAD) → `transcript sanitize` / `transcript organize` |
| **4. Escrita e Submissão** | *"Sincronize o BibTeX e veja o status do Overleaf"* / *"Importe este PDF como review da ICSOB 2026"* | `library sync`, `overleaf pull/push` (`latexmk`), `conference submit/import` |

---

## Núcleo e Addons Opcionais

O **núcleo** funciona sem nenhuma chave de API. Ative addons somente quando precisar:

| Módulo | Tipo | Ativa quando | O que habilita |
|---|---|---|---|
| **Início de Projeto, Busca e Inbox** | Núcleo | Sempre ativo | Configuração guiada (`init`), busca em 4 APIs, deduplicação, ranking e inbox cumulativo |
| **Anonimização de Transcrições** | Núcleo | Sempre ativo | Sanitização local de PII (`init`, `sanitize`, `organize`) para HTML/TXT/VTT/SRT/JSON/PDF |
| **Whisper (`faster-whisper`)** | Extra opcional | `uv sync --extra whisper` ou `pip install -e ".[whisper]"` | Transcrição local de áudio/vídeo em CPU/GPU com filtro VAD |
| **Zotero e BibTeX** | Addon opcional | `ZOTERO_API_KEY` + `ZOTERO_GROUP_ID` em `WORKSPACE/.env` | Gestão de biblioteca e sincronização de BibTeX em `WORKSPACE/latex/` |
| **PDFs Open Access** | Addon opcional | `UNPAYWALL_EMAIL` em `WORKSPACE/.env` | Downloads validados (`%PDF`) via Unpaywall e arXiv |
| **Overleaf** | Addon opcional | `OVERLEAF_ENABLED=true` + `git remote overleaf` | Sincronização Git isolada com validação via `latexmk` |
| **Conferências** | Addon opcional | Primeiro `conference add` ou `init --conference` | Submissões, CFPs, diretrizes e reviews append-only |

Peça ao agente *"rode o doctor"* (ou execute `python3 research.py doctor`) para ver addons ativos e a saúde do ambiente.

---

## Documentação

- **Primeiros Passos:** [Português](SYSTEM/docs/pt-BR/getting-started.md) · [English](SYSTEM/docs/getting-started.md)
- **Fluxos de Trabalho (Agente + CLI):** [SYSTEM/docs/workflows.md](SYSTEM/docs/workflows.md)
- **Referência da CLI (Bastidores):** [SYSTEM/docs/cli-reference.md](SYSTEM/docs/cli-reference.md)
- **Addons:** [Zotero](SYSTEM/addons/zotero.md) · [Overleaf](SYSTEM/addons/overleaf.md) · [Conferências](SYSTEM/addons/conferences.md) · [Whisper](SYSTEM/addons/whisper.md)
- **Arquitetura e Casos de Uso:** [architecture.md](SYSTEM/docs/architecture.md) · [data-contract.md](SYSTEM/docs/data-contract.md) · [use_cases.md](SYSTEM/docs/use_cases.md)
- **Posicionamento e Segurança:** [POSITIONING.md](POSITIONING.md) · [SECURITY.md](SECURITY.md)
- **Contribuição e Changelog:** [CONTRIBUTING.md](CONTRIBUTING.md) · [CHANGELOG.md](CHANGELOG.md)

---

## Segurança Operacional

- **Prévia por padrão:** toda mutação mostra prévia e aguarda confirmação (`--apply`).
- **`WORKSPACE/` protegido:** `system update` e `system rollback` validam manifesto SHA-256 e nunca alteram dados da pesquisa.
- **Privacidade em primeiro lugar:** mídia bruta, `originais/`, regras de anonimização, mapeamento de participantes e `WORKSPACE/.env` são ignorados pelo Git e auditados pelo `doctor`.
- **Escritas atômicas e locks:** execuções concorrentes não corrompem o inbox nem o BibTeX.

## Licença

MIT — veja [LICENSE](LICENSE).
