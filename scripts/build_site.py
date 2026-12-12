"""Generate the static site from data/catalog.json."""
import hashlib
import html
import json
import os
import re
import shutil
import sys
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402

try:
    import pikepdf  # noqa: E402
except ImportError:  # the generator also runs without the PDFs or pikepdf
    pikepdf = None

KM_DIGITS = str.maketrans('0123456789', '០១២៣៤៥៦៧៨៩')


def km_num(value):
    """Display a number (or numeric string) with Khmer digits."""
    return str(value).translate(KM_DIGITS)


GRADES_KM = {f'grade-{i}': f'ថ្នាក់ទី{km_num(i)}' for i in range(1, 13)}
GRADES_KM['general'] = 'សៀវភៅទូទៅ'

ORDER = ['general'] + [f'grade-{i}' for i in range(1, 13)]

LEVELS = [
    ('បឋមសិក្សា', range(1, 7)),
    ('មធ្យមសិក្សាបឋមភូមិ', range(7, 10)),
    ('មធ្យមសិក្សាទុតិយភូមិ', range(10, 13)),
]

PDFJS = 'https://cdn.jsdelivr.net/npm/pdfjs-dist@4.7.76/build/pdf.min.mjs'

INK = '#161513'
PAPER = '#f6f3ec'
ORANGE = '#e8772e'

# open book on a dark square with an orange ribbon; flat, no gradients
MARK = (
    f'<rect width="32" height="32" rx="6" fill="{INK}"/>'
    f'<path d="M5.5 9.5c3.6-1.2 7-.9 9.6 1v13.3c-2.6-1.7-6-2-9.6-.9z" fill="{PAPER}"/>'
    f'<path d="M26.5 9.5c-3.6-1.2-7-.9-9.6 1v13.3c2.6-1.7 6-2 9.6-.9z" fill="{PAPER}"/>'
    f'<path d="M19.5 9.2h3.6v8.3l-1.8-1.6-1.8 1.6z" fill="{ORANGE}"/>'
)
FAVICON = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">{MARK}</svg>\n'
BRAND_MARK = (f'<svg class="brand-mark" viewBox="0 0 32 32" width="28" height="28" '
              f'aria-hidden="true" focusable="false">{MARK}</svg>')


# subject -> (icon in /assets/icons.svg, cover tone); first substring match wins.
# Tones stay inside the palette: ink (black), orange, blue, paper (white).
SUBJECT_STYLES = [
    ('គណិត', 'math', 'ink'),
    ('រូបវិទ្យា', 'atom', 'ink'),
    ('គីមី', 'flask', 'ink'),
    ('ជីវវិទ្យា', 'leaf', 'blue'),
    ('ផែនដី', 'mountain', 'blue'),
    ('ភូមិវិទ្យា', 'map', 'blue'),
    ('សុខភាព', 'health', 'blue'),
    ('វិទ្យាសាស្ត្រ', 'science', 'blue'),
    ('អក្សរសាស្ត្រ', 'book', 'orange'),
    ('ខ្មែរ', 'khmer', 'orange'),
    ('ប្រវត្តិ', 'temple', 'orange'),
    ('ពលរដ្ឋ', 'civic', 'orange'),
    ('សង្គម', 'people', 'orange'),
    ('សេដ្ឋកិច្ច', 'chart', 'orange'),
    ('គេហ', 'home', 'orange'),
    # general books
    ('អភិវឌ្ឍ', 'sprout', 'orange'),
    ('ជំនួញ', 'briefcase', 'ink'),
    ('បង្រៀន', 'cap', 'blue'),
    ('ដឹកនាំ', 'flag', 'ink'),
    ('បុគ្គល', 'star', 'orange'),
    ('លក់', 'tag', 'blue'),
    ('និយាយ', 'speech', 'orange'),
    ('អាស៊ាន', 'globe', 'blue'),
]
# subjects shown first on a grade tile's stack of covers
STACK_PRIORITY = ['ខ្មែរ', 'គណិត', 'វិទ្យាសាស្ត្រ', 'ជីវវិទ្យា', 'រូបវិទ្យា', 'សង្គម', 'ប្រវត្តិ']

ICONS = '/assets/icons.svg'  # set to the cache-busted URL in build()
COVERS = {}                   # 'grade/slug' -> [w, h], from data/covers.json (scripts/make_covers.py)


def subject_style(subject):
    for needle, icon_key, tone in SUBJECT_STYLES:
        if needle in (subject or ''):
            return icon_key, tone
    return 'book', 'paper'


def icon(key, cls='ico', hidden=True):
    aria = ' aria-hidden="true"' if hidden else ''
    return f'<svg class="{cls}"{aria}><use href="{ICONS}#{key}"/></svg>'


def cover(book):
    """A real cover thumbnail when scripts/make_covers.py made one, else a flat drawn cover."""
    key = f"{book['grade']}/{book['slug']}"
    answer = ' cover-answer' if book['kind'] == 'answer' else ''
    if key in COVERS:
        w, h = COVERS[key]
        return (f'<img class="cover cover-img{answer}" src="/assets/covers/{key}.webp" width="{w}" height="{h}" '
                'alt="" loading="lazy" decoding="async">')
    icon_key, tone = subject_style(book['subject'])
    return f'<span class="cover cover-{tone}{answer}" aria-hidden="true">{icon(icon_key, hidden=False)}</span>'


def stack(books, limit=3):
    """Up to `limit` covers of different subjects, fanned behind each other."""
    def rank(b):
        for i, needle in enumerate(STACK_PRIORITY):
            if needle in b['subject']:
                return i
        return len(STACK_PRIORITY)
    picked, seen = [], set()
    for b in sorted((b for b in books if b['kind'] == 'book'), key=rank) or books:
        if b['subject'] in seen:
            continue
        seen.add(b['subject'])
        picked.append(b)
        if len(picked) == limit:
            break
    return '<span class="stack" aria-hidden="true">' + ''.join(cover(b) for b in picked).replace(' aria-hidden="true"', '') + '</span>'


def esc(value):
    return html.escape(value or '', quote=True)


def write(path, text):
    full = os.path.join(config.SITE, path)
    os.makedirs(os.path.dirname(full) or config.SITE, exist_ok=True)
    open(full, 'w', encoding='utf8').write(text)


def slugify(value):
    value = re.sub(r'[^a-z0-9]+', '-', (value or '').lower()).strip('-')
    return value or 'book'


def asset_url(name):
    """/assets/name?v=HASH with HASH = 8 hex of the file's content; no ?v if the file is missing."""
    try:
        with open(os.path.join(config.SITE, 'assets', name), 'rb') as fh:
            digest = hashlib.sha256(fh.read()).hexdigest()[:8]
    except OSError:
        return f'/assets/{name}'
    return f'/assets/{name}?v={digest}'


def origin(url):
    parts = urlsplit(url)
    return f'{parts.scheme}://{parts.netloc}'


def layout(title, body, description='', page='home', head_extra='', scripts='', wide=False):
    return f"""<!doctype html>
<html lang="km">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="{PAPER}">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="{esc(asset_url('style.css'))}">
{head_extra}</head>
<body class="page-{page}">
<a class="skip" href="#main">រំលងទៅខ្លឹមសារ</a>
<header class="site-head"><div class="wrap">
<a class="brand" href="/">{BRAND_MARK}<span>សៀវភៅសិក្សា</span></a>
<nav class="site-nav" aria-label="ម៉ឺនុយ"><a href="/#grades">ថ្នាក់</a><a href="/general/">សៀវភៅទូទៅ</a><a href="/about/">អំពី</a></nav>
</div></header>
<main id="main" class="wrap{' wrap-wide' if wide else ''}">
{body}
</main>
<footer class="site-foot"><div class="wrap">
<p>ខ្លឹមសារជាសម្បត្តិរបស់ក្រសួងអប់រំ យុវជន និងកីឡា។ ឥតគិតថ្លៃ គ្មានការផ្សាយពាណិជ្ជកម្ម។</p>
<p><a href="/about/">អំពី</a></p>
</div></footer>
{scripts}</body>
</html>
"""


def crumb(*links, current):
    parts = ''.join(f'<a href="{esc(href)}">{esc(label)}</a>' for href, label in (('/', 'ទំព័រដើម'),) + links)
    return f'<nav class="crumb" aria-label="ទីតាំង">{parts}<span aria-current="page">{esc(current)}</span></nav>'


def book_path(book):
    return f"/{book['grade']}/{book['slug']}/"


def pdf_url(book):
    return f"{config.BOOKS_BASE}/{book['grade']}/{book['slug']}.pdf"


def kind_tags(book):
    tags = ('<span class="tag tag-answer">ចម្លើយ</span>' if book['kind'] == 'answer'
            else '<span class="tag">សៀវភៅ</span>')
    if book['edition']:
        tags += '<span class="tag tag-new">ថ្មី</span>'
    return tags


def size_label(book):
    try:
        size = float(book.get('size_mb') or 0)
    except ValueError:
        return ''
    if size <= 0:
        return ''
    text = f'{size:.0f}' if size >= 100 else f'{size:.1f}'
    return f'<small> · {km_num(text)} MB</small>'


def grade_sort_key(book):
    return (book['subject'], 0 if book['kind'] == 'book' else 1, book['slug'])


def build():
    global ICONS
    catalog = json.load(open(os.path.join(config.DATA, 'catalog.json'), encoding='utf8'))
    os.makedirs(config.SITE, exist_ok=True)
    ICONS = asset_url('icons.svg')
    try:
        COVERS.update(json.load(open(os.path.join(config.DATA, 'covers.json'), encoding='utf8')))
    except (OSError, ValueError):
        pass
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
    for books in by_grade.values():
        books.sort(key=grade_sort_key)

    # ---- search index: [path, title, gradeKm, subject, kindFlag, icon, tone, hasCover] ----
    indexed = [b for g in ORDER[1:] + ORDER[:1] if g in by_grade for b in by_grade[g]]
    rows = [[book_path(b), b['title'], GRADES_KM[b['grade']], b['subject'], 1 if b['kind'] == 'answer' else 0,
             *subject_style(b['subject']), 1 if f"{b['grade']}/{b['slug']}" in COVERS else 0]
            for b in indexed]
    data = json.dumps(rows, ensure_ascii=False, separators=(',', ':'))
    write('assets/books.json', data)

    # ---- home ----
    levels = []
    for name, grades in LEVELS:
        items = ''.join(
            f'<li><a class="grade" href="/grade-{i}/">{stack(by_grade[f"grade-{i}"])}'
            f'<span class="grade-num">{km_num(i)}</span>'
            f'<span class="grade-name">{GRADES_KM[f"grade-{i}"]}</span>'
            f'<span class="grade-meta">{km_num(len(by_grade[f"grade-{i}"]))} ឯកសារ</span></a></li>\n'
            for i in grades if f'grade-{i}' in by_grade)
        if items:
            levels.append(f'<div class="level">\n<h3 class="level-title">{name}</h3>\n<ul class="grades">\n{items}</ul>\n</div>')

    general_cta = ''
    if 'general' in by_grade:
        general_cta = (
            '<section class="general-cta">\n'
            f'<a class="card-link" href="/general/">{stack(by_grade["general"])}'
            f'<span class="card-text"><span class="card-title">សៀវភៅទូទៅ</span>'
            f'<span class="meta">{km_num(len(by_grade["general"]))} ឯកសារ · ការអភិវឌ្ឍខ្លួន ជំនួញ ការដឹកនាំ …</span></span></a>\n'
            '</section>\n')

    total_books = len(catalog)
    school_books = sum(len(v) for k, v in by_grade.items() if k != 'general')
    hero_books = []
    # a fan of five covers for the hero: blue, black, orange (front), black, blue
    for needle, grade in (('ជីវវិទ្យា', 10), ('គណិត', 9), ('ខ្មែរ', 7), ('រូបវិទ្យា', 11), ('ភូមិវិទ្យា', 8)):
        pool = [b for b in by_grade.get(f'grade-{grade}', []) if b['kind'] == 'book' and needle in b['subject']]
        if pool:
            hero_books.append(pool[0])
    hero_art = ('<div class="hero-art" aria-hidden="true">'
                + ''.join(cover(b) for b in hero_books).replace(' aria-hidden="true"', '') + '</div>')

    steps = (
        ('layers', 'ជ្រើសថ្នាក់', 'ចុចលើថ្នាក់របស់អ្នក ពីថ្នាក់ទី១ ដល់ទី១២។'),
        ('book', 'ជ្រើសសៀវភៅ', 'សៀវភៅ និងសៀវភៅកំណែ រៀបតាមមុខវិជ្ជា។'),
        ('phone', 'អាន ឬទាញយក', 'អានលើទូរស័ព្ទភ្លាមៗ ឬរក្សាទុកជា PDF។'),
    )
    features = (
        ('gift', 'ឥតគិតថ្លៃ', 'គ្មានការជាវ គ្មានការចុះឈ្មោះ គ្មានការផ្សាយពាណិជ្ជកម្ម។'),
        ('phone', 'លឿនលើទូរស័ព្ទធម្មតា', 'ផ្ទុកតែទំព័រដែលអ្នកកំពុងអាន ដើម្បីសន្សំទិន្នន័យ។'),
        ('download', 'អានពេលគ្មានអ៊ីនធឺណិត', 'ទាញយក PDF ទុកក្នុងទូរស័ព្ទ ហើយអានបានគ្រប់ពេល។'),
        ('shield', 'ខ្លឹមសារពីក្រសួងអប់រំ', 'សៀវភៅសិក្សា និងសៀវភៅកំណែ របស់ក្រសួងអប់រំ យុវជន និងកីឡា។'),
    )
    how = (
        '<section class="how" aria-labelledby="how-title">\n'
        '<h2 id="how-title" class="section-title">របៀបប្រើ</h2>\n<ol class="steps">\n'
        + ''.join(f'<li class="step"><span class="step-num">{km_num(n)}</span>'
                  f'<span class="step-text"><b>{t}</b><span class="meta">{d}</span></span></li>\n'
                  for n, (k, t, d) in enumerate(steps, 1))
        + '</ol>\n</section>\n\n'
        '<section class="why" aria-labelledby="why-title">\n'
        '<h2 id="why-title" class="section-title">ធ្វើឡើងសម្រាប់សិស្ស</h2>\n<ul class="features">\n'
        + ''.join(f'<li class="feature">{icon(k, "ico feature-ico")}<h3>{t}</h3><p class="meta">{d}</p></li>\n'
                  for k, t, d in features)
        + '</ul>\n</section>\n\n')

    write('index.html', layout(
        'សៀវភៅសិក្សា ឥតគិតថ្លៃ · ថ្នាក់ទី១ ដល់ទី១២',
        '<section class="hero">\n'
        '<div class="hero-text">\n'
        '<h1>សៀវភៅសិក្សាគ្រប់ថ្នាក់ នៅក្នុងទូរស័ព្ទរបស់អ្នក</h1>\n'
        '<p class="lede">សៀវភៅ និងសៀវភៅកំណែ ពីថ្នាក់ទី១ ដល់ថ្នាក់ទី១២។ អានភ្លាមៗ ឬទាញយក PDF ដោយឥតគិតថ្លៃ។ មិនបាច់ចុះឈ្មោះ។</p>\n'
        '</div>\n'
        + hero_art + '\n'
        f'<form class="search" role="search" action="/" method="get" data-icons="{esc(ICONS)}" hidden>\n'
        f'{icon("search", "ico search-ico")}\n'
        '<label class="visually-hidden" for="q">ស្វែងរកសៀវភៅ</label>\n'
        '<input id="q" name="q" type="search" placeholder="ស្វែងរក ឧ. គណិតវិទ្យា ថ្នាក់ទី៩" autocomplete="off" enterkeyhint="search">\n'
        '</form>\n'
        '<ol class="results" id="results" hidden aria-live="polite"></ol>\n'
        '<ul class="facts">'
        f'<li>{icon("layers")}<span><b>{km_num(school_books)}</b> សៀវភៅសិក្សា</span></li>'
        f'<li>{icon("book")}<span><b>{km_num(total_books - school_books)}</b> សៀវភៅទូទៅ</span></li>'
        f'<li>{icon("gift")}<span>ឥតគិតថ្លៃ</span></li>'
        '</ul>\n'
        '</section>\n\n'
        '<section class="levels" id="grades" aria-labelledby="grades-title">\n'
        '<h2 id="grades-title" class="section-title">ជ្រើសរើសថ្នាក់</h2>\n'
        + '\n'.join(levels) +
        '\n</section>\n\n'
        + general_cta + '\n' + how,
        'សៀវភៅសិក្សា និងសៀវភៅកំណែ ថ្នាក់ទី១ ដល់ថ្នាក់ទី១២ និងសៀវភៅទូទៅ។ អានលើទូរស័ព្ទ ឬទាញយក PDF ដោយឥតគិតថ្លៃ។',
        page='home',
        scripts=f'<script type="module" src="{esc(asset_url("search.js"))}"></script>\n'))

    # ---- grade pages (/grade-N/, /general/) ----
    for grade, books in by_grade.items():
        groups = {}
        for book in books:
            groups.setdefault(book['subject'], []).append(book)

        chips = []
        blocks = []
        for n, (subject, items) in enumerate(groups.items(), 1):
            icon_key, _ = subject_style(subject)
            chips.append(f'<a class="chip" href="#s{n}">{icon(icon_key)}{esc(subject)}</a>')
            links = ''.join(
                f'<li><a class="book" href="{book_path(b)}">{cover(b)}<span class="book-text">'
                f'<span class="book-title">{esc(b["title"])}</span>'
                f'<span class="book-meta">{kind_tags(b)} {km_num(b["pdf_pages"])} ទំព័រ'
                + (f' · {esc(b["price"])}' if b['price'] else '')
                + '</span></span></a></li>\n'
                for b in items)
            blocks.append(
                f'<section class="subject" id="s{n}" aria-labelledby="s{n}-t">\n'
                f'<h2 id="s{n}-t" class="subject-title">{icon(icon_key)}{esc(subject)}</h2>\n'
                f'<ul class="books">\n{links}</ul>\n</section>')

        if grade == 'general':
            description = f'សៀវភៅទូទៅ {km_num(len(books))} ក្បាល អានលើទូរស័ព្ទ ឬទាញយក PDF ដោយឥតគិតថ្លៃ។'
        else:
            description = f'សៀវភៅសិក្សា និងសៀវភៅកំណែ {GRADES_KM[grade]} អានលើទូរស័ព្ទ ឬទាញយក PDF ដោយឥតគិតថ្លៃ។'

        write(f'{grade}/index.html', layout(
            f'{GRADES_KM[grade]} · សៀវភៅ',
            crumb(current=GRADES_KM[grade]) + '\n'
            '<header class="page-head">\n'
            f'<h1>{esc(GRADES_KM[grade])}</h1>\n'
            f'<p class="meta">{km_num(len(books))} ឯកសារ · {km_num(len(groups))} មុខវិជ្ជា</p>\n'
            '</header>\n'
            f'<nav class="chips subjects" aria-label="មុខវិជ្ជា">{"".join(chips)}</nav>\n'
            + '\n'.join(blocks),
            description,
            page='grade'))

    # ---- book pages ----
    book_head = (
        '<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>\n'
        f'<link rel="preconnect" href="{esc(origin(config.BOOKS_BASE))}" crossorigin>\n'
        f'<link rel="modulepreload" href="{PDFJS}" crossorigin>\n')
    viewer_script = f'<script type="module" src="{esc(asset_url("viewer.js"))}"></script>\n'

    for book in catalog:
        grade_km = GRADES_KM[book['grade']]
        url = esc(pdf_url(book))
        pages = book['pdf_pages']

        mates = [b for b in by_grade[book['grade']] if b['subject'] == book['subject'] and b['slug'] != book['slug']]
        related = ''
        if mates:
            related = ('\n<nav class="chips related" aria-label="សៀវភៅពាក់ព័ន្ធ">'
                       + ''.join(f'<a class="chip" href="{book_path(m)}">{esc(m["title"])}</a>' for m in mates)
                       + '</nav>')

        toc = ''
        if book['toc']:
            lessons = ''.join(
                f'<li><a href="?p={item["page"]}" data-page="{item["page"]}">'
                f'<span class="lesson-title">{esc(item["title"])}</span>'
                f'<span class="lesson-page">{km_num(item["page"])}</span></a></li>\n'
                for item in book['toc'])
            toc = ('<details class="toc" id="toc">\n'
                   f'<summary>មាតិកា <span class="meta">({km_num(len(book["toc"]))} មេរៀន)</span></summary>\n'
                   f'<ol class="lessons">\n{lessons}</ol>\n'
                   '</details>\n\n')

        meta = f'{kind_tags(book)} {esc(grade_km)} · {esc(book["subject"])} · {km_num(pages)} ទំព័រ'
        if book['price']:
            meta += f' · {esc(book["price"])}'

        write(book_path(book).lstrip('/') + 'index.html', layout(
            f'{book["title"]} · {grade_km}',
            crumb((f'/{book["grade"]}/', grade_km), current=book['title']) + '\n'
            '<header class="book-head">\n'
            + cover(book).replace(' loading="lazy"', '') + '\n'
            '<div class="book-head-text">\n'
            f'<h1>{esc(book["title"])}</h1>\n'
            f'<p class="meta">{meta}</p>\n'
            '<p class="actions">\n'
            f'<a class="btn btn-primary" href="{url}" download>{icon("download")}ទាញយក PDF{size_label(book)}</a>\n'
            '</p>\n</div>'
            + related +
            '\n</header>\n\n'
            '<div class="reader">\n'
            + toc +
            '<form class="goto" id="goto" action="" method="get">\n'
            '<label for="goto-p">ទៅទំព័រ</label>\n'
            f'<input id="goto-p" name="p" type="number" inputmode="numeric" min="1" max="{pages}" required>\n'
            '<button type="submit" class="btn btn-ghost">ទៅ</button>\n'
            '</form>\n\n'
            '<p id="status" class="status" role="status">កំពុងបើក…</p>\n'
            f'<div id="viewer" class="viewer" data-file="{url}" data-pages="{pages}"></div>\n'
            f'<noscript><p class="status">ត្រូវការ JavaScript ដើម្បីអាន។ <a href="{url}">ទាញយក PDF</a></p></noscript>\n\n'
            '<div class="pager" id="pager">\n'
            '<button type="button" id="prev" class="btn" aria-label="ទំព័រមុន">មុន</button>\n'
            f'<span class="pager-count">ទំព័រ <b id="page">១</b> / <b id="count">{km_num(pages)}</b></span>\n'
            '<button type="button" id="next" class="btn" aria-label="ទំព័របន្ទាប់">បន្ទាប់</button>\n'
            '</div>\n'
            '</div>',
            f'{book["title"]} {grade_km} អានលើទូរស័ព្ទ ឬទាញយក PDF ដោយឥតគិតថ្លៃ។',
            page='book', head_extra=book_head, scripts=viewer_script, wide=True))

    # ---- about ----
    write('about/index.html', layout(
        'អំពី · សៀវភៅសិក្សា',
        crumb(current='អំពី') + '\n'
        '<header class="page-head">\n<h1>អំពី</h1>\n'
        '<p class="lede">គេហទំព័រនេះប្រមូលសៀវភៅសិក្សា និងសៀវភៅចម្លើយ ពីថ្នាក់ទី១ ដល់ថ្នាក់ទី១២ ទុកជាកន្លែងតែមួយ សម្រាប់សិស្ស។</p>\n'
        '</header>\n'
        '<section>\n<h2>ប្រភព</h2>\n'
        '<p>ខ្លឹមសារទាំងអស់ជាសម្បត្តិរបស់ក្រសួងអប់រំ យុវជន និងកីឡា។ យើងគ្រាន់តែចម្លងទុក និងចែកចាយបន្ត ដោយឥតគិតថ្លៃ ដើម្បីងាយស្រួលដល់សិស្ស។</p>\n'
        '</section>\n'
        '<section>\n<h2>មិនមែនផ្លូវការ</h2>\n'
        '<p>គេហទំព័រនេះមិនពាក់ព័ន្ធនឹងក្រសួង ឬកម្មវិធី Merean ឡើយ។ គ្មានការជាវ គ្មានការចុះឈ្មោះ គ្មានការផ្សាយពាណិជ្ជកម្ម។</p>\n'
        '</section>\n'
        '<section>\n<h2>ម្ចាស់សិទ្ធិ</h2>\n'
        '<p>បើអ្នកជាម្ចាស់សិទ្ធិ ហើយចង់ឱ្យយើងដកចេញ ឬកែអ្វីមួយ សូម <a href="https://github.com/reparking-parker/merean/issues">បើក issue</a>។ យើងនឹងដោះស្រាយជាបន្ទាន់។</p>\n'
        '</section>\n'
        '<p class="meta" lang="en">Content belongs to the Cambodian Ministry of Education, Youth and Sport. Unofficial mirror, no ads, no paywall. Rights holders can open an issue and it is handled.</p>',
        'អំពីគេហទំព័រសៀវភៅសិក្សា ឥតគិតថ្លៃ។',
        page='about'))

    # ---- 404 ----
    write('404.html', layout(
        'រកមិនឃើញ',
        '<header class="page-head">\n<h1>រកមិនឃើញទំព័រ</h1>\n'
        '<p class="meta">ទំព័រនេះមិនមាន ឬត្រូវបានផ្លាស់ទី។</p>\n</header>\n'
        '<p class="actions"><a class="btn btn-primary" href="/">ត្រឡប់ទៅទំព័រដើម</a> '
        '<a class="btn btn-ghost" href="/#grades">ជ្រើសរើសថ្នាក់</a></p>',
        page='404'))

    urls = ['/'] + [f'/{g}/' for g in by_grade] + [book_path(b) for b in catalog] + ['/about/']
    write('sitemap.xml',
          '<?xml version="1.0" encoding="UTF-8"?>\n'
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + '\n'.join(f'<url><loc>{config.SITE_URL}{u}</loc></url>' for u in urls)
          + '\n</urlset>\n')
    write('robots.txt', f'User-agent: *\nAllow: /\nSitemap: {config.SITE_URL}/sitemap.xml\n')
    write('CNAME', 'merean.reparked.dev\n')
    write('favicon.svg', FAVICON)
    write('.nojekyll', '')

    print(f'built {len(catalog)} books, {len(by_grade)} grades, {len(urls)} urls, '
          f'books.json {len(data.encode("utf8"))} bytes')


if __name__ == '__main__':
    build()
