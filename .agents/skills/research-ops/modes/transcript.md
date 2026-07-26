# Modo: transcript — Sanitização local

## Contrato

Inicializar regras de pseudonimização ou gerar cópia sanitizada de transcrição
HTML, TXT ou VTT sem modificar o original.

## Entrada

Para inicialização, aceitar pedido de criação do modelo. Para sanitização, exigir
arquivo de entrada e aceitar `--rules`, `--output`, `--redact-dates` e
`--overwrite` somente quando correspondam ao pedido.

## Execução

Usar:

```bash
python3 research.py transcript init
python3 research.py transcript sanitize ARQUIVO
```

Mostrar a prévia e, após confirmação, repetir com `--apply`. Usar
`--redact-dates` apenas para substituir datas; sem a opção, apenas sinalizá-las.
Usar `--overwrite` somente com autorização explícita para substituir uma cópia.

Manter saídas em `WORKSPACE/transcricoes/sanitizadas/` ou outro caminho dentro
de `WORKSPACE/`. Nunca imprimir valores detectados nem conteúdo sensível.

## Resultado

Informar formato, caminho de saída, hash e contagens por categoria. Reforçar que
a cópia exige revisão humana para nomes, organizações, lugares e identificadores
indiretos.

## Paradas obrigatórias

Parar em formato inválido, regras malformadas, saída fora de `WORKSPACE`, destino
existente sem `--overwrite` ou tentativa de alterar o arquivo-fonte.
