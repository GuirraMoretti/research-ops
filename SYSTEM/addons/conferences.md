# Addon: Conferências

## O que faz

Rastreia submissões de artigos, reviews recebidos e calls for papers de
conferências científicas, com suporte a texto extraído e PDFs.

## Ativação

Nenhuma variável de ambiente obrigatória. O addon é considerado **ativo** quando
`WORKSPACE/conferencias/` existe. O diretório é criado automaticamente pelo
primeiro `conference add`.

## Interface com o agente

O pesquisador fala em linguagem natural; o agente orquestra os subcomandos:

| O pesquisador diz... | O agente executa... |
|---|---|
| *"Vou enviar este artigo como poster para [URL]"* | `conference add` + fetch da LP + `conference submit` |
| *"Recebi o review da ICSOB"* + arquivo PDF | `conference import --as review` |
| *"Guarda as guidelines daqui: [URL]"* | `conference import --as guidelines` |
| *"Qual o status das minhas submissões?"* | `conference list` + `conference status` |

## Estrutura de dados

```
WORKSPACE/conferencias/
  <id>/                          ← slug da conferência (ex.: icsob2026)
    call.md                      ← call for papers em texto
    call.pdf                     ← call for papers em PDF (opcional)
    guidelines.md                ← submission guidelines em texto
    guidelines.pdf               ← submission guidelines em PDF (opcional)
    lp/                          ← landing page baixada (HTML)
      index.html
    submissoes/
      <slug>.md                  ← metadados da submissão
    reviews/
      review_<slug>_<data>.md    ← feedback em texto (append-only)
      review_<slug>_<data>.pdf   ← PDF do review (append-only)
    diario_conferencia.md        ← notas do pesquisador (append)
```

**Invariantes:**
- `reviews/` é append-only: nunca substitui — sufixo de data garante unicidade.
- PDFs são copiados (nunca movidos) do caminho de origem.
- `call.md`/`guidelines.md` preservam a URL de origem e a data de extração.

## Subcomandos CLI

```bash
# Criar pasta e baixar landing page
python3 research.py conference add "Nome da Conferência" --url https://...

# Importar PDF (call, guidelines ou review)
python3 research.py conference import "id" --file caminho.pdf --as call
python3 research.py conference import "id" --file caminho.pdf --as guidelines
python3 research.py conference import "id" --file caminho.pdf --as review \
  --submission "Título da Submissão"

# Registrar submissão
python3 research.py conference submit "id" \
  --title "Título" --type poster --deadline 2026-03-15 --status submitted

# Consultas somente leitura
python3 research.py conference list
python3 research.py conference status "id"
```

## Paradas obrigatórias

- `add` para se a URL for inválida ou o diretório já existir.
- `import --as review` exige `--submission` identificando a submissão.
- Nenhum subcomando mutável persiste sem `--apply`.
- Importação nunca sobrescreve um review existente.
