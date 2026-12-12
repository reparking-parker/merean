"""Upload rendered page images (scripts/make_pages.py) to R2 under pages/.

    set R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY (as for upload_r2.py)
    python scripts/upload_pages.py            # add --dry-run to only count

Keys are pages/<grade>/<slug>/<n>.webp. Objects already in the bucket with the
same size are skipped, so it is safe to re-run after an interruption.
"""
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

import boto3  # noqa: E402
from botocore.config import Config  # noqa: E402

BUCKET = os.environ.get('R2_BUCKET', 'merean-books')
PREFIX = 'pages/'
THREADS = 32


def client():
    return boto3.client(
        's3',
        endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
        aws_access_key_id=os.environ['R2_ACCESS_KEY_ID'],
        aws_secret_access_key=os.environ['R2_SECRET_ACCESS_KEY'],
        region_name='auto',
        config=Config(signature_version='s3v4', max_pool_connections=THREADS, retries={'max_attempts': 5}),
    )


def local_files():
    for dirpath, _, files in os.walk(config.PAGES):
        for name in files:
            if name.endswith('.webp'):
                path = os.path.join(dirpath, name)
                rel = os.path.relpath(path, config.PAGES).replace(os.sep, '/')
                yield PREFIX + rel, path


def main():
    dry = '--dry-run' in sys.argv
    files = dict(local_files())
    size = sum(os.path.getsize(p) for p in files.values())
    print(f'{len(files)} page images, {size / 1e9:.2f} GB in {config.PAGES}')
    if dry:
        return

    s3 = client()
    remote = {}
    for page in s3.get_paginator('list_objects_v2').paginate(Bucket=BUCKET, Prefix=PREFIX):
        for obj in page.get('Contents', []):
            remote[obj['Key']] = obj['Size']
    todo = [(k, p) for k, p in files.items() if remote.get(k) != os.path.getsize(p)]
    print(f'{len(files) - len(todo)} already uploaded, {len(todo)} to go')

    lock = threading.Lock()
    done = {'ok': 0, 'fail': 0}

    def put(item):
        key, path = item
        try:
            with open(path, 'rb') as fh:
                s3.put_object(Bucket=BUCKET, Key=key, Body=fh, ContentType='image/webp',
                              CacheControl='public, max-age=31536000, immutable')
            ok = True
        except Exception as exc:
            print('FAIL', key, exc)
            ok = False
        with lock:
            done['ok' if ok else 'fail'] += 1
            n = done['ok'] + done['fail']
            if n % 1000 == 0:
                print(f'{n}/{len(todo)}', flush=True)

    with ThreadPoolExecutor(THREADS) as ex:
        list(ex.map(put, todo))
    print(f"uploaded {done['ok']}, failed {done['fail']}")
    sys.exit(1 if done['fail'] else 0)


if __name__ == '__main__':
    main()
