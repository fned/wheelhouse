// Runs in GitHub Actions: downloads delayed prices + option chains for every symbol
// in symbols.txt and scan.txt, writes site/data/<SYM>.json, and copies the app into site/.
import fs from 'node:fs';
const UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36';
const num = v => (Number.isFinite(+v) ? +v : 0);
const pad = n => String(n).padStart(2, '0');
const clean = s => s.toUpperCase().replace(/[^A-Z0-9.\-]/g, '').slice(0, 10);
const list = f => fs.existsSync(f) ? fs.readFileSync(f, 'utf8').split(/[\s,;]+/).map(clean).filter(Boolean) : [];
const syms = [...new Set([...list('symbols.txt'), ...list('scan.txt')])].slice(0, 120);

async function getJSON(url) {
  const r = await fetch(url, { headers: { 'User-Agent': UA, Accept: 'application/json' } });
  if (!r.ok) throw new Error(`HTTP ${r.status} ${url}`);
  return r.json();
}
async function history(sym) {
  try {
    const j = await getJSON(`https://query1.finance.yahoo.com/v8/finance/chart/${sym}?range=1mo&interval=1d`);
    const r = j?.chart?.result?.[0];
    if (r) {
      const off = num(r.meta?.gmtoffset), q = r.indicators?.quote?.[0] || {};
      const h = (r.timestamp || []).map((t, i) => {
        const d = new Date((num(t) + off) * 1000);
        return { d: `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`, o: num(q.open?.[i]), c: num(q.close?.[i]) };
      }).filter(x => x.c > 0);
      if (h.length) return { hist: h, price: num(r.meta?.regularMarketPrice) };
    }
  } catch (e) { console.log(sym, 'yahoo history failed:', e.message); }
  try {
    const j = await getJSON(`https://cdn.cboe.com/api/global/delayed_quotes/charts/historical/${sym}.json`);
    return { hist: (j?.data || []).slice(-25).map(x => ({ d: String(x.date).slice(0, 10), o: num(x.open), c: num(x.close) })).filter(x => x.c > 0), price: 0 };
  } catch (e) { console.log(sym, 'cboe history failed:', e.message); return { hist: [], price: 0 }; }
}
async function chains(sym) {
  const j = await getJSON(`https://cdn.cboe.com/api/global/delayed_quotes/options/${sym}.json`);
  const d = j?.data; if (!d) throw new Error('no data');
  const price = num(d.current_price) || num(d.close);
  const now = Date.now(), exps = {};
  for (const o of d.options || []) {
    const m = /^([A-Z.]+?)(\d{6})([CP])(\d{8})$/.exec(String(o.option || ''));
    if (!m) continue;
    const ds = `20${m[2].slice(0, 2)}-${m[2].slice(2, 4)}-${m[2].slice(4, 6)}`, t = Date.parse(ds + 'T21:00:00Z');
    if (t < now - 864e5 || t > now + 24 * 864e5) continue;
    const K = +(num(m[4]) / 1000).toFixed(3);
    if (price && (K < price * 0.7 || K > price * 1.3)) continue;
    const e = exps[ds] || (exps[ds] = { C: {}, P: {} });
    e[m[3]][K] = { b: num(o.bid), a: num(o.ask), l: num(o.last_trade_price), iv: num(o.iv) };
  }
  return { price, exps };
}

fs.rmSync('site', { recursive: true, force: true });
fs.cpSync('web', 'site', { recursive: true });
fs.mkdirSync('site/data', { recursive: true });
const ok = [];
for (let i = 0; i < syms.length; i += 5) {
  await Promise.all(syms.slice(i, i + 5).map(async sym => {
    try {
      const [c, h] = await Promise.all([chains(sym).catch(e => { console.log(sym, 'chain failed:', e.message); return null; }), history(sym)]);
      const price = c?.price || h.price || h.hist[h.hist.length - 1]?.c || 0;
      if (!price) { console.log(sym, 'no price, skipped'); return; }
      fs.writeFileSync(`site/data/${sym}.json`, JSON.stringify({ sym, at: Date.now(), price, hist: h.hist.slice(-25), exps: c?.exps || {} }));
      ok.push(sym);
    } catch (e) { console.log(sym, 'failed:', e.message); }
  }));
}
fs.writeFileSync('site/data/index.json', JSON.stringify({ at: Date.now(), syms: ok.sort() }));
console.log(`Wrote ${ok.length} of ${syms.length} symbols`);
