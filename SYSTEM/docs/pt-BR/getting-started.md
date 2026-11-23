# Primeiros Passos — Research-Ops

> 🇺🇸 [English version](../getting-started.md)

O Research-Ops foi desenhado para ser operado **principalmente pelo seu agente de IA** (Antigravity, Codex ou Claude Code), com o `research.py` rodando nos bastidores para economizar tokens e manter cada alteração segura.

## 1. Crie o Repositório da Sua Pesquisa

Clique em **"Use this template"** no GitHub para criar o repositório do seu estudo e faça o clone localmente.

## 2. Instale as Dependências Uma Vez

```bash
# Opção A: uv (recomendado)
uv sync
# Extras opcionais:
uv sync --extra whisper       # transcrição local de áudio/vídeo (faster-whisper)
uv sync --extra transcripts   # extração de texto de PDFs (pypdf)
uv sync --extra all           # ambos os extras

# Opção B: venv + pip
python3 -m venv .venv
source .venv/bin/activate     # Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

## 3. Abra no Seu Agente de IA (Antigravity, Codex ou Claude Code)

Os três clientes carregam automaticamente o mesmo `AGENTS.md` canônico (`CLAUDE.md` importa `@AGENTS.md` no Claude Code):

- **Antigravity:** `/research-ops ...`
- **Codex:** `$research-ops ...`
- **Claude Code:** linguagem natural (*"Use research-ops para..."*)

## 4. Inicie Seu Projeto (Conferência + Brief)

Informe ao agente a conferência alvo (com a URL da Call for Papers) e um brief curto do que pretende pesquisar:

```text
/research-ops Quero iniciar uma nova pesquisa para a conferência ICSOB 2026 (https://icsob2026.github.io/). Estou pensando em investigar como Product Operations impacta entrega contínua.
```

O agente vai propor palavras-chave estruturadas, rodar uma **prévia** (`research.py init ...`), aguardar sua confirmação e aplicar (`--apply`) — criando a pasta da conferência, `WORKSPACE/contexto_pesquisa.md`, o registro inicial no `WORKSPACE/diario_pesquisa.md` e `WORKSPACE/.env`.

## 5. Faça Sua Primeira Busca e Triagem

```text
/research-ops Pesquise artigos usando o contexto da minha pesquisa
/research-ops Mostre os artigos ativos no inbox
/research-ops Leve os artigos 1 e 2 ao Zotero, descarte o 3 e adicione à blacklist
```

> **Equivalente no terminal:** Cada passo acima corresponde a `python3 research.py init`, `doctor`, `search`, `inbox list` e `library` — veja [cli-reference.md](../cli-reference.md).

## 6. Ative Addons Opcionais Quando Precisar

- **Whisper (`faster-whisper`):** [SYSTEM/addons/whisper.md](../../addons/whisper.md)
- **Zotero e BibTeX:** [SYSTEM/addons/zotero.md](../../addons/zotero.md)
- **Overleaf:** [SYSTEM/addons/overleaf.md](../../addons/overleaf.md)
- **Conferências e reviews:** [SYSTEM/addons/conferences.md](../../addons/conferences.md)
