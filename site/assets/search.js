// Home page book search. No dependencies.
// Data: /assets/books.json = [[path, title, gradeKm, subject, kindFlag, icon, tone, hasCover, gradeEn, subjectEn], ...]
const form = document.querySelector('form.search');
const input = document.getElementById('q');
const list = document.getElementById('results');

const MAX = 30;
const KM = '០១២៣៤៥៦៧៨៩';
const ZW = /[​‌‍]/g;
// "9", "៩", "ថ្នាក់ទី៩", "ថ្នាក់៩", "grade9", "g9" -> 9
const GRADE_TERM = /^(?:ថ្នាក់ទី|ថ្នាក់|grade|g)?(\d{1,2})$/;

const toArabic = (s) => s.replace(/[០-៩]/g, (d) => String(KM.indexOf(d)));
const norm = (s) => toArabic(String(s || '').replace(ZW, '').toLowerCase());

let books = null;
let loading = null;

function load() {
  if (!loading) {
    loading = fetch(new URL('books.json', import.meta.url))
      .then((r) => {
        if (!r.ok) throw new Error(r.status);
        return r.json();
      })
      .then((rows) => {
        books = rows.map((row) => {
          const grade = /(\d+)/.exec(norm(row[2]));
          return {
            path: row[0],
            title: row[1],
            gradeKm: row[2],
            subject: row[3],
            answer: row[4] === 1,
            icon: row[5] || 'book',
            tone: row[6] || 'paper',
            hasCover: row[7] === 1,
            gradeEn: row[8] || row[2],
            subjectEn: row[9] || '',
            grade: grade ? Number(grade[1]) : 0,
            titleN: norm(row[1]),
            hay: norm([row[1], row[2], row[3], row[8], row[9], row[4] === 1 ? 'answers answer key' : 'textbook'].join(' ')),
          };
        });
      })
      .catch((err) => {
        loading = null; // let a later focus retry
        throw err;
      });
  }
  return loading;
}

function search(query) {
  const terms = norm(query).split(/\s+/).filter(Boolean);
  if (!terms.length) return [];
  const tests = terms.map((t) => {
    const g = GRADE_TERM.exec(t);
    if (g) {
      const n = Number(g[1]);
      const re = new RegExp('(^|\\D)' + n + '(\\D|$)');
      return { text: t, grade: n, fn: (b) => b.grade === n || re.test(b.titleN) };
    }
    return { text: t, fn: (b) => b.hay.includes(t) };
  });
  const hits = [];
  for (const b of books) {
    if (!tests.every((t) => t.fn(b))) continue;
    // rank: more terms found in the title first, then books before answer keys
    let score = 0;
    for (const t of tests) {
      if (t.grade) score += b.grade === t.grade ? 3 : 0;
      else if (b.titleN.includes(t.text)) score += 2;
    }
    if (b.titleN.startsWith(tests[0].text)) score += 1;
    if (!b.answer) score += 0.5;
    hits.push({ b, score });
  }
  hits.sort((x, y) => y.score - x.score); // stable: keeps catalog order on ties
  return hits.slice(0, MAX).map((h) => h.b);
}

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text != null) node.textContent = text;
  return node;
}

const ICONS = (form && form.dataset.icons) || '/assets/icons.svg';
const SVG = 'http://www.w3.org/2000/svg';

// Same markup build_site.py writes: a real cover thumbnail, or a flat drawn cover with the subject icon.
function cover(b) {
  const answer = b.answer ? ' cover-answer' : '';
  if (b.hasCover) {
    const img = el('img', 'cover cover-img' + answer);
    img.src = '/assets/covers/' + b.path.replace(/^\/|\/$/g, '') + '.webp';
    img.alt = '';
    img.loading = 'lazy';
    img.decoding = 'async';
    img.width = 60;
    img.height = 84;
    return img;
  }
  const span = el('span', 'cover cover-' + b.tone + answer);
  span.setAttribute('aria-hidden', 'true');
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('class', 'ico');
  svg.setAttribute('focusable', 'false');
  const use = document.createElementNS(SVG, 'use');
  use.setAttribute('href', ICONS + '#' + b.icon);
  svg.append(use);
  span.append(svg);
  return span;
}

function render(query) {
  if (!query.trim()) {
    list.replaceChildren();
    list.hidden = true;
    return;
  }
  const found = search(query);
  const items = found.map((b) => {
    const li = el('li');
    const a = el('a', 'result');
    a.href = b.path;
    const meta = [b.gradeEn, b.subjectEn || b.subject];
    if (b.answer) meta.push('Answers');
    const text = el('span', 'result-text');
    const title = el('span', 'result-title', b.title);
    title.lang = 'km';
    text.append(title, el('span', 'meta', meta.join(' · ')));
    a.append(cover(b), text);
    li.append(a);
    return li;
  });
  if (!items.length) items.push(el('li', 'results-empty', 'Nothing found. Try another word.'));
  list.replaceChildren(...items);
  list.hidden = false;
}

let urlTimer = 0;
function syncUrl(query) {
  clearTimeout(urlTimer);
  urlTimer = setTimeout(() => {
    const url = new URL(location.href);
    const q = query.trim();
    if (q) url.searchParams.set('q', q);
    else url.searchParams.delete('q');
    if (url.href !== location.href) history.replaceState(history.state, '', url);
  }, 400);
}

function update() {
  const query = input.value;
  syncUrl(query);
  if (!query.trim()) {
    render('');
    return;
  }
  if (books) {
    render(query);
    return;
  }
  load().then(() => render(input.value), () => {
    list.replaceChildren(el('li', 'results-empty', 'Could not load the book list. Please try again.'));
    list.hidden = false;
  });
}

if (form && input && list) {
  form.hidden = false;
  input.addEventListener('focus', () => { load().catch(() => {}); }, { once: true });
  input.addEventListener('input', update);
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    update();
    input.blur(); // close the phone keyboard so the results are visible
  });
  const q = new URLSearchParams(location.search).get('q');
  if (q) {
    input.value = q;
    update();
  }
}
