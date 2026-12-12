// Builds src/main.tsx into ../site/assets/glass/glass.js (one minified ES module) and copies glass.css.
import { build } from 'esbuild'
import { copyFileSync, mkdirSync } from 'node:fs'

const out = new URL('../site/assets/glass/', import.meta.url)
mkdirSync(out, { recursive: true })
await build({
  entryPoints: [new URL('./src/main.tsx', import.meta.url).pathname],
  outfile: new URL('glass.js', out).pathname,
  bundle: true,
  minify: true,
  format: 'esm',
  target: ['es2020', 'safari15'],
  jsx: 'automatic',
  define: { 'process.env.NODE_ENV': '"production"' },
  legalComments: 'eof',
  logLevel: 'info',
})
copyFileSync(new URL('./src/glass.css', import.meta.url), new URL('glass.css', out))
