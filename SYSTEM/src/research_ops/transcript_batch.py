"""Organize a numbered interview corpus without changing its originals."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import asdict

from .config import ProjectPaths
from .errors import ConfigurationError, SafetyError
from .storage import FileLock, locked_atomic_write_text, sha256_file
from .transcript import _load_rules, default_rules_path, sanitize_transcript


def _name_variants(name: str) -> set[str]:
    name = " ".join(name.replace("_", " ").split())
    plain = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    variants = {name, plain}
    for form in (name, plain):
        variants.update(
            word
            for word in form.split()
            if len(word) >= 3 and word.casefold() not in {"dos", "das"}
        )
    return {value for value in variants if value}


def _discover(paths: ProjectPaths, mapping: dict[str, str]) -> list[dict]:
    root = paths.transcripts / "originais"
    entries = []
    seen = set()
    for original in sorted(root.iterdir()):
        title = original.name if original.is_dir() else original.stem
        match = re.fullmatch(r"(\d{2})\s*-\s*(.+?)(?:\s+-\s+.*)?", title)
        if not match:
            continue  # Unnumbered media folder is retained unchanged.
        number, name = match.groups()
        if number not in mapping or number in seen:
            raise ConfigurationError("numeração desconhecida ou duplicada nos originais")
        seen.add(number)
        if original.is_dir():
            candidates = sorted(original.glob("*.json"))
            if len(candidates) != 1:
                raise ConfigurationError("pasta numerada deve ter exatamente um JSON de segmentos")
            source = candidates[0]
        else:
            source = original
        if source.is_symlink() or not source.resolve().is_relative_to(root.resolve()):
            raise SafetyError("fonte deve ser um arquivo regular dentro de originais")
        participant = mapping[number]
        entries.append(
            {
                "number": number,
                "participant": participant,
                "name": name,
                "source": source,
                "output": paths.sanitized_transcripts / "pendentes" / f"{participant}.txt",
            }
        )
    if seen != set(mapping):
        raise ConfigurationError("há participantes do mapeamento sem fonte numerada")
    return entries


def organize_transcripts(
    paths: ProjectPaths,
    *,
    interviewer: str | None = None,
    apply: bool,
) -> dict:
    mapping_path = paths.transcripts / "mapeamento_participantes.json"
    if not mapping_path.is_file():
        raise ConfigurationError("mapeamento_participantes.json não encontrado")
    try:
        mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ConfigurationError("mapeamento de participantes inválido") from exc
    if (
        not isinstance(mapping, dict)
        or not mapping
        or any(
            not re.fullmatch(r"\d{2}", key)
            or not isinstance(value, str)
            or not re.fullmatch(r"P[1-9]\d*", value)
            for key, value in mapping.items()
        )
        or len(set(mapping.values())) != len(mapping)
    ):
        raise ConfigurationError("mapa deve associar números únicos a participantes únicos")
    if not (paths.transcripts / "originais").is_dir():
        raise ConfigurationError("pasta de originais não encontrada")
    entries = _discover(paths, mapping)
    owners: dict[str, set[str]] = {}
    for entry in entries:
        for variant in _name_variants(entry["name"]):
            owners.setdefault(variant.casefold(), set()).add(f"[{entry['participant']}]")
    if interviewer:
        for variant in _name_variants(interviewer):
            owners.setdefault(variant.casefold(), set()).add("[ENTREVISTADOR]")
    rules = {
        name: next(iter(labels)) if len(labels) == 1 else "[PESSOA]"
        for name, labels in owners.items()
    }
    rules_path = default_rules_path(paths)
    existing_rules = _load_rules(rules_path) if rules_path.exists() else None
    if existing_rules is not None:
        # Existing user rules have priority, including reviewed ambiguous names.
        for name, replacement in existing_rules.items():
            rules[name.casefold()] = replacement
    previews = [
        sanitize_transcript(
            entry["source"],
            paths,
            output=entry["output"],
            output_format="txt",
            literal_rules=rules,
            apply=False,
        )
        for entry in entries
    ]
    report_path = paths.sanitized_transcripts / "pendentes" / "relatorio_processamento.json"
    if report_path.exists():
        raise SafetyError("relatório já existe; nenhuma saída foi substituída")
    report = {
        "status": "preview",
        "manual_review_required": True,
        "rules_count": len(rules),
        "originals_modified": False,
        "source_selection": "numbered PDF/TXT or sole segments JSON in numbered directory",
        "items": [
            {
                "participant": entry["participant"],
                "original_number": entry["number"],
                "format": entry["source"].suffix,
                **asdict(result),
            }
            for entry, result in zip(entries, previews, strict=True)
        ],
    }
    if not apply:
        return report
    # Serialize competing batch calls; recheck all outputs before the first write.
    with FileLock(paths.transcripts / "batch", paths):
        for entry, preview in zip(entries, previews, strict=True):
            if entry["output"].exists():
                raise SafetyError("saída já existe; nenhuma cópia será sobrescrita")
            if sha256_file(entry["source"]) != preview.source_sha256:
                raise SafetyError("uma fonte mudou após a prévia")
        if report_path.exists():
            raise SafetyError("relatório já existe")
        if rules_path.exists() != (existing_rules is not None):
            raise SafetyError("o mapa privado mudou após a prévia")
        if existing_rules is not None and _load_rules(rules_path) != existing_rules:
            raise SafetyError("o mapa privado mudou após a prévia")
        # Title-derived additions are regenerated deterministically on each run;
        # do not overwrite an existing user-maintained private identity file.
        if existing_rules is None:
            payload = {
                "schema_version": 1,
                "literals": rules,
                "sources": {
                    entry["participant"]: str(entry["source"].relative_to(paths.transcripts))
                    for entry in entries
                },
            }
            locked_atomic_write_text(
                rules_path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n", paths
            )
        for item, entry in zip(report["items"], entries, strict=True):
            result = sanitize_transcript(
                entry["source"],
                paths,
                output=entry["output"],
                output_format="txt",
                literal_rules=rules,
                apply=True,
            )
            if result.source_sha256 != item["source_sha256"]:
                raise SafetyError("fonte alterada durante o processamento; revisar saídas")
            item.update(asdict(result))
            item["output_sha256"] = sha256_file(entry["output"])
        report["status"] = "completed"
        locked_atomic_write_text(
            report_path, json.dumps(report, ensure_ascii=False, indent=2) + "\n", paths
        )
    return report
