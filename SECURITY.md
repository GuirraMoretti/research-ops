# Security & Research Privacy Policy

## Reporting a Vulnerability

If you discover a security issue, credential leak vector, or privacy flaw in Research-Ops:

1. **Do not** open a public GitHub issue with sensitive details or real research data.
2. Report it privately using GitHub Security Advisories (if enabled on the repository) or by contacting the maintainer directly.
3. Include steps to reproduce and the affected command or module.

## Researcher Privacy Model

Research-Ops is designed to keep sensitive academic data and credentials strictly local:

- **Never tracked by Git (`.gitignore`):**
  - `WORKSPACE/.env` and `.env` (API keys and tokens)
  - `WORKSPACE/pdfs/` (downloaded papers)
  - `WORKSPACE/transcricoes/originais/` (raw transcripts and source media)
  - `WORKSPACE/transcricoes/regras_anonimizacao.json` (real-name substitution rules)
  - `WORKSPACE/transcricoes/mapeamento_participantes.json` (participant number-to-ID map)
  - `WORKSPACE/transcricoes/sanitizadas/pendentes/` (unreviewed anonymized outputs)
  - Audio and video files (`.mp3`, `.wav`, `.m4a`, `.flac`, `.ogg`, `.mp4`, `.mov`, `.mkv`, `.webm`)

## Built-In Safeguards

- **Preview by default:** No command mutates files or remote services unless `--apply` is passed.
- **POSIX credential permissions:** `research.py init --apply` sets `WORKSPACE/.env` to `0600` on POSIX systems, and `doctor` warns if permissions are overly broad.
- **Git tracking audits:** `python3 research.py doctor` runs `credential-tracking` (`WORKSPACE/.env`) and `privacy-tracking` (`mapeamento_participantes.json`, `regras_anonimizacao.json`) checks.
- **No sensitive content in logs:** `transcript transcribe` and `transcript sanitize` report SHA-256 hashes and category counts rather than printing raw speech or detected PII values.
- **Safe downloads & updates:** PDF downloads reject HTML and verify `%PDF` headers; `system update` and `system rollback` enforce a positive SHA-256 manifest (`SYSTEM/manifest.json`) that forbids touching `WORKSPACE/`.
- **Offline transcription:** The optional `faster-whisper` addon runs locally on your CPU/GPU; audio files are never uploaded to external APIs.
