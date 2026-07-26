# Modo: overleaf — Sincronização Git subtree

## Contrato

Consultar e sincronizar `WORKSPACE/latex/` com o remoto Overleaf sem resolver
conflitos automaticamente.

## Entrada

Aceitar `status`, `pull`/“puxar” ou `push`/“enviar”. Usar por padrão remoto
`overleaf`, branch `master`, prefixo `WORKSPACE/latex` e pull recente de até
24 horas, salvo parâmetros explícitos do usuário.

## Execução

Usar:

```bash
python3 research.py overleaf status
python3 research.py overleaf pull
python3 research.py overleaf push
```

`status` é somente leitura. Para `pull` ou `push`, mostrar a prévia e aguardar
confirmação antes de acrescentar `--apply`.

Exigir repositório válido, remoto configurado, prefixo existente e árvore limpa.
Um push exige pull recente. Compilar `main.tex` com `latexmk` em diretório
temporário antes do push e após o pull aplicado.

## Resultado

Informar operação, remoto, branch, prefixo, limpeza da árvore, compilador, pull
recente e resultado. Em erro, incluir a próxima ação segura.

## Paradas obrigatórias

Parar em conflito, autenticação falha, árvore suja, remoto/prefixo ausente,
compilação falha ou push sem pull recente. Nunca corrigir, commitar ou forçar o
Git automaticamente.
