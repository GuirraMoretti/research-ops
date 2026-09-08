# Contrato de dados do Research-Ops

Este contrato separa os arquivos substituíveis do sistema dos dados permanentes
da pesquisa. Atualizações e rollbacks devem falhar de modo fechado quando um
caminho não puder ser classificado com segurança.

## Camada do usuário

O atualizador nunca cria, substitui, move ou remove:

- `WORKSPACE/**`, inclusive `WORKSPACE/latex/**`;
- `WORKSPACE/.env` e outros arquivos de credenciais;
- PDFs, BibTeX, manuscritos, diário, inbox e dados derivados da pesquisa;
- transcrições brutas (`originais/`), regras de pseudonimização e cópias sanitizadas (`sanitizadas/`);
- submissões, reviews e landing pages de conferências (`conferencias/**`);
- arquivos adicionais de suporte conceitual e instrumental (`suporte/**`).

Esses arquivos pertencem ao pesquisador. Testes de update e rollback calculam
SHA-256 de todos os arquivos em `WORKSPACE/` antes e depois de cada operação.
Qualquer divergência interrompe a operação.

Releases também não podem declarar `SYSTEM/.state/**`. Esse diretório não é
camada substituível: o runtime o utiliza exclusivamente para locks, estado
operacional e backups locais.

O antigo `workspace/agentes.md` foi a única migração de conteúdo autorizada:
sua documentação técnica foi transferida para `SYSTEM/docs/architecture.md`.
Depois dessa migração, `WORKSPACE/**` é integralmente tratado como dados do
usuário.

## Camada do sistema

Somente os arquivos enumerados em `SYSTEM/manifest.json` são substituíveis. A
lista inclui as âncoras mínimas da raiz (`research.py`, `AGENTS.md`,
`README.md`, `pyproject.toml`, `.gitignore` e `.gitattributes`), roteadores em
`.agents/`, CI e os arquivos versionados dentro de `SYSTEM/`.

O manifesto é positivo: ausência da lista significa ausência de autorização.
Cada entrada contém um caminho relativo e seu SHA-256. São rejeitados:

- caminhos absolutos, `..`, separadores não portáveis e links simbólicos;
- sobreposição com `WORKSPACE/`, os caminhos legados `workspace/` e `latex/`,
  `.git/`, `SYSTEM/.state/`, `.research-ops/` ou credenciais;
- credenciais e extensões reservadas a PDFs, BibTeX e manuscritos;
- releases com arquivos não declarados, ausentes ou com hash divergente.

## Semântica operacional

- `python3 research.py system check` compara versão, presença e hashes sem
  escrever.
- `system update` baixa ou lê uma release em diretório temporário e mostra o
  diff. Nada muda sem `--apply`.
- `system update --apply` valida a release, salva todos os arquivos de sistema
  atuais que serão afetados e substitui somente os caminhos permitidos.
- Arquivos obsoletos declarados pelo manifesto anterior são removidos somente
  depois do backup.
- Mudanças locais da camada do sistema aparecem na prévia e são preservadas no
  backup antes da substituição.
- Downgrade é bloqueado, salvo com `--allow-downgrade` explícito.
- `system rollback` mostra o último backup pendente; `--apply` restaura esse
  backup e não toca a camada do usuário.
- Atualização e rollback não criam commits nem alteram remotos Git.

## Persistência científica

O inbox é cumulativo. Novas descobertas são deduplicadas contra todo o arquivo
e inseridas antes de qualquer seção histórica. Triagem e descarte preservam o
bloco original no histórico. Blacklist e exclusão física de PDF exigem opções
explícitas independentes.

Credenciais reais não são rastreadas. `SYSTEM/examples/env.example` documenta
apenas nomes e valores fictícios; a configuração local fica em
`WORKSPACE/.env`.

Transcrições brutas ficam em `WORKSPACE/transcricoes/originais/`, e esse
diretório, os arquivos de áudio/vídeo e o mapa de identidades são ignorados
pelo Git. Cópias sanitizadas e revisadas podem ser versionadas. O sanitizador
nunca modifica o arquivo-fonte, não escreve fora de `WORKSPACE/` e não inclui
os valores detectados no relatório. Uma cópia sanitizada continua sendo dado
científico protegido até que sua revisão humana seja concluída.
