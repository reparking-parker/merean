import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import requests

ROOT = os.path.join(os.path.expanduser('~'), 'Desktop', 'merean-books')
BASE = 'https://pub-89aa78000ccf4186b880b781169b7e1a.r2.dev/'
ENV = {**os.environ, 'WRANGLER_HIDE_BANNER': 'true'}
LOCK = threading.Lock()
COUNTS = {'ok': 0, 'skip': 0, 'fail': 0}


def upload(rel):
    try:
        if requests.head(BASE + rel, timeout=20).status_code == 200:
            with LOCK:
                COUNTS['skip'] += 1
            return
    except Exception:
        pass

    path = os.path.join(ROOT, rel)
    for _ in range(3):
        r = subprocess.run(
            ['npx', 'wrangler', 'r2', 'object', 'put', f'merean-books/{rel}',
             '--file', path, '--content-type', 'application/pdf',
             '--cache-control', 'public, max-age=31536000, immutable', '--remote'],
            capture_output=True, env=ENV, shell=True)
        if r.returncode == 0:
            with LOCK:
                COUNTS['ok'] += 1
                if COUNTS['ok'] % 25 == 0:
                    print(COUNTS, flush=True)
            return
    with LOCK:
        COUNTS['fail'] += 1
        print('FAIL', rel, flush=True)


def main():
    files = sorted(os.path.relpath(os.path.join(d, f), ROOT).replace('\\', '/')
                   for d, _, fs in os.walk(ROOT) for f in fs if f.endswith('.pdf'))
    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(upload, files))
    print(COUNTS, flush=True)


if __name__ == '__main__':
    main()
