# Modo: overleaf — Sincronização Git isolada

## Contrato

Consultar e sincronizar `WORKSPACE/latex/` com o remoto Overleaf por meio de
clones temporários, mantendo o Git do projeto raiz independente e sem resolver
divergências automaticamente.

## Entrada

Aceitar `status`, `pull`/“puxar” ou `push`/“enviar”. Usar por padrão remoto
`overleaf`, branch `main`, prefixo `WORKSPACE/latex` e pull recente de até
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

Exigir repositório raiz válido, remoto configurado, prefixo existente e ausência
de alterações pendentes dentro do próprio prefixo. Alterações fora de
`WORKSPACE/latex/` não bloqueiam a sincronização.

No pull, clonar `overleaf/main` em diretório temporário, compilar
`prodops.tex` antes de substituir somente `WORKSPACE/latex/` e registrar o
commit remoto consultado. O pull não cria commits nem altera o índice do Git
raiz.

No push, exigir pull recente, diretório LaTeX limpo e remoto ainda no mesmo
commit observado pelo último pull. Compilar o manuscrito local, clonar o
Overleaf em diretório temporário, copiar somente os arquivos LaTeX rastreados
pelo Git raiz e fazer commit e push exclusivamente dentro do clone temporário.

## Resultado

Informar operação, remoto, branch, prefixo, limpeza do diretório LaTeX,
compilador, pull recente e resultado. Em erro, incluir a próxima ação segura.

## Paradas obrigatórias

Parar quando o remoto mudar depois do último pull, houver falha de autenticação,
alterações pendentes dentro do diretório LaTeX, remoto/prefixo ausente,
compilação falha ou push sem pull recente. Nunca sobrescrever uma mudança remota,
alterar o Git raiz, fazer force-push ou escolher automaticamente entre versões.
