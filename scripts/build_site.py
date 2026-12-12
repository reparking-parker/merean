"""Generate the static site from data/catalog.json."""
import html
import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

try:
    import pikepdf  # noqa: E402
except ImportError:  # the generator also runs without the PDFs or pikepdf
    pikepdf = None

GRADES_KM = {f'grade-{i}': f'ថ្នាក់ទី{str(i).translate(str.maketrans("0123456789", "០១២៣៤៥៦៧៨៩"))}' for i in range(1, 13)}
GRADES_KM['general'] = 'សៀវភៅទូទៅ'
GRADES_EN = {f'grade-{i}': f'Grade {i}' for i in range(1, 13)}
GRADES_EN['general'] = 'General books'

ORDER = ['general'] + [f'grade-{i}' for i in range(1, 13)]

ARTICLES = {
    'general': 'រកមើលសៀវភៅទូទៅ សម្រាប់អាន និងទាញយកដោយឥតគិតថ្លៃ។',
}


def esc(value):
    return html.escape(value or '', quote=True)


def write(path, text):
    full = os.path.join(config.SITE, path)
    os.makedirs(os.path.dirname(full) or config.SITE, exist_ok=True)
    open(full, 'w', encoding='utf8').write(text)


def slugify(value):
    value = re.sub(r'[^a-z0-9]+', '-', (value or '').lower()).strip('-')
    return value or 'book'


def layout(title, body, description=''):
    return f"""<!doctype html>
<html lang="km">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/assets/style.css">
</head>
<body>
<header>
<nav>
<a href="/">សៀវភៅសិក្សា</a>
</nav>
</header>
<main>
{body}
</main>
<footer>
<p>ខ្លឹមសារជាសម្បត្តិរបស់ក្រសួងអប់រំ យុវជន និងកីឡា។ <a href="/about/">អំពី</a></p>
</footer>
</body>
</html>
"""


def book_path(book):
    return f"/{book['grade']}/{book['slug']}/"


def pdf_url(book):
    return f"{config.BOOKS_BASE}/{book['grade']}/{book['slug']}.pdf"


def build():
    catalog = json.load(open(os.path.join(config.DATA, 'catalog.json'), encoding='utf8'))
    os.makedirs(config.SITE, exist_ok=True)
    for stale in ORDER + ['about']:
        shutil.rmtree(os.path.join(config.SITE, stale), ignore_errors=True)

    # real page counts: from the local PDF when it is there, else the cache
    # in data/pages.json (refreshed on every run that can see the PDFs)
    cache_path = os.path.join(config.DATA, 'pages.json')
    try:
        cache = json.load(open(cache_path, encoding='utf8'))
    except (OSError, ValueError):
        cache = {}
    for book in catalog:
        key = f"{book['grade']}/{book['slug']}"
        count = None
        if pikepdf is not None:
            try:
                with pikepdf.open(os.path.join(config.BOOKS, book['grade'], book['slug'] + '.pdf')) as doc:
                    count = len(doc.pages)
            except Exception:
                count = None
        book['pdf_pages'] = count or cache.get(key) or book['pages']
        cache[key] = book['pdf_pages']
    with open(cache_path, 'w', encoding='utf8') as fh:
        json.dump(cache, fh, indent=0, sort_keys=True)
        fh.write('\n')

    by_grade = {}
    for book in catalog:
        by_grade.setdefault(book['grade'], []).append(book)

    rows = ''.join(
        f'<li><a href="/{g}/">{esc(GRADES_KM[g])}<small>{esc(GRADES_EN[g])} · {len(by_grade[g])} ឯកសារ</small></a></li>'
        for g in ORDER if g in by_grade)

    write('index.html', layout(
        'សៀវភៅសិក្សា គ្រប់ថ្នាក់',
        f'<h1>សៀវភៅសិក្សា</h1>'
        f'<p>ជ្រើសរើសថ្នាក់ រួចជ្រើសរើសសៀវភៅ។ អានលើអនឡាញ ឬទាញយកជា PDF ដោយឥតគិតថ្លៃ។</p>'
        f'<ul class="index">{rows}</ul>',
        'សៀវភៅសិក្សា គ្រប់ថ្នាក់ និងសៀវភៅទូទៅ ទាញយកដោយឥតគិតថ្លៃ។'))

    for grade, books in by_grade.items():
        books.sort(key=lambda b: (b['subject'], 0 if b['kind'] == 'book' else 1, b['slug']))
        groups = {}
        for book in books:
            groups.setdefault(book['subject'], []).append(book)

        blocks = []
        for subject, items in groups.items():
            links = ''.join(
                f'<li><a href="{book_path(b)}">{esc(b["title"])}'
                f'<small>{"ចម្លើយ" if b["kind"] == "answer" else "សៀវភៅ"} · {b["pdf_pages"]} ទំព័រ'
                + (f' · ថ្មី' if b['edition'] else '')
                + (f' · {esc(b["price"])}' if b['price'] else '')
                + f'</small></a></li>'
                for b in items)
            blocks.append(f'<h2>{esc(subject)}</h2><ul class="index">{links}</ul>')

        write(f'{grade}/index.html', layout(
            f'{GRADES_KM[grade]} · សៀវភៅ',
            f'<p class="crumb"><a href="/">សៀវភៅសិក្សា</a></p>'
            f'<h1>{esc(GRADES_KM[grade])}</h1>'
            f'<p class="meta">{esc(GRADES_EN[grade])} · {len(books)} ឯកសារ</p>'
            + ''.join(blocks),
            f'សៀវភៅសិក្សា {GRADES_KM[grade]}'))

    for book in catalog:
        lessons = ''.join(
            f'<li><a href="?p={item["page"]}" data-page="{item["page"]}">{esc(item["title"])}</a></li>'
            for item in book['toc'])
        mates = [b for b in by_grade[book['grade']] if b['subject'] == book['subject'] and b['slug'] != book['slug']]
        mate_link = ''.join(f'<a href="{book_path(m)}">{esc(m["title"])}</a> ' for m in mates)

        write(book_path(book).lstrip('/') + 'index.html', layout(
            f'{book["title"]} · {GRADES_KM[book["grade"]]}',
            f'<p class="crumb"><a href="/">សៀវភៅសិក្សា</a> / <a href="/{book["grade"]}/">{esc(GRADES_KM[book["grade"]])}</a></p>'
            f'<h1>{esc(book["title"])}</h1>'
            f'<p class="meta">{"ចម្លើយ" if book["kind"] == "answer" else "សៀវភៅ"} · {book["pdf_pages"]} ទំព័រ</p>'
            f'<p class="actions"><a href="{esc(pdf_url(book))}" download>ទាញយក PDF</a> {mate_link}</p>'
            f'<h2>មាតិកា</h2><ol class="index lessons">{lessons}</ol>'
            f'<h2>អាន</h2>'
            f'<p id="status" class="meta">កំពុងបើក…</p>'
            f'<div id="viewer" data-file="{esc(pdf_url(book))}"></div>'
            f'<p class="pager"><button type="button" id="prev">មុន</button> '
            f'<span class="meta">ទំព័រ <b id="page">1</b> / <b id="count">1</b></span> '
            f'<button type="button" id="next">បន្ទាប់</button></p>'
            f'<script type="module" src="/assets/viewer.js"></script>',
            f'{book["title"]} {GRADES_KM[book["grade"]]} PDF'))

    write('about/index.html', layout(
        'អំពី',
        '<h1>អំពី</h1>'
        '<p>គេហទំព័រនេះប្រមូលសៀវភៅសិក្សា និងសៀវភៅចម្លើយ ពីថ្នាក់ទី១ ដល់ថ្នាក់ទី១២ ទុកជាកន្លែងតែមួយ សម្រាប់សិស្ស។</p>'
        '<h2>ប្រភព</h2>'
        '<p>ខ្លឹមសារទាំងអស់ជាសម្បត្តិរបស់ក្រសួងអប់រំ យុវជន និងកីឡា។ យើងគ្រាន់តែចម្លងទុក និងចែកចាយបន្ត ដោយឥតគិតថ្លៃ ដើម្បីងាយស្រួលដល់សិស្ស។</p>'
        '<h2>មិនមែនផ្លូវការ</h2>'
        '<p>គេហទំព័រនេះមិនពាក់ព័ន្ធនឹងក្រសួង ឬកម្មវិធី Merean ឡើយ។ គ្មានការជាវ គ្មានការចុះឈ្មោះ គ្មានការផ្សាយពាណិជ្ជកម្ម។</p>'
        '<h2>ម្ចាស់សិទ្ធិ</h2>'
        '<p>បើអ្នកជាម្ចាស់សិទ្ធិ ហើយចង់ឱ្យយើងដកចេញ ឬកែអ្វីមួយ សូម <a href="https://github.com/reparking-parker/merean/issues">បើក issue</a>។ យើងនឹងដោះស្រាយជាបន្ទាន់។</p>'
        '<p class="meta">Content belongs to the Cambodian Ministry of Education, Youth and Sport. Unofficial mirror, no ads, no paywall. Rights holders can open an issue and it is handled.</p>'))

    write('404.html', layout('រកមិនឃើញ', '<h1>រកមិនឃើញទំព័រ</h1><p><a href="/">ត្រឡប់ទៅទំព័រដើម</a></p>'))

    urls = ['/'] + [f'/{g}/' for g in by_grade] + [book_path(b) for b in catalog] + ['/about/']
    write('sitemap.xml',
          '<?xml version="1.0" encoding="UTF-8"?>\n'
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + '\n'.join(f'<url><loc>{config.SITE_URL}{u}</loc></url>' for u in urls)
          + '\n</urlset>\n')
    write('robots.txt', f'User-agent: *\nAllow: /\nSitemap: {config.SITE_URL}/sitemap.xml\n')
    write('CNAME', 'merean.reparked.dev\n')
    write('favicon.svg',
          '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
          '<rect width="32" height="32" rx="4" fill="#1c1b19"/>'
          '<path d="M9 8h6a7 7 0 0 1 0 14H9z" fill="none" stroke="#f7f5f0" stroke-width="2.5"/>'
          '<path d="M22 9v14" stroke="#e2703a" stroke-width="2.5"/></svg>')
    write('.nojekyll', '')

    print(f'built {len(catalog)} books, {len(by_grade)} grades, {len(urls)} urls')


if __name__ == '__main__':
    build()
