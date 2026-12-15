# Runs in GitHub Actions: downloads delayed prices + weekly option chains with yfinance
# for every symbol in symbols.txt and scan.txt, writes site/data/<SYM>.json,
# and copies the app from web/ into site/.
import json, math, os, re, shutil, time
from datetime import date, datetime, timedelta, timezone
import yfinance as yf
from zoneinfo import ZoneInfo

# Weekly record: on the first market run of each week from Monday 10:00 ET, store the
# at-the-money call and put for that week's Friday expiry. Kept in history/weekly.json in the repo.
ET = ZoneInfo('America/New_York')
now_et = datetime.now(ET)
HIST_PATH = 'history/weekly.json'
try:
    weekly = json.load(open(HIST_PATH))
except Exception:
    weekly = {}
mins = now_et.hour * 60 + now_et.minute
can_record = now_et.weekday() < 5 and 600 <= mins <= 960
week_fri = (now_et.date() + timedelta(days=(4 - now_et.weekday()) % 7)) if now_et.weekday() < 5 else None

def clean(s):
    return re.sub(r'[^A-Z0-9.\-]', '', s.upper())[:10]

def read_list(path):
    if not os.path.exists(path):
        return []
    return [c for c in (clean(x) for x in re.split(r'[\s,;]+', open(path).read())) if c]

def num(v):
    try:
        v = float(v)
        return 0.0 if math.isnan(v) or math.isinf(v) else v
    except Exception:
        return 0.0

watch = set(read_list('symbols.txt'))
syms = list(dict.fromkeys(read_list('symbols.txt') + read_list('scan.txt')))[:120]
shutil.rmtree('site', ignore_errors=True)
shutil.copytree('web', 'site')
os.makedirs('site/data', exist_ok=True)

def write_chart(sym, t):
    # price history for the Back-check chart: today's 5-minute bars, last week's 30-minute bars,
    # daily for the last 2.5 years and weekly before that
    out = {'sym': sym, 'at': int(time.time() * 1000)}
    def bars(df, fmt):
        return [{'t': idx.strftime(fmt), 'c': round(num(r['Close']), 4), 'h': round(num(r['High']), 4), 'l': round(num(r['Low']), 4)}
                for idx, r in df.iterrows() if num(r['Close']) > 0]
    out['d1'] = bars(t.history(period='1d', interval='5m', auto_adjust=False), '%Y-%m-%dT%H:%M')
    out['w1'] = bars(t.history(period='5d', interval='30m', auto_adjust=False), '%Y-%m-%dT%H:%M')
    dly = bars(t.history(period='max', interval='1d', auto_adjust=False), '%Y-%m-%d')
    cut = (date.today() - timedelta(days=930)).isoformat()
    old = [x for x in dly if x['t'] < cut]
    wk, cur = [], None
    for x in old:
        k = datetime.strptime(x['t'], '%Y-%m-%d').isocalendar()[:2]
        if cur and cur[0] == k:
            b = cur[1]; b['c'] = x['c']; b['h'] = max(b['h'], x['h']); b['l'] = min(b['l'], x['l'])
        else:
            cur = (k, dict(x)); wk.append(cur[1])
    out['daily'] = wk + [x for x in dly if x['t'] >= cut]
    with open(f'site/data/{sym}.chart.json', 'w') as f:
        json.dump(out, f, separators=(',', ':'))

today = date.today()
ok = []
for sym in syms:
    try:
        t = yf.Ticker(sym)
        h = t.history(period='1mo', interval='1d', auto_adjust=False)
        hist = [{'d': idx.strftime('%Y-%m-%d'), 'o': round(num(r['Open']), 4), 'c': round(num(r['Close']), 4), 'v': int(num(r.get('Volume')))}
                for idx, r in h.iterrows() if num(r['Close']) > 0]
        price = prev = hi = lo = vol = avol = 0.0
        try:
            fi = t.fast_info
            price = num(fi['last_price'])
            prev = num(fi['previous_close'])
            hi = num(fi['day_high'])
            lo = num(fi['day_low'])
        except Exception:
            pass
        try:
            vol = num(fi['last_volume'])
            avol = num(fi['three_month_average_volume'])
        except Exception:
            pass
        if not vol and hist:
            vol = hist[-1]['v']
        if not avol and hist:
            avol = sum(x['v'] for x in hist) / len(hist)
        if not price and hist:
            price = hist[-1]['c']
        if not price:
            print(sym, 'no price, skipped')
            continue
        exps = {}
        try:
            for e in t.options:
                ed = datetime.strptime(e, '%Y-%m-%d').date()
                if ed < today or ed > today + timedelta(days=60 if sym in watch else 24):
                    continue
                oc = t.option_chain(e)
                ex = {'C': {}, 'P': {}}
                for side, df in (('C', oc.calls), ('P', oc.puts)):
                    for _, r in df.iterrows():
                        k = num(r['strike'])
                        if k < price * 0.7 or k > price * 1.3:
                            continue
                        key = ('%g' % k)
                        ex[side][key] = {'b': num(r.get('bid')), 'a': num(r.get('ask')),
                                         'l': num(r.get('lastPrice')), 'iv': round(num(r.get('impliedVolatility')), 4),
                                         'v': int(num(r.get('volume'))), 'oi': int(num(r.get('openInterest')))}
                exps[e] = ex
                time.sleep(0.3)
        except Exception as err:
            print(sym, 'options failed:', err)
        if sym in watch:
            wk = weekly.setdefault(sym, {})
            # fill Friday's close for past weeks
            closes = {x['d']: x['c'] for x in hist}
            for e, rec in wk.items():
                if 'close' not in rec and e in closes and (e < now_et.date().isoformat() or mins > 965):
                    rec['close'] = round(closes[e], 2)
            if can_record and week_fri:
                cands = [e for e in exps if 0 <= (week_fri - datetime.strptime(e, '%Y-%m-%d').date()).days <= 1]
                if cands:
                    e = max(cands)
                    if e not in wk:
                        ch = exps[e]
                        ks = sorted(float(k) for k in ch['C'] if k in ch['P'])
                        if ks:
                            K = min(ks, key=lambda k: abs(k - price))
                            key = '%g' % K
                            c, p_ = ch['C'][key], ch['P'][key]
                            wk[e] = {'at': now_et.strftime('%Y-%m-%d %H:%M'), 'px': round(price, 2), 'K': K,
                                     'c': {'b': c['b'], 'a': c['a'], 'l': c['l'], 'iv': c['iv']},
                                     'p': {'b': p_['b'], 'a': p_['a'], 'l': p_['l'], 'iv': p_['iv']}}
                            print('recorded week', sym, e, K)
        if sym in watch:
            try:
                write_chart(sym, t)
            except Exception as err:
                print(sym, 'chart failed:', err)
        with open(f'site/data/{sym}.json', 'w') as f:
            json.dump({'sym': sym, 'at': int(time.time() * 1000), 'price': round(price, 4), 'prev': round(prev, 4), 'hi': round(hi, 4), 'lo': round(lo, 4),
                       'vol': int(vol), 'avol': int(avol),
                       'hist': hist[-25:], 'exps': exps}, f, separators=(',', ':'))
        ok.append(sym)
        time.sleep(0.5)
    except Exception as err:
        print(sym, 'failed:', err)

try:
    fx = num(yf.Ticker('CAD=X').fast_info['last_price'])
    if 1 < fx < 2:
        with open('site/data/fx.json', 'w') as f:
            json.dump({'usdcad': round(fx, 5), 'at': int(time.time() * 1000)}, f)
except Exception as err:
    print('fx failed:', err)
os.makedirs('history', exist_ok=True)
with open(HIST_PATH, 'w') as f:
    json.dump(weekly, f, separators=(',', ':'), sort_keys=True)
shutil.copy(HIST_PATH, 'site/data/weekly.json')
with open('site/data/watch.json', 'w') as f:
    json.dump({'syms': read_list('symbols.txt')}, f)
with open('site/data/index.json', 'w') as f:
    json.dump({'at': int(time.time() * 1000), 'syms': sorted(ok)}, f)
print(f'Wrote {len(ok)} of {len(syms)} symbols')
if ok:
    d = json.load(open(f'site/data/{ok[0]}.json'))
    print('sample', ok[0], d['price'], len(d['hist']), {e: (len(x['C']), len(x['P'])) for e, x in d['exps'].items()})
