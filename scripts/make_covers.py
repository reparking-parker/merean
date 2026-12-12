"""Pick a cover-like page from the start of every local PDF and save it as WebP.

Run on the machine that has the PDFs (config.BOOKS), then rebuild:

    pip install pypdfium2 pillow numpy
    python scripts/make_covers.py            # add --sheet covers.png for a review sheet
    python scripts/build_site.py

Most of these PDFs have no printed cover: school books open on lesson 1 and
the general books on a plain title page. So the first PAGES pages are scored
and a page is used only if it looks like a cover: one large picture or colour
area, little body text. Books with no such page get no entry in
data/covers.json, and the site keeps its drawn cover for them.

Writes site/assets/covers/<grade>/<slug>.webp (about 10-20 KB each) and
data/covers.json ({"grade/slug": [width, height]}). Books that already have a
cover (e.g. from scripts/fetch_covers.py) are left alone unless you pass
--force; with --force, covers of books that no longer pass are removed.
Books whose PDF is not present keep their entry.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

import numpy as np  # noqa: E402
import pypdfium2 as pdfium  # noqa: E402

WIDTH = 240      # px; shown at 60-120 CSS px, so this covers 2x screens
QUALITY = 55     # WebP quality; covers stay readable and small
PAGES = 8        # how many leading pages to consider
PROBE = 160      # px width used for scoring
BLOCK = 8        # px; pages are scored on a grid of BLOCK x BLOCK cells

# a page passes when all three hold (tuned by eye over all 394 books)
MAX_TEXT = 0.20      # share of cells that look like lines of text
MIN_PICTURE = 0.15   # largest connected picture region, share of the page
MIN_SCORE = 0.05     # 3 x colour share + solid share - 0.6 x text share

# reviewed by eye: pass the numbers but are lesson pages, not covers
SKIP = {
    'grade-1/science-books', 'grade-4/health-education-books-new',
    'grade-5/health-education-books-new', 'grade-7/physics-book',
    'grade-11/health-education-books-new',
}


def largest_region(mask):
    """Size of the largest 4-connected region of True cells."""
    seen = np.zeros_like(mask, dtype=bool)
    h, w = mask.shape
    best = 0
    for y0, x0 in zip(*np.nonzero(mask)):
        if seen[y0, x0]:
            continue
        seen[y0, x0] = True
        stack, size = [(y0, x0)], 0
        while stack:
            y, x = stack.pop()
            size += 1
            for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        best = max(best, size)
    return best / mask.size


def page_score(page):
    """(score, passes) for one PDF page."""
    w, _ = page.get_size()
    rgb = np.asarray(page.render(scale=PROBE / w).to_pil().convert('RGB')).astype(np.float32) / 255
    hi, lo = rgb.max(2), rgb.min(2)
    colour = float(((hi - lo > 0.15) & ((hi - lo) / np.maximum(hi, 1e-3) > 0.3)).mean())
    ink = rgb.mean(2) < 0.85
    gh, gw = ink.shape[0] // BLOCK, ink.shape[1] // BLOCK
    cells = ink[:gh * BLOCK, :gw * BLOCK].reshape(gh, BLOCK, gw, BLOCK).mean((1, 3))
    solid = float((cells > 0.6).mean())
    text = float(((cells > 0.04) & (cells < 0.45)).mean())
    score = 3 * colour + solid - 0.6 * text
    ok = text < MAX_TEXT and score >= MIN_SCORE and largest_region(cells > 0.35) >= MIN_PICTURE
    return score, ok


def pick_page(doc):
    """Index of the most cover-like page among the first PAGES, or None."""
    best = None
    for i in range(min(PAGES, len(doc))):
        score, ok = page_score(doc[i])
        if ok and (best is None or score > best[0]):
            best = (score, i)
    return best and best[1]


def main():
    out_root = os.path.join(config.SITE, 'assets', 'covers')
    manifest_path = os.path.join(config.DATA, 'covers.json')
    try:
        manifest = json.load(open(manifest_path, encoding='utf8'))
    except (OSError, ValueError):
        manifest = {}
    sheet_path = sys.argv[sys.argv.index('--sheet') + 1] if '--sheet' in sys.argv else None

    catalog = json.load(open(os.path.join(config.DATA, 'catalog.json'), encoding='utf8'))
    force = '--force' in sys.argv
    made = kept = none = missing = failed = 0
    chosen = []
    for book in catalog:
        key = f"{book['grade']}/{book['slug']}"
        pdf = os.path.join(config.BOOKS, book['grade'], book['slug'] + '.pdf')
        out = os.path.join(out_root, book['grade'], book['slug'] + '.webp')
        if not os.path.exists(pdf):
            missing += 1
            continue
        if not force and key in manifest and os.path.exists(out):
            kept += 1
            continue
        try:
            doc = pdfium.PdfDocument(pdf)
            index = None if key in SKIP else pick_page(doc)
            if index is None:
                manifest.pop(key, None)
                if os.path.exists(out):
                    os.remove(out)
                none += 1
                doc.close()
                continue
            page = doc[index]
            w, _ = page.get_size()
            img = page.render(scale=WIDTH / w).to_pil().convert('RGB')
            doc.close()
            os.makedirs(os.path.dirname(out), exist_ok=True)
            img.save(out, 'WEBP', quality=QUALITY, method=6)
            manifest[key] = [img.width, img.height]
            chosen.append((key, index + 1, img))
            made += 1
        except Exception as exc:  # one bad PDF should not stop the rest
            print('FAIL', key, exc)
            failed += 1

    with open(manifest_path, 'w', encoding='utf8') as f:
        json.dump(dict(sorted(manifest.items())), f, ensure_ascii=False, indent=0)
        f.write('\n')
    total = sum(os.path.getsize(os.path.join(out_root, k + '.webp')) for k in manifest
                if os.path.exists(os.path.join(out_root, k + '.webp')))
    print(f'{made} covers, {kept} kept, {none} use the drawn cover, {missing} PDFs missing, {failed} failed, '
          f'{len(manifest)} in manifest, {total / 1e6:.2f} MB')

    if sheet_path and chosen:
        from PIL import Image, ImageDraw
        cols, cw, ch = 6, 240, 360
        sheet = Image.new('RGB', (cols * cw, -(-len(chosen) // cols) * (ch + 16)), 'white')
        draw = ImageDraw.Draw(sheet)
        for n, (key, page_no, img) in enumerate(chosen):
            x, y = (n % cols) * cw, (n // cols) * (ch + 16)
            sheet.paste(img.crop((0, 0, cw, min(ch, img.height))), (x, y))
            draw.text((x + 2, y + ch + 2), f'{key.split("/")[1][:34]} p{page_no}', fill='black')
        sheet.save(sheet_path)
        print('sheet', sheet_path)


if __name__ == '__main__':
    main()
