// Home page book search. No dependencies.
// Data: /assets/books.json = [[path, title, gradeKm, subject, kindFlag, title_en?], ...]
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
            grade: grade ? Number(grade[1]) : 0,
            titleN: norm(row[1]) + ' ' + norm(row[5]),
            hay: norm([row[1], row[2], row[3], row[5]].join(' ')),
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
    const meta = [b.gradeKm, b.subject];
    if (b.answer) meta.push('ចម្លើយ');
    a.append(el('span', 'result-title', b.title), el('span', 'meta', meta.join(' · ')));
    li.append(a);
    return li;
  });
  if (!items.length) items.push(el('li', 'results-empty', 'រកមិនឃើញ។ សាកល្បងពាក្យផ្សេង។'));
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
    list.replaceChildren(el('li', 'results-empty', 'មិនអាចផ្ទុកបញ្ជីសៀវភៅបានទេ។ សូមព្យាយាមម្តងទៀត។'));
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
