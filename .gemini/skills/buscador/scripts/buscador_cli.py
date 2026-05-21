#!/usr/bin/env python3
"""CLI helper para o agente 'buscador'.

Comportamento:
- Usa `discovery_engine.search_crossref` como fonte primária.
- Consulta Semantic Scholar como enriquecimento.
- Opcionalmente usa `scholarly` (se instalado e autorizado) para ampliar buscas no Google Scholar.
- Escreve resultados consolidados em `workspace/inbox_pesquisa.md` no formato de checklist.

Uso:
python .gemini/scripts/buscador_cli.py --query "product operations" --mode theme --limit 20 --allow-scholar no
"""
import argparse
import json
import os
import sys
import textwrap
from datetime import datetime

try:
    from .discovery_engine import search_crossref
except Exception:
    # se executado como script fora do pacote, tente o import direto
    from discovery_engine import search_crossref

import requests
import subprocess

def semantic_scholar_lookup(doi):
    if not doi:
        return None
    url = f"https://api.semanticscholar.org/graph/v1/paper/DOI:{doi}"
    params = {'fields': 'title,authors,year,abstract,venue,externalIds'}
    try:
        r = requests.get(url, params=params, timeout=8)
        if r.status_code == 200:
            return r.json()
    except Exception:
        return None
    return None

def scholar_search(query, limit=10):
    try:
        from scholarly import scholarly
    except Exception:
        return []
    results = []
    try:
        gen = scholarly.search_pubs(query)
        for i, pub in enumerate(gen):
            if i >= limit:
                break
            try:
                bib = pub.get('bib', {})
                results.append({
                    'title': bib.get('title', ''),
                    'authors': bib.get('author', ''),
                    'year': bib.get('pub_year', ''),
                    'venue': bib.get('venue', ''),
                    'doi': bib.get('doi', ''),
                    'abstract': bib.get('abstract', '')
                })
            except Exception:
                continue
    except Exception:
        return []
    return results

def gemini_web_search(query, limit=10):
    """Tenta usar o CLI `gemini web-search --engine google_web_search` quando disponível.
    Retorna lista de itens (dicionários) ou [] em caso de falha.
    """
    cmd = ['gemini', 'web-search', '--engine', 'google_web_search', '--query', query, '--limit', str(limit)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        out = proc.stdout.strip()
        if not out:
            return []
        # Tentar interpretar como JSON
        try:
            data = json.loads(out)
            # Espera-se que seja uma lista de resultados
            if isinstance(data, list):
                return data
            # Se for um object com campo 'results'
            if isinstance(data, dict) and 'results' in data:
                return data['results']
        except Exception:
            # Não JSON — encapsular saída bruta como um único item
            return [{
                'title': query,
                'authors': '',
                'year': '',
                'venue': 'google_web_search',
                'doi': '',
                'abstract': out,
                'url': ''
            }]
    except Exception:
        return []
    return []

def to_checklist_item(item):
    year = item.get('year') or ''
    title = item.get('title') or 'Sem título'
    authors = item.get('authors')
    if isinstance(authors, list):
        authors_str = ', '.join(authors)
    else:
        authors_str = str(authors or '')
    venue = item.get('venue') or ''
    abstract = item.get('abstract') or ''
    doi = item.get('doi') or item.get('url') or ''
    link = doi if doi else '[LINK NÃO ENCONTRADO - BUSCA MANUAL]'

    # tornar resumo curto
    resumo = textwrap.shorten(abstract.replace('\n', ' '), width=400, placeholder='...')

    lines = []
    lines.append(f"- [ ] **[{year}] {title}**")
    lines.append(f"  - *Autores:* {authors_str}")
    lines.append(f"  - *Fonte:* {venue}")
    lines.append(f"  - *Resumo Rápido:* {resumo}")
    lines.append(f"  - *Link/DOI:* {link}")
    return '\n'.join(lines)

def write_inbox(items, path='workspace/inbox_pesquisa.md'):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    header = f"# Inbox de Pesquisa — gerado em {datetime.utcnow().isoformat()}Z\n\n"
    existing = ''
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            existing = f.read()

    with open(path, 'w', encoding='utf-8') as f:
        f.write(header)
        for it in items:
            f.write(to_checklist_item(it) + "\n\n")
        # preserve previous content after a separator
        if existing:
            f.write("---\n\n")
            f.write(existing)

def dedupe_by_doi_title(items):
    seen = set()
    out = []
    for it in items:
        doi = (it.get('doi') or '').lower()
        title = (it.get('title') or '').strip().lower()
        key = doi if doi else title
        if not key:
            key = json.dumps(it, sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out

def load_context_filters(path='workspace/contexto_pesquisa.md'):
    filters = {'min_year': 2022, 'languages': ['pt','en'], 'exclude_grey': True}
    try:
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                txt = f.read()
            # procura por padrão de ano: "Apenas artigos de 2022"
            import re
            m = re.search(r'Apenas artigos de\s*(\d{4})', txt)
            if m:
                filters['min_year'] = int(m.group(1))
            # idiomas listados
            if 'Português' in txt or 'Português' in txt.capitalize():
                filters['languages'] = ['pt','en']
    except Exception:
        pass
    return filters

def is_academic(item):
    """Heurística simples para excluir literatura cinzenta: exige DOI ou publisher/venue conhecido.
    Retorna True se parece acadêmico, False se for provavelmente literatura cinzenta.
    """
    doi = (item.get('doi') or '')
    venue = (item.get('venue') or '') or (item.get('publisher') or '')
    url = (item.get('url') or '')
    if doi:
        return True
    known_domains = ['doi.org','arxiv.org','ieee','acm.org','springer','sciencedirect','nature','tandfonline','jstor']
    for d in known_domains:
        if d in url.lower() or d in venue.lower():
            return True
    # sem DOI e sem domínio conhecido -> provavelmente cinzenta
    return False

def contains_keyword(item, keyword):
    if not keyword:
        return False
    k = keyword.lower()
    title = (item.get('title') or '').lower()
    abstract = (item.get('abstract') or '').lower()
    return k in title or k in abstract

def apply_context_filters(items, mode, keyword, context_path='workspace/contexto_pesquisa.md'):
    cfg = load_context_filters(context_path)
    out = []
    for it in items:
        # Ano
        year = None
        try:
            year = int(it.get('year') or 0)
        except Exception:
            year = 0
        if year and year < cfg.get('min_year', 2022):
            continue

        # Excluir literatura cinzenta
        if cfg.get('exclude_grey', True) and not is_academic(it):
            continue

        # Modo keyword: exigir presença da palavra-chave no título ou resumo
        if mode == 'keyword':
            if not contains_keyword(it, keyword):
                continue
        else:
            # modo theme: se não contiver a keyword, marcar como relacionado
            if keyword and not contains_keyword(it, keyword):
                it['related_no_keyword'] = True

        out.append(it)
    return out

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--query', required=True)
    parser.add_argument('--mode', choices=['keyword','theme'], default='keyword')
    parser.add_argument('--limit', type=int, default=15)
    parser.add_argument('--allow-scholar', choices=['yes','no'], default='no')
    args = parser.parse_args()

    q = args.query.strip()
    items = []

    # 1) Gemini native web search (google_web_search) — obrigatório quando disponível
    try:
        gw = gemini_web_search(q, limit=args.limit)
        if gw:
            items.extend(gw)
            print(f"[+] google_web_search: {len(gw)} resultados")
        else:
            print("[i] google_web_search não retornou resultados ou não disponível; fallback para CrossRef")
    except Exception as e:
        print(f"[!] Erro google_web_search: {e}")

    # 2) CrossRef (discovery_engine)
    try:
        items_cr = search_crossref(q, limit=args.limit)
        items.extend(items_cr)
        print(f"[+] CrossRef: {len(items_cr)} resultados")
    except Exception as e:
        print(f"[!] Erro CrossRef: {e}")

    # 2) Enriquecimento Semantic Scholar por DOI quando disponível
    enriched = []
    for it in items:
        doi = it.get('doi')
        if doi:
            ss = semantic_scholar_lookup(doi)
            if ss:
                # merge campos se vazios
                if not it.get('abstract') and ss.get('abstract'):
                    it['abstract'] = ss.get('abstract')
                if not it.get('authors') and ss.get('authors'):
                    authors = []
                    for a in ss.get('authors', []):
                        name = a.get('name') or ''
                        authors.append(name)
                    it['authors'] = authors
        enriched.append(it)
    items = enriched

    # 3) Google Scholar (opcional)
    if args.allow_scholar == 'yes':
        try:
            scholar_items = scholar_search(q, limit=args.limit)
            print(f"[+] Scholar: {len(scholar_items)} resultados")
            items.extend(scholar_items)
        except Exception as e:
            print(f"[!] Erro Scholar: {e}")

    # 4) Aplicar filtros do contexto e regras de modo (keyword vs theme)
    items = apply_context_filters(items, mode=args.mode, keyword=q)

    # 5) Dedup e limitar
    items = dedupe_by_doi_title(items)
    items = items[:args.limit]

    # 6) Se modo theme e item marcado como related_no_keyword, anexe nota no título
    for it in items:
        if it.get('related_no_keyword'):
            it['title'] = f"{it.get('title','Sem título')} (RELACIONADO - SEM PALAVRA-CHAVE)"

    # 7) Export to inbox
    write_inbox(items)
    print(f"[+] Escritos {len(items)} itens em workspace/inbox_pesquisa.md")

if __name__ == '__main__':
    main()
