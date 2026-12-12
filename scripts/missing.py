import json
import os
import sys

sys.path.insert(0, 'scripts')
import config

catalog = json.load(open('data/catalog.json', encoding='utf8'))
rows = []
for book in catalog:
    d = os.path.join(config.RAW, book['grade'], book['slug'])
    if book['general_url']:
        need = [os.path.join(d, '0000.pdf')]
    else:
        need = [os.path.join(d, f"{item['page']:04d}.pdf") for item in book['toc']]
    miss = sum(1 for p in need if not os.path.exists(p))
    if miss:
        rows.append((miss, book['pages'], book['grade'], book['slug']))

rows.sort(reverse=True)
print('books affected', len(rows), 'missing files', sum(r[0] for r in rows))
print('fully missing books', sum(1 for r in rows if r[0] == r[1]))
for r in rows:
    print(r[0], 'of', r[1], r[2], r[3])
