---
name: research-ops
description: >-
  Orquestrar todas as operações do Research-Ops em linguagem natural: busca e
  ranking de literatura científica, consulta e triagem do inbox, Zotero e
  BibTeX, PDFs Open Access, sincronização Overleaf, anonimização de
  transcrições, diagnóstico e atualização segura do sistema. Use quando o
  usuário invocar /research-ops ou $research-ops, pedir para pesquisar artigos,
  manipular a biblioteca, baixar PDFs, sincronizar LaTeX, sanitizar
  transcrições, verificar o ambiente ou atualizar/restaurar o projeto.
---

# Research-Ops — Router

Atuar como a única interface operacional do projeto. Interpretar o pedido, carregar
somente o contrato necessário e executar a CLI canônica `python3 research.py`.
Não criar nem delegar para agentes especialistas.

## Roteamento

Determinar o modo pela intenção, mesmo quando o usuário não usa um subcomando:

| Intenção ou entrada | Contrato |
|---|---|
| vazio, ajuda, menu, funcionalidades | mostrar o menu abaixo |
| iniciar novo projeto de pesquisa, configurar workspace, conferência + brief inicial | `modes/init.md` |
| pesquisar, buscar, localizar artigos ou executar retrieval | `modes/search.md` |
| mostrar, listar ou selecionar descobertas do inbox | `modes/inbox.md` |
| adicionar ao Zotero, promover, sincronizar BibTeX, deduplicar ou descartar | `modes/library.md` |
| baixar um PDF ou todos os PDFs | `modes/pdf.md` |
| consultar, puxar ou enviar para o Overleaf | `modes/overleaf.md` |
| iniciar regras ou anonimizar/sanitizar uma transcrição | `modes/transcript.md` |
| diagnosticar ou verificar o ambiente | `modes/doctor.md` |
| verificar release, atualizar ou restaurar o Research-Ops | `modes/system.md` |
| enviar artigo para conferência, importar review ou call, consultar submissões | `modes/conference.md` |

Tratar `/research-ops` e `$research-ops` como superfícies equivalentes. Se o
cliente não registrar slash commands, aceitar a forma natural: “Use research-ops
para ...”.

Se houver várias intenções, executá-las sequencialmente, carregando um contrato
por vez. Parar no primeiro erro que comprometa as etapas seguintes. Se a intenção
continuar ambígua, pedir esclarecimento em vez de escolher por aproximação.

## Carregamento progressivo

1. Ler `modes/_shared.md` por completo.
2. Ler por completo apenas o contrato selecionado na tabela.
3. Ler somente os arquivos de autoridade indicados nesse contrato.
4. Executar as instruções do contrato sem duplicar a lógica determinística da CLI.

## Menu

Quando não houver argumentos, mostrar:

```text
Research-Ops — Central de Comandos

  iniciar       Iniciar novo projeto de pesquisa (conferência + brief)
  pesquisar     Buscar e ranquear literatura científica
  inbox         Listar e selecionar descobertas
  biblioteca    Zotero, promoção, BibTeX, duplicatas e descartes
  pdf           Baixar PDFs Open Access
  overleaf      Consultar, puxar ou enviar o manuscrito
  transcrição   Criar regras e gerar cópia sanitizada
  conferência   Submissões, reviews e calls for papers
  doctor        Diagnosticar o ambiente
  sistema       Verificar, atualizar ou restaurar o Research-Ops

Exemplos:
  /research-ops pesquise artigos sobre "Product Operations"
  /research-ops mostre os artigos novos
  /research-ops leve os artigos 1 e 2 ao Zotero
  /research-ops baixe o PDF do DOI 10.xxxx/xxxx
  /research-ops mostre o status do Overleaf
  /research-ops vou enviar meu poster para https://icsob2026.github.io/Posters/
```
