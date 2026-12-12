"""Glass experiment: add the glass stylesheet and script to the pages that get them.

Run after scripts/build_site.py and after `npm run build` in glass/. Only the home page,
the grade and general index pages, the about page and 404 are touched; book pages (the PDF
reader) are left exactly as build_site.py wrote them. Safe to run more than once.
"""
import hashlib
import re
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"
ASSETS = SITE / "assets" / "glass"
THEME = "#07090c"


def version(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def pages():
    yield SITE / "index.html"
    yield SITE / "404.html"
    yield SITE / "about" / "index.html"
    yield SITE / "general" / "index.html"
    yield from sorted(SITE.glob("grade-*/index.html"))


def main():
    css = f'<link rel="stylesheet" href="/assets/glass/glass.css?v={version(ASSETS / "glass.css")}">'
    js = f'<script type="module" src="/assets/glass/glass.js?v={version(ASSETS / "glass.js")}"></script>'
    n = 0
    for page in pages():
        if not page.exists():
            continue
        html = page.read_text(encoding="utf-8")
        html = re.sub(r'\n?<link rel="stylesheet" href="/assets/glass/glass\.css[^"]*">', "", html)
        html = re.sub(r'\n?<script type="module" src="/assets/glass/glass\.js[^"]*"></script>', "", html)
        html = re.sub(r'(<link rel="stylesheet" href="/assets/style\.css[^"]*">)', r"\1\n" + css, html, count=1)
        html = re.sub(r'<meta name="theme-color" content="[^"]*">', f'<meta name="theme-color" content="{THEME}">', html, count=1)
        html = html.replace("</body>", js + "\n</body>", 1)
        page.write_text(html, encoding="utf-8")
        n += 1
    print(f"glass: {n} pages")


if __name__ == "__main__":
    main()
