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
GRADES_EN = {f'grade-{i}': f'Grade {i}' for i in range(1, 13)}
GRADES_EN['general'] = 'General books'

# English names shown first, with the Khmer subject name beside them (catalog subjects are Khmer)
SUBJECT_EN = {
    'គណិតវិទ្យា': 'Math',
    'គណិតវិទ្យា វិទ្យាសាស្ត្រសង្គម': 'Math & Social Science',
    'គណិតវិទ្យាភាគ១': 'Math, Part 1',
    'គណិតវិទ្យាភាគ២': 'Math, Part 2',
    'គីមីវិទ្យា': 'Chemistry',
    'គេហវិទ្យា': 'Home Economics',
    'ជីវវិទ្យា': 'Biology',
    'ប្រវត្តិវិទ្យា': 'History',
    'ផែនដីវិទ្យា': 'Earth Science',
    'ពលរដ្ឋវិទ្យា': 'Civics',
    'ភាសាខ្មែរ': 'Khmer',
    'ភាសារខ្មែរ': 'Khmer',
    'ភូមិវិទ្យា': 'Geography',
    'រូបវិទ្យា': 'Physics',
    'វិទ្យាសាស្ត្រ': 'Science',
    'សិក្សាសង្គម': 'Social Studies',
    'សេដ្ឋកិច្ច': 'Economics',
    'អក្សរសាស្ត្រខ្មែរ': 'Khmer Literature',
    'អប់រំសុខភាព': 'Health Education',
    'ការគ្រប់គ្រងនិងការដឹកនាំ': 'Management & Leadership',
    'ការអភិវឌ្ឍន៍': 'Self-Development',
    'ជំនួញ និងទុរកិច្ច': 'Business',
    'បុគ្គលល្បីៗ': 'Famous People',
    'ប្រវត្តិសាស្ត្រនិងនយោបាយ': 'History & Politics',
    'ភាពជាអ្នកដឹកនាំ': 'Leadership',
    'វិធីសាស្ត្ររៀន វិធីសាស្ត្របង្រៀន និងអប់រំ': 'Learning & Teaching',
    'វីធីសាស្រ្តលក់': 'Sales',
    'សិល្បះនៃការនិយាយ': 'Public Speaking',
    'សុខភាព គ្រួសារ ជំនឿនិងសាសនា': 'Health, Family & Faith',
    'សំណើច ប្រលោមលោក និងស្នេហា': 'Humor, Novels & Romance',
    'អាស៊ាន': 'ASEAN',
}


def subject_en(subject):
    return SUBJECT_EN.get((subject or '').strip(), '')

ORDER = ['general'] + [f'grade-{i}' for i in range(1, 13)]

LEVELS = [
    ('Primary school', 'បឋមសិក្សា', range(1, 7)),
    ('Lower secondary', 'មធ្យមសិក្សាបឋមភូមិ', range(7, 10)),
    ('Upper secondary', 'មធ្យមសិក្សាទុតិយភូមិ', range(10, 13)),
]


INK = '#161513'
PAPER = '#f6f3ec'
ORANGE = '#e8772e'
BLACK = '#000000'  # the site's background; theme-color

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


def stack(books, limit=3, cls='stack'):
    """Up to `limit` covers of different subjects, fanned behind each other."""
    def rank(b):
        for i, needle in enumerate(STACK_PRIORITY):
            if needle in b['subject']:
                return i
        return len(STACK_PRIORITY)
    picked, seen = [], set()
    pool = sorted((b for b in books if b['kind'] == 'book'), key=rank) or books
    for distinct in (True, False):  # first pass: a different subject and icon each; then fill up
        for b in pool:
            look = subject_style(b['subject'])[0]
            if b in picked or (distinct and (b['subject'] in seen or look in seen)):
                continue
            seen.update((b['subject'], look))
            picked.append(b)
            if len(picked) == limit:
                break
        if len(picked) == limit:
            break
    return f'<span class="{cls}" aria-hidden="true">' + ''.join(cover(b) for b in picked).replace(' aria-hidden="true"', '') + '</span>'


def esc(value):
    return html.escape(value or '', quote=True)


def km(text, cls='km-sub'):
    """A Khmer phrase inside English text: tagged so Khmer fonts and spacing apply."""
    return f'<span class="{cls}" lang="km">{esc(text)}</span>'


def subject_html(subject):
    en = subject_en(subject)
    return f'{esc(en)} {km(subject)}' if en else km(subject, 'km-only')


def grade_html(grade):
    return f'{esc(GRADES_EN[grade])} {km(GRADES_KM[grade])}'



def page_url(path):
    """site/<dir>/index.html -> https://host/<dir>/ ; None for files that are not pages."""
    if not path.endswith('index.html'):
        return None
    return config.SITE_URL + '/' + path[:-len('index.html')]


def write(path, text):
    url = page_url(path)
    if url and '</head>' in text:
        text = text.replace('</head>', f'<link rel="canonical" href="{esc(url)}">\n'
                                       f'<meta property="og:url" content="{esc(url)}">\n</head>', 1)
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


NAV = (('/#grades', 'Grades', 'grade'), ('/general/', 'General books', 'general'), ('/about/', 'About', 'about'))


def nav_links(current):
    return ''.join(f'<a href="{href}"' + (' aria-current="page"' if key == current else '') + f'>{label}</a>'
                   for href, label, key in NAV)


def layout(title, body, description='', page='home', head_extra='', scripts='', current=''):
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="{BLACK}">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<meta property="og:site_name" content="sievphov">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:type" content="website">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="{esc(asset_url('style.css'))}">
{head_extra}</head>
<body class="page-{page}">
<a class="skip" href="#main">Skip to content</a>
<header class="site-head"><div class="wrap">
<a class="brand" href="/">{BRAND_MARK}<span>sievphov</span></a>
<nav class="site-nav" aria-label="Main">{nav_links(current)}</nav>
</div></header>
<main id="main" class="wrap">
{body}
</main>
<footer class="site-foot"><div class="wrap">
<p>The books belong to Cambodia's Ministry of Education, Youth and Sport. sievphov is free, has no ads and is not the Ministry's official site.</p>
<nav class="foot-nav" aria-label="Footer">{nav_links('')}</nav>
<p>Made by <a href="https://reparked.dev/">reparked</a></p>
</div></footer>
{scripts}{'' if page == 'book' else f'<script type="module" src="{esc(asset_url("motion.js"))}"></script>{chr(10)}'}</body>
</html>
"""


def crumb(*links, current, current_km=False):
    parts = ''.join(f'<a href="{esc(href)}">{esc(label)}</a>' for href, label in (('/', 'Home'),) + links)
    lang = ' lang="km"' if current_km else ''
    return f'<nav class="crumb" aria-label="Breadcrumb">{parts}<span aria-current="page"{lang}>{esc(current)}</span></nav>'


def book_path(book):
    return f"/{book['grade']}/{book['slug']}/"


def pdf_url(book):
    return f"{config.BOOKS_BASE}/{book['grade']}/{book['slug']}.pdf"


def kind_tags(book, plain=True):
    """Answer key / book tag, plus "new" unless the title already says it.
    plain=False (book tiles) leaves out the plain "book" tag: only what sets a book apart."""
    if book['kind'] == 'answer':
        tags = '<span class="tag tag-answer">Answers</span>'
    else:
        tags = '<span class="tag">Book</span>' if plain else ''
    if book['edition'] and 'ថ្មី' not in book['title']:
        tags += '<span class="tag tag-new">New</span>'
    return tags


def price_label(price):
    """'១១៥០០ រៀល' -> '11,500 riel'; anything else is passed through."""
    text = (price or '').translate(str.maketrans('០១២៣៤៥៦៧៨៩', '0123456789')).strip()
    m = re.fullmatch(r'(\d+)\s*រៀល', text)
    return f'{int(m.group(1)):,} riel' if m else text


def size_label(book):
    try:
        size = float(book.get('size_mb') or 0)
    except ValueError:
        return ''
    if size <= 0:
        return ''
    text = f'{size:.0f}' if size >= 100 else f'{size:.1f}'
    return f'<small> · {text} MB</small>'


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
    # real lesson start pages for books merged from per-lesson PDFs
    # (scripts/lesson_pages.py); flagged books get contents without page links
    try:
        lesson_map = json.load(open(os.path.join(config.DATA, 'lesson_pages.json'), encoding='utf8'))
    except (OSError, ValueError):
        lesson_map = {}
    for book in catalog:
        key = f"{book['grade']}/{book['slug']}"
        if not (book['toc'] and all(t.get('url') for t in book['toc'])):
            continue
        starts = lesson_map.get('pages', {}).get(key)
        book['toc'] = [dict(t, page=starts[i] if starts else None) for i, t in enumerate(book['toc'])]
    # pixel size of every page image (scripts/make_pages.py); the reader reserves
    # each page's box from it before the image loads
    try:
        page_sizes = json.load(open(os.path.join(config.DATA, 'page_sizes.json'), encoding='utf8'))
    except (OSError, ValueError):
        page_sizes = {}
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

    # ---- search index: [path, title, gradeKm, subject, kindFlag, icon, tone, hasCover, gradeEn, subjectEn] ----
    indexed = [b for g in ORDER[1:] + ORDER[:1] if g in by_grade for b in by_grade[g]]
    rows = [[book_path(b), b['title'], GRADES_KM[b['grade']], b['subject'], 1 if b['kind'] == 'answer' else 0,
             *subject_style(b['subject']), 1 if f"{b['grade']}/{b['slug']}" in COVERS else 0,
             GRADES_EN[b['grade']], subject_en(b['subject'])]
            for b in indexed]
    data = json.dumps(rows, ensure_ascii=False, separators=(',', ':'))
    write('assets/books.json', data)

    # ---- home ----
    arrow = ('<span class="tile-go" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
             'stroke-width="2.4"><path d="M5 12h14M13 6l6 6-6 6"/></svg></span>')

    def counts(books):
        n_book = sum(1 for b in books if b['kind'] == 'book')
        n_ans = len(books) - n_book
        text = f'{n_book} textbook' + ('s' if n_book != 1 else '')
        if n_ans:
            text += f', {n_ans} answer book' + ('s' if n_ans != 1 else '')
        return text

    def tile(grade, big, meta, cls='tile'):
        """A dark grade tile: big number, name + Khmer name, counts, then the covers under the counts."""
        name = GRADES_EN[grade]
        return (f'<li><a class="{cls}" href="/{grade}/" aria-label="{esc(name)}, {esc(meta)}">'
                f'<span class="tile-num" aria-hidden="true">{big}</span>{arrow}'
                f'<span class="tile-name">{esc(name)}<span lang="km">{GRADES_KM[grade]}</span></span>'
                f'<span class="tile-meta">{esc(meta)}</span>'
                f'{stack(by_grade[grade], cls="stack tile-stack")}</a></li>\n')

    levels = []
    for name, name_km, grades in LEVELS:
        present = [i for i in grades if f'grade-{i}' in by_grade]
        items = ''.join(tile(f'grade-{i}', i, counts(by_grade[f'grade-{i}'])) for i in present)
        if items:
            span = f'Grades {present[0]} to {present[-1]}'
            wide = ' tiles-6' if len(present) > 3 else ''
            levels.append(f'<div class="level">\n<h3 class="level-title">{name} {km(name_km)} <span class="meta">{span}</span></h3>\n'
                          f'<ul class="tiles{wide}">\n{items}</ul>\n</div>')
    if 'general' in by_grade:
        levels.append(
            f'<div class="level">\n<h3 class="level-title">Outside the syllabus {km("សៀវភៅទូទៅ")}</h3>\n'
            '<ul class="tiles">\n'
            + tile('general', len(by_grade['general']), 'Self-development, business, leadership and more', 'tile tile-gen')
            + '</ul>\n</div>')

    # the scrolling grade strip: outlined Khmer names over solid English ones; each row twice, for a seamless loop
    strip_km = ''.join(f'<span>{GRADES_KM[f"grade-{i}"]}</span>' for i in range(1, 13))
    strip_en = ''.join(f'<span>Grade {i}</span>' for i in range(1, 13))
    strip = ('<div class="strip" aria-hidden="true">\n'
             f'<div class="strip-row strip-km" lang="km"><div>{strip_km}</div><div>{strip_km}</div></div>\n'
             f'<div class="strip-row strip-en"><div>{strip_en}</div><div>{strip_en}</div></div>\n'
             '</div>\n')

    total_books = len(catalog)
    school = [b for k, v in by_grade.items() if k != 'general' for b in v]
    school_answers = sum(1 for b in school if b['kind'] == 'answer')
    hero_books = []
    # five covers standing on a shelf: blue, black, orange (front), black, blue
    for needle, grade in (('ជីវវិទ្យា', 10), ('គណិត', 9), ('ខ្មែរ', 7), ('រូបវិទ្យា', 11), ('ភូមិវិទ្យា', 8)):
        pool = [b for b in by_grade.get(f'grade-{grade}', []) if b['kind'] == 'book' and needle in b['subject']]
        if pool:
            hero_books.append(pool[0])
    hero_art = ('<div class="hero-art" aria-hidden="true">'
                + ''.join(cover(b) for b in hero_books).replace(' aria-hidden="true"', '') + '</div>')

    # "how it works": each step shows the site's own parts, built from a real book and its answer key
    demo_grade = 'grade-8' if 'grade-8' in by_grade else ORDER[1]
    demo_pool = [b for b in by_grade.get(demo_grade, []) if 'គណិត' in b['subject']] or by_grade[demo_grade]
    demo_book = next((b for b in demo_pool if b['kind'] == 'book'), demo_pool[0])
    demo_answer = next((b for b in demo_pool if b['kind'] == 'answer'), None)
    demo_rows = ''.join(
        '<span class="mini-book">' + cover(b).replace(' aria-hidden="true"', '') +
        f'<span><b lang="km">{esc(b["title"])}</b>{kind_tags(b)}</span></span>'
        for b in (demo_book, demo_answer) if b)
    panels = (
        '<span class="mini-grades">' + ''.join(
            f'<span class="mini-grade{" is-on" if i == 8 else ""}"><small>Grade</small>{i}</span>'
            for i in (7, 8, 9)) + '</span>',
        f'<span class="mini-list">{demo_rows}</span>',
        '<span class="mini-phone"><span class="mini-sheet"><i></i><i></i><i></i><i></i><i></i></span>'
        f'<span class="mini-pager">Page 1 / {demo_book["pdf_pages"]}</span></span>'
        f'<span class="mini-btn">{icon("download")}PDF</span>',
    )
    steps = (
        ('Pick your grade', 'Tap your grade, from 1 to 12.'),
        ('Pick a book', 'Textbooks and answer books, sorted by subject.'),
        ('Read or download', 'Read right away on your phone, or save the PDF.'),
    )
    points = (
        ('gift', 'Free', 'No subscription, no sign-up, no ads.'),
        ('phone', 'Saves data', 'Only the pages you read are loaded.'),
        ('download', 'Read offline', 'Download the PDF and read it any time.'),
        ('civic', 'Ministry books', "The books belong to Cambodia's Ministry of Education, Youth and Sport. This is not the Ministry's official site."),
    )
    how = (
        '<section class="how" aria-labelledby="how-title">\n'
        '<h2 id="how-title" class="section-title">Read a book in 3 steps</h2>\n<ol class="steps">\n'
        + ''.join(f'<li class="step"><h3><span class="step-num">{n}</span>{t}</h3><p>{d}</p>'
                  f'<span class="panel" aria-hidden="true">{panel}</span></li>\n'
                  for n, ((t, d), panel) in enumerate(zip(steps, panels), 1))
        + '</ol>\n<ul class="points">\n'
        + ''.join(f'<li>{icon(k)}<span><b>{t}</b>{d}</span></li>\n' for k, t, d in points)
        + '</ul>\n</section>\n')

    write('index.html', layout(
        'sievphov · Khmer textbooks, grades 1 to 12',
        '<section class="hero">\n'
        '<div class="hero-text">\n'
        '<h1>Free school textbooks, grades 1 to 12</h1>\n'
        '<p class="lede">Textbooks and answer books from the Ministry, sorted by grade and subject. Read on your phone or download the PDF. No sign-up.</p>\n'
        '</div>\n'
        + hero_art + '\n'
        f'<form class="search" role="search" action="/" method="get" data-icons="{esc(ICONS)}" hidden>\n'
        f'{icon("search", "ico search-ico")}\n'
        '<label class="visually-hidden" for="q">Search books</label>\n'
        '<input id="q" name="q" type="search" placeholder="Search, e.g. math grade 9 or គណិតវិទ្យា" autocomplete="off" enterkeyhint="search">\n'
        '</form>\n'
        '<ol class="results" id="results" hidden aria-live="polite"></ol>\n'
        '<ul class="facts">'
        f'<li>{icon("book")}<span><b>{len(school) - school_answers}</b> textbooks</span></li>'
        f'<li>{icon("layers")}<span><b>{school_answers}</b> answer books</span></li>'
        f'<li>{icon("star")}<span><b>{total_books - len(school)}</b> general books</span></li>'
        '</ul>\n'
        '</section>\n\n'
        + strip +
        '<section class="levels" id="grades" aria-labelledby="grades-title">\n'
        '<h2 id="grades-title" class="section-title">Books by grade</h2>\n'
        '<div class="levels-grid">\n' + '\n'.join(levels) + '\n</div>\n'
        '</section>\n\n'
        + how,
        'Khmer textbooks and answer books for grades 1 to 12.',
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
            chips.append(f'<a class="chip" href="#s{n}">{icon(icon_key)}{subject_html(subject)}</a>')
            links = ''.join(
                f'<li><a class="book" href="{book_path(b)}">{cover(b)}'
                f'<span class="book-title" lang="km">{esc(b["title"])}</span>'
                f'<span class="book-meta">{kind_tags(b, plain=False)}{b["pdf_pages"]} pages'
                + (f' · {esc(price_label(b["price"]))}' if b['price'] else '')
                + '</span></a></li>\n'
                for b in items)
            blocks.append(
                f'<section class="subject" id="s{n}" aria-labelledby="s{n}-t">\n'
                f'<h2 id="s{n}-t" class="subject-title">{icon(icon_key)}<span>{subject_html(subject)}</span></h2>\n'
                f'<ul class="shelf">\n{links}</ul>\n</section>')

        if grade == 'general':
            description = f'{len(books)} free general books in Khmer.'
        else:
            description = f'Khmer textbooks and answer books for {GRADES_EN[grade]}.'

        write(f'{grade}/index.html', layout(
            f'{GRADES_EN[grade]} books · sievphov',
            crumb(current=GRADES_EN[grade]) + '\n'
            '<header class="page-head">\n'
            '<div>\n'
            f'<h1>{grade_html(grade)}</h1>\n'
            f'<p class="meta">{len(books)} books · {len(groups)} subjects</p>\n'
            '</div>\n'
            + stack(books) + '\n'
            '</header>\n'
            f'<nav class="chips subjects" aria-label="Subjects">{"".join(chips)}</nav>\n'
            + '\n'.join(blocks),
            description,
            page='grade', current='general' if grade == 'general' else 'grade'))

    # ---- book pages ----
    book_head = (
        f'<link rel="preconnect" href="{esc(origin(config.PAGES_BASE))}">\n')
    viewer_script = f'<script type="module" src="{esc(asset_url("viewer.js"))}"></script>\n'

    for book in catalog:
        grade_en = GRADES_EN[book['grade']]
        url = esc(pdf_url(book))
        pages = book['pdf_pages']
        sizes = page_sizes.get(f"{book['grade']}/{book['slug']}", '')

        mates = [b for b in by_grade[book['grade']] if b['subject'] == book['subject'] and b['slug'] != book['slug']]
        related = ''
        if mates:
            related = ('\n<nav class="chips related" aria-label="Related books">'
                       + ''.join(f'<a class="chip" href="{book_path(m)}">{cover(m)}<span lang="km">{esc(m["title"])}</span></a>' for m in mates)
                       + '</nav>')

        toc = ''
        if book['toc']:
            lessons = ''.join(
                f'<li><a href="?p={item["page"]}" data-page="{item["page"]}">'
                f'<span class="lesson-title" lang="km">{esc(item["title"])}</span>'
                f'<span class="lesson-page">{item["page"]}</span></a></li>\n'
                if item['page'] else
                f'<li><span class="lesson-row"><span class="lesson-title" lang="km">{esc(item["title"])}</span></span></li>\n'
                for item in book['toc'])
            toc = ('<details class="toc" id="toc">\n'
                   f'<summary>Contents <span class="meta">({len(book["toc"])} lessons)</span></summary>\n'
                   f'<ol class="lessons">\n{lessons}</ol>\n'
                   '</details>\n\n')

        meta = f'{kind_tags(book)} {esc(grade_en)} · {subject_html(book["subject"])} · {pages} pages'
        if book['price']:
            meta += f' · {esc(price_label(book["price"]))}'

        write(book_path(book).lstrip('/') + 'index.html', layout(
            f'{book["title"]} · {grade_en} · sievphov',
            crumb((f'/{book["grade"]}/', grade_en), current=book['title'], current_km=True) + '\n'
            '<header class="book-head">\n'
            + cover(book).replace(' loading="lazy"', '') + '\n'
            '<div class="book-head-text">\n'
            f'<h1 lang="km">{esc(book["title"])}</h1>\n'
            f'<p class="meta">{meta}</p>\n'
            '<p class="actions">\n'
            f'<a class="btn btn-primary" href="{url}" download>{icon("download")}Download PDF{size_label(book)}</a>\n'
            '</p>\n</div>'
            + related +
            '\n</header>\n\n'
            '<div class="reader">\n'
            + toc +
            '<form class="goto" id="goto" action="" method="get">\n'
            '<label for="goto-p">Go to page</label>\n'
            f'<input id="goto-p" name="p" type="number" inputmode="numeric" min="1" max="{pages}" required>\n'
            '<button type="submit" class="btn btn-ghost">Go</button>\n'
            '</form>\n\n'
            '<p id="status" class="status" role="status">Opening…</p>\n'
            f'<div id="viewer" class="viewer" data-file="{url}" data-pages="{pages}"'
            + (f' data-base="{esc(config.PAGES_BASE)}/{book["grade"]}/{book["slug"]}/" data-sizes="{sizes}"'
               if sizes else '') + '></div>\n'
            f'<noscript><p class="status">Reading here needs JavaScript. <a href="{url}">Download the PDF</a></p></noscript>\n\n'
            '<div class="pager" id="pager">\n'
            '<button type="button" id="prev" class="btn" aria-label="Previous page">Prev</button>\n'
            f'<span class="pager-count">Page <b id="page">1</b> / <b id="count">{pages}</b></span>\n'
            '<button type="button" id="next" class="btn" aria-label="Next page">Next</button>\n'
            '</div>\n'
            '</div>',
            f'{book["title"]} ({grade_en}, {subject_en(book["subject"]) or book["subject"]}). Read free on your phone or download the PDF.',
            page='book', head_extra=book_head, scripts=viewer_script,
            current='general' if book['grade'] == 'general' else 'grade'))

    # ---- about ----
    write('about/index.html', layout(
        'About · sievphov',
        crumb(current='About') + '\n'
        '<header class="page-head">\n<div>\n<h1>About sievphov</h1>\n'
        '<p class="lede">sievphov (សៀវភៅ, “book”) puts Cambodian school textbooks and answer books for grades 1 to 12 in one place, free, for students.</p>\n'
        '</div>\n'
        + '<span class="stack" aria-hidden="true">'
        + ''.join(cover(b) for b in hero_books[1:4]).replace(' aria-hidden="true"', '') + '</span>\n'
        '</header>\n'
        '<section class="prose">\n'
        f'<h2>{icon("civic")}Where the books come from</h2>\n'
        "<p>All the books belong to Cambodia's Ministry of Education, Youth and Sport. We only keep a copy and share it for free, to make it easier for students.</p>\n"
        f'<h2>{icon("gift")}Not official</h2>\n'
        '<p>This site is not connected to the Ministry or to the Merean app. No subscription, no sign-up, no ads.</p>\n'
        f'<h2>{icon("flag")}Rights holders</h2>\n'
        '<p>If you own the rights and want something removed or fixed, please <a href="https://github.com/reparking-parker/sievphov/issues">open an issue</a>. We will deal with it quickly.</p>\n'
        '</section>',
        'About sievphov, a free library of Cambodian school textbooks.',
        page='about', current='about'))

    # ---- 404 ----
    write('404.html', layout(
        'Page not found · sievphov',
        f'<span class="cover cover-orange" aria-hidden="true">{icon("search", hidden=False)}</span>\n'
        '<header class="page-head">\n<div>\n<h1>Page not found</h1>\n'
        "<p class=\"meta\">This page doesn't exist or has moved.</p>\n</div>\n</header>\n"
        '<p class="actions"><a class="btn btn-primary" href="/">Back to home</a> '
        '<a class="btn btn-ghost" href="/#grades">Pick a grade</a></p>',
        page='404'))

    urls = ['/'] + [f'/{g}/' for g in by_grade] + [book_path(b) for b in catalog] + ['/about/']
    write('sitemap.xml',
          '<?xml version="1.0" encoding="UTF-8"?>\n'
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + '\n'.join(f'<url><loc>{config.SITE_URL}{u}</loc></url>' for u in urls)
          + '\n</urlset>\n')
    write('robots.txt', f'User-agent: *\nAllow: /\nSitemap: {config.SITE_URL}/sitemap.xml\n')
    write('CNAME', urlsplit(config.SITE_URL).netloc + '\n')
    write('favicon.svg', FAVICON)
    write('.nojekyll', '')

    print(f'built {len(catalog)} books, {len(by_grade)} grades, {len(urls)} urls, '
          f'books.json {len(data.encode("utf8"))} bytes')


if __name__ == '__main__':
    build()
