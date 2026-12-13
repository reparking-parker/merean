"""Harvest the source API and write data/catalog.json."""
import html
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

import requests  # noqa: E402


def text(value):
    if not value:
        return ''
    value = re.sub(r'<br\s*/?>', ' ', value)
    value = re.sub(r'<[^>]+>', '', value)
    value = html.unescape(value).replace('\u200b', '')
    value = value.replace('ភាសារខ្មែរ', 'ភាសាខ្មែរ')  # source site misspells Khmer
    return re.sub(r'\s+', ' ', value).strip()


def kind_of(lesson_urls):
    segs = []
    for url in lesson_urls:
        m = re.search(r'/kh/[^/]+/[^/]+/([^/]+)/', url)
        segs.append(m.group(1) if m else '')
    if segs and sum(s.startswith('answer') for s in segs) * 2 > len(segs):
        return 'answer'
    return 'book'


def edition_of(slug):
    if slug.endswith('-new'):
        return 'ថ្មី'
    return ''


def main():
    os.makedirs(config.DATA, exist_ok=True)
    raw_path = os.path.join(config.DATA, 'programs.json')
    if os.path.exists(raw_path) and '--refetch' not in sys.argv:
        programs = json.load(open(raw_path, encoding='utf8'))
        print('using cached programs.json')
    else:
        r = requests.get(config.API, headers={'User-Agent': config.UA}, timeout=180)
        r.raise_for_status()
        programs = r.json()
        json.dump(programs, open(raw_path, 'w', encoding='utf8'), ensure_ascii=False)

    catalog = []
    for program in programs:
        grade = 'general' if program['slug'] == 'general-books' else program['slug']
        for cat in program['categories']:
            if not cat.get('is_visible', True):
                continue
            lessons = [l for l in cat['lessons'] if l.get('is_visible', True)]
            urls = [l.get('pdf_object_key') or l.get('web_url') or '' for l in lessons]
            urls = [u for u in urls if u]
            general_url = cat.get('url') or ''

            if not urls and not general_url:
                continue

            toc = []
            if urls:
                kind = kind_of(urls)
                seen = set()
                for lesson, url in zip([l for l in lessons if (l.get('pdf_object_key') or l.get('web_url'))], urls):
                    if url in seen:
                        continue
                    seen.add(url)
                    i = len(toc) + 1
                    toc.append({'title': text(lesson.get('title_km') or lesson.get('title_en')) or f'ទំព័រ {i}',
                                'page': i, 'url': url})
            else:
                kind = 'book'
                for lesson in lessons:
                    if not lesson.get('page'):
                        continue
                    toc.append({'title': text(lesson.get('title_km') or lesson.get('title_en')) or f'ទំព័រ {lesson["page"]}',
                                'page': int(lesson['page']), 'url': ''})

            catalog.append({
                'grade': grade,
                'slug': cat['slug'],
                'kind': kind,
                'subject': re.sub(r'^សៀវភៅ\s*', '', text(cat.get('subject')) or text(cat.get('title_km'))),
                'title': re.sub(r'^សៀវភៅ\s*', '', text(cat.get('title_km')) or text(cat.get('title_en')) or cat['slug']),
                'title_en': text(cat.get('title_en')),
                'edition': edition_of(cat['slug']),
                'sort': cat.get('sort_order', 0),
                'price': text(cat.get('book_price')),
                'size_mb': cat.get('book_size'),
                'general_url': general_url,
                'toc': toc,
                'pages': len(toc),
            })

    catalog = [b for b in catalog if b['pages']]
    catalog.sort(key=lambda b: (b['grade'], b['sort'], b['slug']))
    json.dump(catalog, open(os.path.join(config.DATA, 'catalog.json'), 'w', encoding='utf8'),
              ensure_ascii=False, indent=1)
    print('catalog', len(catalog), 'books', sum(b['pages'] for b in catalog), 'pages')


if __name__ == '__main__':
    main()
