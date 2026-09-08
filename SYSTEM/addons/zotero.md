# Addon: Zotero

## O que faz

Integra a biblioteca de referências Zotero: adiciona artigos do inbox, promove-os
à coleção de produção, sincroniza BibTeX e deduplica entradas.

## Ativação

Configure as variáveis em `WORKSPACE/.env`:

```dotenv
ZOTERO_API_KEY=sua_chave_aqui
ZOTERO_GROUP_ID=seu_grupo_aqui
ZOTERO_PRODUCTION_COLLECTION_ID=id_da_colecao   # opcional: habilita promote
```

O addon é considerado **ativo** quando `ZOTERO_API_KEY` e `ZOTERO_GROUP_ID`
estão presentes. O `doctor` reporta o estado e indica o que está faltando.

## Comandos afetados

```bash
python3 research.py library add "DOI"
python3 research.py library promote "DOI"
python3 research.py library sync
python3 research.py library dedupe
python3 research.py library discard "DOI"
```

## Paradas obrigatórias

- Credenciais ausentes ou inválidas param qualquer operação mutável.
- A criação no Zotero precisa ser confirmada antes de o item ser arquivado no inbox.
- Consulta ambígua (mais de um item correspondente) para `promote`.
