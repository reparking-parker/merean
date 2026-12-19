import './ink-grain.js';

// sievphov: quiet reveal-on-scroll for blocks below the fold (not loaded on book pages).
// Only opacity and transform change, so nothing shifts. Blocks already on screen when the
// page opens are left alone, and nothing happens under prefers-reduced-motion.
const ITEMS = [
  '.levels .section-title', '.level-title', '.tiles > li', '.how .section-title',
  '.step', '.points > li', '.subject-title', '.shelf > li', '.page-about main > section',
].join(',');

if (!matchMedia('(prefers-reduced-motion: reduce)').matches && 'IntersectionObserver' in window) {
  const io = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      e.target.classList.remove('reveal-wait');
      io.unobserve(e.target);
    }
  }, { rootMargin: '0px 0px -6% 0px' });

  const fold = innerHeight;
  const seen = new Map(); // parent -> count, for a short stagger among siblings
  for (const el of document.querySelectorAll(ITEMS)) {
    if (el.getBoundingClientRect().top < fold) continue;
    const n = seen.get(el.parentNode) || 0;
    seen.set(el.parentNode, n + 1);
    el.style.setProperty('--d', (n % 6) * 40 + 'ms');
    el.classList.add('reveal', 'reveal-wait');
    io.observe(el);
  }
}

// the grade strip on the home page only runs while it is on screen
const strip = document.querySelector('.strip');
if (strip && 'IntersectionObserver' in window) {
  new IntersectionObserver(([e]) => strip.classList.toggle('is-off', !e.isIntersecting)).observe(strip);
}
