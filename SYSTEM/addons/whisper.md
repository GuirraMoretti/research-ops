# Addon: Whisper (`faster-whisper`)

Local, offline-capable audio and video transcription powered by [`faster-whisper`](https://github.com/SYSTRAN/faster-whisper) (CTranslate2).

- **Privacy:** Audio and video never leave your machine. Model weights are downloaded once to your local Hugging Face cache.
- **Performance:** Up to 4× faster than `openai-whisper` on CPU, no PyTorch required, with Silero VAD enabled by default to prevent hallucination loops during interview pauses.

## Installation

```bash
# With uv (recommended)
uv sync --extra whisper

# Or with pip
pip install -e ".[whisper]"
```

## Optional Environment Variables (`WORKSPACE/.env`)

```dotenv
WHISPER_MODEL=small       # tiny, base, small, medium, large-v3, turbo
WHISPER_LANGUAGE=         # e.g. pt, en (leave empty for auto-detection)
WHISPER_DEVICE=auto       # auto, cpu, cuda
```

## Usage

Preview first (validates media file, `faster-whisper`, and target paths without running inference):

```bash
python3 research.py transcript transcribe WORKSPACE/transcricoes/originais/interview.mp3
```

Run transcription and save timestamped segments JSON into `WORKSPACE/transcricoes/originais/`:

```bash
python3 research.py transcript transcribe WORKSPACE/transcricoes/originais/interview.mp3 \
  --model small --language pt --formats json,txt --apply
```

The generated `.json` is directly compatible with `transcript sanitize --format txt` and `transcript organize`.
