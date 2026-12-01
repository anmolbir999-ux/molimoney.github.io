// Compare cone-account rule variants (run: node pc/experiments/cone-rules.js india usa germany japan; W=windows, NS=stocks).
// Result 2026-12-01 (12 windows): no cone stop-loss +15.4%/window, current +14.6%, grace 3/5 days ≈14.2%, stop at day-10
// low +13.0%; simply holding +38.5%. → cone lower edge no longer used as a stop.
// Result 2026-11-29 (16 windows): every variant far behind simply holding the same stocks; no Sell-call exit + 40-session
// hold was least bad (+6.7%/window vs +3.7% old rules vs +31.6% holding). Cone z=1.8 held 89.7% at session 10 (1.64: 86.9%).
// Compare cone-account rule variants on the same pre-computed predictions (no look-ahead: predictAt each session).
const E = require('../../app/web/engine.js'), fs = require('fs'), zlib = require('zlib'), path = require('path');
const MK = require('../markets.js');
const CACHE = __dirname + '/../../moli-data/experiment-cache'; fs.mkdirSync(CACHE, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function hist(sym) {
  const f = path.join(CACHE, sym.replace(/[^A-Za-z0-9.^-]/g, '_') + '.json.gz');
  if (fs.existsSync(f)) return JSON.parse(zlib.gunzipSync(fs.readFileSync(f)));
  await sleep(300);
  const r = await fetch(`https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(sym)}?period1=0&period2=${Math.floor(Date.now() / 1000)}&interval=1d&events=div%2Csplit`, { headers: { 'User-Agent': 'Mozilla/5.0' } });
  const x = (await r.json()).chart.result[0], q = x.indicators.quote[0], ac = (x.indicators.adjclose || [{}])[0].adjclose || q.close, off = x.meta.gmtoffset || 0;
  const b = { d: [], o: [], h: [], l: [], c: [], v: [], ac: [] };
  x.timestamp.forEach((ts, i) => { if ([q.open[i], q.high[i], q.low[i], q.close[i]].some((v) => !(v > 0))) return; const d = new Date((ts + off) * 1000).toISOString().slice(0, 10); if (b.d.length && b.d[b.d.length - 1] === d) return; b.d.push(d); b.o.push(q.open[i]); b.h.push(q.high[i]); b.l.push(q.low[i]); b.c.push(q.close[i]); b.v.push(q.volume[i] || 0); b.ac.push(ac[i] == null ? q.close[i] : ac[i]); });
  fs.writeFileSync(f, zlib.gzipSync(JSON.stringify(b))); return b;
}
let seed = 11; const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
const VARIANTS = {
  now_rules: { sellExit: 0, belowExit: 1, aboveExit: 1, hold: 40, z: 1.8 },
  grace3: { sellExit: 0, belowExit: 1, aboveExit: 1, hold: 40, z: 1.8, grace: 3 },
  grace5: { sellExit: 0, belowExit: 1, aboveExit: 1, hold: 40, z: 1.8, grace: 5 },
  stop_at_day10_low: { sellExit: 0, belowExit: 1, aboveExit: 1, hold: 40, z: 1.8, fixedStop: 1 },
  no_cone_stop: { sellExit: 0, belowExit: 0, aboveExit: 1, hold: 40, z: 1.8 },
  no_stop_no_tp: { sellExit: 0, belowExit: 0, aboveExit: 0, hold: 40, z: 1.8 },
};
const COST = 0.10, SLIP = 0.05;
function simulate(V, preds, bars, syms, j0, j1, D) {
  let cash = 1e9, slice = 1e9 / syms.length; const pos = {}, pend = {}, trades = [];
  for (let j = j0; j <= j1; j++) {
    const d = D[j];
    for (const s of syms) {
      const b = bars[s], i = b.idx[d]; if (i === undefined) continue;
      const pd = pend[s];
      if (pd) { delete pend[s];
        if (pd.side === 'BUY' && !pos[s]) { const p = b.o[i] * (1 + SLIP / 100), q = Math.floor(slice / (p * (1 + COST / 100))); if (q > 0) { cash -= q * p * (1 + COST / 100); pos[s] = { q, ep: p, k: 0, info: pd.info }; } }
        else if (pd.side === 'SELL' && pos[s]) { const H = pos[s], p = b.o[i] * (1 - SLIP / 100), net = H.q * p * (1 - COST / 100), c0 = H.q * H.ep * (1 + COST / 100); cash += net; trades.push({ ret: (net / c0 - 1) * 100, why: pd.why }); delete pos[s]; } }
      const P = preds[s][j]; const H = pos[s];
      if (H) {
        H.k++; const c = b.c[i], k = H.k; let why = null;
        if (V.belowExit && V.fixedStop && c < H.info.lo[10]) why = 'below';
        else if (V.belowExit && !V.fixedStop && k <= 10 && k > (V.grace || 0) && c < H.info.lo[k]) why = 'below';
        else if (V.aboveExit && k <= 10 && c > H.info.hi[k]) why = 'above';
        else if (V.sellExit && P && P.call === 'sell') why = 'sell';
        else if (P && P.trend === 'down') why = 'trend';
        else if (k >= V.hold) why = 'time';
        if (why) pend[s] = { side: 'SELL', why };
      } else if (P && P.call === 'buy' && P.slope > 0 && P.trend !== 'down' && !(V.leanNotDown && P.lean === 'down') && !pend[s]) {
        const f = b.ac[i] / b.c[i], sc = V.z / 1.64;
        pend[s] = { side: 'BUY', info: { lo: P.lo.map((v, k) => (P.mid[k] * Math.pow(v / P.mid[k], sc)) / f), hi: P.hi.map((v, k) => (P.mid[k] * Math.pow(v / P.mid[k], sc)) / f) } };
      }
    }
  }
  let val = cash; for (const s in pos) { const b = bars[s], i = b.idx[D[j1]]; val += pos[s].q * (i !== undefined ? b.c[i] : pos[s].ep); }
  return { ret: (val / 1e9 - 1) * 100, trades };
}
(async () => {
  const markets = process.argv.slice(2).length ? process.argv.slice(2) : ['india', 'usa', 'germany', 'japan'];
  const W = +(process.env.W || 4), NS = +(process.env.NS || 10), res = {}, cover = { n: 0, in164: 0, in18: 0, in2: 0 };
  for (const mid of markets) {
    const m = MK.find((x) => x.id === mid), idx = await hist(m.index), bars = {};
    for (const s of m.stocks.slice(0, NS)) { try { const b = await hist(s); if (b.d.length > 1500) { b.idx = Object.fromEntries(b.d.map((d, i) => [d, i])); bars[s] = b; } } catch (e) {} }
    const syms = Object.keys(bars), D = idx.d.filter((d) => d >= '2005-01-01');
    for (let w = 0; w < W; w++) {
      const j0 = 300 + Math.floor(rnd() * (D.length - 300 - 540)), j1 = j0 + 500, t0 = Date.now();
      const preds = {};
      for (const s of syms) { preds[s] = {}; const b = bars[s];
        for (let j = j0; j <= j1; j++) { const i = b.idx[D[j]]; if (i === undefined || i < 260) continue;
          const P = E.predictAt(b, idx, D[j], { noTrend: true }); if (!P) continue;
          preds[s][j] = { call: P.call && P.call.call, slope: P.proj.slopePct, trend: P.trend && P.trend.now, lean: P.outlook.lean, lo: P.proj.loPath, hi: P.proj.hiPath, mid: P.proj.path };
          // cone calibration at session 10 (adjusted prices both sides)
          if (j % 5 === 0 && i + 10 < b.d.length) { const a = b.ac[i + 10], m0 = P.proj.path[10], w = Math.abs(Math.log(a / m0)), w164 = Math.log(P.proj.hiPath[10] / m0);
            cover.n++; if (w <= w164) cover.in164++; if (w <= w164 * 1.8 / 1.64) cover.in18++; if (w <= w164 * 2 / 1.64) cover.in2++; } } }
      const hold = syms.map((s) => { const b = bars[s], i0 = b.idx[D[j0]], i1 = b.idx[D[j1]]; return i0 !== undefined && i1 !== undefined ? (b.c[i1] / b.o[i0 + 1] - 1) * 100 : null; }).filter((x) => x != null);
      const holdRet = hold.reduce((a, x) => a + x, 0) / hold.length;
      for (const [k, V] of Object.entries(VARIANTS)) { const r = simulate(V, preds, bars, syms, j0, j1, D); (res[k] = res[k] || []).push({ mid, w, ret: r.ret, hold: holdRet, n: r.trades.length, avg: r.trades.reduce((a, t) => a + t.ret, 0) / (r.trades.length || 1), win: r.trades.filter((t) => t.ret > 0).length / (r.trades.length || 1) }); }
      console.error(`${mid} window ${w} ${D[j0]}→${D[j1]} done in ${Math.round((Date.now() - t0) / 1000)}s`);
    }
  }
  console.log(`cone coverage at session 10: z=1.64 ${(cover.in164 / cover.n * 100).toFixed(1)}% · z=1.8 ${(cover.in18 / cover.n * 100).toFixed(1)}% · z=2.0 ${(cover.in2 / cover.n * 100).toFixed(1)}% (n=${cover.n})`);
  for (const [k, rows] of Object.entries(res)) {
    const avg = (f) => rows.reduce((a, r) => a + f(r), 0) / rows.length, beat = rows.filter((r) => r.ret > r.hold).length;
    const byM = {}; rows.forEach((r) => { (byM[r.mid] = byM[r.mid] || []).push(r.ret - r.hold); });
    console.log(`${k.padEnd(22)} window ret ${avg((r) => r.ret).toFixed(2).padStart(6)}% vs hold ${avg((r) => r.hold).toFixed(2)}% · beat hold ${beat}/${rows.length} · trades/window ${avg((r) => r.n).toFixed(0)} avg/trade ${avg((r) => r.avg).toFixed(2)}% win ${(avg((r) => r.win) * 100).toFixed(0)}% · excess by market ${Object.entries(byM).map(([m, v]) => m + ' ' + (v.reduce((a, x) => a + x, 0) / v.length).toFixed(1)).join(', ')}`);
  }
})();
