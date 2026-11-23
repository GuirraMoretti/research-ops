## Summary
Briefly describe the change and which pillar/addon it affects.

## Checklist
- [ ] Mutating operations are preview-by-default and require `--apply`.
- [ ] `WORKSPACE/` user data is untouched by system changes.
- [ ] `ruff check .` passes.
- [ ] `pytest` passes.
- [ ] `SYSTEM/system-files.txt` and `SYSTEM/manifest.json` updated (`python3 SYSTEM/scripts/build_manifest.py`).
- [ ] Documentation updated (EN and/or PT-BR as applicable).
