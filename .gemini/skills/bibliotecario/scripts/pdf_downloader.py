import os
import sys
import re
import requests
import argparse

def normalize_doi(doi):
    if not doi: return ""
    doi = re.sub(r'^https?://(dx\.)?doi\.org/', '', doi, flags=re.I)
    return doi.strip().lower()

def download_pdf(doi, output_dir="workspace/pdfs"):
    doi = normalize_doi(doi)
    if not doi:
        print("[!] DOI inválido.")
        return False
    
    os.makedirs(output_dir, exist_ok=True)
    
    # Fontes de Download (Unpaywall API)
    print(f"[*] Buscando versão PDF Open Access para DOI: {doi}")
    unpaywall_url = f"https://api.unpaywall.org/v2/{doi}?email=template@example.com"
    
    try:
        r = requests.get(unpaywall_url, timeout=10)
        if r.status_code == 200:
            data = r.json()
            best_link = data.get('best_oa_location', {}).get('url_for_pdf')
            
            if not best_link:
                print("[!] Nenhuma versão Open Access direta encontrada via Unpaywall.")
                return False

            # Tratamento especial para arXiv (converter /abs/ para /pdf/)
            if "arxiv.org/abs/" in best_link:
                best_link = best_link.replace("/abs/", "/pdf/") + ".pdf"

            filename = doi.replace('/', '_') + ".pdf"
            filepath = os.path.join(output_dir, filename)
            
            print(f"[*] Baixando de: {best_link}")
            # User-agent para evitar bloqueios simples de bots
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"}
            pdf_r = requests.get(best_link, stream=True, timeout=20, headers=headers, allow_redirects=True)
            
            if pdf_r.status_code == 200:
                # Validação de Content-Type
                content_type = pdf_r.headers.get('Content-Type', '').lower()
                if 'html' in content_type:
                    print(f"[!] Erro: O link retornou uma página HTML em vez de um PDF. (URL: {best_link})")
                    return False

                with open(filepath, 'wb') as f:
                    for chunk in pdf_r.iter_content(chunk_size=8192):
                        f.write(chunk)
                
                # Validação do Magic Number (Deve começar com %PDF)
                with open(filepath, 'rb') as f:
                    header = f.read(4)
                    if header != b'%PDF':
                        print(f"[!] Erro: Arquivo baixado não é um PDF válido (Header: {header}). Removendo...")
                        f.close()
                        os.remove(filepath)
                        return False

                print(f"[+] PDF válido salvo com sucesso: {filepath}")
                return True
            else:
                print(f"[!] Falha no download do PDF (Status {pdf_r.status_code})")
        else:
            print(f"[!] Erro ao consultar Unpaywall (Status {r.status_code})")
    except Exception as e:
        print(f"[!] Erro durante o processo: {e}")
    
    return False

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("doi", help="DOI do artigo para download")
    args = parser.parse_args()
    download_pdf(args.doi)
