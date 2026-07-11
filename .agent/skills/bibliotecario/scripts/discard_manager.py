import os
import sys
import re
import argparse
from pathlib import Path

try:
    from common import atomic_write_text, normalize_title as normalize_title_value, project_path
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from common import atomic_write_text, normalize_title as normalize_title_value, project_path

def normalize_title(title):
    return normalize_title_value(title)

def discard_article(identifier, inbox_path="workspace/inbox_pesquisa.md", pdf_dir="workspace/pdfs", blacklist_path="workspace/blacklist.md", dry_run=False):
    inbox_path = project_path(inbox_path)
    pdf_dir = project_path(pdf_dir)
    blacklist_path = project_path(blacklist_path)
    print(f"[*] Iniciando descarte global para: {identifier}")

    # 1. Adicionar à Blacklist (Para o buscador nunca mais trazer)
    blacklist_content = blacklist_path.read_text(encoding='utf-8') if blacklist_path.exists() else ''
    if identifier.lower() not in blacklist_content.lower():
        if dry_run:
            print(f"[dry-run] Adicionaria à blacklist: {identifier}")
        else:
            existing = blacklist_content.rstrip()
            separator = "\n" if existing else ""
            atomic_write_text(blacklist_path, existing + separator + f"{identifier}\n")
            print(f"[+] Identificador adicionado à Blacklist: {identifier}")

    # 2. Remover do inbox_pesquisa.md
    if inbox_path.exists():
        with inbox_path.open('r', encoding='utf-8') as f:
            lines = f.readlines()

        search_pattern = identifier.lower()
        removed_count = 0
        preamble = []
        blocks = []
        current = None
        for line in lines:
            if re.match(r'^\d+\.', line.strip()):
                if current is not None:
                    blocks.append(current)
                current = [line]
            elif current is None:
                preamble.append(line)
            else:
                current.append(line)
        if current is not None:
            blocks.append(current)

        new_lines = list(preamble)
        for block in blocks:
            if search_pattern in ''.join(block).lower():
                removed_count += 1
            else:
                new_lines.extend(block)

        if removed_count > 0:
            if dry_run:
                print(f"[dry-run] Removeria {removed_count} entrada(s) do inbox.")
            else:
                atomic_write_text(inbox_path, ''.join(new_lines))
                print(f"[+] {removed_count} entrada(s) removida(s) do inbox.")

    # 3. Remover PDFs
    if pdf_dir.exists():
        normalized_id = normalize_title(identifier)
        for filename in os.listdir(pdf_dir):
            if normalized_id in normalize_title(filename) or (identifier in filename):
                file_path = pdf_dir / filename
                if dry_run:
                    print(f"[dry-run] Removeria PDF: {file_path}")
                else:
                    file_path.unlink()
                    print(f"[-] PDF removido: {file_path}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("identifier", help="Título ou DOI do artigo a ser descartado")
    parser.add_argument("--dry-run", action="store_true", help="Lista alterações sem executá-las")
    args = parser.parse_args()
    discard_article(args.identifier, dry_run=args.dry_run)
