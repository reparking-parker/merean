// merean glass experiment: puts liquid glass (github.com/bilalgursen/liquid-glass, MIT,
// copied verbatim into ./liquid-glass) behind a few surfaces of the static pages that
// scripts/build_site.py makes. The HTML stays as built: this script finds the elements by
// class, marks them as glass hosts and renders one GlassLayer into each through a portal.
//
// Loaded only on the home page and the grade/general pages, never on book pages, because
// the PDF reader needs the phone's graphics chip more than the glass does.
//
// Skipped (the CSS look in glass.css stays) when there is no WebGL2, when the browser asks
// to save data, or on phones that report 2 GB of memory or less. ?glass=1 forces it on,
// ?glass=0 forces it off.
import { createPortal } from 'react-dom'
import { createRoot } from 'react-dom/client'
import { flushSync } from 'react-dom'
import { GlassLayer, type GlassLayerProps } from './liquid-glass/glass-layer'

type Spec = { sel: string; props: GlassLayerProps }

// Blue-black tint so the glass reads as part of the page; a faint light-blue rim.
const DARK_OPTICS = { tintColor: '#0b1016', borderColor: '#9fd4ff', borderAlpha: 0.28, borderWidth: 1 }

const SPECS: Spec[] = [
  // Pinned header: the page scrolls under it, so this is where the bend shows most.
  { sel: '.site-head', props: { material: 'clear', tint: 0.55, blur: 10, swell: false, optics: { ...DARK_OPTICS, borderAlpha: 0 } } },
  // Search box sits over the bottom of the cover fan.
  { sel: 'form.search', props: { material: 'clear', tint: 0.5, blur: 4, swell: false, optics: DARK_OPTICS } },
  // Grade tiles and the general-books card: links, so they swell under a finger.
  { sel: 'a.grade', props: { material: 'clear', tint: 0.6, blur: 2, optics: DARK_OPTICS } },
  { sel: 'a.card-link', props: { material: 'clear', tint: 0.6, blur: 2, optics: DARK_OPTICS } },
  // Grade page: the pinned row of subject chips. Each chip is its own glass, because the row
  // scrolls sideways on phones and a canvas inside a scrolling box would scroll away with it.
  { sel: '.chips.subjects > .chip', props: { material: 'clear', tint: 0.5, blur: 6, optics: DARK_OPTICS } },
]

function wanted(): boolean {
  const q = new URLSearchParams(location.search).get('glass')
  if (q === '0') return false
  const probe = document.createElement('canvas').getContext('webgl2')
  probe?.getExtension('WEBGL_lose_context')?.loseContext()
  if (!probe) return false
  if (q === '1') return true
  const nav = navigator as Navigator & { connection?: { saveData?: boolean }; deviceMemory?: number }
  if (nav.connection?.saveData) return false
  if (nav.deviceMemory !== undefined && nav.deviceMemory <= 2) return false
  return true
}

function start() {
  const hosts: { el: HTMLElement; props: GlassLayerProps }[] = []
  for (const { sel, props } of SPECS) {
    for (const el of document.querySelectorAll<HTMLElement>(sel)) {
      el.setAttribute('data-glass-host', '')
      hosts.push({ el, props })
    }
  }
  if (!hosts.length) return
  document.documentElement.classList.add('glass-on')

  const mount = document.createElement('div')
  mount.hidden = true
  document.body.append(mount)
  flushSync(() => {
    createRoot(mount).render(<>{hosts.map(({ el, props }, i) => createPortal(<GlassLayer {...props} />, el, String(i)))}</>)
  })
  // The library wants its canvas as the host's first child; a portal appends it last.
  for (const { el } of hosts) {
    const canvas = el.querySelector(':scope > canvas')
    if (canvas && el.firstChild !== canvas) el.insertBefore(canvas, el.firstChild)
  }
}

if (wanted()) start()
