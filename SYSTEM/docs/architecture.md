# Arquitetura do Research-Ops

Esta documentação técnica foi migrada do antigo `workspace/agentes.md` para
manter `WORKSPACE/**` exclusivamente como camada de dados da pesquisa.

## Componentes

```mermaid
flowchart TD
    A[AGENTS.md] --> B[research-ops/SKILL.md]
    B --> M[Contrato do modo]
    M --> C[research.py]
    C --> D[SYSTEM/src/research_ops]
    D --> E[APIs acadêmicas]
    D --> F[Zotero e Unpaywall]
    D --> G[Clone Overleaf isolado e LaTeX]
    D --> I[noScribe e anonimização local]
    D --> H[WORKSPACE protegido]
```

- `AGENTS.md` decide quando uma diretiva explícita ativa o Research-Ops.
- `.agents/skills/research-ops/SKILL.md` roteia linguagem natural.
- `.agents/skills/research-ops/modes/` mantém um contrato por área funcional;
  somente `_shared.md` e o modo selecionado entram no contexto.
- `research.py` é o único entrypoint suportado.
- `SYSTEM/src/research_ops/` concentra regras determinísticas, adaptadores e
  segurança.
- `SYSTEM/tests/` e `SYSTEM/docs/` mantêm testes e documentação junto do
  projeto, fora do ambiente do pesquisador.
- `SYSTEM/docs/data-contract.md` define a fronteira entre sistema substituível
  e dados do pesquisador.

## Interface conversacional

A skill única segue um modelo router + modos. Pedidos como “pesquise artigos”,
“leve o artigo 2 ao Zotero” ou “envie para o Overleaf” são classificados pelo
router e executados no mesmo agente; os modos não são agentes e não delegam
trabalho entre si.

Cada contrato declara entradas, fontes de autoridade, comandos canônicos,
prévia/aplicação, relatório e condições de parada. Regras transversais ficam em
`modes/_shared.md` para evitar duplicação. A CLI continua sendo a fonte do
comportamento determinístico e pode ser usada diretamente no terminal.

## Busca acadêmica

O comando `research.py search` lê filtros de
`WORKSPACE/contexto_pesquisa.md`, consulta OpenAlex, Semantic Scholar, Crossref
e DBLP e degrada de forma independente quando uma fonte falha.

Registros são unidos por DOI ou título normalizado, preservando fontes e
consultas de descoberta. O modo exato exige a frase completa no título, resumo
ou palavras-chave; o modo contextual calcula sobreposição lexical ponderada.
Todo item com score menor ou igual a zero é descartado.

OpenAlex fornece metadados, autoria e abstracts reconstruídos; Semantic Scholar
enriquece abstracts, citações e score; Crossref fornece DOI e metadados
editoriais; DBLP amplia a cobertura de computação. Requisições aplicam retry
exponencial limitado, respeitam `Retry-After` e registram páginas, contagens e
erros por fonte.

A persistência adquire lock, relê o inbox, deduplica globalmente e faz
substituição atômica. Descobertas novas entram antes do histórico e nunca
reordenam registros existentes.

## Biblioteca e PDFs

`library add` resolve metadados por DOI, verifica DOI, URL e título no Zotero e
só move o item do inbox depois da confirmação de criação. `library promote`
interrompe quando a consulta é ambígua. `library sync` prepara estado e BibTeX
sem escrever na prévia.

`library dedupe` exige simultaneamente `--apply` e `--confirm-delete`.
`library discard` preserva o registro; blacklist e remoção de PDF são opções
separadas. Downloads usam Unpaywall com `UNPAYWALL_EMAIL`, validam cabeçalho e
assinatura `%PDF` e substituem o destino atomicamente.

O adaptador Zotero usa PyZotero, normaliza DOI, URL e título e enriquece
metadados por negociação CSL/JSON no Crossref, com Semantic Scholar como
fallback. Links do arXiv são convertidos da página de resumo para o PDF direto
antes do download.

## Overleaf

O adaptador valida repositório raiz, remoto, prefixo, limpeza restrita ao
diretório LaTeX, pull recente e compilação antes de operações mutáveis. O GitHub
continua responsável pelo projeto inteiro, incluindo `WORKSPACE/latex/`, mas o
remoto Overleaf é manipulado somente em clones temporários.

No pull, a versão remota é compilada antes de substituir o diretório LaTeX, sem
alterar o índice ou criar commits no Git raiz. No push, somente arquivos LaTeX
rastreados pelo GitHub são copiados para o clone temporário. O envio é bloqueado
se o commit remoto divergir daquele registrado pelo último pull.

Pull e push são prévias por padrão. Alterações fora do diretório LaTeX não
bloqueiam a operação. Autenticação, compilação falha, mudanças locais pendentes
no manuscrito ou uma atualização remota concorrente interrompem o fluxo.

## Transcrições

`transcript sanitize` recebe as saídas HTML, TXT ou VTT do noScribe sem
executar chamadas de rede. O original é somente leitura e a saída deve
permanecer em `WORKSPACE/`. A prévia calcula o resultado em memória, mas mostra
somente hash e contagens; `--apply` grava atomicamente uma cópia sanitizada.
Uma saída preexistente só pode ser substituída com `--overwrite --apply`.

Detectores determinísticos cobrem identificadores estruturados. Um JSON local
fornece substituições literais estáveis para participantes, organizações,
produtos e lugares. Datas exatas são sinalizadas e sua remoção requer opção
explícita. O relatório sempre marca revisão humana como obrigatória, porque
identificadores indiretos não podem ser eliminados com garantia por regras
automáticas.

## Atualização

`SYSTEM/manifest.json` é a lista positiva da camada do sistema. Releases são
validadas em área temporária, alterações locais aparecem no diff e o backup
precede qualquer substituição. O estado e os backups ficam em
`SYSTEM/.state/`, que não integra releases. Update e rollback comparam hashes
da camada do usuário antes e depois.

## Melhorias futuras preservadas da arquitetura anterior

- busca híbrida com embeddings locais, como SBERT em CPU, para similaridade de
  cosseno com o contexto;
- adaptadores para arXiv e repositórios institucionais; Google Scholar
  permanece validação manual por ser instável para scraping;
- tags e coleções Zotero derivadas de temas;
- parser de referências e *citation chaining*;
- confronto de papers com hipóteses de `WORKSPACE/diario_pesquisa.md`;
- monitoramento somente leitura de atualizações do Overleaf.

Essas extensões ficam fora desta fundação operacional.
