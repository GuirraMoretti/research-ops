# Modo: system — Integridade, atualização e rollback

## Contrato

Comparar a instalação com o manifesto, pré-visualizar releases, atualizar somente
a camada substituível e restaurar o último backup sem tocar em `WORKSPACE`.

## Entrada

Aceitar `check`, `update` ou `rollback`. Para update, exigir `--source` ou
`--version`; aceitar `--release-url` e `--allow-downgrade` apenas quando
explicitamente informados.

## Execução

Usar:

```bash
python3 research.py system check
python3 research.py system update --source FONTE
python3 research.py system update --version VERSAO
python3 research.py system rollback
```

`check` é somente leitura. Para update e rollback, mostrar primeiro a prévia
com versão, arquivos adicionados/modificados/removidos e backup esperado.
Aplicar somente após confirmação, repetindo o comando com `--apply`.

Depois de update aplicado, executar `python3 research.py doctor --json`. Se a
validação falhar, reportar e oferecer rollback; não declarar sucesso.

## Resultado

Informar versão local/remota, diff, mudanças locais detectadas, backup, status da
aplicação e validação posterior. Em rollback, identificar o backup restaurado.

## Paradas obrigatórias

Parar em manifesto inválido, hash divergente na release, caminho proibido,
credencial incluída, tentativa de tocar `WORKSPACE`, downgrade não autorizado,
download falho, ausência de backup ou doctor pós-update com erro.
