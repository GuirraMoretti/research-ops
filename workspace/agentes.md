# 🕵️ Detalhamento dos Agentes e Fluxos do Ecossistema

Este documento descreve detalhadamente o funcionamento interno, as responsabilidades e a engenharia de dados de cada uma das skills (agentes especialistas) do projeto. Ele serve como referência para entender como os scripts Python e comandos Git são acionados pelo orquestrador central e fornece propostas de melhoria de infraestrutura.

## 🧩 Contratos e infraestrutura compartilhada

Todos os agentes devem respeitar o contrato definido no respectivo `SKILL.md`: entrada explícita, pré-condições, efeitos colaterais, formato de saída e regra de parada.

O módulo `.agent/skills/common.py` centraliza caminhos do projeto, normalização de DOI/títulos e escrita atômica. Os scripts não devem depender do diretório atual para localizar o `workspace`.

As operações que alteram inbox, PDFs, blacklist ou Zotero devem oferecer `--dry-run` quando aplicável. Testes offline ficam em `.agent/tests/` e não devem depender de APIs externas.

---

## 🔍 1. Agente Buscador (`buscador`)

O **Buscador** é o motor responsável por vasculhar as bases bibliográficas mundiais à procura de literatura científica relevante com base no escopo de pesquisa.

```mermaid
sequenceDiagram
    participant O as AGENTS.md
    participant B as buscador_cli
    participant R as academic_retrieval
    participant A1 as OpenAlex API
    participant A2 as Semantic Scholar API

    O->>B: Chamada CLI com QUERY (Exact/Context)
    B->>R: Inicializa classe AcademicRetrieval
    R->>R: Carrega workspace/blacklist.md
    R->>R: Carrega filtros (Período) de workspace/contexto_pesquisa.md
    R->>A1: Busca artigos (OpenAlex)
    R->>A2: Busca artigos (Semantic Scholar)
    R->>R: Deduplica, pontua relevância e descarta blacklisted
    R->>B: Retorna lista filtrada
    B->>O: Salva resultados formatados em workspace/inbox_pesquisa.md
```

### 📋 Scripts e Componentes
1. **[academic_retrieval.py](../.agent/skills/buscador/scripts/academic_retrieval.py):**
   - **Orquestração de APIs:** Faz requisições HTTP paralelas para a API Rest do *Semantic Scholar* e do *OpenAlex*.
   - **Deduplicação Dinâmica:** Compara DOIs e títulos normalizados (removendo espaços e caracteres especiais) contra a lista de vistos e itens na blacklist.
   - **Filtro Temporal Automático:** Lê a data de publicação no [contexto_pesquisa.md](contexto_pesquisa.md). Se não encontrar, calcula o limite padrão (ano atual menos 2 anos).
   - **Cálculo de Score de Relevância:** Tokeniza a query e compara a ocorrência dos termos no título e no abstract do artigo.
2. **`buscador_cli.py` & `discovery_engine.py`:**
   - Interface de linha de comando (CLI) que conecta as chamadas feitas pelo agente com a lógica de recuperação bibliográfica e salva os resultados diretamente no [inbox_pesquisa.md](inbox_pesquisa.md).

### 💡 Propostas de Melhoria para o Buscador
* **Busca Híbrida/Semântica:** Integrar um modelo de *Embeddings* leve e local (como SBERT rodando em CPU) para calcular a similaridade de cosseno entre o abstract do artigo e o [contexto_pesquisa.md](contexto_pesquisa.md), permitindo encontrar artigos que usem sinônimos ou termos conceitualmente relacionados mas não idênticos aos da busca textual.
* **Mais Fontes de Busca:** Adicionar adaptadores para o *arXiv API* (pré-prints de exatas) e *CrossRef Search* diretamente na lógica de *Graceful Degradation* (se uma API falhar ou bater o rate-limit, as outras sustentam a busca).

---

## 📚 2. Agente Bibliotecário (`bibliotecario`)

O **Bibliotecário** gerencia a triagem do inbox, a integração com o gerenciador de referências Zotero, o download seguro de PDFs, o descarte de papers indesejados e a contextualização analítica com base nas conjecturas ativas do [diario_pesquisa.md](diario_pesquisa.md).

### 📋 Scripts e Componentes
1. **[zotero_manager.py](../.agent/skills/bibliotecario/scripts/zotero_manager.py):**
   - **Comunicação com o Zotero:** Utiliza o wrapper oficial `pyzotero` para ler/escrever na biblioteca compartilhada do grupo configurado.
   - **Prevenção de Duplicidade:** Antes de inserir um novo paper, faz uma busca utilizando metadados de DOI/URL na raiz do grupo do Zotero para garantir que o artigo já não foi triado.
   - **Resolução de Metadados robusta (CSL/JSON):** Caso receba apenas um DOI ou uma URL de DOI, negocia conteúdo com a API do *CrossRef* para recuperar metadados limpos e ricos de autoria, periódico, volume e ano. Usa a API do *Semantic Scholar* como fallback caso os metadados do CrossRef estejam incompletos ou indisponíveis.
2. **[pdf_downloader.py](../.agent/skills/bibliotecario/scripts/pdf_downloader.py):**
   - **Busca Open Access:** Faz requisições para a API do *Unpaywall* para descobrir se existe uma URL pública e legal para baixar o PDF completo do paper.
   - **Conversão de pré-prints:** Trata links do *arXiv* convertendo a URL da página de abstract (`/abs/`) para a URL direta do PDF (`/pdf/`).
   - **Validação de Conteúdo (Sanity Check):** Para evitar salvar arquivos HTML corrompidos (páginas de paywall ou cookies disfarçadas de download), verifica o *Content-Type* no cabeçalho HTTP e faz a leitura dos primeiros bytes do arquivo físico buscando a assinatura mágica de arquivo PDF (`%PDF`). Se for inválido, apaga e notifica o usuário.
3. **[discard_manager.py](../.agent/skills/bibliotecario/scripts/discard_manager.py):**
   - Executa a limpeza global de um artigo rejeitado. Adiciona o identificador (DOI ou título) na blacklist, apaga as entradas correspondentes no inbox local e remove o PDF físico correspondente na pasta `workspace/pdfs/`.

### 💡 Propostas de Melhoria para o Bibliotecário
* **Automatização de Tags e Pastas:** Criar regras para que o Bibliotecário insira tags no Zotero de acordo com a área temática identificada no abstract (ex: categorizar artigos de "Web Design" e "Rust" automaticamente).
* **Parser de Referências:** Permitir ler a lista de referências bibliográficas ao final do PDF do artigo promovido para sugerir novas buscas e novos DOIs com base nos trabalhos citados relevantes (*citation chaining*).
* **Verificação Cruzada de Hipóteses (Aprendizado Contínuo):** Automatizar o Bibliotecário para confrontar cada paper lido com as conjecturas e hipóteses em [diario_pesquisa.md](diario_pesquisa.md), reportando automaticamente argumentos de apoio ou contestação identificados na literatura.

---

## 🔄 3. Agente Sincronizador (`sincronizador`)

O **Sincronizador** gerencia o fluxo de sincronização contínua com a plataforma Overleaf para projetos em LaTeX de forma não destrutiva.

### 📋 Funcionamento e Regras de Segurança
* **Utilização de Git Subtree:** Ao invés de trabalhar com git submodules (que requerem gerenciamento complexo de ponteiros e commits separados), o sincronizador gerencia o Overleaf como um diretório remoto aninhado usando o comando:
  ```bash
  git subtree pull --prefix=latex overleaf master --squash
  ```
* **Protocolo de Pull-Before-Push:** Para impedir conflitos insolúveis de texto que poderiam quebrar o repositório principal ou sobrescrever o trabalho em andamento de outros pesquisadores no Overleaf, a skill obriga a puxar as mudanças (`pull`) antes de enviar as novidades (`push`).
* **Tratamento de Conflito de Merge:** O script nunca tenta resolver conflitos de merge automaticamente no código LaTeX do artigo. Caso ocorra um conflito no pull, o processo é abortado imediatamente e o controle é devolvido inteiramente ao usuário humano para resolução manual.

### 💡 Propostas de Melhoria para o Sincronizador
* **Validação de LaTeX Pré-Push:** Executar um parser rápido ou validador sintático de LaTeX (como `chktex`) antes de permitir a subida no Overleaf, evitando que erros simples de compilação (parênteses não fechados, chaves órfãs ou labels duplicados) se propaguem para a nuvem.
* **Monitoramento Automático de Updates:** Desenhar um timer assíncrono para verificar se existem novas atualizações no Overleaf a cada X horas e notificar o usuário caso a cópia local esteja atrasada.
