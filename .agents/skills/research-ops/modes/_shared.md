# Contrato compartilhado

Aplicar estas regras em todos os modos.

## Fontes de autoridade

- `WORKSPACE/contexto_pesquisa.md`: objetivo, filtros e palavras-chave.
- `WORKSPACE/inbox_pesquisa.md`: descobertas cumulativas e histórico.
- `WORKSPACE/blacklist.md`: títulos e identificadores excluídos.
- `WORKSPACE/diario_pesquisa.md`: hipóteses e insights científicos.
- `WORKSPACE/latex/`: manuscrito e bibliografia.
- `WORKSPACE/pdfs/`: PDFs científicos.
- `WORKSPACE/transcricoes/`: transcrições e cópias sanitizadas.
- `SYSTEM/src/research_ops/`: comportamento determinístico.
- `python3 research.py`: único entrypoint operacional suportado.

Nunca tratar memória automática, arquivos externos ou inferências como substitutos
dessas fontes.

## Fluxo obrigatório

1. Confirmar ao usuário quais arquivos serão lidos ou alterados e o efeito esperado.
2. Validar entrada, configuração e pré-condições antes de executar.
3. Executar o comando canônico sem `--apply` para obter a prévia.
4. Para operações mutáveis, apresentar a prévia e aguardar confirmação explícita.
5. Somente depois da confirmação, repetir o mesmo comando com `--apply`.
6. Informar resultado, itens afetados, integrações consultadas e erros.

Não interpretar uma ordem inicial como confirmação da prévia ainda não mostrada.
Comandos somente leitura não exigem uma segunda confirmação.

## Invariantes

- Preservar `WORKSPACE/**` em atualizações do sistema.
- Nunca apagar ou reordenar o histórico científico.
- Manter o inbox append-only e deduplicar globalmente.
- Preservar fonte, consulta, identificador e data quando disponíveis.
- Nunca ignorar blacklist, filtros técnicos ou `score <= 0`.
- Não resolver conflitos Git nem consultas ambíguas automaticamente.
- Não expor credenciais, regras de identidade ou conteúdo sensível em relatórios.
- Não executar scripts alternativos quando existir um subcomando de `research.py`.
- Não delegar para outras skills ou agentes especialistas.

## Relatório comum

Responder de forma curta, incluindo:

- operação e modo;
- status: `prévia`, `concluído`, `ignorado`, `indisponível` ou `erro`;
- arquivos, artigos ou integrações afetados;
- contagens e identificadores relevantes;
- erros por fonte ou etapa;
- próxima ação necessária, especialmente quando faltar confirmação.

## Paradas obrigatórias

Parar e pedir orientação quando houver:

- identificador, seleção ou intenção ambígua;
- credencial ou dependência obrigatória ausente;
- API indisponível sem fallback seguro;
- falha de persistência ou validação;
- conflito Git, árvore inadequada ou compilação LaTeX falha;
- tentativa de escrita fora dos caminhos autorizados;
- divergência entre a prévia confirmada e o comando que seria aplicado.
