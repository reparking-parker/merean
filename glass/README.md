# Glass experiment (branch `experiment-liquid-glass`)

A demo, not the live site. It puts liquid glass from
[bilalgursen/liquid-glass](https://github.com/bilalgursen/liquid-glass) (MIT, commit
`7780238`) behind a few surfaces of the redesign, in black and light blue.

- `src/liquid-glass/` holds the library's `glass-layer.tsx`, `engine.ts`, `dom-snapshot.ts`
  and `LICENSE`, copied verbatim. Only GlassLayer is used, so the library's UI SDK
  dependency and Tailwind are not needed.
- `src/main.tsx` finds the header, the search box, the grade tiles, the general-books card and
  the grade pages' subject chips by class and renders one GlassLayer into each.
- `src/glass.css` is the black and light blue theme, and the frosted CSS look that stays
  when the glass does not run.

The glass is skipped (CSS look only) without WebGL2, under Save-Data, or on phones that
report 2 GB of memory or less. `?glass=1` forces it on, `?glass=0` off.
Book pages (the PDF reader) are not touched.

## Build

```
python3 scripts/build_site.py      # the normal site
cd glass && npm ci && npm run build # writes site/assets/glass/glass.js and glass.css
cd .. && python3 scripts/glass_inject.py  # adds the two tags to home, grade, general, about, 404
```

## Cost (home page, gzip)

| | before | after |
|---|---|---|
| HTML + CSS + JS + icons | 14.3 KB | 127.3 KB |
| of which glass.js | | 111.5 KB (React DOM is 64% of it) |

All glass surfaces share one WebGL2 context. A Preact build of the same code comes to
49 KB gzip but was not tested in a browser.
