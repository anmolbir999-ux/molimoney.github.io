// Part D – tests cone-account rule versions on past windows (called by learning.py; research only, never trades).
// Usage: node rule-lab.js job.json result.json
// job = { cacheDir, predDir, markets: [{ id, index, stocks }], windows: [{ market, from, to, set }], regimes: { market: { date: label } },
//         versions: { id: params } }
// params (production = the RULES in pc/moli-pc.js): sellOnSellCall, sellBelowCone, sellAboveCone, holdMax, coneZ, plus the
// experimental switches sellOnTrendDown (default true), minScore (0), skipRegimes ([]), skipLeanDown (false).
// The same money rules as the live cone account: equal slices, next-open fills, 0.10% cost + 0.05% slippage per side.
// Predictions come from E.predictAt with data only up to each day; they don't depend on the rules, so they are cached
// in predDir and reused by every later learning cycle (the slow part runs once per stock and day).
'use strict';
const fs = require('fs'), path = require('path'), zlib = require('zlib');
const E = require('../../app/web/engine.js');
const [jobFile, outFile] = process.argv.slice(2);
const job = JSON.parse(fs.readFileSync(jobFile, 'utf8'));
const COST = 0.10, SLIP = 0.05, CONE_DAYS = 10;
const r5 = (a) => a.slice(0, CONE_DAYS + 1).map((v) => +v.toPrecision(5)); // 5 digits is plenty, keeps the cache small
const fileOf = (dir, sym) => path.join(dir, sym.replace(/[^A-Za-z0-9.^-]/g, '_') + '.json.gz');
const readGz = (f) => JSON.parse(zlib.gunzipSync(fs.readFileSync(f)).toString('utf8'));
fs.mkdirSync(job.predDir, { recursive: true });

function loadBars(sym) {
  try { const j = readGz(fileOf(job.cacheDir, sym)), b = j.bars || j; b.idx = Object.fromEntries(b.d.map((d, i) => [d, i])); return b; } catch (e) { return null; }
}
/** Prediction summary for one stock on each needed day (cached; cache keyed by the last bar date so new data is used). */
function predsFor(sym, b, idx, dates) {
  const f = fileOf(job.predDir, sym);
  let cache = {}; try { cache = readGz(f); } catch (e) { /* first time */ }
  let added = 0;
  for (const d of dates) {
    if (cache[d] !== undefined) continue;
    const i = b.idx[d]; if (i === undefined || i < 260) { cache[d] = null; continue; }
    let P = null; try { P = E.predictAt(b, idx, d, { noTrend: true }); } catch (e) { P = null; }
    cache[d] = !P ? null : { call: P.call && P.call.call, score: P.call ? P.call.score : null, trend: (P.trend && P.trend.now) || '?',
      lean: P.outlook.lean, lo: r5(P.proj.loPath), hi: r5(P.proj.hiPath), mid: r5(P.proj.path), slope: +P.proj.slopePct.toPrecision(4) };
    added++;
  }
  if (added) fs.writeFileSync(f, zlib.gzipSync(JSON.stringify(cache)));
  return cache;
}

function simulate(V, preds, bars, syms, D, regime) {
  const R = { sellOnTrendDown: true, minScore: 0, skipRegimes: [], skipLeanDown: false, ...V };
  const z = R.coneZ / (E.CONE_Z || 1.64);
  let cash = 1e6; const slice = 1e6 / syms.length, pos = {}, pend = {}, trades = [];
  let peak = 1e6, maxDd = 0, prevVal = 1e6, costs = 0; const daily = [];
  for (const d of D) {
    for (const s of syms) {
      const b = bars[s], i = b.idx[d]; if (i === undefined) continue;
      const pd = pend[s];
      if (pd) {
        delete pend[s];
        if (pd.side === 'BUY' && !pos[s]) { const p = b.o[i] * (1 + SLIP / 100), q = Math.floor(Math.min(slice, cash) / (p * (1 + COST / 100))); if (q > 0) { cash -= q * p * (1 + COST / 100); costs += q * b.o[i] * (COST + SLIP) / 100; pos[s] = { q, ep: p, k: 0, info: pd.info, e: d }; } }
        else if (pd.side === 'SELL' && pos[s]) { const H = pos[s], p = b.o[i] * (1 - SLIP / 100), net = H.q * p * (1 - COST / 100), c0 = H.q * H.ep * (1 + COST / 100); cash += net; costs += H.q * b.o[i] * (COST + SLIP) / 100; trades.push({ ret: (net / c0 - 1) * 100, pnl: net - c0, why: pd.why, e: H.e }); delete pos[s]; }
      }
      const P = preds[s][d], H = pos[s];
      if (H) {
        H.k++; const c = b.c[i], k = H.k; let why = null;
        if (R.sellBelowCone && k <= CONE_DAYS && c < H.info.lo[k]) why = 'below';
        else if (R.sellAboveCone && k <= CONE_DAYS && c > H.info.hi[k]) why = 'above';
        else if (R.sellOnSellCall && P && P.call === 'sell') why = 'sell call';
        else if (R.sellOnTrendDown && P && P.trend === 'down') why = 'trend down';
        else if (k >= R.holdMax) why = 'time';
        if (why) pend[s] = { side: 'SELL', why };
      } else if (P && P.call === 'buy' && P.slope > 0 && P.trend !== 'down' && !pend[s]
        && (P.score == null || P.score >= R.minScore) && !(R.skipLeanDown && P.lean === 'down') && !R.skipRegimes.includes(regime[d] || '')) {
        const f = b.ac[i] / b.c[i], w = (v, k) => P.mid[k] * Math.pow(v / P.mid[k], z) / f;
        pend[s] = { side: 'BUY', info: { lo: P.lo.map(w), hi: P.hi.map(w) } };
      }
    }
    let val = cash; for (const s in pos) { const b = bars[s], i = b.idx[d]; val += pos[s].q * (i !== undefined ? b.c[i] : pos[s].ep); }
    peak = Math.max(peak, val); maxDd = Math.min(maxDd, val / peak - 1);
    daily.push(val / prevVal - 1); prevVal = val;
  }
  let val = cash; const last = D[D.length - 1];
  for (const s in pos) { const b = bars[s], i = b.idx[last]; val += pos[s].q * (i !== undefined ? b.c[i] : pos[s].ep); }
  // Part E metrics (daily returns, 252 sessions a year; risk-free rate 0 – paper money)
  const n = daily.length || 1, mean = daily.reduce((a, x) => a + x, 0) / n, sd = Math.sqrt(daily.reduce((a, x) => a + (x - mean) ** 2, 0) / n);
  const down = Math.sqrt(daily.reduce((a, x) => a + Math.min(0, x) ** 2, 0) / n);
  const gains = trades.filter((t) => t.pnl > 0).reduce((a, t) => a + t.pnl, 0), losses = -trades.filter((t) => t.pnl < 0).reduce((a, t) => a + t.pnl, 0);
  const ret = (val / 1e6 - 1) * 100;
  return { ret, maxDd: maxDd * 100, trades: trades.length, avgTrade: trades.reduce((a, t) => a + t.ret, 0) / (trades.length || 1),
    win: trades.filter((t) => t.ret > 0).length / (trades.length || 1) * 100,
    sharpe: sd > 0 ? (mean / sd) * Math.sqrt(252) : 0, sortino: down > 0 ? (mean / down) * Math.sqrt(252) : 0,
    profitFactor: losses > 0 ? gains / losses : (gains > 0 ? 99 : 0), recovery: maxDd < 0 ? ret / (-maxDd * 100) : 0, costsPct: costs / 1e6 * 100 };
}

const out = { windows: [], started: new Date().toISOString() };
for (const m of job.markets) {
  const idx = loadBars(m.index); if (!idx) continue;
  const bars = {}; for (const s of m.stocks) { const b = loadBars(s); if (b && b.d.length > 600) bars[s] = b; }
  const syms = Object.keys(bars); if (!syms.length) continue;
  for (const w of job.windows.filter((x) => x.market === m.id)) {
    const t0 = Date.now(), D = idx.d.filter((d) => d >= w.from && d <= w.to);
    const preds = {}; for (const s of syms) preds[s] = predsFor(s, bars[s], idx, D);
    const hold = syms.map((s) => { const b = bars[s], i0 = b.idx[D[1]], i1 = b.idx[D[D.length - 1]]; return i0 !== undefined && i1 !== undefined ? (b.c[i1] / b.o[i0] - 1) * 100 : null; }).filter((x) => x != null);
    const row = { ...w, stocks: syms.length, hold: hold.reduce((a, x) => a + x, 0) / (hold.length || 1), res: {} };
    for (const [id, V] of Object.entries(job.versions)) row.res[id] = simulate(V, preds, bars, syms, D, (job.regimes || {})[m.id] || {});
    row.seconds = Math.round((Date.now() - t0) / 1000);
    out.windows.push(row);
    process.stderr.write(`${m.id} ${w.set} ${w.from}→${w.to}: ${row.seconds}s\n`);
  }
}
out.finished = new Date().toISOString();
fs.writeFileSync(outFile, JSON.stringify(out));
