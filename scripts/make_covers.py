"""Render page 1 of every local PDF as a small WebP cover for the site.

Run on the machine that has the PDFs (config.BOOKS), then rebuild:

    pip install pypdfium2 pillow
    python scripts/make_covers.py
    python scripts/build_site.py

Writes site/assets/covers/<grade>/<slug>.webp (about 10-20 KB each) and
data/covers.json ({"grade/slug": [width, height]}). build_site.py uses a real
cover wherever the manifest has one and draws a flat cover everywhere else.
Existing covers are skipped; pass --force to redo them.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

import pypdfium2 as pdfium  # noqa: E402

WIDTH = 240      # px; shown at 60-120 CSS px, so this covers 2x screens
QUALITY = 55     # WebP quality; covers stay readable and small

force = '--force' in sys.argv
out_root = os.path.join(config.SITE, 'assets', 'covers')
manifest_path = os.path.join(config.DATA, 'covers.json')
try:
    manifest = json.load(open(manifest_path, encoding='utf8'))
except (OSError, ValueError):
    manifest = {}

catalog = json.load(open(os.path.join(config.DATA, 'catalog.json'), encoding='utf8'))
made = skipped = missing = failed = 0
total_bytes = 0
for book in catalog:
    key = f"{book['grade']}/{book['slug']}"
    pdf = os.path.join(config.BOOKS, book['grade'], book['slug'] + '.pdf')
    out = os.path.join(out_root, book['grade'], book['slug'] + '.webp')
    if not os.path.exists(pdf):
        missing += 1
        continue
    if not force and key in manifest and os.path.exists(out):
        skipped += 1
        total_bytes += os.path.getsize(out)
        continue
    try:
        doc = pdfium.PdfDocument(pdf)
        page = doc[0]
        w, _ = page.get_size()
        img = page.render(scale=WIDTH / w).to_pil().convert('RGB')
        doc.close()
        os.makedirs(os.path.dirname(out), exist_ok=True)
        img.save(out, 'WEBP', quality=QUALITY, method=6)
        manifest[key] = [img.width, img.height]
        total_bytes += os.path.getsize(out)
        made += 1
    except Exception as exc:  # one bad PDF should not stop the rest
        print('FAIL', key, exc)
        failed += 1

with open(manifest_path, 'w', encoding='utf8') as f:
    json.dump(dict(sorted(manifest.items())), f, ensure_ascii=False, indent=0)
    f.write('\n')
print(f'{made} made, {skipped} kept, {missing} PDFs missing, {failed} failed, '
      f'{len(manifest)} covers, {total_bytes / 1e6:.1f} MB')
