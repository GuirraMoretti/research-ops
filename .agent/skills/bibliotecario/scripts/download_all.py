"""Baixa as versões Open Access dos artigos Zotero que possuem DOI."""
import os
import argparse

from pdf_downloader import download_pdf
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
    print(f"[*] Encontrados {len(all_items)} itens na raiz.")

    success_count = 0
    failed_count = 0
    for item in all_items:
        data = item["data"]
        if data.get("itemType") in {"note", "attachment"}:
            continue

        title = data.get("title", "Sem Título")
        doi = data.get("DOI")
        if not doi:
            url = data.get("url", "")
            if "doi.org/" in url:
                doi = url.split("doi.org/", 1)[-1]

        if not doi:
            print(f"\n[!] Artigo sem DOI, ignorando: {title}")
            failed_count += 1
            continue

        print(f"\n[*] Tentando baixar PDF para: {title}\n[*] DOI: {doi}")
        if download_pdf(doi, dry_run=dry_run):
            success_count += 1
        else:
            failed_count += 1

    print(f"\n[*] Concluído! Sucesso: {success_count} | Falhas/Sem OA: {failed_count}")
    return success_count, failed_count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Baixa PDFs OA dos itens Zotero")
    parser.add_argument("--dry-run", action="store_true", help="Apenas lista os PDFs")
    args = parser.parse_args()
    main(dry_run=args.dry_run)
