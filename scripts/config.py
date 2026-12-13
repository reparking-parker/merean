"""Shared constants."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
SITE = os.path.join(ROOT, 'site')
RAW = os.path.join(ROOT, 'raw')

# books live outside the repo so git stays small (MEREAN_* names still work from before the rename)
BOOKS = os.environ.get('SIEVPHOV_BOOKS') or os.environ.get('MEREAN_BOOKS') or os.path.join(
    os.path.expanduser('~'), 'Desktop', 'merean-books')

API = 'https://merean-api.khoeunchanoun.workers.dev/api/programs'
PDF_PASSWORD = 'L.e.n.g.&.P.@.n.h.@#1'

SITE_URL = 'https://sievphov.reparked.dev'
# r2.dev works on any DNS. Swap for https://books.reparked.dev if the zone moves to Cloudflare.
BOOKS_BASE = os.environ.get('SIEVPHOV_BOOKS_BASE') or os.environ.get('MEREAN_BOOKS_BASE', 'https://pub-89aa78000ccf4186b880b781169b7e1a.r2.dev')

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) merean-archive/1.0'

# rendered page images (scripts/make_pages.py), uploaded to R2 under pages/
PAGES = os.environ.get('SIEVPHOV_PAGES') or os.environ.get('MEREAN_PAGES') or os.path.join(
    os.path.expanduser('~'), 'Desktop', 'merean-pages')
# where the reader loads page images from: <PAGES_BASE>/<grade>/<slug>/<n>.webp
PAGES_BASE = os.environ.get('SIEVPHOV_PAGES_BASE') or os.environ.get('MEREAN_PAGES_BASE', BOOKS_BASE + '/pages')
