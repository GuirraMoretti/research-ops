# Changelog

All notable changes to Research-Ops are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Guided onboarding command (`python3 research.py init`) with interactive and non-interactive modes.
- Deterministic inbox listing command (`python3 research.py inbox list [--all] [--json]`).
- Optional local audio/video transcription (`python3 research.py transcript transcribe`) powered by `faster-whisper` (`[whisper]` extra) with Silero VAD enabled by default.
- Automatic `.venv` detection in `research.py` when invoked with a global Python.
- Modular CLI architecture under `SYSTEM/src/research_ops/commands/`.
- Bilingual documentation (`README.md` in English, `README.pt-BR.md` in Portuguese) plus structured guides in `SYSTEM/docs/`.
- Open-source community template scaffolding: MIT `LICENSE`, `CONTRIBUTING.md`, GitHub issue/PR templates, and automated `.github/workflows/release.yml`.

### Fixed
- Privacy hardening: added `WORKSPACE/transcricoes/mapeamento_participantes.json` to `.gitignore` and added a `privacy-tracking` check in `doctor`.
- Fixed `SYSTEM/examples/env.example` to declare `OVERLEAF_ENABLED` instead of unused `OVERLEAF_GIT_URL`.
- Improved `doctor` readability by classifying intentionally inactive optional addons as `[info]` instead of `[aviso]`.

## [0.3.0] - 2026-03-01

### Added
- Conference tracking addon (`conference add|fetch|import|submit|list|status`).
- Batch interview corpus organization (`transcript organize`) and TXT normalization (`transcript sanitize --format txt`).
- Addon registry (`SYSTEM/addons/registry.json`).
