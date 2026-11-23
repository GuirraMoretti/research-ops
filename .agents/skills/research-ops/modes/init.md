# Modo: init — Iniciar novo projeto de pesquisa (conferência + brief)

## Contrato

Configurar um novo projeto de pesquisa a partir da conferência alvo (com URL da
Call for Papers quando disponível) e de um brief curto sobre o que o pesquisador
pretende investigar: estruturar tema e palavras-chave, vincular a conferência,
atualizar `WORKSPACE/contexto_pesquisa.md`, registrar o brief inicial no
`WORKSPACE/diario_pesquisa.md` e preparar `WORKSPACE/.env`.

## Entrada

Aceitar pedidos em linguagem natural como:
- "Quero iniciar uma nova pesquisa para a conferência X (URL), pensando em pesquisar Y"
- "Start a new research project for ICSE 2027 about ..."
- "Configurar meu workspace / novo projeto"

Se o pesquisador informar uma conferência sem URL, perguntar se ele possui a URL
da Call for Papers / landing page; se não possuir, prosseguir normalmente no modo
offline criando apenas a pasta local da conferência.

## Execução

1. A partir do brief do pesquisador (sem inventar hipóteses não declaradas), propor
   de forma concisa:
   - **Tema (`--topic`)** e **Objetivo**;
   - **Palavras-chave (`--keywords`)** combinando termos exatos entre aspas e termos amplos;
   - **Conferência (`--conference`)** e **URL (`--conference-url`)**;
   - **Título preliminar (`--draft-title`)**, somente se o pesquisador já tiver um título.
2. Executar a prévia via CLI canônica:

```bash
python3 research.py init \
  --conference "NOME" \
  --conference-url "URL" \
  --topic "TEMA" \
  --brief "BRIEF" \
  --keywords '"Termo 1"' "Termo 2" \
  --non-interactive
```

3. Apresentar a prévia completa de todos os arquivos que serão criados ou alterados
   (`contexto_pesquisa.md`, `conferencias/<slug>/`, `diario_pesquisa.md`, `.env`)
   e aguardar confirmação explícita antes de repetir o comando com `--apply`.
4. Nunca usar `--overwrite` sem autorização explícita caso `contexto_pesquisa.md`
   já contenha uma pesquisa configurada.

## Resultado

Relatar os arquivos criados ou reutilizados, o slug da conferência, se o brief foi
anotado em `WORKSPACE/diario_pesquisa.md` e oferecer como próximo passo executar
`python3 research.py search` (prévia somente leitura) — aguardando confirmação
antes de rodá-lo.

## Paradas obrigatórias

Parar quando:
- O brief ou a intenção estiverem vagos demais para propor palavras-chave mínimas.
- A URL da conferência retornar erro HTTP ao tentar baixar a CFP.
- `WORKSPACE/contexto_pesquisa.md` já possuir uma pesquisa ativa e o usuário não
  tiver autorizado `--overwrite`.
