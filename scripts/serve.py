"""Local preview: site at /, merged PDFs at /books/ (with byte ranges), page images at /pages/."""
import os
import re
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=config.SITE, **kw)

    def log_message(self, *a):
        pass

    def translate_path(self, path):
        if path.startswith('/pages/'):
            rel = path[len('/pages/'):].split('?')[0]
            return os.path.join(config.PAGES, rel.replace('/', os.sep))
        if path.startswith('/books/'):
            rel = path[len('/books/'):].split('?')[0]
            return os.path.join(config.BOOKS, rel.replace('/', os.sep))
        return super().translate_path(path)

    def send_head(self):
        if self.path.split('?')[0].endswith('.pdf'):
            return self.send_pdf()
        return super().send_head()

    def send_pdf(self):
        path = self.translate_path(self.path)
        if not os.path.isfile(path):
            self.send_error(404)
            return None
        size = os.path.getsize(path)
        start, end = 0, size - 1
        rng = self.headers.get('Range')
        if rng:
            m = re.match(r'bytes=(\d*)-(\d*)', rng)
            if m:
                if m.group(1):
                    start = int(m.group(1))
                if m.group(2):
                    end = min(int(m.group(2)), size - 1)
        length = end - start + 1
        self.send_response(206 if rng else 200)
        self.send_header('Content-Type', 'application/pdf')
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(length))
        if rng:
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self.end_headers()
        with open(path, 'rb') as fh:
            fh.seek(start)
            self.wfile.write(fh.read(length))
        return None


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8771
    print(f'http://127.0.0.1:{port}/')
    ThreadingHTTPServer(('127.0.0.1', port), Handler).serve_forever()
