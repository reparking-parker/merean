# merean.reparked.dev redirect

The site was called merean and lived at merean.reparked.dev. These files keep
old links working: every page on the old address sends the visitor to the same
path on sievphov.reparked.dev (`/grade-9/math-book/?p=13` goes to
`https://sievphov.reparked.dev/grade-9/math-book/?p=13`).

GitHub Pages gives each repository one custom domain, so these files live in a
second, public repository whose Pages site uses merean.reparked.dev:

1. Copy this folder to the root of the new repository.
2. Settings > Pages: deploy from branch `main`, folder `/ (root)`.
3. Custom domain: `merean.reparked.dev`, then tick Enforce HTTPS.

Pages serves `404.html` for every path that has no file, so one page covers
the whole site. The DNS record for merean (a CNAME to the GitHub Pages host)
stays as it is.
