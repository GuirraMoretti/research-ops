# 🏛️ Assistente de Engenharia Acadêmica

Este repositório contém a infraestrutura e o ecossistema de um **Assistente de Engenharia Acadêmica** avançado. O sistema foi desenvolvido para atuar na descoberta inteligente de literatura científica, gerenciamento bibliográfico no Zotero e sincronização contínua com projetos Overleaf via Git Subtree.

A arquitetura do projeto separa estritamente a tomada de decisões de alto nível (Orquestrador) da execução de tarefas de infraestrutura e API (Skills e Scripts), garantindo robustez, resiliência e controle absoluto para o pesquisador.

---

## 🧭 Arquitetura de Componentes

O ecossistema é organizado em três camadas fundamentais:

```mermaid
graph TD
    A[AGENTS.md Orquestrador Central] -->|Classifica e delega| B{Tipo de Interação}
    B -->|Inquiry| C[Chat / Planejamento Textual]
    B -->|Directive| D[Skills Specialists .agent/skills/]

    D -->|Executa Scripts| E[Python / Git Automation]
    E -->|Salva descobertas| F[workspace/inbox_pesquisa.md]
    E -->|Lê diretrizes e filtros| G[workspace/contexto_pesquisa.md]
    E -->|Filtra papers rejeitados| H[workspace/blacklist.md]
```

### 1. Orquestração e Regras (`AGENTS.md`)
O arquivo [AGENTS.md](AGENTS.md) atua como a constituição compartilhada por Antigravity e Codex. Ele impõe as regras de comportamento do agente no chat, garantindo que o contexto seja economizado através de um protocolo rígido de gatilhos (Inquiry vs Directive).

### 2. O Banco de Dados Plano (`workspace/`)
A pasta [workspace/](workspace/) serve como a única fonte da verdade e repositório de dados estruturados para o assistente:
* **[contexto_pesquisa.md](workspace/contexto_pesquisa.md):** Define o escopo da literatura, palavras-chave e filtros temporais.
* **[inbox_pesquisa.md](workspace/inbox_pesquisa.md):** Registro cumulativo, *append-only*, que atua como porta de entrada dos artigos científicos encontrados pelas skills.
* **[blacklist.md](workspace/blacklist.md):** Contém DOIs e títulos normalizados de artigos descartados para assegurar que nunca sejam sugeridos novamente.
* **[pdfs/](workspace/pdfs/):** Repositório local onde os arquivos PDF completos dos artigos promovidos são armazenados.

### 3. As Skills Especialistas (`.agent/skills/`)
Localizadas em [.agent/skills/](.agent/skills/), elas são módulos focados com responsabilidades isoladas:
* **[buscador](.agent/skills/buscador/SKILL.md):** Responsável pelo querying estruturado em bases científicas globais (Semantic Scholar, OpenAlex, etc.) e classificação inteligente de relevância.
* **[bibliotecario](.agent/skills/bibliotecario/SKILL.md):** Faz a ponte com o Zotero (via PyZotero), resolve metadados (via CrossRef) e faz downloads de PDFs completos.
* **[sincronizador](.agent/skills/sincronizador/SKILL.md):** Automatiza operações seguras do `git subtree` para manter o projeto LaTeX sincronizado com o Overleaf.

Os scripts que alteram o inbox, Zotero, PDFs ou blacklist oferecem `--dry-run` quando aplicável. Use esse modo para revisar os efeitos antes de persistir alterações.

> Em workspaces gerenciados que reservam `.agents/` como somente leitura, as skills permanecem em `.agent/skills/`. Antigravity mantém compatibilidade com esse caminho e o Codex recebe o registro das skills pelo `AGENTS.md` da raiz.

---

## 🚀 Instalação e Configuração

### Requisitos Prévios
* Python 3.10+
* Git instalado e configurado
* Conta no Zotero e no Overleaf

### Passos de Instalação

1. **Clonar e acessar o repositório:**
   ```bash
   git clone <repo-url>
   cd template
   ```

2. **Configurar o Ambiente Virtual (venv) e instalar as dependências:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. **Configuração de Variáveis de Ambiente:**
   Crie um arquivo `.env` na raiz do projeto (ou utilize o arquivo `~/.env` no seu diretório home) com base no [.env.example](.env.example):
   ```bash
   cp .env.example .env
   ```
   Abra o `.env` e preencha as suas credenciais:
   ```env
   ZOTERO_API_KEY=seu_api_key_do_zotero
   ZOTERO_GROUP_ID=seu_group_id_do_zotero
   ZOTERO_PRODUCTION_COLLECTION_ID=id_da_colecao_de_producao
   ```

---

## 📖 Protocolos Operacionais (Como Interagir)

O assistente classifica cada mensagem de acordo com a sua intenção:

### Conversando e Planejando (Inquiry)
* **Gatilho:** "Quero estudar alternativas para o backend do sistema", "Vou ler o artigo X para entender o design".
* **Comportamento:** O assistente apenas conversará e ajudará a ajustar o planejamento ou o arquivo [contexto_pesquisa.md](workspace/contexto_pesquisa.md). Nenhuma skill de busca ou script de código será disparado.

### Executando Ações (Directive)
* **Gatilho:** `/buscar "linguagens de programação funcionais"`, "Promova o artigo de DOI 10.1145/..." ou "Envie as mudanças locais para o Overleaf".
* **Comportamento:** O assistente executará a skill correspondente de forma automatizada e retornará o feedback de sucesso ou erro diretamente no chat.
