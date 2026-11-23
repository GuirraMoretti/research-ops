# Casos de Uso — Research-Ops

Documento canônico de casos de uso do projeto. Cada caso descreve um cenário
real do ponto de vista do pesquisador e os contratos que o sistema deve honrar.

---

## UC-01: Buscar literatura por contexto

**Ator:** Pesquisador
**Gatilho:** `/research-ops pesquise artigos` (sem consulta explícita)
**Pré-condições:** `WORKSPACE/contexto_pesquisa.md` existe e tem seção `## Palavras-Chave`
**Fluxo principal:**
1. Agente lê `modes/search.md` e `modes/_shared.md`
2. CLI executa `python3 research.py search` (prévia)
3. Candidatos ranqueados são apresentados com score, fontes e identificador
4. Pesquisador confirma; CLI executa com `--apply`
5. Novos itens são acrescentados ao inbox antes do histórico

**Fluxo alternativo (sem confirmação):** CLI não persiste; inbox permanece intacto
**Pós-condição:** `inbox_pesquisa.md` cresce; histórico preservado; sem duplicatas
**Invariantes:** score ≤ 0 descartado; blacklist aplicada; fonte e data rastreadas

---

## UC-02: Buscar literatura por consulta exata

**Ator:** Pesquisador
**Gatilho:** `/research-ops pesquise "Product Ops"` (frase entre aspas)
**Pré-condições:** `WORKSPACE/contexto_pesquisa.md` e `WORKSPACE/blacklist.md` existem
**Fluxo principal:**
1. Agente detecta modo exato pela frase entre aspas
2. CLI executa `python3 research.py search "Product Ops" --exact` (prévia)
3. Somente itens com a frase no título, abstract ou palavras-chave são retidos
4. Pesquisador confirma; CLI aplica com `--apply`

**Invariantes:** modo exato filtra unrelated; score ≤ 0 descartado; blacklist aplicada

---

## UC-03: Consultar o inbox

**Ator:** Pesquisador
**Gatilho:** `/research-ops mostre os artigos novos`
**Pré-condições:** `WORKSPACE/inbox_pesquisa.md` existe
**Fluxo principal:**
1. Agente lê `modes/inbox.md`
2. Apresenta itens ativos com número, ano, título, score e identificador
3. Sem alteração no arquivo

**Invariante:** numeração reflete o estado atual do inbox; histórico não é exibido como ativo

---

## UC-04: Adicionar artigo ao Zotero (addon: zotero)

**Ator:** Pesquisador
**Gatilho:** `/research-ops leve o artigo 2 ao Zotero`
**Pré-condições:** Addon Zotero ativo; artigo presente no inbox ativo
**Fluxo principal:**
1. Agente resolve o número para DOI ou URL via `modes/inbox.md`
2. CLI executa `python3 research.py library add "DOI"` (prévia)
3. Prévia mostra metadados que serão criados no Zotero
4. Pesquisador confirma; CLI aplica com `--apply`
5. Item é arquivado no histórico do inbox somente após confirmação do Zotero

**Fluxo alternativo (falha na criação Zotero):** inbox preservado sem alteração
**Invariantes:** item só sai do inbox ativo após confirmação; sem duplicata no Zotero

---

## UC-05: Promover artigo à coleção de produção (addon: zotero)

**Ator:** Pesquisador
**Gatilho:** `/research-ops promova o artigo sobre Product Ops`
**Pré-condições:** Addon Zotero ativo; `ZOTERO_PRODUCTION_COLLECTION_ID` configurado; artigo único no Zotero
**Fluxo principal:**
1. CLI executa `python3 research.py library promote "DOI"` (prévia)
2. Prévia confirma coleção e tenta PDF
3. Pesquisador confirma; CLI aplica

**Parada obrigatória:** consulta ambígua (múltiplos resultados) interrompe sem aplicar

---

## UC-06: Sincronizar BibTeX (addon: zotero)

**Ator:** Pesquisador
**Gatilho:** `/research-ops sincronize o BibTeX`
**Pré-condições:** Addon Zotero ativo; `WORKSPACE/latex/` existe
**Fluxo principal:**
1. CLI executa `python3 research.py library sync` (prévia)
2. Prévia mostra estado do Zotero e arquivo BibTeX que seria gerado
3. Pesquisador confirma; CLI aplica — BibTeX salvo em `WORKSPACE/latex/`

**Invariante:** prévia nunca escreve o arquivo; sync é atômico

---

## UC-07: Descartar artigo (com blacklist opcional)

**Ator:** Pesquisador
**Gatilho:** `/research-ops descarte o artigo 3, adicione à blacklist`
**Pré-condições:** Artigo presente no inbox
**Fluxo principal:**
1. CLI executa `python3 research.py library discard "DOI" --blacklist` (prévia)
2. Prévia mostra movimentação no histórico e entrada que seria adicionada à blacklist
3. Pesquisador confirma; CLI aplica

**Invariantes:** registro histórico preservado; blacklist e remoção de PDF são flags independentes

---

## UC-08: Baixar PDF Open Access (addon: zotero)

**Ator:** Pesquisador
**Gatilho:** `/research-ops baixe o PDF do DOI 10.1234/example`
**Pré-condições:** `UNPAYWALL_EMAIL` configurado
**Fluxo principal:**
1. CLI executa `python3 research.py pdf get "10.1234/example"` (prévia)
2. Prévia mostra URL Open Access ou `indisponível`
3. Pesquisador confirma; CLI valida assinatura `%PDF` e salva em `WORKSPACE/pdfs/`

**Paradas obrigatórias:** DOI inválido; conteúdo HTML disfarçado; sem assinatura PDF válida

---

## UC-09: Sincronizar manuscrito com Overleaf (addon: overleaf)

**Ator:** Pesquisador
**Gatilho:** `/research-ops mostre o status do Overleaf`
**Pré-condições:** Addon Overleaf ativo (`OVERLEAF_ENABLED=true` + `git remote overleaf`)
**Fluxo principal (status):**
1. CLI executa `python3 research.py overleaf status` (somente leitura)
2. Mostra branch, commit remoto, limpeza do diretório LaTeX e idade do último pull

**Fluxo alternativo (pull):**
1. CLI executa prévia de `overleaf pull`; compila manuscrito remoto antes de substituir
2. Pull não cria commits no Git raiz

**Fluxo alternativo (push):**
1. CLI exige pull recente (≤ 24 h) e ausência de alterações pendentes em `WORKSPACE/latex/`
2. Apenas arquivos rastreados pelo Git raiz são enviados ao Overleaf

**Parada obrigatória:** mudança remota após o último pull bloqueia o push

---

## UC-10: Sanitizar transcrição de entrevista

**Ator:** Pesquisador
**Gatilho:** `/research-ops sanitize WORKSPACE/transcricoes/originais/entrevista.html`
**Pré-condições:** Arquivo de transcrição existe; arquivo de regras inicializado
**Fluxo principal:**
1. CLI executa `python3 research.py transcript sanitize ARQUIVO` (prévia)
2. Prévia mostra hash, contagens por categoria e flags de revisão — sem gravar
3. Pesquisador confirma; CLI grava cópia em `WORKSPACE/transcricoes/sanitizadas/`

**Invariantes:** original nunca modificado; saída fora de `WORKSPACE/` bloqueada; revisão humana sempre obrigatória

---

## UC-11: Diagnosticar o ambiente

**Ator:** Pesquisador / Desenvolvedor
**Gatilho:** `/research-ops doctor` ou `python3 research.py doctor`
**Fluxo principal:**
1. CLI executa `python3 research.py doctor` (offline-first)
2. Mostra checks de núcleo (Python, Git, dependências, estrutura, manifesto)
3. Mostra checks de addons agrupados como ativos / inativos com hint de ativação

**Invariante:** doctor nunca instala, cria credenciais ou altera o Git implicitamente

---

## UC-12: Verificar e atualizar o sistema

**Ator:** Pesquisador / Desenvolvedor
**Gatilho:** `/research-ops sistema check`
**Fluxo principal:**
1. CLI executa `python3 research.py system check` (somente leitura)
2. Compara versão local com manifesto; lista arquivos divergentes

**Fluxo alternativo (update):**
1. Prévia mostra diff de versão, arquivos adicionados/modificados/removidos
2. Pesquisador confirma; CLI cria backup e aplica somente a camada substituível
3. Doctor é executado automaticamente após update; falha oferece rollback

**Invariante:** `WORKSPACE/` nunca é tocado por update ou rollback

---

## UC-13: Registrar submissão para conferência (addon: conferences)

**Ator:** Pesquisador
**Gatilho:** *"Vou enviar este artigo como poster para https://icsob2026.github.io/Posters/"*
**Pré-condições:** Nenhuma (cria o addon automaticamente)
**Fluxo principal:**
1. Agente interpreta a intenção e executa em sequência:
   - `python3 research.py conference add "ICSOB 2026" --url URL` (prévia → apply)
   - `python3 research.py conference submit "icsob2026" --title "..." --type poster` (prévia → apply)
2. Pasta `WORKSPACE/conferencias/icsob2026/` é criada; landing page baixada; submissão registrada

**Fluxo alternativo:** conferência já existe → pula `add`, executa apenas `submit`
**Pós-condição:** `WORKSPACE/conferencias/icsob2026/` contém `metadata.json`, `call.md`, `lp/index.html` e arquivo de submissão

---

## UC-14: Importar review recebido de conferência (addon: conferences)

**Ator:** Pesquisador
**Gatilho:** *"Recebi o review da ICSOB"* + arquivo PDF anexado
**Pré-condições:** Conferência `icsob2026` existe; arquivo PDF acessível
**Fluxo principal:**
1. CLI executa `python3 research.py conference import "icsob2026" --file review.pdf --as review --submission "Título"` (prévia)
2. Prévia mostra caminho destino com sufixo de data
3. Pesquisador confirma; CLI copia (nunca move) o PDF para `WORKSPACE/conferencias/icsob2026/reviews/`

**Invariantes:** reviews são append-only com sufixo de data; original nunca movido; sem sobrescrita silenciosa

---

## UC-15: Iniciar novo projeto de pesquisa (conferência + brief)

**Ator:** Pesquisador
**Gatilho:** *"Quero iniciar uma nova pesquisa para a conferência ICSOB 2026 (https://icsob2026.github.io/). Estou pensando em investigar como Product Operations impacta entrega contínua."*
**Pré-condições:** Nenhuma (cria conferência, contexto, diário e `.env` sob demanda)
**Fluxo principal:**
1. Agente lê `modes/init.md` e `modes/_shared.md`
2. Se o pesquisador não tiver enviado a URL da conferência, pergunta se possui a URL (permitindo prosseguir offline caso não tenha)
3. Agente propõe tema, objetivo e palavras-chave estruturados a partir do brief informado e executa:
   - `python3 research.py init --conference "ICSOB 2026" --conference-url URL --topic "..." --brief "..." --keywords ... --non-interactive` (prévia)
4. Prévia lista conferência a criar/reutilizar, `WORKSPACE/contexto_pesquisa.md`, entrada no `WORKSPACE/diario_pesquisa.md` e `WORKSPACE/.env`
5. Pesquisador confirma; CLI executa com `--apply`
6. Agente informa os artefatos criados e oferece executar `python3 research.py search` (prévia) como próximo passo

**Fluxos alternativos:**
- Conferência já existe → `init` reutiliza a pasta existente sem sobrescrever arquivos e baixa `call.md` somente se ausente e se `--conference-url` for informado
- `--draft-title` informado → registra também uma submissão inicial com `status=draft` em `WORKSPACE/conferencias/<slug>/submissoes/`
- `WORKSPACE/contexto_pesquisa.md` já personalizado → preservado intacto salvo `--overwrite` explícito

**Pós-condição:** conferência criada/vinculada (`WORKSPACE/conferencias/<slug>/`), `contexto_pesquisa.md` pronto para `search`, brief registrado com timestamp em `diario_pesquisa.md` e `.env` protegido (`0600` em POSIX)
**Invariantes:** prévia obrigatória antes de `--apply`; diário sempre append-only; contexto customizado nunca sobrescrito sem `--overwrite`; busca inicial só executa após oferta confirmada

---

## Matriz de Invariantes Globais

| Invariante | Contratos afetados |
|---|---|
| Toda operação mutável exige confirmação explícita | todos os modos |
| `init` preserva contexto customizado sem `--overwrite` e apenas acrescenta ao diário | init |
| Inbox é sempre append-only e cumulativo | search, library, inbox |
| `WORKSPACE/` nunca é tocado por `system update` | system |
| Score ≤ 0 nunca entra no inbox | search |
| Blacklist sempre aplicada | search, library |
| Fonte, consulta, identificador e data sempre rastreados | search, inbox |
| Reviews de conferências são append-only com sufixo de data | conference |
| PDFs importados são copiados, nunca movidos | conference, pdf |
| Agente não delega para outros agentes ou skills | todos os modos |
