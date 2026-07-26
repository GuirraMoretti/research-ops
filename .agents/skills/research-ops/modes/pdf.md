# Modo: pdf — PDFs Open Access

## Contrato

Localizar e baixar PDFs Open Access validados, individualmente ou para todos os
itens elegíveis do Zotero.

## Entrada

Aceitar DOI explícito para um arquivo ou pedido inequívoco de todos os PDFs.
Exigir `UNPAYWALL_EMAIL` configurado.

## Execução

Usar:

```bash
python3 research.py pdf get "DOI"
python3 research.py pdf all
```

Mostrar a prévia e aplicar somente após confirmação, acrescentando `--apply`.
Conservar PDFs válidos já existentes. Aceitar conversão automática de URL arXiv
de resumo para PDF.

Validar DOI, resposta Unpaywall, tipo de conteúdo e assinatura `%PDF`. Gravar em
`WORKSPACE/pdfs/` por substituição atômica.

## Resultado

Informar DOI, status (`existente`, `baixado`, `seria baixado` ou `indisponível`),
URL Open Access quando houver e caminho local. No lote, informar disponíveis e
itens sem DOI/sem acesso.

## Paradas obrigatórias

Parar em DOI inválido, configuração ausente, resposta HTTP inesperada, conteúdo
HTML disfarçado de PDF ou arquivo sem assinatura PDF válida.
