"""Drop books whose source pages are gone; trim single missing pages."""
import json
import os
import sys

sys.path.insert(0, 'scripts')
import config

catalog = json.load(open('data/catalog.json', encoding='utf8'))
kept, dropped, trimmed = [], [], []

for book in catalog:
    d = os.path.join(config.RAW, book['grade'], book['slug'])
    if book['general_url']:
        if not os.path.exists(os.path.join(d, '0000.pdf')):
            dropped.append(f"{book['grade']}/{book['slug']} (all pages 404)")
            continue
        kept.append(book)
        continue

    present = [item for item in book['toc']
               if os.path.exists(os.path.join(d, f"{item['page']:04d}.pdf"))]
    if not present:
        dropped.append(f"{book['grade']}/{book['slug']} (all pages 404)")
        continue
    if len(present) != len(book['toc']):
        trimmed.append(f"{book['grade']}/{book['slug']} {len(book['toc']) - len(present)} page(s)")
        for n, item in enumerate(present, 1):
            item['page'] = n
        book['toc'] = present
        book['pages'] = len(present)
    kept.append(book)

json.dump(kept, open(os.path.join(config.DATA, 'catalog.json'), 'w', encoding='utf8'),
          ensure_ascii=False, indent=1)
json.dump({'dropped': dropped, 'trimmed': trimmed},
          open(os.path.join(config.DATA, 'dropped.json'), 'w', encoding='utf8'),
          ensure_ascii=False, indent=1)

print(f'kept {len(kept)}, dropped {len(dropped)}, trimmed {len(trimmed)}')
for line in dropped:
    print('drop', line)
