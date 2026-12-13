# Fills past weeks of history/weekly.json from MarketData.app historical end-of-day option chains.
# Runs only when the workflow is started with repository_dispatch type "backfill" and the
# MARKETDATA_TOKEN secret is set. Only missing weeks are requested.
import json, os, re, sys, time, urllib.request, urllib.error
from datetime import date, timedelta
import yfinance as yf

TOKEN = os.environ.get('MARKETDATA_TOKEN', '').strip()
WEEKS = int(os.environ.get('BACKFILL_WEEKS', '8'))
if not TOKEN:
    print('No MARKETDATA_TOKEN secret, skipping backfill')
    sys.exit(0)

def read_list(path):
    if not os.path.exists(path):
        return []
    return [c for c in (re.sub(r'[^A-Z0-9.\-]', '', x.upper())[:10] for x in re.split(r'[\s,;]+', open(path).read())) if c]

def chain(sym, day, exp):
    url = f'https://api.marketdata.app/v1/options/chain/{sym}/?date={day}&expiration={exp}&strikeLimit=6'
    req = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + TOKEN, 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', 'replace')[:300]
        print(sym, day, exp, 'HTTP', e.code, body)
        return {'s': 'error', 'code': e.code}
    except Exception as e:
        print(sym, day, exp, 'failed', e)
        return {'s': 'error'}

path = 'history/weekly.json'
try:
    weekly = json.load(open(path))
except Exception:
    weekly = {}
syms = read_list('symbols.txt')
today = date.today()
this_fri = today + timedelta(days=(4 - today.weekday()) % 7) if today.weekday() < 5 else today - timedelta(days=today.weekday() - 4)
fridays = [this_fri - timedelta(days=7 * i) for i in range(1, WEEKS + 1)] if this_fri >= today else [this_fri - timedelta(days=7 * i) for i in range(0, WEEKS)]
stop = False
for sym in syms:
    if stop:
        break
    wk = weekly.setdefault(sym, {})
    try:
        h = yf.Ticker(sym).history(period='6mo', interval='1d', auto_adjust=False)
        closes = {idx.strftime('%Y-%m-%d'): round(float(r['Close']), 2) for idx, r in h.iterrows()}
    except Exception as e:
        print(sym, 'history failed', e)
        closes = {}
    for fri in fridays:
        have = [e for e in wk if 0 <= (fri - date.fromisoformat(e)).days <= 1]
        if have:
            continue
        got = None
        for mon in (fri - timedelta(days=4), fri - timedelta(days=3)):
            for exp in (fri, fri - timedelta(days=1)):
                j = chain(sym, mon.isoformat(), exp.isoformat())
                if j.get('code') in (401, 402, 403, 429):
                    stop = True
                    break
                if j.get('s') == 'ok' and j.get('strike'):
                    got = (mon, exp, j)
                    break
                time.sleep(0.3)
            if got or stop:
                break
        if stop:
            break
        if not got:
            print(sym, fri, 'no data')
            continue
        mon, exp, j = got
        n = len(j['strike'])
        rows = {}
        for i in range(n):
            rows.setdefault(float(j['strike'][i]), {})[j['side'][i]] = {
                'b': float(j['bid'][i] or 0), 'a': float(j['ask'][i] or 0), 'l': float(j['last'][i] or 0) if j.get('last') else 0,
                'iv': round(float(j['iv'][i] or 0), 4) if j.get('iv') else 0}
        px = float(j['underlyingPrice'][0] or 0)
        both = [k for k, v in rows.items() if 'call' in v and 'put' in v]
        if not both or not px:
            continue
        K = min(both, key=lambda k: abs(k - px))
        e = exp.isoformat()
        rec = {'at': mon.isoformat() + ' close', 'src': 'md', 'px': round(px, 2), 'K': K, 'c': rows[K]['call'], 'p': rows[K]['put']}
        if e in closes:
            rec['close'] = closes[e]
        wk[e] = rec
        print('backfilled', sym, e, K, rec['c']['b'], rec['p']['b'])
        time.sleep(0.3)
os.makedirs('history', exist_ok=True)
with open(path, 'w') as f:
    json.dump(weekly, f, separators=(',', ':'), sort_keys=True)
