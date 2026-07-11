#!/usr/bin/env python3
"""CLI helper para o agente 'buscador'.

Comportamento:
- Usa `discovery_engine.search_crossref` como fonte primária.
- Consulta Semantic Scholar como enriquecimento.
- Opcionalmente usa `scholarly` (se instalado e autorizado) para ampliar buscas no Google Scholar.
- Escreve resultados consolidados em `workspace/inbox_pesquisa.md` no formato de checklist.

Uso:
python .agent/skills/buscador/scripts/buscador_cli.py --query "product operations" --mode theme --limit 20 --allow-scholar no
"""
import argparse
import json
import os
import re
import sys
import textwrap
from datetime import datetime

try:
    from .discovery_engine import search_crossref
except Exception:
    # se executado como script fora do pacote, tente o import direto
    from discovery_engine import search_crossref

import requests
from pathlib import Path

try:
    from common import INBOX_PATH, append_text, normalize_doi, normalize_title, project_path
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from common import INBOX_PATH, append_text, normalize_doi, normalize_title, project_path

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
    doi = normalize_doi(item.get('doi')) or item.get('url') or ''
    link = doi if doi else '[LINK NÃO ENCONTRADO - BUSCA MANUAL]'

    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    # tornar resumo curto
    resumo = textwrap.shorten(abstract.replace('\n', ' '), width=400, placeholder='...')

    lines = []
    lines.append(f"- [ ] **[{year}] {title}**")
    lines.append(f"  - *Adicionado em:* {now}")
    lines.append(f"  - *Autores:* {authors_str}")
    lines.append(f"  - *Fonte:* {venue}")
    lines.append(f"  - *Resumo Rápido:* {resumo}")
    lines.append(f"  - *Link/DOI:* {link}")
    return '\n'.join(lines)

def write_inbox(items, path=INBOX_PATH, dry_run=False):
    path = project_path(path)
    existing = ''
    if path.exists():
        with path.open('r', encoding='utf-8') as f:
            existing = f.read()

    existing_dois = {
        normalize_doi(value)
        for value in re.findall(r'https://doi.org/([^\s\)]+)', existing)
    }
    existing_titles = {
        normalize_title(value)
        for value in re.findall(r'(?:^\d+\.|^- \[[ x]\]) \*\*\[[^\]]*\] (.*?)\*\*', existing, re.MULTILINE)
    }
    filtered = []
    for item in items:
        doi = normalize_doi(item.get('doi'))
        title = normalize_title(item.get('title'))
        if (doi and doi in existing_dois) or (title and title in existing_titles):
            continue
        filtered.append(item)

    if not filtered:
        print('[i] Nenhum item novo para adicionar ao inbox.')
        return 0

    content = ''.join(to_checklist_item(item) + "\n\n" for item in filtered)
    if dry_run:
        print(content, end='')
        return len(filtered)

    separator = "\n\n" if existing and not existing.endswith("\n\n") else ""
    append_text(path, separator + content)
    return len(filtered)

def dedupe_by_doi_title(items):
    seen = set()
    out = []
    for it in items:
        doi = normalize_doi(it.get('doi'))
        title = normalize_title(it.get('title'))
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
        path = project_path(path)
        if path.exists():
            with path.open('r', encoding='utf-8') as f:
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
    parser.add_argument('--dry-run', action='store_true', help='Exibe resultados sem alterar o inbox')
    args = parser.parse_args()

    q = args.query.strip()
    items = []

    # 1) CrossRef (discovery_engine). A busca web do workspace permanece a
    # cargo do agente Antigravity/Codex, sem dependência de um CLI específico.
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
    written = write_inbox(items, dry_run=args.dry_run)
    prefix = "[dry-run]" if args.dry_run else "[+]"
    print(f"{prefix} Processados {written} itens em workspace/inbox_pesquisa.md")

if __name__ == '__main__':
    main()
