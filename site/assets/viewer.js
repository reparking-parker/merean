import * as pdfjs from 'https://cdn.jsdelivr.net/npm/pdfjs-dist@4.7.76/build/pdf.min.mjs';

pdfjs.GlobalWorkerOptions.workerSrc =
  'https://cdn.jsdelivr.net/npm/pdfjs-dist@4.7.76/build/pdf.worker.min.mjs';

const host = document.getElementById('viewer');
const statusEl = document.getElementById('status');
const pageEl = document.getElementById('page');
const countEl = document.getElementById('count');
const prevBtn = document.getElementById('prev');
const nextBtn = document.getElementById('next');

let doc = null;
let current = 1;
const rendered = new Set();
const tasks = new Map();

function paintStatus(text) {
  statusEl.textContent = text;
}

function sheetFor(n) {
  return host.children[n - 1];
}

async function render(n) {
  if (!doc || rendered.has(n) || tasks.has(n)) return;
  const sheet = sheetFor(n);
  if (!sheet) return;

  const page = await doc.getPage(n);
  const base = page.getViewport({ scale: 1 });
  const target = Math.min(window.innerWidth - 40, 860);
  const viewport = page.getViewport({ scale: Math.min(2, target / base.width) });

  const canvas = document.createElement('canvas');
  canvas.width = Math.round(viewport.width);
  canvas.height = Math.round(viewport.height);
  canvas.style.aspectRatio = `${viewport.width} / ${viewport.height}`;

  const task = page.render({ canvasContext: canvas.getContext('2d'), viewport });
  tasks.set(n, task);
  try {
    await task.promise;
    sheet.replaceChildren(canvas);
    rendered.add(n);
  } catch (err) {
    if (err?.name !== 'RenderingCancelledException') console.error(err);
  } finally {
    tasks.delete(n);
  }
}

function go(n, smooth = true) {
  if (!doc) return;
  current = Math.max(1, Math.min(doc.numPages, n));
  pageEl.textContent = String(current);
  prevBtn.disabled = current === 1;
  nextBtn.disabled = current === doc.numPages;
  sheetFor(current)?.scrollIntoView({ block: 'start', behavior: smooth ? 'smooth' : 'auto' });
}

// placeholders grow as pages above them load, so re-pin while that settles
async function pin(n) {
  for (let i = 0; i < 4; i++) {
    await render(n);
    sheetFor(n)?.scrollIntoView({ block: 'start', behavior: 'auto' });
    await new Promise((r) => setTimeout(r, 180));
  }
}

function mark(n) {
  pageEl.textContent = String(n);
  prevBtn.disabled = n === 1;
  nextBtn.disabled = n === doc.numPages;
}

async function open() {
  const file = host.dataset.file;
  paintStatus('កំពុងបើក…');
  try {
    doc = await pdfjs.getDocument({ url: file }).promise;
  } catch (err) {
    paintStatus('បើកមិនបានទេ។ សូមទាញយក PDF ជំនួសវិញ។');
    console.error(err);
    return;
  }

  countEl.textContent = String(doc.numPages);
  paintStatus('');

  const observer = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (entry.isIntersecting) render(Number(entry.target.dataset.page));
    }
  }, { rootMargin: '800px 0px' });

  for (let n = 1; n <= doc.numPages; n++) {
    const sheet = document.createElement('div');
    sheet.className = 'sheet';
    sheet.dataset.page = n;
    sheet.append(Object.assign(document.createElement('span'), { className: 'label', textContent: String(n) }));
    host.append(sheet);
    observer.observe(sheet);
    doc.getPage(n).then((p) => {
      const v = p.getViewport({ scale: 1 });
      sheet.style.aspectRatio = `${v.width} / ${v.height}`;
    });
  }

  const start = Math.max(1, Math.min(doc.numPages, Number(new URLSearchParams(location.search).get('p')) || 1));
  mark(start);
  current = start;
  render(start).then(() => {
    if (start > 1) pin(start);
    else paintStatus('');
  });

  new IntersectionObserver((entries) => {
    const visible = entries.filter((e) => e.isIntersecting);
    if (!visible.length) return;
    const first = visible.sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0];
    const n = Number(first.target.dataset.page);
    current = n;
    mark(n);
  }, { threshold: 0.2 });

  // page indicator follows scrolling
  const spy = new IntersectionObserver((entries) => {
    const visible = entries.filter((e) => e.isIntersecting);
    if (!visible.length) return;
    visible.sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
    const n = Number(visible[0].target.dataset.page);
    if (n !== current) { current = n; mark(n); }
  }, { rootMargin: `-45% 0px -45% 0px` });
  for (const sheet of host.children) spy.observe(sheet);
}

prevBtn.addEventListener('click', () => go(current - 1));
nextBtn.addEventListener('click', () => go(current + 1));

for (const link of document.querySelectorAll('.lessons a')) {
  link.addEventListener('click', (e) => {
    e.preventDefault();
    const n = Number(link.dataset.page);
    go(n);
    pin(n);
    history.replaceState(null, '', `?p=${n}`);
  });
}

open();
