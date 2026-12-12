// Book reader: lazy pdf.js rendering tuned for cheap phones and prepaid data.
// DOM contract: #viewer[data-file][data-pages], #status, #page, #count, #prev, #next,
// .lessons a[data-page], form#goto, details#toc, ?p=N deep links.

const PDFJS = 'https://cdn.jsdelivr.net/npm/pdfjs-dist@4.7.76';
const ERROR_TEXT = 'Could not open this book. Please download the PDF instead.';
const DEFAULT_RATIO = '1 / 1.4142'; // A4 until the PDF tells us otherwise
const KEEP_BEFORE = 3;   // canvases kept above the visible range
const KEEP_AFTER = 5;    // ...and below it
const MAX_RENDERS = 2;   // renders in flight at once
const MAX_PIXELS = 3e6;  // per-page canvas cap (~12 MB of RGBA)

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

const km = (n) => String(n); // page numbers are shown in Arabic digits (English UI)
const status = (text) => { if (statusEl) statusEl.textContent = text; };

let doc = null;
let total = Math.max(1, parseInt(host?.dataset.pages, 10) || 1);
let current = 1;
let defaultRatio = DEFAULT_RATIO;
const sheets = [];             // sheets[n - 1] is page n
const measured = new Set();    // pages whose real aspect ratio is applied
const rendered = new Map();    // n -> { page, width } (width = viewer width when drawn)
const jobs = new Map();        // n -> in-flight render job
const failed = new Set();
const visible = new Set();     // pages intersecting the viewport
const middle = new Set();      // pages crossing the middle line (current page)

const clamp = (n) => Math.max(1, Math.min(total, n));
const sheetFor = (n) => sheets[n - 1];

function label(n) {
  const span = document.createElement('span');
  span.className = 'label';
  span.textContent = km(n);
  return span;
}

// ---------- placeholders ----------

// Each sheet's box comes only from width:100% + aspect-ratio, so the page can be
// laid out (and deep-linked) before any PDF bytes arrive.
function setCount(n) {
  total = Math.max(1, n);
  const frag = document.createDocumentFragment();
  while (sheets.length < total) {
    const p = sheets.length + 1;
    const sheet = document.createElement('div');
    sheet.className = 'sheet';
    sheet.dataset.page = p;
    sheet.style.aspectRatio = defaultRatio;
    sheet.append(label(p));
    sheets.push(sheet);
    frag.append(sheet);
    visIO.observe(sheet);
    midIO.observe(sheet);
  }
  host.append(frag);
  while (sheets.length > total) {
    const p = sheets.length;
    unload(p);
    const sheet = sheets.pop();
    visIO.unobserve(sheet);
    midIO.unobserve(sheet);
    visible.delete(p);
    middle.delete(p);
    measured.delete(p);
    failed.delete(p);
    sheet.remove();
  }
  if (countEl) countEl.textContent = km(total);
  if (gotoInput) gotoInput.max = total;
  if (current > total) setCurrent(total);
  else paintIndicator();
}

function ratioOf(page) {
  const v = page.getViewport({ scale: 1 }); // honours /Rotate
  return `${Math.round(v.width * 100) / 100} / ${Math.round(v.height * 100) / 100}`;
}

function measure(n, page) {
  const sheet = sheetFor(n);
  if (!sheet) return;
  measured.add(n);
  const ratio = ratioOf(page);
  if (sheet.style.aspectRatio !== ratio) sheet.style.aspectRatio = ratio;
}

// ---------- current page ----------

function paintIndicator() {
  if (pageEl) pageEl.textContent = km(current);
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

// Visible (or nearly visible) pages decide what to draw and what to free.
const visIO = new IntersectionObserver((entries) => {
  for (const e of entries) {
    const n = Number(e.target.dataset.page);
    if (e.isIntersecting) visible.add(n); else visible.delete(n);
  }
  schedule();
}, { rootMargin: '50% 0px' }); // start drawing half a screen before a page scrolls in

// ---------- rendering ----------

function visibleRange() {
  if (!visible.size) return [current, current];
  return [Math.min(...visible), Math.max(...visible)];
}

function density() {
  const lowMemory = navigator.deviceMemory && navigator.deviceMemory <= 2;
  return Math.min(window.devicePixelRatio || 1, lowMemory ? 1.5 : 2);
}

function freeCanvas(canvas) {
  if (canvas) canvas.width = canvas.height = 0; // releases the bitmap right away
}

// Swap a drawn page back to its label; the sheet keeps its size (aspect-ratio).
function unload(n) {
  jobs.get(n)?.cancel();
  const sheet = sheetFor(n);
  const entry = rendered.get(n);
  if (entry && sheet) {
    freeCanvas(sheet.querySelector('canvas'));
    sheet.replaceChildren(label(n));
    sheet.classList.remove('is-rendered');
    rendered.delete(n);
    entry.page.cleanup();
  }
  if (failed.delete(n)) sheet?.classList.remove('is-error'); // retry when it comes back
}

let queue = [];
let scheduled = false;
function schedule() {
  if (scheduled) return;
  scheduled = true;
  queueMicrotask(() => { scheduled = false; plan(); });
}

function plan() {
  if (!doc) return;
  const [lo, hi] = visibleRange();
  const keepLo = lo - KEEP_BEFORE;
  const keepHi = hi + KEEP_AFTER;
  for (const n of [...jobs.keys()]) if (n < keepLo || n > keepHi) jobs.get(n).cancel();
  for (const n of [...rendered.keys(), ...failed]) if (n < keepLo || n > keepHi) unload(n);

  // Draw what's on screen plus a small prefetch; re-draw pages whose canvas was
  // made for a very different viewer width (rotation, window resize).
  const width = host.clientWidth;
  queue = [];
  for (let n = Math.max(1, lo - 1); n <= Math.min(total, hi + 2); n++) {
    if (jobs.has(n) || failed.has(n)) continue;
    const r = rendered.get(n);
    if (!r || Math.abs(r.width - width) > r.width * 0.15) queue.push(n);
  }
  pump();
}

function pump() {
  while (jobs.size < MAX_RENDERS && queue.length) {
    // nearest to the current page first; ties go to the page below
    queue.sort((a, b) => Math.abs(a - current) - Math.abs(b - current) || b - a);
    render(queue.shift());
  }
}

async function render(n) {
  const sheet = sheetFor(n);
  if (!sheet) return;
  const job = {
    cancelled: false,
    task: null,
    cancel() {
      this.cancelled = true;
      this.task?.cancel();
      if (jobs.get(n) === this) jobs.delete(n); // free the slot now
    },
  };
  jobs.set(n, job);
  let page = null;
  let canvas = null;
  try {
    page = await doc.getPage(n);
    if (job.cancelled) throw new Error('cancelled');
    measure(n, page); // only now, right before drawing

    const width = host.clientWidth;
    const cssWidth = sheet.clientWidth || width || 360;
    const base = page.getViewport({ scale: 1 });
    let scale = (cssWidth * density()) / base.width;
    const pixels = base.width * base.height * scale * scale;
    if (pixels > MAX_PIXELS) scale *= Math.sqrt(MAX_PIXELS / pixels);
    const viewport = page.getViewport({ scale });

    canvas = document.createElement('canvas');
    canvas.width = Math.floor(viewport.width);
    canvas.height = Math.floor(viewport.height);
    canvas.style.width = '100%';
    canvas.style.height = '100%';
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('aria-label', `Page ${km(n)}`);
    job.task = page.render({ canvasContext: canvas.getContext('2d', { alpha: false }), viewport });
    await job.task.promise;
    if (job.cancelled) throw new Error('cancelled');

    freeCanvas(sheet.querySelector('canvas')); // old canvas when re-drawing at a new width
    sheet.replaceChildren(canvas);
    sheet.classList.add('is-rendered');
    rendered.set(n, { page, width });
  } catch (err) {
    freeCanvas(canvas);
    if (job.cancelled || err?.name === 'RenderingCancelledException') {
      if (page && !rendered.has(n)) page.cleanup();
    } else {
      console.error(err);
      failed.add(n);
      sheet.classList.add('is-error');
    }
  } finally {
    if (jobs.get(n) === job) jobs.delete(n);
    pump();
  }
}

// ---------- navigation ----------

const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
const docY = (el) => el.getBoundingClientRect().top + window.scrollY;

// Pages above the target can change height as they get measured, so after a jump
// we keep the target pinned until it's drawn and its position holds for two checks
// (or ~2.5 s pass once the PDF is open). Any user input ends it immediately.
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
          since: doc ? performance.now() : 0, born: performance.now(), timer: 0 };
  pin.timer = setTimeout(tick, 120);
}

function tick() {
  if (!pin) return;
  const sheet = sheetFor(pin.n);
  const now = performance.now();
  if (!sheet || now - pin.born > 20000) return stopPin();
  if (doc && !pin.since) pin.since = now;
  const y = docY(sheet);
  const top = sheet.getBoundingClientRect().top;
  if (Math.abs(y - pin.y) > 1 || Math.abs(top - pin.top) > 1) {
    sheet.scrollIntoView({ block: 'start' });
    pin.y = docY(sheet);
    pin.top = sheet.getBoundingClientRect().top;
    pin.stable = 0;
  } else if (doc && (sheet.classList.contains('is-rendered') || sheet.classList.contains('is-error'))) {
    pin.stable++;
  }
  if (pin.stable >= 2 || (pin.since && now - pin.since > 2500)) return stopPin();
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
let touched = false;
function stopAuto(e) {
  if (e.target instanceof Element && e.target.closest('#prev, #next')) return;
  touched = true;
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

  let resizeTimer = 0;
  window.addEventListener('resize', () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(schedule, 250); // plan() re-draws on a big width change
  });
}

// ---------- open ----------

async function open() {
  if (toc && wide.matches) toc.open = true;
  history.scrollRestoration = 'manual'; // ?p=N is our restore point

  setCount(total);
  wire();

  const requested = parseInt(new URLSearchParams(location.search).get('p'), 10);
  const wanted = requested >= 1 ? requested : 1;
  if (wanted > 1) jump(wanted);
  else setCurrent(1);

  status('Opening…');
  try {
    const pdfjs = await import(`${PDFJS}/build/pdf.min.mjs`);
    pdfjs.GlobalWorkerOptions.workerSrc = `${PDFJS}/build/pdf.worker.min.mjs`;
    const task = pdfjs.getDocument({
      url: host.dataset.file,
      disableAutoFetch: true, // fetch only the byte ranges of pages we draw
      disableStream: true,
      isEvalSupported: false,
      cMapUrl: `${PDFJS}/cmaps/`,
      cMapPacked: true,
      standardFontDataUrl: `${PDFJS}/standard_fonts/`,
    });
    task.onProgress = ({ loaded, total: size }) => {
      if (size > 0 && !doc) status(`Opening… ${km(Math.min(100, Math.round((loaded / size) * 100)))}%`);
    };
    doc = await task.promise;
  } catch (err) {
    console.error(err);
    stopPin();
    status(ERROR_TEXT);
    visIO.disconnect();
    midIO.disconnect();
    host.replaceChildren();
    sheets.length = 0;
    if (prevBtn) prevBtn.disabled = true;
    if (nextBtn) nextBtn.disabled = true;
    return;
  }
  status('');

  // Page 1's shape is the best guess for every page not yet measured.
  doc.getPage(1).then((page) => {
    defaultRatio = ratioOf(page);
    measure(1, page);
    for (let n = 2; n <= sheets.length; n++) {
      if (!measured.has(n)) sheets[n - 1].style.aspectRatio = defaultRatio;
    }
  }).catch(() => {});

  const before = total;
  setCount(doc.numPages);
  if (pin && pin.n > total) jump(total); // fewer pages than data-pages said
  // A deep link past the old placeholder count may fit the real page count.
  else if (wanted > before && total > before && !touched) jump(wanted);
  schedule();
}

if (host) open();
