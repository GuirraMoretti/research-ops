# Research-Ops

Research-Ops é uma central local de operações de pesquisa acadêmica. Ela conecta
descoberta de literatura, gestão de referências, escrita do manuscrito e
acompanhamento de conferências em um único sistema controlável.

## Como funciona

O ciclo de trabalho tem três fases:

1. **Descoberta** — `pesquisar` varre OpenAlex, Semantic Scholar, Crossref e DBLP
   e apresenta candidatos ranqueados. Nada é salvo sem sua confirmação.

2. **Triagem** — `inbox` lista as descobertas ativas. Com o addon **Zotero** ativo,
   `biblioteca add` leva o artigo confirmado para sua biblioteca. Com o addon
   **Conferências** ativo, você registra submissões e importa reviews com uma frase.

3. **Produção** — Com o addon **Overleaf** ativo, `overleaf push` sincroniza o
   manuscrito. O BibTeX é gerado por `biblioteca sync` e salvo em `WORKSPACE/latex/`.

**Toda operação mutável apresenta uma prévia por padrão. Nada é persistido sem
confirmação explícita (`--apply`).**

### Addons

Os addons são módulos opcionais que requerem configuração específica. O núcleo
(busca, inbox, doctor) funciona sem nenhum addon ativo.

| Addon | Ativa quando | O que habilita |
|---|---|---|
| **Zotero** | `ZOTERO_API_KEY` + `ZOTERO_GROUP_ID` no `.env` | biblioteca, BibTeX, PDFs |
| **Overleaf** | `OVERLEAF_ENABLED=true` no `.env` + `git remote overleaf` | sincronização do manuscrito |
| **Conferências** | automático ao primeiro `conference add` | submissões, reviews, calls for papers |

Use `python3 research.py doctor` para ver quais addons estão ativos e o que
falta configurar.

### Interface

Há duas formas equivalentes de uso:

- **linguagem natural:** a skill `/research-ops` interpreta o pedido e
  executa os comandos necessários nos bastidores;
- **terminal:** `python3 research.py` oferece a CLI determinística diretamente.

## Requisitos

- Python 3.10, 3.11 ou 3.12;
- Git;
- `latexmk` para sincronizações Overleaf que compilam o manuscrito;
- credenciais Zotero apenas para operações de biblioteca;
- e-mail Unpaywall apenas para downloads de PDF.

## Instalação

```bash
git clone https://github.com/GuirraMoretti/research-ops.git
cd research-ops

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"

python3 research.py doctor
```

No Windows PowerShell, ative a virtualenv com:

```powershell
.\.venv\Scripts\Activate.ps1
```

## Configuração

### Contexto da pesquisa

Edite `WORKSPACE/contexto_pesquisa.md`:

```markdown
# Contexto de Pesquisa: Meu tema

## Objetivo
Descrever o objetivo científico.

## Filtros de Busca
- Idiomas: Qualquer idioma
- Período: 2022 - 2026
- Score Mínimo: 0

## Palavras-Chave
- "Product Operations"
- Software
```

Quando `search` não recebe uma consulta, ele monta a busca usando a seção
`Palavras-Chave`. Período e idioma são filtros técnicos. Seções iniciadas por
`## Notas` são orientação humana e não são aplicadas automaticamente pelo motor.

### Integrações opcionais

Crie a configuração local:

```bash
cp SYSTEM/examples/env.example WORKSPACE/.env
chmod 600 WORKSPACE/.env
```

Preencha somente o que for usar:

```dotenv
ZOTERO_API_KEY=
ZOTERO_GROUP_ID=
ZOTERO_PRODUCTION_COLLECTION_ID=
UNPAYWALL_EMAIL=
```

Credenciais reais ficam em `WORKSPACE/.env` e não são versionadas.

## Uso pela skill única

Em clientes que registram slash commands:

```text
/research-ops
/research-ops pesquise artigos sobre "Product Operations"
/research-ops mostre os artigos novos
/research-ops leve os artigos 1 e 2 ao Zotero
/research-ops baixe o PDF do DOI 10.1234/exemplo
/research-ops mostre o status do Overleaf
```

Em sessões do Codex, use a skill pelo nome:

```text
$research-ops pesquise artigos sobre "Product Operations"
$research-ops leve os artigos 1 e 2 ao Zotero
```

Também funciona com linguagem natural:

```text
Use research-ops para sincronizar o BibTeX.
Use research-ops para sanitizar WORKSPACE/transcricoes/originais/entrevista.html.
Vou enviar meu poster para https://icsob2026.github.io/Posters/.
Recebi o review da ICSOB — importe este PDF como review do meu poster.
```

O router em `.agents/skills/research-ops/SKILL.md` escolhe um contrato em
`modes/`. Os modos são instruções da mesma skill, não agentes independentes.

## Uso direto no terminal

### Ver todos os comandos

```bash
python3 research.py --help
python3 research.py search --help
python3 research.py library --help
```

### Diagnóstico

```bash
python3 research.py doctor
python3 research.py doctor --json
python3 research.py doctor --strict
```

O modo normal é offline-first. `--strict` adiciona testes de rede somente
leitura para integrações configuradas.

### Busca acadêmica

Prévia de uma busca contextual:

```bash
python3 research.py search "Product Operations"
```

Correspondência exata:

```bash
python3 research.py search "Product Operations" --exact
```

Usar as palavras-chave do contexto:

```bash
python3 research.py search
```

Controlar coleta e seleção:

```bash
python3 research.py search "Product Operations" --fetch-limit 200 --limit 30
```

Depois de revisar a prévia, persistir os resultados:

```bash
python3 research.py search "Product Operations" --apply
```

A busca consulta OpenAlex, Semantic Scholar, Crossref e DBLP. Falhas isoladas
degradam graciosamente. Os resultados são combinados, deduplicados por DOI ou
título, filtrados pela blacklist e descartados quando `score <= 0`.

### Inbox

As descobertas ficam em `WORKSPACE/inbox_pesquisa.md`. A skill pode listar e
resolver números em linguagem natural:

```text
/research-ops mostre os artigos ativos
/research-ops leve todos ao Zotero, exceto o 3
```

O inbox é cumulativo. Itens processados são preservados no histórico; novas
descobertas nunca apagam ou reordenam blocos históricos.

### Zotero e BibTeX

Adicionar por DOI ou URL:

```bash
python3 research.py library add "10.1234/exemplo"
python3 research.py library add "10.1234/exemplo" --apply
```

Promover para a coleção de produção e tentar baixar o PDF:

```bash
python3 research.py library promote "10.1234/exemplo"
python3 research.py library promote "10.1234/exemplo" --apply
```

Sincronizar coleção, estado e BibTeX:

```bash
python3 research.py library sync
python3 research.py library sync --apply
```

Identificar duplicatas:

```bash
python3 research.py library dedupe
```

Excluir as duplicatas revisadas exige duas autorizações:

```bash
python3 research.py library dedupe --apply --confirm-delete
```

Descartar preservando o histórico:

```bash
python3 research.py library discard "10.1234/exemplo"
python3 research.py library discard "10.1234/exemplo" --apply
```

Blacklist e remoção física do PDF são opções independentes:

```bash
python3 research.py library discard "10.1234/exemplo" --blacklist
python3 research.py library discard "10.1234/exemplo" \
  --blacklist --remove-pdf --apply
```

### PDFs Open Access

```bash
python3 research.py pdf get "10.1234/exemplo"
python3 research.py pdf get "10.1234/exemplo" --apply

python3 research.py pdf all
python3 research.py pdf all --apply
```

Os downloads usam Unpaywall, convertem links arXiv quando necessário, rejeitam
HTML e validam a assinatura `%PDF` antes da substituição atômica.

### Overleaf

Consultar o estado:

```bash
python3 research.py overleaf status
```

Receber alterações:

```bash
python3 research.py overleaf pull
python3 research.py overleaf pull --apply
```

Enviar alterações:

```bash
python3 research.py overleaf push
python3 research.py overleaf push --apply
```

Pull e push exigem que apenas `WORKSPACE/latex/` esteja limpo; alterações no
restante do projeto não bloqueiam a sincronização. O remoto Overleaf é clonado
em diretório temporário, sem commits ou stashes no Git raiz. Push exige pull
recente e é bloqueado se colaboradores tiverem alterado o Overleaf desde esse
pull. O manuscrito é compilado com `latexmk` antes de substituir ou enviar
arquivos.

### Transcrições do noScribe

Criar o modelo de regras:

```bash
python3 research.py transcript init
python3 research.py transcript init --apply
```

Edite `WORKSPACE/transcricoes/regras_anonimizacao.json` e gere uma cópia
sanitizada:

```bash
python3 research.py transcript sanitize \
  WORKSPACE/transcricoes/originais/entrevista.html \
  --rules WORKSPACE/transcricoes/regras_anonimizacao.json

python3 research.py transcript sanitize \
  WORKSPACE/transcricoes/originais/entrevista.html \
  --rules WORKSPACE/transcricoes/regras_anonimizacao.json \
  --redact-dates --apply
```

São aceitos HTML, TXT e VTT. O original nunca é modificado. E-mails, URLs, CPF,
CNPJ, telefones, IPs, caminhos e rótulos de falantes são tratados
automaticamente. Datas só são substituídas com `--redact-dates`.

Uma saída existente requer `--overwrite --apply`. A cópia sempre precisa de
revisão humana para identificadores indiretos.

### Integridade, atualização e rollback

Verificar os arquivos instalados:

```bash
python3 research.py system check
python3 research.py system check --json
```

Pré-visualizar uma atualização:

```bash
python3 research.py system update --version 0.4.0
python3 research.py system update --source /caminho/release
```

Aplicar depois da revisão:

```bash
python3 research.py system update --version 0.4.0 --apply
```

Pré-visualizar e aplicar rollback:

```bash
python3 research.py system rollback
python3 research.py system rollback --apply
```

O manifesto é uma lista positiva da camada substituível. Updates criam backup,
não modificam `WORKSPACE`, não criam commits e bloqueiam downgrade salvo
`--allow-downgrade`.

## Arquitetura

```text
AGENTS.md
└── .agents/skills/research-ops/
    ├── SKILL.md                 # router de linguagem natural
    ├── agents/openai.yaml       # metadados de interface
    └── modes/                   # contratos carregados sob demanda
        ├── _shared.md
        ├── search.md
        ├── inbox.md
        ├── library.md
        ├── pdf.md
        ├── overleaf.md
        ├── transcript.md
        ├── conference.md
        ├── doctor.md
        └── system.md

research.py                      # entrypoint único
└── SYSTEM/src/research_ops/     # lógica determinística e integrações

SYSTEM/addons/                   # registro e documentação de addons opcionais
├── registry.json
├── zotero.md
├── overleaf.md
└── conferences.md

WORKSPACE/                       # dados permanentes do pesquisador
```

Responsabilidades:

- `AGENTS.md`: decide entre conversa e diretiva;
- `research-ops/SKILL.md`: detecta a intenção;
- `modes/*.md`: define o contrato de uso;
- `research.py`: executa o subcomando;
- `research_ops`: implementa regras, APIs e segurança;
- `SYSTEM/addons/`: documenta cada addon e suas pré-condições;
- `WORKSPACE`: contém todos os dados científicos do usuário.

Consulte também:

- `SYSTEM/docs/use_cases.md` — 14 casos de uso do ponto de vista do pesquisador;
- `SYSTEM/docs/architecture.md`;
- `SYSTEM/docs/data-contract.md`.


## Segurança operacional

- prévia é o padrão;
- `--dry-run` continua aceito como alias temporário da prévia;
- `--apply` autoriza persistência;
- locks evitam escritas concorrentes;
- arquivos são substituídos atomicamente;
- o inbox é append-only;
- credenciais não são rastreadas;
- updates e rollbacks protegem integralmente `WORKSPACE`;
- ambiguidades, conflitos e falhas de validação interrompem a operação.

## Desenvolvimento

```bash
python -m pip install -e ".[dev]"
ruff check .
pytest
python3 SYSTEM/scripts/build_manifest.py
git diff --exit-code SYSTEM/manifest.json
```

O CI executa Python 3.10–3.12 em Linux e Windows, valida o manifesto, aplica
lint, testes com cobertura e o diagnóstico do ambiente.
