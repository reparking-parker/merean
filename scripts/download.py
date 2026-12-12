"""Download every page PDF into raw/ and record sha256."""
import hashlib
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

import requests  # noqa: E402

LOCK = threading.Lock()
MANIFEST = os.path.join(config.RAW, 'manifest.jsonl')
FAILS = []
DONE = [0]


def target(book, n, url):
    d = os.path.join(config.RAW, book['grade'], book['slug'])
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, f'{n:04d}.pdf')


def fetch(session, url, path):
    for attempt in range(5):
        try:
            with session.get(url, timeout=120) as r:
                if r.status_code == 404:
                    return 'missing'
                r.raise_for_status()
                data = r.content
            tmp = path + '.part'
            with open(tmp, 'wb') as fh:
                fh.write(data)
            os.replace(tmp, path)
            return 'ok'
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return 'fail'


def job(book, n, url):
    path = target(book, n, url)
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return
    session = requests.Session()
    session.headers['User-Agent'] = config.UA
    result = fetch(session, url, path)
    with LOCK:
        DONE[0] += 1
        if result != 'ok':
            FAILS.append(f'{result} {url}')
        elif DONE[0] % 250 == 0:
            print(f'{DONE[0]} done')
        if result == 'ok':
            digest = hashlib.sha256(open(path, 'rb').read()).hexdigest()
            with open(MANIFEST, 'a', encoding='utf8') as fh:
                fh.write(json.dumps({'url': url, 'path': os.path.relpath(path, config.ROOT),
                                     'sha256': digest, 'bytes': os.path.getsize(path)}) + '\n')


def main():
    os.makedirs(config.RAW, exist_ok=True)
    catalog = json.load(open(os.path.join(config.DATA, 'catalog.json'), encoding='utf8'))
    jobs = []
    for book in catalog:
        if book['general_url']:
            jobs.append((book, 0, book['general_url']))
        for item in book['toc']:
            if item['url']:
                jobs.append((book, item['page'], item['url']))

    print(f'{len(jobs)} files')
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda j: job(*j), jobs))

    print(f'{DONE[0]} fetched, {len(FAILS)} failed')
    for f in FAILS[:20]:
        print('FAIL', f)
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
