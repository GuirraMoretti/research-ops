import os
import sys
import re
import requests
import argparse
import tempfile
from pathlib import Path
from urllib.parse import quote

try:
    from common import PDF_DIR, normalize_doi as normalize_doi_value, project_path
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from common import PDF_DIR, normalize_doi as normalize_doi_value, project_path

def normalize_doi(doi):
    return normalize_doi_value(doi)

def download_pdf(doi, output_dir=PDF_DIR, dry_run=False):
    doi = normalize_doi(doi)
    if not doi:
        print("[!] DOI inválido.")
        return False

    output_dir = project_path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Fontes de Download (Unpaywall API)
    print(f"[*] Buscando versão PDF Open Access para DOI: {doi}")
    unpaywall_email = os.getenv("UNPAYWALL_EMAIL", "biblioteca.pesquisa.bot@gmail.com")
    unpaywall_url = f"https://api.unpaywall.org/v2/{quote(doi, safe='/')}?email={quote(unpaywall_email)}"

    try:
        r = requests.get(unpaywall_url, timeout=10)
        if r.status_code == 200:
            data = r.json()
            best_link = (data.get('best_oa_location') or {}).get('url_for_pdf')

            if not best_link:
                print("[!] Nenhuma versão Open Access direta encontrada via Unpaywall.")
                return False

            # Tratamento especial para arXiv (converter /abs/ para /pdf/)
            if "arxiv.org/abs/" in best_link:
                best_link = best_link.replace("/abs/", "/pdf/") + ".pdf"

            filename = doi.replace('/', '_') + ".pdf"
            filepath = output_dir / filename

            if filepath.exists():
                with filepath.open('rb') as existing:
                    if existing.read(4) == b'%PDF':
                        print(f"[i] PDF já existe e é válido: {filepath}")
                        return True

            if dry_run:
                print(f"[dry-run] Baixaria de: {best_link}")
                print(f"[dry-run] Destino: {filepath}")
                return True

            print(f"[*] Baixando de: {best_link}")
            # User-agent para evitar bloqueios simples de bots
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"}
            temporary_path = None
            pdf_r = requests.get(best_link, stream=True, timeout=20, headers=headers, allow_redirects=True)

            if pdf_r.status_code == 200:
                # Validação de Content-Type
                content_type = pdf_r.headers.get('Content-Type', '').lower()
                if 'html' in content_type:
                    print(f"[!] Erro: O link retornou uma página HTML em vez de um PDF. (URL: {best_link})")
                    return False

                with tempfile.NamedTemporaryFile('wb', dir=output_dir, delete=False) as temporary:
                    temporary_path = Path(temporary.name)
                    for chunk in pdf_r.iter_content(chunk_size=8192):
                        temporary.write(chunk)

                # Validação do Magic Number (Deve começar com %PDF)
                with temporary_path.open('rb') as f:
                    header = f.read(4)
                    if header != b'%PDF':
                        print(f"[!] Erro: Arquivo baixado não é um PDF válido (Header: {header}). Removendo...")
                        temporary_path.unlink(missing_ok=True)
                        return False

                temporary_path.replace(filepath)

                print(f"[+] PDF válido salvo com sucesso: {filepath}")
                return True
            else:
                print(f"[!] Falha no download do PDF (Status {pdf_r.status_code})")
        else:
            print(f"[!] Erro ao consultar Unpaywall (Status {r.status_code})")
    except Exception as e:
        if 'temporary_path' in locals() and temporary_path:
            temporary_path.unlink(missing_ok=True)
        print(f"[!] Erro durante o processo: {e}")

    return False

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("doi", help="DOI do artigo para download")
    parser.add_argument("--dry-run", action="store_true", help="Consulta a fonte sem salvar o PDF")
    args = parser.parse_args()
    download_pdf(args.doi, dry_run=args.dry_run)
