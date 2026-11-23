# Modo: transcript — Transcrição local e sanitização

## Contrato

Transcrever áudio/vídeo localmente com `faster-whisper` (opcional), inicializar
regras de pseudonimização, gerar cópia sanitizada de transcrição ou organizar um
corpus numerado sem modificar os originais.

## Entrada

- Para inicialização: aceitar pedido de criação do modelo de regras.
- Para transcrição local: exigir arquivo de mídia (`.mp3`, `.wav`, `.m4a`, `.flac`,
  `.ogg`, `.mp4`, `.mov`, `.mkv`, `.webm`) e aceitar `--model`, `--language`,
  `--device`, `--compute-type`, `--no-vad`, `--formats`, `--output-dir` e `--overwrite`.
- Para sanitização: exigir arquivo de entrada e aceitar `--rules`, `--output`,
  `--format txt`, `--redact-dates` e `--overwrite` somente quando correspondam ao pedido.
- Para organização em lote: exigir `WORKSPACE/transcricoes/mapeamento_participantes.json`
  e aceitar `--interviewer` opcional.

## Execução

Usar:

```bash
python3 research.py transcript init
python3 research.py transcript transcribe AUDIO_OU_VIDEO
python3 research.py transcript sanitize ARQUIVO
python3 research.py transcript sanitize ARQUIVO --format txt --rules REGRAS
python3 research.py transcript organize --interviewer "Nome"
```

Mostrar a prévia e, após confirmação, repetir com `--apply`. Usar
`--redact-dates` apenas para substituir datas; sem a opção, apenas sinalizá-las.
Usar `--overwrite` somente com autorização explícita para substituir uma cópia.

Manter transcrições brutas em `WORKSPACE/transcricoes/originais/` e saídas
sanitizadas em `WORKSPACE/transcricoes/sanitizadas/` (sempre dentro de `WORKSPACE/`).
Nunca imprimir valores detectados nem conteúdo sensível.

## Resultado

Informar formato, caminho de saída, hash e contagens por categoria (ou idioma,
duração e contagem de segmentos no caso de `transcribe`). Reforçar que cópias
sanitizadas exigem revisão humana para nomes, organizações, lugares e
identificadores indiretos.

## Paradas obrigatórias

Parar em formato inválido, extra `whisper` ausente (quando solicitado `transcribe`),
regras ou mapeamento malformados, saída fora de `WORKSPACE`, destino existente
sem `--overwrite` ou tentativa de alterar o arquivo-fonte.
