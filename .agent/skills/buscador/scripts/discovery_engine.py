import requests
import sys
import json
import re
from pathlib import Path

try:
    from common import normalize_doi
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from common import normalize_doi

def search_crossref(query_phrase, limit=15):
    url = "https://api.crossref.org/works"
    # Usamos query.bibliographic para busca ampla, mas filtraremos rigorosamente depois
    params = {
        "query.bibliographic": query_phrase,
        "rows": 50, # Buscamos mais para filtrar e sobrar o limite
        "filter": "from-pub-date:2020",
        "select": "title,author,DOI,container-title,published-print,abstract,publisher"
    }
    try:
        response = requests.get(url, params=params, timeout=15)
        if response.status_code == 200:
            items = response.json().get('message', {}).get('items', [])
            results = []

            # Normalizar a frase de busca para o filtro
            search_term = query_phrase.lower()

            for item in items:
                title = item.get('title', [''])[0]
                abstract = item.get('abstract', '')
                clean_abstract = re.sub('<[^<]+?>', '', abstract) if abstract else ""

                # FILTRO ESTREITO: A frase deve estar no título OU no abstract
                if search_term in title.lower() or search_term in clean_abstract.lower():
                    results.append({
                        "title": title,
                        "year": item.get('published-print', {}).get('date-parts', [[None]])[0][0],
                        "authors": [f"{a.get('family', '')}, {a.get('given', '')}" for a in item.get('author', [])],
                        "venue": item.get('container-title', [''])[0],
                        "doi": normalize_doi(item.get('DOI', '')),
                        "abstract": clean_abstract,
                        "publisher": item.get('publisher', '')
                    })

                if len(results) >= limit:
                    break
            return results
        else:
            return []
    except Exception as e:
        return []

if __name__ == "__main__":
    import re
    # Se o usuário passar "Product Operations", buscamos exatamente isso
    query = " ".join(sys.argv[1:])
    results = search_crossref(query)
    print(json.dumps(results, indent=2))
