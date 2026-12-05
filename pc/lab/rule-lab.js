// Part D – tests cone-account rule versions on past windows (called by learning.py; research only, never trades).
// Usage: node rule-lab.js job.json result.json
// job = { cacheDir, predDir, markets: [{ id, index, stocks }], windows: [{ market, from, to, set }], regimes: { market: { date: label } },
//         versions: { id: params } }
// params = changes to the production RULES in pc/cone.js. The account itself is pc/cone.js – the SAME code the live trader
// and training use (fills at the next open, the cone limit order, dividends, costs, lessons learned only from earlier
// trades in the same test). Metrics come from pc/metrics.js, the same as training: total return, max fall, Sharpe,
// exposure, turnover … and the "hold all" and index benchmarks on the same dates and stocks.
// Predictions are made with data only up to each day (E.predictSeries – identical to E.predictAt, ~200× faster); they
// don't depend on the rules, so they are also cached in predDir and reused by every later learning cycle.
'use strict';
const fs = require('fs'), path = require('path'), zlib = require('zlib');
const E = require('../../app/web/engine.js');
const Cone = require('../cone.js'), Met = require('../metrics.js');
const [jobFile, outFile] = process.argv.slice(2);
const job = JSON.parse(fs.readFileSync(jobFile, 'utf8'));
const fileOf = (dir, sym) => path.join(dir, sym.replace(/[^A-Za-z0-9.^-]/g, '_') + '.json.gz');
const readGz = (f) => JSON.parse(zlib.gunzipSync(fs.readFileSync(f)).toString('utf8'));
fs.mkdirSync(job.predDir, { recursive: true });

function loadBars(sym) {
  try { const j = readGz(fileOf(job.cacheDir, sym)), b = j.bars || j; b.idx = Object.fromEntries(b.d.map((d, i) => [d, i])); b.divs = j.divs || {}; return b; } catch (e) { return null; }
}
/** Prediction summary (pc/cone.js signal) for one stock on each needed day; cached per stock and date. */
function predsFor(sym, b, idx, dates) {
  const f = fileOf(job.predDir, sym);
  let cache = {}; try { cache = readGz(f); } catch (e) { /* first time */ }
  let added = 0;
  const need = dates.filter((d) => cache[d] === undefined && b.idx[d] !== undefined && b.idx[d] >= 259);
  for (const d of dates) if (cache[d] === undefined && !need.includes(d)) { cache[d] = null; added++; }
  if (need.length) { const P = E.predictSeries(b, need); for (const d of need) { cache[d] = Cone.signal(P[d]); added++; } }
  if (added) fs.writeFileSync(f, zlib.gzipSync(JSON.stringify(cache)));
  return cache;
}

const out = { windows: [], started: new Date().toISOString(), basis: 'pc/cone.js + pc/metrics.js (total return, costs, cone limit, lessons without look-ahead)' };
for (const m of job.markets) {
  const idx = loadBars(m.index); if (!idx) continue;
  const bars = {}; for (const s of m.stocks) { const b = loadBars(s); if (b && b.d.length > 600) bars[s] = b; }
  const syms = Object.keys(bars); if (!syms.length) continue;
  for (const w of job.windows.filter((x) => x.market === m.id)) {
    const t0 = Date.now(), D = idx.d.filter((d) => d >= w.from && d <= w.to);
    if (D.length < 20) continue;
    const preds = {}; for (const s of syms) preds[s] = predsFor(s, bars[s], idx, D);
    const H = Met.holdAll(bars, syms, D), ix = Met.indexReturn(idx, D);
    const row = { ...w, stocks: syms.length, sessions: D.length, hold: H ? H.ret : null, holdM: H, index: ix ? ix.ret : null, indexDd: ix ? ix.maxDd : null, res: {} };
    for (const [id, V] of Object.entries(job.versions)) {
      // the account starts in cash at D[0]'s close (decides that evening, first fills at D[1]'s open), like hold
      const r = Cone.simulate(V, preds, bars, syms, D, { regime: (job.regimes || {})[m.id] || {} }), C = r.account;
      const M = Met.summary({ values: r.values, capital: C.capital, trades: r.trades, costs: C.costs, divs: C.divs, traded: C.traded, heldDays: r.heldDays, slotDays: r.slotDays });
      M.why = r.trades.reduce((a, t) => ((a[t.reason] = (a[t.reason] || 0) + 1), a), {});
      M.held = r.trades.length ? r.trades.reduce((a, t) => a + t.k, 0) / r.trades.length : 0;
      M.blocked = r.blocked.length;
      row.res[id] = M;
    }
    row.seconds = Math.round((Date.now() - t0) / 1000);
    out.windows.push(row);
    process.stderr.write(`${m.id} ${w.set} ${w.from}→${w.to}: ${row.seconds}s\n`);
  }
}
out.finished = new Date().toISOString();
fs.writeFileSync(outFile, JSON.stringify(out));
