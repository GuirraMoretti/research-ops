# Modo: search — Descoberta acadêmica

## Contrato

Buscar literatura em OpenAlex, Semantic Scholar, Crossref e DBLP, combinar
metadados, filtrar, ranquear e preparar novas descobertas para o inbox.

## Entrada

Aceitar uma consulta em linguagem natural, uma expressão entre aspas ou a ausência
de consulta. Usar modo exato quando o usuário fornecer frase entre aspas ou pedir
correspondência literal. Sem consulta, usar as palavras-chave de
`WORKSPACE/contexto_pesquisa.md`.

Ler `WORKSPACE/contexto_pesquisa.md`, `WORKSPACE/blacklist.md` e, para
deduplicação, `WORKSPACE/inbox_pesquisa.md`.

## Execução

Usar exclusivamente:

```bash
python3 research.py search "CONSULTA"
python3 research.py search "CONSULTA" --exact
python3 research.py search
```

Aceitar `--limit N` para selecionados e `--fetch-limit N` para coleta por fonte
quando o usuário informar esses limites. Mostrar a prévia. Após confirmação para
persistir, repetir o comando idêntico acrescentando `--apply`.

Verificar coerência temática dos resultados e avisar quando uma consulta genérica
produzir candidatos fora do objetivo. As seções `# Notas` do contexto não são
filtros técnicos; não alegar que foram aplicadas pelo motor.

## Resultado

Relatar, por fonte, recebidos, aceitos, páginas e erros; depois informar candidatos
únicos, descartados, selecionados e itens novos. Na aplicação, confirmar quantos
blocos foram acrescentados ao inbox.

## Paradas obrigatórias

Parar diante de contexto ausente ou inválido, falha total das fontes, persistência
insegura ou pedido para ignorar blacklist/filtros. A falha de uma fonte isolada
não impede as demais.
