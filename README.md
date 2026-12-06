# Wheelhouse

Options desk for selling covered calls and cash-secured puts, built to run on an iPhone home screen.

- `web/` is the app (one HTML page; your trades stay in the browser on your device).
- `scripts/fetch.mjs` downloads delayed prices and weekly option chains (Cboe delayed quotes, Yahoo Finance daily history) for every symbol in `symbols.txt` and `scan.txt`.
- `.github/workflows/prices.yml` runs that every 15 minutes during US market hours and publishes the site to GitHub Pages.

Setup: make the repo public, then Settings → Pages → Source: GitHub Actions. Run the workflow once from the Actions tab.
On iPhone: open the Pages link in Safari → Share → Add to Home Screen.
