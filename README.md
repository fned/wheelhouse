# Wheelhouse

Options desk for selling covered calls and cash-secured puts, built to run on an iPhone home screen.

- `web/coach/` is Daybreak, a day trading coach: 10 strategies from low to high risk, money needed and profit for each, a trade checker, a journal and a watchlist that reads the same price data.
- `web/` is the app (one HTML page; your trades stay in the browser on your device).
- `scripts/fetch.py` downloads delayed prices, daily history and weekly option chains from Yahoo Finance (via yfinance) for every symbol in `symbols.txt` and `scan.txt`.
- `.github/workflows/prices.yml` runs that every 15 minutes during US market hours and publishes the site to GitHub Pages.

Setup: make the repo public, then Settings → Pages → Source: Deploy from a branch, branch gh-pages, folder / (root).
On iPhone: open the Pages link in Safari → Share → Add to Home Screen.
