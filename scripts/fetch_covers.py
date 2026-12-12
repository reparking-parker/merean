"""Pull each book's cover from the source catalog, resize, save as WebP.

Writes site/assets/covers/<grade>/<slug>.webp and data/covers.json.
Existing files are skipped; pass --force to redo.
"""
import io
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

import requests  # noqa: E402
from PIL import Image  # noqa: E402

WIDTH = 240
QUALITY = 58

force = '--force' in sys.argv


def main():
    raw = json.load(open(os.path.join(config.DATA, 'programs.json'), encoding='utf8'))
    catalog = json.load(open(os.path.join(config.DATA, 'catalog.json'), encoding='utf8'))
    want = {(b['grade'], b['slug']) for b in catalog}

    jobs = {}
    for program in raw:
        grade = 'general' if program['slug'] == 'general-books' else program['slug']
        for cat in program['categories']:
            if (grade, cat['slug']) in want and cat.get('icon_url'):
                jobs[(grade, cat['slug'])] = cat['icon_url']

    manifest_path = os.path.join(config.DATA, 'covers.json')
    try:
        manifest = json.load(open(manifest_path, encoding='utf8'))
    except (OSError, ValueError):
        manifest = {}

    def fetch(job):
        grade, slug = job
        url = jobs[job]
        key = f'{grade}/{slug}'
        out = os.path.join(config.SITE, 'assets', 'covers', grade, slug + '.webp')
        if not force and key in manifest and os.path.exists(out):
            return 'skip'
        for _ in range(3):
            try:
                r = requests.get(url, timeout=60)
                r.raise_for_status()
                img = Image.open(io.BytesIO(r.content)).convert('RGB')
                ratio = WIDTH / img.width
                img = img.resize((WIDTH, max(1, round(img.height * ratio))), Image.LANCZOS)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                img.save(out, 'WEBP', quality=QUALITY, method=6)
                manifest[key] = [img.width, img.height]
                return 'ok'
            except Exception:
                pass
        return 'fail'

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(fetch, jobs))

    with open(manifest_path, 'w', encoding='utf8') as fh:
        json.dump(dict(sorted(manifest.items())), fh, ensure_ascii=False, indent=0)
        fh.write('\n')

    total = sum(os.path.getsize(os.path.join(config.SITE, 'assets', 'covers', g, s + '.webp'))
                for g, s in jobs if os.path.exists(os.path.join(config.SITE, 'assets', 'covers', g, s + '.webp')))
    print(results.count('ok'), 'new,', results.count('skip'), 'kept,', results.count('fail'),
          'failed,', len(manifest), 'covers,', f'{total / 1e6:.1f} MB')


if __name__ == '__main__':
    main()
