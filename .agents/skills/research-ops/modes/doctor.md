# Modo: doctor — Diagnóstico do ambiente

## Contrato

Verificar instalação, dependências, configuração, estrutura, Git, skills e
integridade do sistema sem modificar o projeto.

## Entrada

Aceitar saída humana ou JSON. Usar modo estrito somente quando o usuário pedir
testes de conectividade.

## Execução

Usar:

```bash
python3 research.py doctor
python3 research.py doctor --json
python3 research.py doctor --strict
```

O modo padrão é offline-first. `--strict` pode sondar OpenAlex, Crossref, Zotero
e remoto Overleaf em modo somente leitura.

## Resultado

Agrupar checks em `ok`, `aviso` e `erro`. Destacar primeiro erros acionáveis,
depois avisos opcionais. Não tratar ausência de Zotero, Unpaywall ou Overleaf
como bloqueio para busca e trabalho local quando o próprio doctor os classificar
como opcionais.

## Paradas obrigatórias

Não instalar dependências, alterar permissões, criar credenciais ou corrigir Git
implicitamente. Relatar o comando recomendado e aguardar uma ordem separada.
