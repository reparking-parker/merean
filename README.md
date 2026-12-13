<p align="center">
  <a href="https://sievphov.reparked.dev"><img src="docs/banner.webp" alt="sievphov: free school textbooks for Cambodian students, grades 1 to 12" width="100%"></a>
</p>

<p align="center">
  <b>Free Cambodian school textbooks and answer books, grade 1 to 12, in one place.</b><br>
  No account, no app, no ads. Pick a grade, pick a book, read it on your phone.
</p>

<p align="center">
  <a href="https://sievphov.reparked.dev"><img alt="Open the site" src="https://img.shields.io/badge/open-sievphov.reparked.dev-e8772e?style=flat-square&labelColor=161513"></a>
  <img alt="394 books" src="https://img.shields.io/badge/books-394-e8772e?style=flat-square&labelColor=161513">
  <img alt="No framework" src="https://img.shields.io/badge/framework-none-e8772e?style=flat-square&labelColor=161513">
  <a href="LICENSE"><img alt="MIT licence for the code" src="https://img.shields.io/badge/code-MIT-e8772e?style=flat-square&labelColor=161513"></a>
</p>

<p align="center">
  <img src="docs/screenshot.webp" alt="The sievphov home page in a browser, and the Grade 9 page and the book reader on phones" width="100%">
</p>

## What it is

**sievphov** (សៀវភៅ, "book") is a free library of the textbooks Cambodian students use at school,
from grade 1 to grade 12, with the answer books next to them and a shelf of
general books. You find your grade, tap a book, and read it in the browser or
save the PDF.

It is built for students on cheap Android phones and prepaid data: small static
pages, no sign-up, no ads, no analytics, nothing to install.

| | |
|---|---|
| **96** textbooks | grades 1 to 12 |
| **107** answer books | linked from the textbook they go with |
| **191** general books | self-development, business, leadership and more |

The books belong to Cambodia's Ministry of Education, Youth and Sport. sievphov is
an unofficial mirror and is not connected to the Ministry.

The site used to be called merean and lived at merean.reparked.dev. Old links
still work and send you to the same page here. It is not connected to the
Merean app.

## Features

- **Books by grade and subject.** Primary, lower secondary and upper secondary,
  each grade split into subjects with their own icons and the books' real covers.
- **Search in English or Khmer.** "math grade 9", "ថ្នាក់ទី៩" or "គណិតវិទ្យា" all
  work, with Khmer or Arabic digits.
- **Reader in the page.** Every page is a small picture, and only the ones near
  where you are are loaded, so a book opens fast and stays smooth on low-end
  phones. Jump to a lesson from the contents list or type a page number, and
  share a link to a page with `?p=`.
- **Download the PDF** to read offline, one file per book.
- **Fast and light.** Plain HTML and CSS with a few small scripts, no framework,
  a subset Khmer heading font, and covers of about 12 KB each.
- **Easy to read.** English UI, with Khmer kept for book titles, grade and
  subject names.

## How it works

```mermaid
flowchart LR
    A[Source catalog] -->|build_catalog.py| B[data/catalog.json]
    B -->|download.py + merge.py| C[One PDF per book]
    C -->|upload_r2.py| D[(Cloudflare R2)]
    C -->|make_pages.py + upload_pages.py| D
    C -->|make_covers.py| E[site/assets/covers]
    B -->|build_site.py| F[site/]
    E --> F
    F -->|GitHub Pages| G[sievphov.reparked.dev]
    D -->|reader and downloads| G
```

- `scripts/build_site.py` turns `data/catalog.json` into the whole static site
  in `site/`: home page, grade pages, one page per book, `books.json` for search,
  and the sitemap. The generated `site/` is committed.
- Pushing to `main` deploys `site/` with GitHub Pages
  (`.github/workflows/pages.yml`), so **`main` is live**. Changes go through a
  pull request.
- The PDFs and the page images live in a Cloudflare R2 bucket, not in git. The
  reader shows the page images; the download button links to the PDF.

## Run it locally

You need Python 3. The site builds from the catalog alone, without the PDFs.

```bash
git clone https://github.com/reparking-parker/sievphov
cd sievphov
python scripts/build_site.py      # regenerate site/ from data/catalog.json
python scripts/serve.py           # http://127.0.0.1:8771/
```

The reader loads page images from R2, so books open without the PDFs.
`serve.py` also serves local PDFs under `/books/` with byte ranges and local
page images under `/pages/`, if you have them: `~/Desktop/merean-books` and
`~/Desktop/merean-pages`, or the folders set in `SIEVPHOV_BOOKS` and
`SIEVPHOV_PAGES` (the older `MEREAN_` names still work).

## Rebuilding the library

Only needed when the books themselves change. These steps need the PDFs and a
few packages (`requests`, `pikepdf`, `pypdfium2`, `pillow`, `boto3`).

| Step | Script | What it does |
|---|---|---|
| 1 | `build_catalog.py` | Reads the source catalog and writes `data/catalog.json` |
| 2 | `download.py` | Downloads every page into `raw/` |
| 3 | `merge.py` | Joins each book into one PDF with bookmarks |
| 4 | `verify.py` | Checks that every book has its PDF with the right page count |
| 5 | `lesson_pages.py` | Finds the start page of each lesson in books merged from per-lesson PDFs |
| 6 | `make_covers.py` | Renders a small WebP cover for each book |
| 7 | `upload_r2.py` | Uploads the PDFs to R2 (needs `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`) |
| 8 | `make_pages.py` | Renders every page to a WebP image and writes `data/page_sizes.json` |
| 9 | `upload_pages.py` | Uploads the page images to R2 (same keys as `upload_r2.py`) |
| 10 | `build_site.py` | Regenerates `site/` |

## Project layout

```
site/      the generated site, published by GitHub Pages
scripts/   catalog, download, merge, verify, lesson pages, covers, page images, upload, build
data/      catalog.json plus the page-count, lesson-page and cover manifests
docs/      images for this README
redirect/  the page that sends old merean.reparked.dev links here
```

## Rights holders

If you hold the rights to a book here and want it removed or corrected, please
[open an issue](https://github.com/reparking-parker/sievphov/issues). It will be
dealt with quickly.

## License

The site code and scripts are under the [MIT License](LICENSE). The book
contents belong to Cambodia's Ministry of Education, Youth and Sport and are not
covered by this licence.
