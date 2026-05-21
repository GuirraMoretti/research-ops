import os
import sys
import re
import argparse

def normalize_title(title):
    return re.sub(r'[^a-z0-9]', '', title.lower())

def discard_article(identifier, inbox_path="workspace/inbox_pesquisa.md", pdf_dir="workspace/pdfs", blacklist_path="workspace/blacklist.md"):
    print(f"[*] Iniciando descarte global para: {identifier}")
    
    # 1. Adicionar à Blacklist (Para o buscador nunca mais trazer)
    os.makedirs(os.path.dirname(blacklist_path), exist_ok=True)
    with open(blacklist_path, 'a', encoding='utf-8') as f:
        f.write(f"{identifier}\n")
    print(f"[+] Identificador adicionado à Blacklist: {identifier}")

    # 2. Remover do inbox_pesquisa.md
    if os.path.exists(inbox_path):
        with open(inbox_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        
        new_lines = []
        search_pattern = identifier.lower()
        removed_count = 0
        i = 0
        while i < len(lines):
            line = lines[i]
            # Detecta o início de um bloco de artigo no inbox: "1. **[ANO] Título**"
            if re.match(r'^\d+\.', line.strip()) and search_pattern in line.lower():
                removed_count += 1
                i += 1
                while i < len(lines) and not (lines[i].strip() == "" and (i+1 < len(lines) and (re.match(r'^\d+\.', lines[i+1].strip()) or lines[i+1].strip().startswith("---")))):
                    i += 1
            else:
                new_lines.append(line)
                i += 1
        
        if removed_count > 0:
            with open(inbox_path, 'w', encoding='utf-8') as f:
                f.writelines(new_lines)
            print(f"[+] {removed_count} entrada(s) removida(s) do inbox.")

    # 3. Remover PDFs
    if os.path.exists(pdf_dir):
        normalized_id = normalize_title(identifier)
        for filename in os.listdir(pdf_dir):
            if normalized_id in normalize_title(filename) or (identifier in filename):
                file_path = os.path.join(pdf_dir, filename)
                os.remove(file_path)
                print(f"[-] PDF removido: {file_path}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("identifier", help="Título ou DOI do artigo a ser descartado")
    args = parser.parse_args()
    discard_article(args.identifier)
