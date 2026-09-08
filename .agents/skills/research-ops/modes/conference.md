# Modo: conference — Submissões, reviews e calls for papers

## Contrato

Gerenciar o ciclo de vida de submissões de artigos para conferências científicas:
criar a pasta da conferência, baixar a call for papers, importar PDFs de reviews
e guidelines, registrar submissões e consultar o status.

## Entrada

Aceitar pedidos em linguagem natural. O pesquisador não precisa conhecer os
subcomandos — o agente orquestra os passos necessários:

| Intenção | Ação |
|---|---|
| "Vou enviar este artigo como poster para [URL]" | `conference add` + fetch da landing page + `conference submit` |
| "Recebi o review da [conferência]" + arquivo PDF | `conference import --as review` |
| "Guarda as submission guidelines de [URL ou arquivo]" | `conference import --as guidelines` |
| "Qual o status das minhas submissões?" | `conference list` |
| "Como está a [conferência]?" | `conference status` |

Ao resolver o id da conferência, usar o slug gerado pelo `add` (ex.: `icsob2026`
para "ICSOB 2026"). Se houver ambiguidade, perguntar antes de agir.

## Execução

Usar exclusivamente:

```bash
python3 research.py conference add "Nome" --url URL
python3 research.py conference fetch ID --url URL
python3 research.py conference import ID --file CAMINHO --as call|guidelines|review \
  [--submission "Título"]
python3 research.py conference submit ID --title "Título" --type TIPO \
  [--deadline DATA] [--status STATUS]
python3 research.py conference list
python3 research.py conference status ID
```

`list` e `status` são somente leitura e não precisam de confirmação.
Para operações mutáveis (`add`, `fetch`, `import`, `submit`), mostrar a prévia
e aguardar confirmação antes de repetir o comando com `--apply`.

Quando o pesquisador diz "Vou enviar para [URL]", executar em sequência:
1. `conference add "Nome" --url URL` (prévia → confirmação → `--apply`)
2. `conference submit ID --title "Título" --type TIPO --status submitted --apply`

## Resultado

Relatar operação, id da conferência, arquivos criados/copiados e status.
Para `list`, mostrar nome, URL e contagem de submissões e reviews por conferência.
Para `status`, mostrar arquivos disponíveis, submissões com status e reviews.

## Paradas obrigatórias

Parar quando:
- A conferência não existir ao tentar fetch/import/submit (sugerir `add` primeiro).
- Ao importar review sem `--submission`.
- Ao tentar sobrescrever um review existente.
- A URL de fetch retornar erro HTTP.
- O arquivo de importação não existir.
