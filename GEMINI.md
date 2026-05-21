# 🏛️ Arquitetura do Assistente de Engenharia Acadêmica

Este projeto utiliza o `GEMINI.md` como **Orquestrador Central**. As skills são ferramentas especialistas ativadas apenas sob demanda explícita.

---

## 🧠 Protocolo de Orquestração (Gatilhos)

O agente deve classificar cada interação antes de agir:

1. **Inquiry (Conversa/Planejamento):**
   - *Gatilhos:* Comentários sobre temas ("Vou pesquisar X"), perguntas sobre o projeto, discussões de setup.
   - *Comportamento:* **NÃO ativar skills.** Responda apenas com texto, ajude a configurar o `workspace/contexto_pesquisa.md` ou discuta a engenharia do sistema.
     * **Persistência de Insights:** Sempre que identificar que o pesquisador compartilhou uma conjectura científica, hipótese de trabalho ou insight conceitual no chat, extraia a informação e registre-a ativamente no arquivo `workspace/diario_pesquisa.md` com timestamp.
   - *Objetivo:* Manter o ambiente limpo, economizar contexto e reter a memória do pesquisador.

2. **Directive (Execução/Ordem):**
   - *Gatilhos:* Comandos explícitos (`/buscar`, "Pesquise agora", "Execute o retrieval").
   - *Comportamento:* Ative a skill pertinente (`buscador`, `bibliotecario` ou `sincronizador`) e execute o pipeline técnico.

---

## 📂 Mapa de Autoridade

- **`workspace/contexto_pesquisa.md`**: Ordem de serviço para filtros.
- **`workspace/inbox_pesquisa.md`**: Registro Append-Only de descobertas.
- **`workspace/blacklist.md`**: Filtro de exclusão global (papers descartados).
- **`workspace/diario_pesquisa.md`**: Registro de hipóteses, ideias e diário de bordo do pesquisador (Aprendizado Contínuo).
- **`.gemini/skills/`**: Ferramentas especialistas (Músculos).

---

## 🛠️ Mandatos de Engenharia (P0)

1. **Separação de Preocupações (SoC):**
   - **GEMINI.md:** Orquestração e decisão de ativação.
   - **Skills:** Estratégia de execução da tarefa específica.
   - **Scripts:** Lógica determinística e APIs.
2. **Anti-Drift:** O retrieval deve filtrar `score <= 0`.
3. **Persistência:** O inbox é sagrado e cumulativo.
4. **Aprendizado Contínuo:** As conjecturas e hipóteses anotadas no diário de bordo devem guiar a análise analítica e contextualização crítica de papers conduzida pelos agentes especialistas.
