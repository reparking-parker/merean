import './ink-grain.js';

// Book reader: pre-rendered page images, loaded only near the viewport.
// DOM contract: #viewer[data-pages][data-base][data-sizes], #status, #page, #count,
// #prev, #next, .lessons a[data-page], form#goto, details#toc, ?p=N deep links.
//
// data-sizes lists every page's pixel size ("720x1018*12,720x990,..."), so each
// page's box is final before its image arrives: nothing jumps while you read.
// Only pages near the screen hold an <img>; pages scrolled far away drop theirs,
// which cancels the download and frees the decoded bitmap (cheap phones, 400-page books).

const ERROR_TEXT = 'Could not show this book here. Please download the PDF instead.';
const KEEP_BEFORE = 4;   // images kept above the visible range
const KEEP_AFTER = 6;    // ...and below it
const MAX_LOADS = 3;     // image downloads in flight at once

const $ = (id) => document.getElementById(id);
const host = $('viewer');
const statusEl = $('status');
const pageEl = $('page');
const countEl = $('count');
const prevBtn = $('prev');
const nextBtn = $('next');
const toc = $('toc');
const gotoForm = $('goto');
const gotoInput = gotoForm?.querySelector('input[name="p"]');

const status = (text) => { if (statusEl) statusEl.textContent = text; };

const base = host?.dataset.base || '';
const sizes = parseSizes(host?.dataset.sizes || '');
const total = Math.max(1, sizes.length);
let current = 1;
const sheets = [];             // sheets[n - 1] is page n
const loaded = new Set();      // pages whose image has arrived
const loading = new Map();     // n -> <img> still downloading
const failed = new Set();
const visible = new Set();     // pages intersecting the viewport (+ margin)
const middle = new Set();      // pages crossing the middle line (current page)

const clamp = (n) => Math.max(1, Math.min(total, n));
const sheetFor = (n) => sheets[n - 1];

function parseSizes(text) {
  const out = [];
  for (const run of text.split(',')) {
    const m = /^(\d+)x(\d+)(?:\*(\d+))?$/.exec(run.trim());
    if (!m) continue;
    for (let i = 0; i < (Number(m[3]) || 1); i++) out.push([Number(m[1]), Number(m[2])]);
  }
  return out;
}

function label(n) {
  const span = document.createElement('span');
  span.className = 'label';
  span.textContent = String(n);
  return span;
}

// ---------- placeholders ----------

function build() {
  const frag = document.createDocumentFragment();
  sizes.forEach(([w, h], i) => {
    const sheet = document.createElement('div');
    sheet.className = 'sheet';
    sheet.dataset.page = i + 1;
    sheet.style.aspectRatio = `${w} / ${h}`;
    sheet.append(label(i + 1));
    sheets.push(sheet);
    frag.append(sheet);
  });
  host.append(frag);
  for (const sheet of sheets) { visIO.observe(sheet); midIO.observe(sheet); }
  if (countEl) countEl.textContent = String(total);
  if (gotoInput) gotoInput.max = total;
  paintIndicator();
}

// ---------- current page ----------

function paintIndicator() {
  if (pageEl) pageEl.textContent = String(current);
  if (prevBtn) prevBtn.disabled = current <= 1;
  if (nextBtn) nextBtn.disabled = current >= total;
}

let urlTimer = 0;
function writeUrl() {
  const url = new URL(location.href);
  const had = url.searchParams.has('p');
  if (String(current) === url.searchParams.get('p')) return;
  if (!had && current === 1) return; // don't decorate a plain visit to the book
  url.searchParams.set('p', current);
  history.replaceState(history.state, '', url.pathname + url.search + url.hash);
}

function setCurrent(n) {
  if (n !== current) {
    current = n;
    paintIndicator();
  }
  if (aim === current) aim = null;
  clearTimeout(urlTimer);
  urlTimer = setTimeout(writeUrl, 800); // so a reload keeps the place
  schedule();
}

// The page crossing the middle of the viewport is "current".
const midIO = new IntersectionObserver((entries) => {
  for (const e of entries) {
    const n = Number(e.target.dataset.page);
    if (e.isIntersecting) middle.add(n); else middle.delete(n);
  }
  if (middle.size) setCurrent(Math.min(...middle));
}, { rootMargin: '-49% 0px -50% 0px' });

// Pages on or near the screen decide what to load and what to drop.
const visIO = new IntersectionObserver((entries) => {
  for (const e of entries) {
    const n = Number(e.target.dataset.page);
    if (e.isIntersecting) visible.add(n); else visible.delete(n);
  }
  schedule();
}, { rootMargin: '100% 0px' }); // start loading a screen before a page scrolls in

// ---------- loading ----------

function visibleRange() {
  if (!visible.size) return [current, current];
  return [Math.min(...visible), Math.max(...visible)];
}

// Drop a page's image; the sheet keeps its size (aspect-ratio).
function unload(n) {
  const sheet = sheetFor(n);
  const img = loading.get(n) || sheet?.querySelector('img');
  if (img) {
    img.onload = img.onerror = null;
    img.removeAttribute('src'); // cancels a pending download
    img.remove();
  }
  loading.delete(n);
  if (loaded.delete(n) || failed.delete(n)) {
    sheet?.classList.remove('is-rendered', 'is-error');
    if (sheet && !sheet.querySelector('.label')) sheet.append(label(n));
  }
}

// Debounced: during a fast fling through a long book the visible set keeps
// changing, so nothing is requested until it settles for a moment.
let planTimer = 0;
function schedule() {
  clearTimeout(planTimer);
  planTimer = setTimeout(plan, 80);
}

function plan() {
  const [lo, hi] = visibleRange();
  const keepLo = lo - KEEP_BEFORE;
  const keepHi = hi + KEEP_AFTER;
  for (const n of [...loading.keys(), ...loaded, ...failed]) {
    if (n < keepLo || n > keepHi) unload(n);
  }
  const queue = [];
  for (let n = Math.max(1, lo - 1); n <= Math.min(total, hi + 2); n++) {
    if (!loaded.has(n) && !loading.has(n) && !failed.has(n)) queue.push(n);
  }
  // nearest to the current page first; ties go to the page below
  queue.sort((a, b) => Math.abs(a - current) - Math.abs(b - current) || b - a);
  while (loading.size < MAX_LOADS && queue.length) load(queue.shift());
}

function load(n) {
  const sheet = sheetFor(n);
  if (!sheet) return;
  const [w, h] = sizes[n - 1];
  const img = new Image(w, h); // width/height reserve the box even without CSS
  img.alt = `Page ${n}`;
  img.decoding = 'async';
  loading.set(n, img);
  img.onload = () => {
    loading.delete(n);
    loaded.add(n);
    sheet.replaceChildren(img);
    sheet.classList.add('is-rendered');
    schedule();
  };
  img.onerror = () => {
    loading.delete(n);
    failed.add(n); // retried when the page scrolls away and back
    sheet.classList.add('is-error');
    schedule();
  };
  img.src = `${base}${n}.webp`;
}

// ---------- navigation ----------

const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
const docY = (el) => el.getBoundingClientRect().top + window.scrollY;

// Content above the reader (fonts, the contents list) can still shift after a
// jump, so the target stays pinned until its position holds for two checks
// (or ~2.5 s pass). Any user input ends it immediately.
let pin = null;

function stopPin() {
  if (pin) clearTimeout(pin.timer);
  pin = null;
}

function jump(n) {
  n = clamp(n);
  stopPin();
  aim = null;
  visible.clear(); // stale after an instant jump; the observer refills it
  setCurrent(n);
  const sheet = sheetFor(n);
  sheet.scrollIntoView({ block: 'start' });
  pin = { n, y: docY(sheet), top: sheet.getBoundingClientRect().top, stable: 0,
          born: performance.now(), timer: 0 };
  pin.timer = setTimeout(tick, 120);
}

function tick() {
  if (!pin) return;
  const sheet = sheetFor(pin.n);
  const now = performance.now();
  if (!sheet || now - pin.born > 10000) return stopPin();
  const y = docY(sheet);
  const top = sheet.getBoundingClientRect().top;
  if (Math.abs(y - pin.y) > 1 || Math.abs(top - pin.top) > 1) {
    sheet.scrollIntoView({ block: 'start' });
    pin.y = docY(sheet);
    pin.top = sheet.getBoundingClientRect().top;
    pin.stable = 0;
  } else if (loaded.has(pin.n) || failed.has(pin.n)) {
    pin.stable++;
  }
  if (pin.stable >= 2 || now - pin.born > 2500) return stopPin();
  pin.timer = setTimeout(tick, 120);
}

// prev/next aim from the last target, so double taps during a smooth scroll advance twice
let aim = null;
let aimTimer = 0;
function step(delta) {
  stopPin();
  const n = clamp((aim ?? current) + delta);
  aim = n;
  clearTimeout(aimTimer);
  aimTimer = setTimeout(() => { aim = null; }, 1200);
  sheetFor(n)?.scrollIntoView({ block: 'start', behavior: reduceMotion.matches ? 'auto' : 'smooth' });
}

// Real user input ends any automatic scrolling. Taps on prev/next are exempt so a
// quick double tap still advances from the pending target.
function stopAuto(e) {
  if (e.target instanceof Element && e.target.closest('#prev, #next')) return;
  stopPin();
  aim = null;
}
for (const type of ['wheel', 'touchstart', 'pointerdown', 'keydown']) {
  window.addEventListener(type, stopAuto, { passive: true, capture: true });
}

function setUrlPage(n) {
  const url = new URL(location.href);
  url.searchParams.set('p', n);
  history.replaceState(history.state, '', url.pathname + url.search + url.hash);
}

const wide = matchMedia('(min-width: 60rem)');

function wire() {
  prevBtn?.addEventListener('click', () => step(-1));
  nextBtn?.addEventListener('click', () => step(1));

  for (const link of document.querySelectorAll('.lessons a[data-page]')) {
    link.addEventListener('click', (e) => {
      if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; // new tab etc.
      e.preventDefault();
      const n = clamp(parseInt(link.dataset.page, 10) || 1);
      if (toc && !wide.matches) toc.open = false; // close first so the jump lands right
      setUrlPage(n);
      jump(n);
    });
  }

  gotoForm?.addEventListener('submit', (e) => {
    const n = parseInt(gotoInput?.value, 10);
    if (!(n >= 1)) return; // let the browser handle it
    e.preventDefault();
    const target = clamp(n);
    if (gotoInput) { gotoInput.value = target; gotoInput.blur(); } // blur closes the phone keyboard
    setUrlPage(target);
    jump(target);
  });
}

// ---------- open ----------

function open() {
  if (!base || !sizes.length) {
    status(ERROR_TEXT);
    if (prevBtn) prevBtn.disabled = true;
    if (nextBtn) nextBtn.disabled = true;
    return;
  }
  if (toc && wide.matches) toc.open = true;
  history.scrollRestoration = 'manual'; // ?p=N is our restore point
  status('');
  build();
  wire();
  const requested = parseInt(new URLSearchParams(location.search).get('p'), 10);
  if (requested > 1) jump(requested);
  else setCurrent(1);
}

if (host) open();
