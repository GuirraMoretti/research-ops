import os
import sys
import json
import re
import requests
import argparse
from datetime import datetime

# --- APIs Configuration ---
SEMANTIC_SCHOLAR_API = "https://api.semanticscholar.org/graph/v1/paper/search"
OPENALEX_API = "https://api.openalex.org/works"
CROSSREF_API = "https://api.crossref.org/works"

class AcademicRetrieval:
    def __init__(self, query="", exact_mode=False, limit=10):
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
        self._load_blacklist()
        self._load_context_filters()

    def _normalize_title(self, title):
        return re.sub(r'[^a-z0-9]', '', title.lower())

    def _load_blacklist(self, path="workspace/blacklist.md"):
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                for line in f:
                    item = line.strip()
                    if not item: continue
                    if re.match(r'10.\d{4,9}/', item):
                        self.blacklist_dois.add(item.lower())
                    else:
                        self.blacklist_titles.add(self._normalize_title(item))

    def _load_context_filters(self, path="workspace/contexto_pesquisa.md"):
        if not os.path.exists(path): return
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read()
            # Extrair apenas a seção de Filtros de Busca, ignorando "Notas de Direcionamento"
            tech_section = content.split("## Notas")[0] if "## Notas" in content else content
            year_match = re.search(r'Período:\s*(\d{4})', tech_section)
            if year_match:
                self.min_year = int(year_match.group(1))

    def _is_duplicate(self, item):
        doi = (item.get('doi') or '').lower()
        title = self._normalize_title(item.get('title', ''))
        
        if doi and doi in self.blacklist_dois: return True
        if title and title in self.blacklist_titles: return True
        
        if doi and doi in self.seen_dois: return True
        if title and title in self.seen_titles: return True
        return False

    def _add_result(self, item):
        if not self._is_duplicate(item):
            self.results.append(item)
            if item.get('doi'): self.seen_dois.add(item['doi'])
            if item.get('title'): self.seen_titles.add(self._normalize_title(item['title']))

    def search_openalex(self, query):
        params = {
            "search": query,
            "filter": f"from_publication_date:{self.min_year}-01-01",
            "per_page": 20,
            "select": "id,doi,title,display_name,publication_year,authorships,abstract_inverted_index,primary_location"
        }
        try:
            r = requests.get(OPENALEX_API, params=params, timeout=15)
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
                        "doi": work.get('doi', '').replace('https://doi.org/', '') if work.get('doi') else None,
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
            r = requests.get(SEMANTIC_SCHOLAR_API, params=params, timeout=15)
            if r.status_code == 200:
                data = r.json()
                for paper in data.get('data', []):
                    self._add_result({
                        "source": "SemanticScholar",
                        "title": paper.get('title'),
                        "year": paper.get('year'),
                        "authors": [a.get('name') for a in paper.get('authors', [])],
                        "venue": paper.get('venue'),
                        "doi": paper.get('externalIds', {}).get('DOI'),
                        "abstract": paper.get('abstract'),
                        "citations": paper.get('citationCount', 0),
                        "relevance": paper.get('relevanceScore', 0)
                    })
        except Exception as e:
            print(f"Error SemanticScholar: {e}", file=sys.stderr)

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

    def format_inbox(self, items, start_index=1):
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        mode = "EXACT" if self.exact_mode else "CONTEXT"
        header = f"# 📥 Inbox de Pesquisa: {now} (Modo: {mode})\n\n"
        
        body = ""
        for i, item in enumerate(items, start_index):
            authors = ", ".join(item['authors'][:3]) + ("..." if len(item['authors']) > 3 else "")
            year = item.get('year') or "N/A"
            doi = item.get('doi')
            link = f"https://doi.org/{doi}" if doi else "[LINK NÃO ENCONTRADO]"
            
            body += f"{i}. **[{year}] {item['title']}**\n"
            body += f"  - *Autores:* {authors}\n"
            body += f"  - *Fonte:* {item.get('venue') or 'N/A'}\n"
            
            abstract = item.get('abstract')
            if abstract:
                abstract = abstract.replace('\n', ' ')
                if len(abstract) > 300:
                    abstract = abstract[:300] + "..."
                body += f"  - *Resumo Rápido:* {abstract}\n"
            
            body += f"  - *Link/DOI:* {link}\n\n"
            
        return header + body

    def write_to_inbox(self, items, path="workspace/inbox_pesquisa.md"):
        existing_dois = set()
        existing_titles = set()
        existing_content = ""
        max_index = 0
        
        if os.path.exists(path):
            with open(path, "r") as f:
                existing_content = f.read()
                # Extrair DOIs e títulos existentes
                existing_dois.update(re.findall(r'https://doi.org/([^\s\)]+)', existing_content))
                existing_titles.update([self._normalize_title(t) for t in re.findall(r'\d+\. \*\*\[\d+\] (.*?)\*\*', existing_content)])
                
                # Encontrar o maior índice numérico atual
                indices = [int(n) for n in re.findall(r'^(\d+)\.', existing_content, re.MULTILINE)]
                if indices:
                    max_index = max(indices)

        # Filtrar itens que já existem no arquivo
        new_items = []
        for it in items:
            normalized_title = self._normalize_title(it.get('title', ''))
            doi = it.get('doi')
            if doi in existing_dois or normalized_title in existing_titles:
                continue
            new_items.append(it)

        if not new_items:
            print("[i] Nenhum item novo para adicionar (todos já existem no inbox).")
            return

        # Gerar relatório começando do max_index + 1
        new_report = self.format_inbox(new_items, start_index=max_index + 1)
        
        with open(path, "w") as f:
            if existing_content:
                f.write(existing_content.strip())
                f.write("\n\n---\n\n")
            f.write(new_report)

if __name__ == "__main__":
    import textwrap
    parser = argparse.ArgumentParser()
    parser.add_argument("query")
    parser.add_argument("--exact", action="store_true")
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()

    engine = AcademicRetrieval(query=args.query, exact_mode=args.exact, limit=args.limit)
    engine.search_openalex(args.query)
    engine.search_semantic_scholar(args.query)
    
    ranked = engine.rank_and_filter(args.query)
    engine.write_to_inbox(ranked)
    
    print(f"Found {len(ranked)} papers. Results persisted in workspace/inbox_pesquisa.md")
