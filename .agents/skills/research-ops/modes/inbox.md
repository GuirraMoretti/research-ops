# Modo: inbox — Consulta e seleção de descobertas

## Contrato

Ler o inbox de forma determinística via CLI, apresentar descobertas ativas e
resolver referências do usuário para DOIs, URLs ou títulos sem alterar o arquivo
diretamente.

## Entrada

Aceitar pedidos por número, intervalo, título, DOI, URL, “todos” ou “todos exceto”.
Distinguir sempre a área ativa das seções históricas.

## Execução

Usar o comando determinístico:

```bash
python3 research.py inbox list
python3 research.py inbox list --json
python3 research.py inbox list --all
```

Para consulta, resumir os itens ativos com número, ano, título, score e
identificador. Para uma seleção destinada a outra operação, mostrar o mapeamento
resolvido antes de carregar o contrato de destino.

Não usar numeração antiga depois que o inbox mudar. Não editar blocos manualmente:
arquivamento e descarte devem ocorrer pelos comandos de biblioteca.

## Resultado

Relatar quantidade ativa, seleção resolvida e itens não encontrados. Preservar o
identificador original em qualquer próxima operação.

## Paradas obrigatórias

Parar quando um número não existir, um título corresponder a vários itens ou a
seleção “todos” não indicar claramente a área ativa. Pedir esclarecimento antes
de carregar um modo mutável.
