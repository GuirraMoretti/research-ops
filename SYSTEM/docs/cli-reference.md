# CLI Reference — Research-Ops

Every mutating command runs in **preview mode** by default. Pass `--apply` to persist changes (`--dry-run` is accepted as a preview alias).

## Onboarding & Diagnostics

```bash
python3 research.py init \
  [--conference "ICSOB 2026"] [--conference-url URL] [--draft-title TITLE] \
  [--topic ...] [--brief ...] [--keywords ...] [--period ...] \
  [--non-interactive] [--json] [--overwrite] [--apply]
python3 research.py doctor [--json] [--strict]
```

## Literature Search & Inbox

```bash
python3 research.py search [QUERY] [--exact | --no-exact] [--limit 20] [--fetch-limit 100] [--apply]
python3 research.py inbox list [--all] [--json]
```

## Zotero Library & BibTeX (Optional Addon)

```bash
python3 research.py library add <DOI_OR_URL> [--apply]
python3 research.py library promote <QUERY> [--apply]
python3 research.py library sync [--apply]
python3 research.py library dedupe [--apply --confirm-delete]
python3 research.py library discard <ID> [--blacklist] [--remove-pdf] [--apply]
```

## Open Access PDFs (Optional Addon)

```bash
python3 research.py pdf get <DOI> [--apply]
python3 research.py pdf all [--apply]
```

## Overleaf LaTeX Sync (Optional Addon)

```bash
python3 research.py overleaf status
python3 research.py overleaf pull [--apply]
python3 research.py overleaf push [--apply]
```

## Transcripts: Local Whisper & Anonymization

```bash
# 1. Create starter anonymization rules
python3 research.py transcript init [--apply]

# 2. Local audio/video transcription via faster-whisper (optional [whisper] extra)
python3 research.py transcript transcribe <AUDIO_OR_VIDEO> \
  [--model small] [--language pt] [--device auto] \
  [--formats json,txt,vtt] [--no-vad] [--overwrite] [--apply]

# 3. Sanitize a single transcript (HTML/TXT/VTT or normalized --format txt from SRT/JSON/PDF)
python3 research.py transcript sanitize <FILE> \
  [--rules WORKSPACE/transcricoes/regras_anonimizacao.json] \
  [--format txt] [--redact-dates] [--overwrite] [--apply]

# 4. Batch-organize a numbered interview corpus using mapeamento_participantes.json
python3 research.py transcript organize [--interviewer "Name"] [--apply]
```

## Conferences (Optional Addon)

```bash
python3 research.py conference add <NAME> [--url URL] [--apply]
python3 research.py conference fetch <CONF_ID> --url <URL> [--apply]
python3 research.py conference import <CONF_ID> --file <PDF> --as call|guidelines|review [--submission TITLE] [--apply]
python3 research.py conference submit <CONF_ID> --title <TITLE> [--type paper] [--deadline YYYY-MM-DD] [--status submitted] [--apply]
python3 research.py conference list
python3 research.py conference status <CONF_ID>
```

## System Integrity & Safe Updates

```bash
python3 research.py system check [--source PATH] [--json]
python3 research.py system update (--version X.Y.Z | --source PATH) [--allow-downgrade] [--apply]
python3 research.py system rollback [--apply]
```
