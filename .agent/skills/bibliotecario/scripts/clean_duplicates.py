"""Remove itens duplicados por título da biblioteca Zotero do grupo.

Use somente após revisar a lista exibida: a operação de exclusão é permanente
no Zotero.
"""
import os
import re
import argparse
import sys
from pathlib import Path

try:
    from common import normalize_title
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from common import normalize_title


def main(dry_run=False):
    try:
        from dotenv import load_dotenv
        from pyzotero import zotero
    except ImportError as exc:
        raise RuntimeError("Instale as dependências do Zotero antes de executar este agente") from exc
    env_path = os.path.expanduser("~/.env")
    load_dotenv(env_path if os.path.exists(env_path) else None)
    zotero_api_key = os.getenv("ZOTERO_API_KEY")
    zotero_group_id = os.getenv("ZOTERO_GROUP_ID")
    if not all([zotero_api_key, zotero_group_id]):
        raise ValueError("As credenciais do Zotero não foram encontradas no .env ou ~/.env")
    print("[*] Conectando ao Zotero para buscar todos os itens...")
    zot = zotero.Zotero(zotero_group_id, "group", zotero_api_key)
    all_items = zot.everything(zot.top())
    print(f"[*] Total de itens encontrados na raiz: {len(all_items)}")

    seen_titles = {}
    duplicates = []
    for item in all_items:
        data = item["data"]
        if data.get("itemType") in {"note", "attachment"}:
            continue
        title = data.get("title", "")
        if not title:
            continue

        normalized = normalize_title(title)
        if normalized in seen_titles:
            original = seen_titles[normalized]
            print(f"[!] Duplicata encontrada: '{title}'")
            print(f"    - Mantendo chave: {original['data']['key']}")
            print(f"    - Marcando para deleção: {data['key']}")
            duplicates.append(item)
        else:
            seen_titles[normalized] = item

    print(f"\n[*] Total de duplicatas identificadas: {len(duplicates)}")
    if dry_run:
        print("[dry-run] Nenhum item será removido.")
        return len(duplicates)
    for item in duplicates:
        try:
            zot.delete_item(item)
            print(f"[+] Deletado item: {item['data']['key']}")
        except Exception as exc:
            print(f"[!] Erro ao deletar {item['data']['key']}: {exc}")
    print("[+] Limpeza concluída!")
    return len(duplicates)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Identifica duplicatas no Zotero")
    parser.add_argument("--dry-run", action="store_true", help="Apenas lista duplicatas")
    args = parser.parse_args()
    main(dry_run=args.dry_run)
