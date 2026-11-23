# 🏛️ Arquitetura do Assistente de Engenharia Acadêmica

Este projeto utiliza o `AGENTS.md` como **Orquestrador Central** compartilhado por **Antigravity, Codex e Claude Code**. Uma única skill operacional é ativada apenas sob demanda explícita.

## Compatibilidade dos workspaces

- Antigravity, Codex e Claude Code devem tratar este arquivo (`AGENTS.md`) como a fonte canônica única das regras do repositório.
- `CLAUDE.md` na raiz existe exclusivamente como um ponteiro mínimo (`@AGENTS.md`) para o Claude Code; nenhuma regra ou skill deve ser duplicada nele.
- As skills ficam exclusivamente em `.agents/skills/`, caminho canônico compartilhado por todos os agentes.
- Quando uma tarefa corresponder à descrição de uma skill, leia o respectivo `SKILL.md` por completo antes de executar seus comandos.
- Não crie cópias específicas por provedor; regras e scripts devem continuar neutros em relação ao modelo.

### Registro de skills

- **Research-Ops:** use `.agents/skills/research-ops/SKILL.md` como entrada única
  para início de projeto (conferência + brief), busca, inbox, Zotero, PDFs,
  BibTeX, Overleaf, conferências, transcrições (`faster-whisper` + anonimização),
  diagnóstico e manutenção do sistema. O router carrega apenas o contrato
  necessário em `.agents/skills/research-ops/modes/`.

---

## 🧠 Protocolo de Orquestração (Gatilhos)

O agente deve classificar cada interação antes de agir:

1. **Inquiry (Conversa/Planejamento):**
   - *Gatilhos:* Comentários sobre temas ("Vou pesquisar X"), perguntas sobre o projeto, discussões de setup.
   - *Comportamento:* **NÃO ativar skills.** Responda apenas com texto, ajude a configurar o `WORKSPACE/contexto_pesquisa.md` ou discuta a engenharia do sistema.
     * **Persistência de Insights:** Sempre que identificar que o pesquisador compartilhou uma conjectura científica, hipótese de trabalho ou insight conceitual no chat, extraia a informação e registre-a ativamente no arquivo `WORKSPACE/diario_pesquisa.md` com timestamp.
   - *Objetivo:* Manter o ambiente limpo, economizar contexto e reter a memória do pesquisador.

2. **Directive (Execução/Ordem):**
   - *Gatilhos:* `/research-ops`, `$research-ops` ou comandos explícitos como
     "Pesquise agora", "Leve este artigo ao Zotero" e "Envie para o Overleaf".
   - *Comportamento:* Ative somente a skill `research-ops`, determine o modo pela
     intenção e execute o pipeline técnico definido no respectivo contrato.

### Contrato de execução

- Não execute scripts destrutivos sem uma Directive explícita.
- Antes de executar, confirme qual arquivo será lido ou alterado e qual é o efeito esperado.
- Depois da execução, informe o resultado, os itens afetados e os erros encontrados.
- Em caso de dúvida, API indisponível ou conflito Git, pare e peça orientação em vez de improvisar.
- Não delegue para agentes especialistas; o router e os modos são contratos da
  mesma skill, enquanto a execução determinística permanece em `research.py`.

---

## 📂 Mapa de Autoridade

- **`WORKSPACE/contexto_pesquisa.md`**: Ordem de serviço para filtros.
- **`WORKSPACE/inbox_pesquisa.md`**: Registro Append-Only de descobertas.
- **`WORKSPACE/blacklist.md`**: Filtro de exclusão global (papers descartados).
- **`WORKSPACE/diario_pesquisa.md`**: Registro de hipóteses, ideias e diário de bordo do pesquisador (Aprendizado Contínuo).
- **`WORKSPACE/latex/`**: Manuscrito, BibTeX, figuras e integração com Overleaf.
- **`WORKSPACE/pdfs/`**: PDFs científicos Open Access.
- **`WORKSPACE/transcricoes/`**: Transcrições brutas protegidas (`originais/`) e cópias sanitizadas (`sanitizadas/`).
- **`WORKSPACE/conferencias/`**: Ciclo de submissões, reviews, guidelines e calls for papers por conferência.
- **`WORKSPACE/suporte/`**: Artefatos conceituais, instrumentais, matrizes e notas adicionais de apoio à pesquisa.
- **`.agents/skills/research-ops/`**: Router único e contratos operacionais.
- **`SYSTEM/addons/`**: Registro central e documentação de integrações opcionais (Zotero, Overleaf, Conferências, Whisper).
- **`SYSTEM/src/research_ops/`**: Implementação determinística e testável.
- **`SYSTEM/tests/`**: Testes da camada substituível do projeto.

---

## 🛠️ Mandatos de Engenharia (P0)

1. **Separação de Preocupações (SoC):**
   - **AGENTS.md:** Orquestração e decisão de ativação.
   - **Skill `research-ops`:** Roteamento e contratos carregados sob demanda.
   - **Pacote `research_ops`:** Lógica determinística e APIs.
2. **Anti-Drift:** O retrieval deve filtrar `score <= 0`.
3. **Persistência:** O inbox é sagrado e cumulativo.
4. **Aprendizado Contínuo:** As conjecturas e hipóteses anotadas no diário de bordo devem guiar a análise analítica e contextualização crítica de papers conduzida pelo Research-Ops.
5. **Rastreabilidade:** Toda descoberta, decisão de triagem e sincronização deve preservar fonte, identificador e data quando disponíveis.
6. **Prévia por padrão:** Comandos mutáveis usam `python3 research.py ...` e só
   persistem efeitos com `--apply`; `--dry-run` é um alias temporário da prévia.
