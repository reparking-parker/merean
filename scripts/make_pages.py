"""Render every page of every local PDF to a WebP image for the page-image reader.

Run on the machine that has the PDFs (config.BOOKS):

    pip install pypdfium2 pillow
    python scripts/make_pages.py          # renders into config.PAGES, skips pages already done
    python scripts/upload_pages.py        # uploads to R2 under pages/<grade>/<slug>/<n>.webp
    python scripts/build_site.py

Pages are WIDTH px wide (a 360 CSS px phone screen at 2x), WebP QUALITY,
about 60 KB a page. Writes data/page_sizes.json: {"grade/slug": "WxH*count,..."}
with the pixel size of every page, run-length encoded, so the reader can
reserve each page's space before its image loads.
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

import pypdfium2 as pdfium  # noqa: E402

WIDTH = 720
QUALITY = 50


def encode_sizes(sizes):
    runs = []
    for s in sizes:
        if runs and runs[-1][0] == s:
            runs[-1][1] += 1
        else:
            runs.append([s, 1])
    return ','.join(f'{w}x{h}' + (f'*{n}' if n > 1 else '') for (w, h), n in runs)


def render_book(key):
    grade, slug = key.split('/')
    pdf = os.path.join(config.BOOKS, grade, slug + '.pdf')
    out_dir = os.path.join(config.PAGES, grade, slug)
    os.makedirs(out_dir, exist_ok=True)
    doc = pdfium.PdfDocument(pdf)
    sizes, made = [], 0
    try:
        for i in range(len(doc)):
            page = doc[i]
            w, h = page.get_size()
            scale = WIDTH / w
            size = (WIDTH, round(h * scale))
            out = os.path.join(out_dir, f'{i + 1}.webp')
            if not os.path.exists(out):
                img = page.render(scale=scale).to_pil().convert('RGB')
                if img.size != size:
                    img = img.resize(size)
                img.save(out + '.part', 'WEBP', quality=QUALITY, method=4)
                os.replace(out + '.part', out)
                made += 1
            page.close()
            sizes.append(size)
    finally:
        doc.close()
    return key, sizes, made


def main():
    catalog = json.load(open(os.path.join(config.DATA, 'catalog.json'), encoding='utf8'))
    sizes_path = os.path.join(config.DATA, 'page_sizes.json')
    try:
        all_sizes = json.load(open(sizes_path, encoding='utf8'))
    except (OSError, ValueError):
        all_sizes = {}
    keys = [f"{b['grade']}/{b['slug']}" for b in catalog
            if os.path.exists(os.path.join(config.BOOKS, b['grade'], b['slug'] + '.pdf'))]
    print(f'{len(keys)} books with a local PDF of {len(catalog)}', flush=True)
    total = 0
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2))) as ex:
        for n, (key, sizes, made) in enumerate(ex.map(render_book, keys), 1):
            all_sizes[key] = encode_sizes(sizes)
            total += made
            print(f'[{n}/{len(keys)}] {key}: {len(sizes)} pages, {made} rendered', flush=True)
    with open(sizes_path, 'w', encoding='utf8') as f:
        json.dump(dict(sorted(all_sizes.items())), f, ensure_ascii=False, indent=0)
        f.write('\n')
    print(f'done: {total} pages rendered')


if __name__ == '__main__':
    main()
