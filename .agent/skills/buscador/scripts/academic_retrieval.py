import os
import sys
import json
import re
import requests
import argparse
import time
from pathlib import Path
from datetime import datetime

try:
    from common import (
        BLACKLIST_PATH,
        CONTEXT_PATH,
        INBOX_PATH,
        atomic_write_text,
        normalize_doi,
        normalize_title,
        project_path,
    )
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from common import (
        BLACKLIST_PATH,
        CONTEXT_PATH,
        INBOX_PATH,
        atomic_write_text,
        normalize_doi,
        normalize_title,
        project_path,
    )

# --- APIs Configuration ---
SEMANTIC_SCHOLAR_API = "https://api.semanticscholar.org/graph/v1/paper/search"
OPENALEX_API = "https://api.openalex.org/works"
CROSSREF_API = "https://api.crossref.org/works"

class AcademicRetrieval:
    def __init__(self, query="", exact_mode=False, limit=10, context_path=None, blacklist_path=None):
        self.query_original = query
        self.exact_mode = exact_mode
        self.limit = limit
        # Fallback dinâmico: Ano atual - 2 (ex: 2024 se estivermos em 2026)
        self.min_year = datetime.now().year - 2
        self.results = []
        self.seen_dois = set()
        self.seen_titles = set()
        self.blacklist_dois = set()
        self.blacklist_titles = set()
        self.blacklist_path = project_path(blacklist_path or BLACKLIST_PATH)
        self.context_path = project_path(context_path or CONTEXT_PATH)
        self._load_blacklist(self.blacklist_path)
        self._load_context_filters(self.context_path)

    def _normalize_title(self, title):
        return normalize_title(title)

    def _load_blacklist(self, path=BLACKLIST_PATH):
        path = project_path(path)
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                for line in f:
                    item = line.strip()
                    if not item: continue
                    if re.match(r'^10\.\d{4,9}/', item, re.I):
                        self.blacklist_dois.add(normalize_doi(item))
                    else:
                        self.blacklist_titles.add(self._normalize_title(item))

    def _load_context_filters(self, path=CONTEXT_PATH):
        path = project_path(path)
        self.languages = []
        if not os.path.exists(path): return
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read()
            # Extrair apenas a seção de Filtros de Busca, ignorando "Notas de Direcionamento"
            tech_section = content.split("## Notas")[0] if "## Notas" in content else content
            year_match = re.search(r'Período:\s*(\d{4})', tech_section)
            if year_match:
                self.min_year = int(year_match.group(1))

            lang_match = re.search(r'Idiomas:\s*(.*)', tech_section)
            if lang_match:
                langs_str = lang_match.group(1).lower()
                if 'português' in langs_str or 'pt' in langs_str:
                    self.languages.append('pt')
                if 'inglês' in langs_str or 'en' in langs_str:
                    self.languages.append('en')

    def _matches_languages(self, item):
        if not hasattr(self, 'languages') or not self.languages: return True
        # Se aceitar inglês e português, retorna True (já que são os dois principais)
        if 'pt' in self.languages and 'en' in self.languages:
            return True

        title = item.get('title') or ''
        abstract = item.get('abstract') or ''
        text = (title + ' ' + abstract).lower()

        # Heurística de stop words em Português
        pt_stops = {'o', 'a', 'os', 'as', 'de', 'do', 'da', 'dos', 'das', 'em', 'um', 'uma', 'para', 'com', 'se', 'no', 'na', 'por', 'mais', 'ao', 'aos', 'que', 'ou', 'como', 'são', 'uma'}
        en_stops = {'the', 'of', 'and', 'to', 'in', 'is', 'for', 'with', 'on', 'at', 'by', 'an', 'this', 'that', 'it', 'are', 'as', 'from', 'with'}

        tokens = self._tokenize(text)
        pt_count = len(tokens.intersection(pt_stops))
        en_count = len(tokens.intersection(en_stops))

        if 'pt' in self.languages and 'en' not in self.languages:
            # Quer apenas português
            return pt_count > en_count or (pt_count > 0 and en_count == 0)
        if 'en' in self.languages and 'pt' not in self.languages:
            # Quer apenas inglês
            return en_count > pt_count or (en_count > 0 and pt_count == 0)

        return True

    def _is_duplicate(self, item):
        doi = normalize_doi(item.get('doi'))
        title = self._normalize_title(item.get('title', ''))

        if doi and doi in self.blacklist_dois: return True
        if title and title in self.blacklist_titles: return True

        if doi and doi in self.seen_dois: return True
        if title and title in self.seen_titles: return True
        return False

    def _add_result(self, item):
        if not self._matches_languages(item):
            return
        if not self._is_duplicate(item):
            self.results.append(item)
            if item.get('doi'): self.seen_dois.add(item['doi'])
            if item.get('title'): self.seen_titles.add(self._normalize_title(item['title']))

    def _get(self, url, **kwargs):
        """Perform a bounded retry for transient API failures."""
        kwargs.setdefault("timeout", 15)
        last_error = None
        for attempt in range(2):
            try:
                response = requests.get(url, **kwargs)
                if response.status_code in {429, 500, 502, 503, 504} and attempt == 0:
                    time.sleep(0.25)
                    continue
                return response
            except requests.RequestException as exc:
                last_error = exc
        if last_error:
            raise last_error
        return None

    def search_openalex(self, query):
        filter_str = f"from_publication_date:{self.min_year}-01-01"
        if hasattr(self, 'languages') and self.languages:
            if len(self.languages) == 1:
                filter_str += f",language:{self.languages[0]}"
            elif len(self.languages) > 1:
                filter_str += f",language:{'|'.join(self.languages)}"
        params = {
            "search": query,
            "filter": filter_str,
            "per_page": 20,
            "select": "id,doi,title,display_name,publication_year,authorships,abstract_inverted_index,primary_location"
        }
        try:
            r = self._get(OPENALEX_API, params=params)
            if r.status_code == 200:
                data = r.json()
                for work in data.get('results', []):
                    # Reconstruct abstract from inverted index
                    abstract = ""
                    idx = work.get('abstract_inverted_index')
                    if idx:
                        words = {}
                        for word, positions in idx.items():
                            for pos in positions: words[pos] = word
                        abstract = " ".join([words[i] for i in sorted(words.keys())])

                    location = work.get('primary_location')
                    source = location.get('source') if location else None
                    venue = source.get('display_name') if source else None

                    self._add_result({
                        "source": "OpenAlex",
                        "title": work.get('display_name') or work.get('title'),
                        "year": work.get('publication_year'),
                        "authors": [a.get('author', {}).get('display_name') for a in work.get('authorships', [])],
                        "venue": venue,
                        "doi": normalize_doi(work.get('doi')),
                        "abstract": abstract,
                        "score": 0
                    })
        except Exception as e:
            print(f"Error OpenAlex: {e}", file=sys.stderr)

    def search_semantic_scholar(self, query):
        params = {
            "query": query,
            "year": f"{self.min_year}-",
            "limit": 20,
            "fields": "title,authors,year,abstract,venue,externalIds,citationCount,relevanceScore"
        }
        try:
            r = self._get(SEMANTIC_SCHOLAR_API, params=params)
            if r.status_code == 200:
                data = r.json()
                for paper in data.get('data', []):
                    self._add_result({
                        "source": "SemanticScholar",
                        "title": paper.get('title'),
                        "year": paper.get('year'),
                        "authors": [a.get('name') for a in paper.get('authors', [])],
                        "venue": paper.get('venue'),
                        "doi": normalize_doi(paper.get('externalIds', {}).get('DOI')),
                        "abstract": paper.get('abstract'),
                        "citations": paper.get('citationCount', 0),
                        "relevance": paper.get('relevanceScore', 0)
                    })
        except Exception as e:
            print(f"Error SemanticScholar: {e}", file=sys.stderr)

    def search_crossref(self, query):
        params = {
            "query": query,
            "filter": f"from-pub-date:{self.min_year}-01-01",
            "rows": 30
        }
        try:
            r = self._get(CROSSREF_API, params=params)
            if r.status_code == 200:
                data = r.json()
                items = data.get('message', {}).get('items', [])
                for item in items:
                    title = item.get('title')
                    title_str = title[0] if isinstance(title, list) and title else ""
                    if not title_str:
                        continue

                    year = None
                    for key in ['published-print', 'published-online', 'created', 'issued']:
                        date_parts = item.get(key, {}).get('date-parts')
                        if date_parts and date_parts[0]:
                            year = int(date_parts[0][0])
                            break

                    authors = []
                    for aut in item.get('author', []):
                        if 'name' in aut:
                            if len(aut['name'].split()) < 4:
                                authors.append(aut['name'])
                        else:
                            given = aut.get('given', '')
                            family = aut.get('family', '')
                            if given or family:
                                authors.append(f"{given} {family}".strip())

                    venue = item.get('container-title')
                    venue_str = venue[0] if isinstance(venue, list) and venue else None

                    abstract = item.get('abstract', '')
                    if abstract:
                        abstract = re.sub(r'<[^>]+>', '', abstract).strip()

                    self._add_result({
                        "source": "Crossref",
                        "title": title_str,
                        "year": year,
                        "authors": authors,
                        "venue": venue_str,
                        "doi": normalize_doi(item.get('DOI')),
                        "abstract": abstract,
                        "score": 0
                    })
        except Exception as e:
            print(f"Error Crossref: {e}", file=sys.stderr)

    def _tokenize(self, text):
        """Normaliza e tokeniza o texto: lowercase, remove pontuação e split."""
        if not text: return set()
        # Remove pontuação e converte para lowercase
        clean_text = re.sub(r'[^\w\s]', ' ', text.lower())
        return set(clean_text.split())

    def rank_and_filter(self, query):
        query_tokens = self._tokenize(query)
        query_lower = query.lower().strip()

        filtered_results = []
        for item in self.results:
            score = 0
            title = (item.get('title') or '').lower().strip()
            abstract = (item.get('abstract') or '').lower().strip()

            title_tokens = self._tokenize(title)
            abstract_tokens = self._tokenize(abstract)

            # --- EXACT MODE LOGIC ---
            if self.exact_mode:
                # P0: Exact phrase match no título (Alta prioridade)
                if query_lower in title:
                    score += 200

                # P1: Token Overlap Ratio (Evita substring matching parcial como 'ops' em 'organophosphorus')
                intersection = query_tokens.intersection(title_tokens)
                overlap_ratio = len(intersection) / len(query_tokens) if query_tokens else 0

                # Hard Filtering: Se não houver overlap de tokens reais, score é 0
                if overlap_ratio < 0.5 and query_lower not in title:
                    score = 0
                else:
                    score += overlap_ratio * 100

                # P2: Field Boosting (Título tem muito mais peso que resumo no modo EXACT)
                abstract_intersection = query_tokens.intersection(abstract_tokens)
                abstract_ratio = len(abstract_intersection) / len(query_tokens) if query_tokens else 0
                score += abstract_ratio * 20 # Peso menor para o resumo

            # --- CONTEXT MODE LOGIC ---
            else:
                intersection = query_tokens.intersection(title_tokens)
                score += len(intersection) * 30

                if item.get('relevance'): score += item['relevance'] * 15
                if item.get('citations'): score += min(item['citations'] / 5, 25)

                # Bônus para termos no resumo
                abstract_overlap = len(query_tokens.intersection(abstract_tokens))
                score += abstract_overlap * 10

            item['final_score'] = score
            if score > 0:
                filtered_results.append(item)

        # Sort by score e aplica limite
        filtered_results.sort(key=lambda x: x['final_score'], reverse=True)
        return filtered_results[:self.limit]

    def format_inbox(self, items, start_index=1, include_header=True):
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        mode = "EXACT" if self.exact_mode else "CONTEXT"
        header = f"# 📥 Inbox de Pesquisa: {now} (Modo: {mode})\n\n"

        body = ""
        for i, item in enumerate(items, start_index):
            author_list = item.get('authors') or []
            if isinstance(author_list, str):
                author_list = [author_list]
            authors = ", ".join(author_list[:3]) + ("..." if len(author_list) > 3 else "")
            year = item.get('year') or "N/A"
            doi = item.get('doi')
            link = f"https://doi.org/{doi}" if doi else "[LINK NÃO ENCONTRADO]"

            body += f"{i}. **[{year}] {item['title']}**\n"
            body += f"  - *Adicionado em:* {now} (Modo: {mode})\n"
            body += f"  - *Autores:* {authors}\n"
            body += f"  - *Fonte:* {item.get('venue') or 'N/A'}\n"

            abstract = item.get('abstract')
            if abstract:
                abstract = abstract.replace('\n', ' ')
                if len(abstract) > 300:
                    abstract = abstract[:300] + "..."
                body += f"  - *Resumo Rápido:* {abstract}\n"

            body += f"  - *Link/DOI:* {link}\n\n"

        return (header if include_header else "") + body

    def write_to_inbox(self, items, path=INBOX_PATH, dry_run=False):
        path = project_path(path)
        existing_dois = set()
        existing_titles = set()
        existing_content = ""
        max_index = 0

        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                existing_content = f.read()
                # Extrair DOIs e títulos existentes
                existing_dois.update(
                    normalize_doi(value)
                    for value in re.findall(r'https://doi.org/([^\s\)]+)', existing_content)
                )
                existing_titles.update([self._normalize_title(t) for t in re.findall(r'\d+\. \*\*\[\d+\] (.*?)\*\*', existing_content)])

                # Encontrar o maior índice numérico atual
                indices = [int(n) for n in re.findall(r'^(\d+)\.', existing_content, re.MULTILINE)]
                if indices:
                    max_index = max(indices)

        # Filtrar itens que já existem no arquivo
        new_items = []
        for it in items:
            normalized_title = self._normalize_title(it.get('title', ''))
            doi = normalize_doi(it.get('doi'))
            if doi in existing_dois or normalized_title in existing_titles:
                continue
            new_items.append(it)

        if not new_items:
            print("[i] Nenhum item novo para adicionar (todos já existem no inbox).")
            return 0

        # Gerar relatório começando do max_index + 1
        new_report = self.format_inbox(
            new_items,
            start_index=max_index + 1,
            include_header=not bool(existing_content.strip()),
        )

        if dry_run:
            print(new_report, end="")
            return len(new_items)

        content = existing_content.rstrip() + "\n\n" + new_report if existing_content else new_report
        atomic_write_text(path, content)
        return len(new_items)

if __name__ == "__main__":
    import textwrap
    parser = argparse.ArgumentParser()
    parser.add_argument("query")
    parser.add_argument("--exact", action="store_true")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--dry-run", action="store_true", help="Exibe resultados sem alterar o inbox")
    args = parser.parse_args()

    engine = AcademicRetrieval(query=args.query, exact_mode=args.exact, limit=args.limit)
    engine.search_openalex(args.query)
    engine.search_semantic_scholar(args.query)
    engine.search_crossref(args.query)

    ranked = engine.rank_and_filter(args.query)
    engine.write_to_inbox(ranked, dry_run=args.dry_run)

    print(f"Found {len(ranked)} papers. Results persisted in workspace/inbox_pesquisa.md")
