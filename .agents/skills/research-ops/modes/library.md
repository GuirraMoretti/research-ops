# Modo: library — Zotero, BibTeX e triagem

## Contrato

Adicionar, promover, sincronizar, deduplicar ou descartar referências preservando
o histórico local e a consistência do Zotero.

## Entrada

Resolver DOI, URL, título ou seleção do inbox. Para números do inbox, carregar
primeiro `inbox.md`. Exigir ação explícita e identificador inequívoco.

## Execução

Mapear a intenção para:

```bash
python3 research.py library add "IDENTIFICADOR"
python3 research.py library promote "IDENTIFICADOR"
python3 research.py library sync
python3 research.py library dedupe
python3 research.py library discard "IDENTIFICADOR"
```

No descarte, acrescentar `--blacklist` e/ou `--remove-pdf` somente quando o
usuário pedir cada impacto. Na remoção de duplicatas, a aplicação exige:

```bash
python3 research.py library dedupe --apply --confirm-delete
```

Executar a prévia individualmente. Depois da confirmação, repetir com `--apply`.
Ao adicionar vários artigos, processar um por vez e preservar os que falharem.

`add` deve arquivar o item somente após o Zotero confirmar a criação. `promote`
deve usar a coleção de produção e tentar o PDF. `sync` deve atualizar estado e
BibTeX atomicamente.

## Resultado

Para cada identificador, informar `concluído`, `duplicado`, `indisponível` ou
`erro`, com detalhes sobre Zotero, histórico, coleção, BibTeX, blacklist e PDF.

## Paradas obrigatórias

Parar em consulta Zotero ambígua, credenciais ausentes, coleção não configurada,
criação não confirmada, prévia diferente da aplicação ou exclusão sem
`--confirm-delete`.
