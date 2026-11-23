# Contributing to Research-Ops

Thank you for helping make Research-Ops better for researchers!

## Core Engineering Principles

1. **Preview by default:** Every mutating command must preview changes first and only persist with `--apply`.
2. **Protect `WORKSPACE/`:** System updates, rollbacks, and tests must never overwrite or leak user research data.
3. **Deterministic core:** Keep business logic in `SYSTEM/src/research_ops/` and keep AI skill modes as thin contracts in `.agents/skills/research-ops/modes/`.
4. **Optional heavy dependencies:** Integrations like `faster-whisper` or `pypdf` stay in `[project.optional-dependencies]`.

## Development Setup

```bash
# With uv
uv sync --extra dev

# Or with venv + pip
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

## Before Opening a Pull Request

Run all checks locally:

```bash
ruff check .
pytest --cov --cov-report=term-missing
python3 SYSTEM/scripts/build_manifest.py
git diff --exit-code SYSTEM/manifest.json
python3 research.py doctor --json
```

If you added or removed any system file, update `SYSTEM/system-files.txt` and rebuild `SYSTEM/manifest.json` using `python3 SYSTEM/scripts/build_manifest.py`.
