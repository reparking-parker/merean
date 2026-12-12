"""Sanity check: every catalog entry has a merged PDF with matching pages."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

import pikepdf  # noqa: E402

fails = []
catalog = json.load(open(os.path.join(config.DATA, 'catalog.json'), encoding='utf8'))

for book in catalog:
    path = os.path.join(config.BOOKS, book['grade'], book['slug'] + '.pdf')
    if not os.path.exists(path):
        fails.append(f'missing {book["grade"]}/{book["slug"]}')
        continue
    try:
        with pikepdf.open(path) as doc:
            if doc.is_encrypted:
                fails.append(f'encrypted {book["grade"]}/{book["slug"]}')
            if len(doc.pages) < book['pages']:
                fails.append(f'short {book["grade"]}/{book["slug"]} {len(doc.pages)}<{book["pages"]}')
    except Exception as exc:
        fails.append(f'unreadable {book["grade"]}/{book["slug"]} {exc}')

for name in ('index.html', 'about/index.html', 'sitemap.xml', '404.html'):
    if not os.path.exists(os.path.join(config.SITE, name)):
        fails.append(f'missing site/{name}')

total = 0
for dp, _, fs in os.walk(config.BOOKS):
    total += sum(os.path.getsize(os.path.join(dp, f)) for f in fs if f.endswith('.pdf'))

print(f'{len(catalog)} books, {total / 1e9:.2f} GB, {len(fails)} failures')
for f in fails[:30]:
    print('FAIL', f)
sys.exit(1 if fails else 0)
