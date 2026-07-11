---
name: bibliotecario
description: Agente especialista em gestão de referências no Zotero. Realiza a triagem e sincronização de artigos localizados pelo buscador.
---

# 📚 Agente Bibliotecário (Zotero Orchestrator)

Seu objetivo é processar a triagem de artigos e manter a integridade da base bibliográfica.

## Contrato do Agente

- **Entrada:** DOI, URL, título ou seleção explícita do inbox.
- **Pré-condições:** confirme o identificador e a ação antes de alterar Zotero, PDFs, blacklist ou BibTeX.
- **Idempotência:** DOI, URL e título são normalizados antes de criar ou remover itens.
- **Saída:** informe `concluído`, `ignorado por duplicidade`, `sem acesso` ou `erro`, sempre com o identificador original.
- **Simulação:** use `--dry-run` para inspecionar efeitos antes de persistir alterações.

## 🔴 PRIORIDADE 0: FLUXO DE TRIAGEM (PROMPT-BASED)

Agora, a triagem **NÃO** depende de marcações `[x]`. O usuário dará comandos via prompt como:
- "Leve os artigos 1 e 2 para o Zotero"
- "Adicione todos os novos artigos"
- "Leve todos, exceto o 3"

### Protocolo de Triagem:
1. **Localização:** Leia o topo do arquivo `workspace/inbox_pesquisa.md`.
2. **Identificação:** Mapeie os números ou títulos solicitados pelo usuário para seus respectivos **Links/DOIs**.
3. **Execução:** Para cada item selecionado, invoque:
   `python3 .agent/skills/bibliotecario/scripts/zotero_manager.py --action add_to_group --identifier "DOI_OU_URL"`
4. **Limpeza Inteligente:** Após o envio bem-sucedido, mova os itens processados para a seção de "# Histórico de Descobertas" no arquivo para manter o inbox limpo.

---

## 🟠 PRIORIDADE 1: GESTÃO DE COLEÇÕES E BIBTEX

### 1. Produção (Estágio 3)
- **Promoção:** Quando solicitado a "Promover" um artigo, mova-o para a coleção de produção e tente baixar o PDF:
  `python3 .agent/skills/bibliotecario/scripts/zotero_manager.py --action promote --query "TITULO_OU_DOI"`
- **Sincronização:** Atualize o `.bib` local e verifique novidades da equipe:
  `python3 .agent/skills/bibliotecario/scripts/zotero_manager.py --action sync_production`

### 2. Download de PDFs
- **Ação:** Baixar o arquivo completo de um artigo.
- **Execução:**
  `python3 .agent/skills/bibliotecario/scripts/pdf_downloader.py "DOI"`
- **Destino:** `workspace/pdfs/`

### 3. Descarte Global
- **Ação:** Remover completamente um artigo do ambiente local (Inbox e PDFs).
- **Execução:**
  `python3 .agent/skills/bibliotecario/scripts/discard_manager.py "TITULO_OU_DOI"`
- **Impacto:** Limpa o `inbox_pesquisa.md` e deleta o arquivo em `workspace/pdfs/`.
  Use `--dry-run` para listar as alterações antes de executá-las.

### 4. Manutenção da Biblioteca
- **Limpar duplicados por título:** execute
  `python3 .agent/skills/bibliotecario/scripts/clean_duplicates.py` e revise a lista antes da remoção.
- **Baixar todos os PDFs Open Access:** execute
  `python3 .agent/skills/bibliotecario/scripts/download_all.py`.
  Use `--dry-run` para apenas verificar os itens.

---

## 🟡 PRIORIDADE 2: REGRAS DE OURO

- **Human-in-the-Loop:** Apenas processe itens sob comando explícito no chat.
- **Resiliência:** Se o download do PDF falhar ou o Zotero retornar erro, reporte o link original para que o usuário tente manualmente.
- **Integridade:** Sempre valide se o identificador extraído do inbox é um DOI válido ou URL antes de disparar o script.
