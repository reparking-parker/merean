"""Decrypt and merge each book into one PDF with bookmarks."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

import pikepdf  # noqa: E402
from pikepdf import Pdf  # noqa: E402

FAILS = []


def pages_for(book):
    d = os.path.join(config.RAW, book['grade'], book['slug'])
    if book['general_url']:
        return [os.path.join(d, '0000.pdf')]
    out = []
    for item in book['toc']:
        p = os.path.join(d, f'{item["page"]:04d}.pdf')
        out.append(p)
    return out


def merge(book):
    paths = pages_for(book)
    missing = [p for p in paths if not os.path.exists(p) or os.path.getsize(p) == 0]
    if missing:
        FAILS.append(f'{book["grade"]}/{book["slug"]}: {len(missing)} pages missing')
        return

    dest_dir = os.path.join(config.BOOKS, book['grade'])
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, book['slug'] + '.pdf')
    tmp = dest + '.part'

    current = 0
    part_starts = []  # 0-based first page of each per-lesson file in the merged PDF
    with Pdf.new() as out:
        first = True
        for path in paths:
            with pikepdf.open(path, password=config.PDF_PASSWORD) as src:
                part_starts.append(current)
                out.pages.extend(src.pages)
                current += len(src.pages)
            if first and len(out.docinfo) == 0:
                out.docinfo['/Title'] = book['title']
                first = False

        with out.open_outline() as outline:
            for i, item in enumerate(book['toc']):
                if book['general_url']:
                    index = min(max(item['page'], 1), len(out.pages)) - 1
                else:
                    index = part_starts[i]  # toc page is the lesson's file number, not its page
                outline.root.append(pikepdf.OutlineItem(item['title'], index))

        out.save(tmp, linearize=True)

    os.replace(tmp, dest)
    toc_path = os.path.join(dest_dir, book['slug'] + '.json')
    json.dump(book['toc'], open(toc_path, 'w', encoding='utf8'), ensure_ascii=False)
    print(f'merged {book["grade"]}/{book["slug"]} {len(paths)} files')


def main():
    os.makedirs(config.BOOKS, exist_ok=True)
    catalog = json.load(open(os.path.join(config.DATA, 'catalog.json'), encoding='utf8'))
    for book in catalog:
        try:
            merge(book)
        except Exception as exc:
            FAILS.append(f'{book["grade"]}/{book["slug"]}: {exc}')
    print(f'{len(catalog)} books, {len(FAILS)} failures')
    for f in FAILS[:30]:
        print('FAIL', f)
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
