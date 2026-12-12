"""Find the real start page of every lesson in books merged from per-lesson PDFs.

Books whose contents come from per-lesson files (toc items with a url) were
merged by merge.py one file per lesson, but the catalog only stores the
lesson's index (1, 2, 3...), not where it starts in the merged PDF. This
script recovers the joins from the local PDFs (config.BOOKS):

  * pages copied from one source file share indirect objects (fonts, images,
    resource dicts); pages from different files never do, and
  * scanned files name their images /Im1, /Im2... restarting in every file,
    so a page whose image number continues the previous page's is the same file.

A page is a lesson start when it shares nothing with the page before it and
its image numbering does not continue. A book is mapped only when the number
of starts equals the number of lessons exactly; anything else is flagged and
left without page links rather than guessed.

    python scripts/lesson_pages.py

Writes data/lesson_pages.json:
  {"pages": {"grade/slug": [start page of lesson 1, 2, ...]},
   "flagged": {"grade/slug": "reason"}}
build_site.py reads it. Books without a local PDF keep their previous entry.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

import pikepdf  # noqa: E402

SKIP_KEYS = {'/Parent', '/P', '/Annots', '/B'}


def _indirect(obj, seen, depth=0):
    if depth > 6:
        return
    if isinstance(obj, pikepdf.Object) and obj.is_indirect:
        if obj.objgen in seen:
            return
        seen.add(obj.objgen)
    if isinstance(obj, pikepdf.Dictionary):
        for key in obj.keys():
            if key not in SKIP_KEYS:
                _indirect(obj[key], seen, depth + 1)
    elif isinstance(obj, pikepdf.Array):
        for item in obj:
            _indirect(item, seen, depth + 1)


def _image_number(resources):
    xobjects = resources.get('/XObject') if resources is not None else None
    if not xobjects:
        return None
    nums = [int(m.group(1)) for name in xobjects.keys() for m in [re.search(r'(\d+)$', name)] if m]
    return min(nums) if nums else None


def part_starts(path):
    """1-based pages where a new source file begins, and the page count."""
    with pikepdf.open(path) as pdf:
        shared, nums = [], []
        for page in pdf.pages:
            res = page.obj.get('/Resources')
            seen = set()
            if res is not None:
                _indirect(res, seen)
            shared.append(seen)
            nums.append(_image_number(res))
    starts = [1]
    for i in range(1, len(shared)):
        if shared[i] & shared[i - 1]:
            continue
        if nums[i - 1] is not None and nums[i] is not None and nums[i] > nums[i - 1]:
            continue
        starts.append(i + 1)
    return starts, len(shared)


def main():
    out_path = os.path.join(config.DATA, 'lesson_pages.json')
    try:
        old = json.load(open(out_path, encoding='utf8'))
    except (OSError, ValueError):
        old = {'pages': {}, 'flagged': {}}
    pages, flagged = dict(old.get('pages', {})), dict(old.get('flagged', {}))

    catalog = json.load(open(os.path.join(config.DATA, 'catalog.json'), encoding='utf8'))
    split = [b for b in catalog if b['toc'] and all(t.get('url') for t in b['toc'])]
    missing = 0
    for book in split:
        key = f"{book['grade']}/{book['slug']}"
        pdf = os.path.join(config.BOOKS, book['grade'], book['slug'] + '.pdf')
        if not os.path.exists(pdf):
            missing += 1
            continue
        pages.pop(key, None)
        flagged.pop(key, None)
        try:
            starts, total = part_starts(pdf)
        except Exception as exc:  # one bad PDF should not stop the rest
            flagged[key] = f'unreadable: {exc}'
            continue
        n = len(book['toc'])
        if len(starts) == n:
            pages[key] = starts
        else:
            flagged[key] = f'{n} lessons but {len(starts)} file joins found in {total} pages'

    with open(out_path, 'w', encoding='utf8') as f:
        json.dump({'pages': dict(sorted(pages.items())), 'flagged': dict(sorted(flagged.items()))},
                  f, ensure_ascii=False, indent=1)
        f.write('\n')
    print(f'{len(split)} split books: {len(pages)} mapped, {len(flagged)} flagged, {missing} PDFs missing')
    for key, why in sorted(flagged.items()):
        print('FLAG', key, '-', why)


if __name__ == '__main__':
    main()
