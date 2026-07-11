import os
import re
import requests
import argparse
import sys
from pathlib import Path
try:
    from pyzotero import zotero
except ImportError:
    zotero = None
try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None
try:
    import bibtexparser
except ImportError:
    bibtexparser = None

try:
    from common import BLACKLIST_PATH, PDF_DIR, bibliography_path, normalize_doi, project_path
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from common import BLACKLIST_PATH, PDF_DIR, bibliography_path, normalize_doi, project_path

# Carregar variáveis de ambiente
env_path = os.path.expanduser("~/.env")
if load_dotenv and os.path.exists(env_path):
    load_dotenv(env_path)
elif load_dotenv:
    load_dotenv() # Fallback para .env local ou variáveis de sistema

ZOTERO_API_KEY = os.getenv('ZOTERO_API_KEY')
ZOTERO_GROUP_ID = os.getenv('ZOTERO_GROUP_ID')
PRODUCTION_COLLECTION_ID = os.getenv('ZOTERO_PRODUCTION_COLLECTION_ID')
PDF_STORAGE_PATH = PDF_DIR

class ZoteroManager:
    def __init__(self, dry_run=False):
        if zotero is None:
            raise RuntimeError("Instale as dependências do Zotero antes de executar este agente")
        if not all([ZOTERO_API_KEY, ZOTERO_GROUP_ID]):
            raise ValueError("As credenciais do Zotero não foram encontradas no ficheiro .env")
        self.zot = zotero.Zotero(ZOTERO_GROUP_ID, 'group', ZOTERO_API_KEY)
        self.dry_run = dry_run

    def _extract_doi_or_url(self, identifier):
        # Regex simples para extrair DOI
        doi_match = re.search(r'10\.\d{4,9}/[-._;()/:A-Z0-9]+', identifier, re.I)
        if doi_match:
            return normalize_doi(doi_match.group()), "doi"
        return identifier, "url"

    def _normalize_doi(self, doi):
        """Limpa o DOI para um formato padrão (ex: 10.1145/...)"""
        if not doi:
            return ""
        # Remove protocolos e domínios comuns
        return normalize_doi(doi)

    def _get_semantic_scholar_metadata(self, doi):
        """Consulta a API do Semantic Scholar para enriquecer metadados (fallback)."""
        print(f"[*] Consultando Semantic Scholar para enriquecimento: {doi}")
        url = f"https://api.semanticscholar.org/graph/v1/paper/DOI:{doi}"
        params = {'fields': 'title,authors,year,abstract,venue,publicationVenue,externalIds,referenceCount,citationCount,openAccessPdf'}
        try:
            response = requests.get(url, params=params, timeout=10)
            if response.status_code == 200:
                return response.json()
        except Exception as e:
            print(f"[!] Erro ao consultar Semantic Scholar: {e}")
        return None

    def add_to_group(self, identifier, dry_run=None):
        """Etapa 2: Adiciona metadados à raiz do grupo via DOI ou URL, evitando duplicados e enriquecendo dados."""
        dry_run = self.dry_run if dry_run is None else dry_run
        id_val, id_type = self._extract_doi_or_url(identifier)
        normalized_id = self._normalize_doi(id_val) if id_type == "doi" else id_val.strip().lower()

        # Verificar duplicados na biblioteca (raiz do grupo)
        print(f"[*] Verificando duplicados para: {normalized_id}")

        try:
            existing_items = self.zot.items(q=normalized_id)
            for item in existing_items:
                item_doi = self._normalize_doi(item['data'].get('DOI', ''))
                item_url = item['data'].get('url', '').strip().lower()
                if (normalized_id == item_doi) or (normalized_id == item_url) or (normalized_id in item_url):
                    print(f"[-] Item já existe no Zotero (Key: {item['data']['key']}). Ignorando.")
                    return
        except Exception as e:
            print(f"[!] Aviso na verificação de duplicados: {e}")

        print(f"[*] Processando {id_type}: {id_val}")

        # Iniciar metadados vazios
        final_metadata = {
            'title': 'Sem Título',
            'DOI': id_val if id_type == "doi" else "",
            'url': id_val if id_type == "url" else f"https://doi.org/{id_val}",
            'creators': [],
            'abstractNote': '',
            'publicationTitle': '',
            'date': '',
            'volume': '',
            'issue': '',
            'pages': '',
            'publisher': '',
            'ISSN': ''
        }

        # 1. Tentar CrossRef (Content Negotiation)
        if id_type == "doi":
            headers = {"Accept": "application/vnd.citationstyles.csl+json"}
            try:
                resp_cr = requests.get(f"https://doi.org/{id_val}", headers=headers, timeout=15)
                if resp_cr.status_code == 200:
                    csl = resp_cr.json()
                    final_metadata['title'] = csl.get('title', final_metadata['title'])
                    final_metadata['publicationTitle'] = csl.get('container-title', '')
                    final_metadata['date'] = str(csl.get('issued', {}).get('date-parts', [[None]])[0][0] or '')
                    final_metadata['volume'] = str(csl.get('volume', ''))
                    final_metadata['issue'] = str(csl.get('issue', csl.get('number', '')))
                    final_metadata['pages'] = str(csl.get('page', ''))
                    final_metadata['publisher'] = csl.get('publisher', '')
                    final_metadata['abstractNote'] = re.sub('<[^<]+?>', '', csl.get('abstract', ''))

                    for author in csl.get('author', []):
                        final_metadata['creators'].append({
                            'creatorType': 'author',
                            'firstName': author.get('given', ''),
                            'lastName': author.get('family', '')
                        })
            except Exception as e:
                print(f"[!] Erro no CrossRef: {e}")

        # 2. Enriquecimento com Semantic Scholar (Fallback ou Complemento)
        if id_type == "doi" or (id_type == "url" and "doi.org" in id_val):
            doi_to_query = id_val if id_type == "doi" else id_val.split("doi.org/")[-1]
            ss_data = self._get_semantic_scholar_metadata(doi_to_query)
            if ss_data:
                # Se o título estiver vazio ou for o padrão, usa do SS
                if final_metadata['title'] == 'Sem Título':
                    final_metadata['title'] = ss_data.get('title', 'Sem Título')

                # Se o abstract estiver vazio, tenta o do SS (geralmente mais completo)
                if not final_metadata['abstractNote']:
                    final_metadata['abstractNote'] = ss_data.get('abstract', '')

                # Se não houver autores do CrossRef, tenta os do SS
                if not final_metadata['creators']:
                    for author in ss_data.get('authors', []):
                        name_parts = author.get('name', '').split(' ')
                        final_metadata['creators'].append({
                            'creatorType': 'author',
                            'firstName': " ".join(name_parts[:-1]),
                            'lastName': name_parts[-1]
                        })

                # Enriquecimento de publicação
                if not final_metadata['publicationTitle']:
                    final_metadata['publicationTitle'] = ss_data.get('venue', '')

        # Verificar duplicados por título antes de adicionar. A busca por DOI
        # não cobre itens importados manualmente sem DOI ou com DOI incompleto.
        if final_metadata['title'] and final_metadata['title'] != 'Sem Título':
            check_title = final_metadata['title'].lower().strip()
            print(f"[*] Verificando duplicados por título: {final_metadata['title']}")
            try:
                existing_title_items = self.zot.items(q=check_title)
                for item in existing_title_items:
                    item_title = item['data'].get('title', '').lower().strip()
                    if item_title and (
                        check_title == item_title
                        or check_title in item_title
                        or item_title in check_title
                    ):
                        print(
                            f"[-] Item com título semelhante já existe no Zotero "
                            f"(Key: {item['data']['key']}). Ignorando."
                        )
                        return
            except Exception as e:
                print(f"[!] Aviso na verificação de duplicados por título: {e}")

        # Criar item no Zotero
        item = self.zot.item_template('journalArticle')
        for key, value in final_metadata.items():
            if key in item:
                item[key] = value

        item['libraryCatalog'] = 'CrossRef+SemanticScholar'

        if dry_run:
            print(f"[dry-run] Artigo não será criado: {final_metadata['title']}")
            print(f"[dry-run] Identificador: {normalized_id}")
            return final_metadata

        try:
            resp = self.zot.create_items([item])
            print(f"[+] Artigo adicionado com sucesso: {final_metadata['title']}")
            return resp
        except Exception as e:
            print(f"[!] Erro ao criar item no Zotero: {e}")

        # Fallback para URL ou erro
        print(f"[!] Não foi possível extrair metadados automáticos. Adicione manualmente no Zotero se necessário.")

    def promote(self, query, dry_run=None):
        """Etapa 3: Move para coleção de Produção e OBRIGATORIAMENTE baixa o PDF."""
        dry_run = self.dry_run if dry_run is None else dry_run
        print(f"[*] Projetando promoção para Produção: {query}")

        # Correção do everything(): deve receber a chamada do método
        items = self.zot.everything(self.zot.items(q=query))

        if not items:
            print("[!] Artigo não encontrado para promoção.")
            return

        item = items[0]
        title = item['data'].get('title', 'artigo')
        doi = item['data'].get('DOI')

        if dry_run:
            print(f"[dry-run] Promoveria '{title}' para a coleção de Produção.")
            return item

        # 1. Mover para coleção de produção
        if PRODUCTION_COLLECTION_ID:
            # Nome correto do método na biblioteca pyzotero é addto_collection
            self.zot.addto_collection(PRODUCTION_COLLECTION_ID, item)
            print(f"[+] Artigo '{title}' movido para Produção.")

        # 2. Executar download obrigatório (via script especializado)
        if doi:
            print(f"[*] Iniciando download obrigatório para item em Produção...")
            # Import dinâmico para evitar dependência circular se houver
            from pdf_downloader import download_pdf
            download_pdf(doi)
        else:
            print("[!] Aviso: Item em produção sem DOI. Download automático impossibilitado.")
    def download_independent(self, identifier):
        """Permite baixar o PDF de qualquer item do grupo (Etapa 2) sem movê-lo para produção."""
        print(f"[*] Solicitado download independente para: {identifier}")
        # Se for um número, buscar no inbox poderia ser feito pelo agente,
        # aqui o script recebe o DOI direto do agente orquestrador.
        try:
            from pdf_downloader import download_pdf
        except ImportError:
            from .pdf_downloader import download_pdf
        download_pdf(identifier)

    def _download_pdf(self, url, title):
        safe_title = re.sub(r'[^\w\s-]', '', title).strip().replace(' ', '_')
        file_path = os.path.join(PDF_STORAGE_PATH, f"{safe_title}.pdf")

        print(f"[*] Tentando descarregar PDF de: {url}")
        try:
            response = requests.get(url, stream=True, timeout=20)
            if response.status_code == 200:
                with open(file_path, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)
                print(f"[+] PDF guardado em: {file_path}")
            elif response.status_code in [401, 403]:
                print(f"[!!] PAYWALL DETECTADO (Status {response.status_code}).")
                print(f"[!!] Por favor, descarregue manualmente em: {url}")
            else:
                print(f"[!] Falha no download. Status: {response.status_code}. Link: {url}")
        except Exception as e:
            print(f"[!] Erro durante o download: {e}")

    def sync_production(self):
        """Etapa 3: Verifica novidades dos colegas na Produção, baixa PDFs faltantes e sincroniza BibTeX."""
        if not PRODUCTION_COLLECTION_ID:
            print("[!] PRODUCTION_COLLECTION_ID não definido.")
            return

        print("[*] Sincronizando estado da nuvem com o ambiente local...")
        import json
        state_file = project_path('workspace/.zotero_state.json')
        known_keys = []
        if os.path.exists(state_file):
            with open(state_file, 'r', encoding='utf-8') as f:
                known_keys = json.load(f)

        try:
            items_nuvem = self.zot.collection_items(PRODUCTION_COLLECTION_ID)
            current_keys = []
            novidades = []

            for item in items_nuvem:
                key = item['data']['key']
                current_keys.append(key)

                if key not in known_keys and item['data'].get('itemType') != 'attachment':
                    titulo = item['data'].get('title', 'Sem título')
                    ano = item['data'].get('date', 'S/D')
                    creators = [c.get('lastName', '') for c in item['data'].get('creators', []) if c.get('creatorType') == 'author']
                    autores = ", ".join(creators)
                    abstract = item['data'].get('abstractNote', '')

                    novidades.append({
                        "titulo": titulo,
                        "ano": ano,
                        "autores": autores,
                        "abstract": abstract[:150] + "..." if len(abstract) > 150 else abstract
                    })

                    # Tentativa de download do PDF se houver URL no item principal
                    pdf_url = item['data'].get('url')
                    if pdf_url:
                        self._download_pdf(pdf_url, titulo)

            # Salva o novo estado de chaves conhecidas
            state_file.parent.mkdir(parents=True, exist_ok=True)
            with open(state_file, 'w', encoding='utf-8') as f:
                json.dump(current_keys, f)

            # Sincroniza o arquivo .bib
            self.sync_bib()

            # Imprime as novidades para o agente do workspace ler
            if novidades:
                print("\n=== NOVIDADES_DOS_COLEGAS ===")
                for n in novidades:
                    print(f"[{n['ano']}] {n['titulo']}")
                    print(f"Autores: {n['autores']}")
                    print(f"Resumo Rápido: {n['abstract']}\n")
            else:
                print("\n[+] Nenhuma novidade de colegas detectada.")

        except Exception as e:
            print(f"[!] Erro ao sincronizar produção: {e}")

    def sync_bib(self):
        """Atualiza o ficheiro .bib local."""
        if not PRODUCTION_COLLECTION_ID:
            return
        print("[*] Atualizando referências BibTeX locais...")
        try:
            bib_data = self.zot.collection_items(PRODUCTION_COLLECTION_ID, format='bibtex')

            # Se bib_data for um objeto BibDatabase (acontece quando bibtexparser está instalado)
            if not isinstance(bib_data, str):
                if bibtexparser is None:
                    raise RuntimeError("bibtexparser é necessário para serializar a bibliografia")
                bib_data = bibtexparser.dumps(bib_data)

            bib_path = bibliography_path()
            bib_path.parent.mkdir(parents=True, exist_ok=True)
            with open(bib_path, 'w', encoding='utf-8') as f:
                f.write(bib_data)
            print(f"[+] Ficheiro '{bib_path}' atualizado com sucesso.")
        except Exception as e:
            print(f"[!] Erro ao sincronizar BibTeX: {e}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Research-Ops Zotero Manager")
    parser.add_argument("--action", choices=["add_to_group", "promote", "sync_bib", "sync_production"], required=True)
    parser.add_argument("--identifier", help="DOI ou URL do artigo")
    parser.add_argument("--query", help="Título ou DOI para busca")
    parser.add_argument("--dry-run", action="store_true", help="Simula a operação sem alterar o Zotero")

    args = parser.parse_args()
    manager = ZoteroManager(dry_run=args.dry_run)

    if args.action == "add_to_group":
        if not args.identifier:
            print("[!] O argumento --identifier é obrigatório para esta ação.")
        else:
            manager.add_to_group(args.identifier)
    elif args.action == "promote":
        if not args.query:
            print("[!] O argumento --query é obrigatório para esta ação.")
        else:
            manager.promote(args.query)
    elif args.action == "sync_bib":
        manager.sync_bib()
    elif args.action == "sync_production":
        manager.sync_production()
