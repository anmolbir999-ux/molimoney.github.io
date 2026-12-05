// Automated tests for the PC trainer's critical data and evaluation functions (Part K).
// Run:  node --test pc/tests/run.js   (Node 18+, no dependencies, no network – synthetic prices only)
'use strict';
const test = require('node:test'), assert = require('node:assert/strict');
const fs = require('fs'), os = require('os'), path = require('path'), zlib = require('zlib'), { execFileSync } = require('child_process');

const TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'moli-test-'));
process.env.MOLI_DATA = TMP; process.env.MOLI_WORKER = '1'; // no server, no main loop
const ROOT = path.join(__dirname, '..', '..');
const E = require('../../app/web/engine.js');
const M = require('../moli-pc.js');
const R = require('../review.js');
const MON = require('../monitor.js');
const Cone = require('../cone.js'), Met = require('../metrics.js');

/** A deterministic random-walk price history (business days). */
function synth(n, seed = 1, drift = 0.0004) {
  let s = seed; const rnd = () => { s = (s * 16807) % 2147483647; return s / 2147483647; };
  const b = { d: [], o: [], h: [], l: [], c: [], v: [], ac: [] }; let p = 100, t = Date.UTC(2010, 0, 4);
  while (b.d.length < n) {
    const day = new Date(t).getUTCDay(); t += 864e5; if (day === 0 || day === 6) continue;
    const r = drift + (rnd() - 0.5) * 0.04, o = p; p = p * (1 + r);
    b.d.push(new Date(t - 864e5).toISOString().slice(0, 10)); b.o.push(o); b.h.push(Math.max(o, p) * 1.005); b.l.push(Math.min(o, p) * 0.995); b.c.push(p); b.v.push(1e6 + rnd() * 1e5); b.ac.push(p);
  }
  return b;
}

test('predictAt has no look-ahead: changing the future does not change a past prediction', () => {
  const b = synth(900, 3), idx = synth(900, 9), day = b.d[700];
  const p1 = E.predictAt(b, idx, day, { noTrend: true });
  const fut = JSON.parse(JSON.stringify(b)); for (let i = 701; i < fut.c.length; i++) { fut.c[i] *= 3; fut.ac[i] *= 3; fut.o[i] *= 3; fut.h[i] *= 3; fut.l[i] *= 3; }
  const p2 = E.predictAt(fut, idx, day, { noTrend: true });
  assert.ok(p1 && p2);
  assert.deepEqual(p1.proj.path, p2.proj.path);
  assert.equal(p1.call && p1.call.call, p2.call && p2.call.call);
});

test('the price cone widens with the horizon and contains the middle path', () => {
  const P = E.predictAt(synth(900, 5), synth(900, 6), synth(900, 5).d[800], { noTrend: true });
  for (let k = 1; k <= 10; k++) { assert.ok(P.proj.loPath[k] <= P.proj.path[k] && P.proj.path[k] <= P.proj.hiPath[k]); }
  assert.ok(P.proj.hiPath[10] - P.proj.loPath[10] > P.proj.hiPath[1] - P.proj.loPath[1]);
});

test('toBars drops null and duplicate days and keeps adjusted closes', () => {
  const ts = [1, 2, 2, 3].map((d) => Date.UTC(2024, 0, d + 1) / 1000);
  const x = { meta: { gmtoffset: 0 }, timestamp: ts, indicators: { quote: [{ open: [1, 2, 2, null], high: [1, 2, 2, 3], low: [1, 2, 2, 3], close: [1, 2, 2, 3], volume: [5, 5, 5, 5] }], adjclose: [{ adjclose: [0.5, 1, 1, 1.5] }] } };
  const b = M.toBars(x).bars;
  assert.deepEqual(b.d, ['2024-01-02', '2024-01-03']);
  assert.deepEqual(b.ac, [0.5, 1]);
});

test('state saves atomically and a damaged file is restored from the daily backup', () => {
  M.save('t.json', { a: 1 });
  assert.deepEqual(M.load('t.json', null), { a: 1 });
  assert.equal(M.backupState(), true);
  assert.equal(M.backupState(), false, 'only one backup per day');
  fs.writeFileSync(path.join(TMP, 'state', 't.json.gz'), 'garbage');
  assert.deepEqual(M.load('t.json', { fresh: true }), { a: 1 }, 'recovered from backup');
  assert.match(fs.readFileSync(path.join(TMP, 'errors.txt'), 'utf8'), /restored the backup/);
  assert.deepEqual(M.load('never-saved.json', { fresh: true }), { fresh: true });
});

test('review: drawdown, mistake categories and totals', () => {
  assert.equal(R.maxDrawdown([100, 120, 90, 130, 117]), (90 / 120 - 1) * 100);
  assert.equal(R.maxDrawdown([1, 2, 3]), 0);
  assert.deepEqual(R.categories({ account: 'brain-memory', details: 'macd_trend with extended+low_volume' }), ['Chasing a stretched price', 'Signal without volume confirmation']);
  assert.deepEqual(R.categories({ account: 'brain-memory', details: 'score with no warning signs' }), ['No warning sign – a normal losing trade']);
  assert.deepEqual(R.categories({ account: 'brain', what_went_wrong: 'A; B' }), ['A', 'B']);
  const today = new Date().toISOString().slice(0, 10);
  const head = 'time_utc\tmarket\taccount\tstock\tside_or_result\tentry_date\tentry_price\texit_date\texit_price\tqty\treturn_pct\tpnl\texit_reason';
  fs.writeFileSync(path.join(TMP, 'trades.txt'), [head, `x\tindia\tcone\tA\tWIN\t${today}\t1\t${today}\t1\t1\t2.5\t100\ttime`, `x\tindia\tcone\tB\tLOSS\t${today}\t1\t${today}\t1\t1\t-1\t-40\ttime`].join('\n') + '\n');
  const r = R.buildReview(TMP, 'weekly', [{ id: 'india', ccy: 'INR' }]);
  assert.equal(r.json.total, 2); assert.equal(r.json.profitable, 1); assert.equal(r.json.pnl.india, 60);
});

test('monitor sampler measures CPU and RAM cheaply', () => {
  const s = MON.makeSampler(); s(); let x = 0; const t0 = Date.now(); while (Date.now() - t0 < 50) for (let i = 0; i < 1e5; i++) x += Math.sqrt(i); // ≥ 50 ms: the OS counts CPU time in ticks
  const v = s(); assert.ok(v && v.sys >= 0 && v.sys <= 100 && v.freeGb > 0, JSON.stringify(v)); assert.ok(x > 0);
});

test('rule tester: identical rule versions give identical results; costs make trading cost money', () => {
  const cache = path.join(TMP, 'rcache'), pred = path.join(TMP, 'rpred'); fs.mkdirSync(cache, { recursive: true });
  const put = (sym, b) => fs.writeFileSync(path.join(cache, sym.replace(/[^A-Za-z0-9.^-]/g, '_') + '.json.gz'), zlib.gzipSync(JSON.stringify({ bars: b })));
  put('^IDX', synth(700, 11)); for (let i = 0; i < 3; i++) put(`S${i}`, synth(700, 20 + i));
  const D = synth(700, 11).d, prod = { sellOnSellCall: false, sellBelowCone: false, sellAboveCone: true, holdMax: 40, coneZ: 1.8 };
  const job = { cacheDir: cache, predDir: pred, markets: [{ id: 'x', index: '^IDX', stocks: ['S0', 'S1', 'S2'] }], windows: [{ market: 'x', from: D[400], to: D[560], set: 'unseen' }], regimes: {},
    versions: { production: prod, same: { ...prod }, never: { ...prod, minScore: 99 } } };
  const jf = path.join(TMP, 'job.json'), of = path.join(TMP, 'out.json'); fs.writeFileSync(jf, JSON.stringify(job));
  execFileSync(process.execPath, [path.join(__dirname, '..', 'lab', 'rule-lab.js'), jf, of], { stdio: 'pipe' });
  const w = JSON.parse(fs.readFileSync(of, 'utf8')).windows[0];
  assert.deepEqual(w.res.production, w.res.same);
  assert.equal(w.res.never.trades, 0); assert.equal(w.res.never.ret, 0, 'no trades → no gain, no loss');
  assert.equal(w.res.never.costsPct, 0); assert.equal(w.res.never.sharpe, 0); assert.equal(w.res.never.maxDd, 0);
  const p = w.res.production; for (const k of ['sharpe', 'sortino', 'profitFactor', 'recovery', 'costsPct', 'win']) assert.ok(Number.isFinite(p[k]), k);
  if (p.trades) assert.ok(p.costsPct > 0, 'every trade pays costs');
  assert.ok(fs.readdirSync(pred).length === 3, 'predictions cached for reuse');
});

test('safety: the simulator contains no broker or order-placing code (Part M)', () => {
  const bad = /kiteconnect|place_order|placeOrder|zerodha|upstox|alpaca|ibkr|interactive ?brokers/i, hits = [];
  const walk = (dir) => { for (const e of fs.readdirSync(dir, { withFileTypes: true })) { const p = path.join(dir, e.name);
    if (e.isDirectory()) { if (!/node_modules|\.venv|android|tests/.test(p)) walk(p); } else if (/\.(js|py|html)$/.test(e.name) && bad.test(fs.readFileSync(p, 'utf8'))) hits.push(path.relative(ROOT, p)); } };
  walk(path.join(ROOT, 'pc')); walk(path.join(ROOT, 'app', 'web'));
  assert.deepEqual(hits, []);
  assert.match(fs.readFileSync(path.join(ROOT, 'algo', 'live_kite.py'), 'utf8'), /^REAL_ORDERS_DISABLED = True$/m);
});

test('predictSeries gives exactly what predictAt gives on every day (the fast path used by training and the rule tester)', () => {
  const b = synth(900, 77), dates = b.d.filter((d, i) => i >= 250 && i % 7 === 0).concat([b.d[899], '2009-06-06']), S = E.predictSeries(b, dates);
  let compared = 0;
  for (const d of dates) {
    const P = E.predictAt(b, null, d, { noTrend: true });
    assert.deepEqual(Cone.signal(S[d]), Cone.signal(P), d);
    if (P) { assert.deepEqual(S[d].proj, P.proj); assert.deepEqual(S[d].outlook, P.outlook); assert.deepEqual(S[d].trend, P.trend); assert.equal(S[d].call.call, P.call.call); assert.equal(S[d].call.score, P.call.score); assert.equal(S[d].price, P.price); compared++; }
  }
  assert.ok(compared > 80, `${compared}`);
});

/** Signals for every day of a synthetic stock (made only from data up to that day). */
function sigsFor(b, idx, D) { const P = E.predictSeries(b, D), o = {}; for (const d of D) o[d] = Cone.signal(P[d]); return o; }
const withIdx = (b, divs = {}) => ({ ...b, idx: Object.fromEntries(b.d.map((d, i) => [d, i])), divs });

test('live and backtest run the same cone strategy: day-by-day live stepping (saved state, intraday limit check) = the replay', () => {
  const idx = synth(700, 41), syms = ['A', 'B', 'C'], raw = { A: synth(700, 42, 0.001), B: synth(700, 43), C: synth(700, 44, 0.0008) };
  const D = idx.d.slice(450, 640), bars = {}, sigs = {};
  for (const s of syms) { bars[s] = withIdx(raw[s], { [D[60]]: 0.5, [D[120]]: 0.7 }); sigs[s] = sigsFor(raw[s], idx, D); }
  const R = Cone.rules({ lessons: false }); // live lessons come from the shared store; the replay learns its own (tested below)
  const sim = Cone.simulate(R, sigs, bars, syms, D, { capital: 1e6 });
  assert.ok(sim.trades.length >= 3, `enough trades to compare (${sim.trades.length})`);
  // live: the account is saved and reloaded between sessions; during each session the intraday check sees the day's
  // open/high/low first (as the 10-minute checks do), then the close-of-day step runs
  let C = Cone.newAccount(syms.length, 1e6); const live = [];
  for (const d of D) {
    C = JSON.parse(JSON.stringify(C));
    for (const s of syms) {
      const b = bars[s], i = b.idx[d], bar = { d, o: b.o[i], h: b.h[i], l: b.l[i], c: b.c[i], ac: b.ac[i], div: b.divs[d] };
      const pend = C.pending[s]; // intraday(): queued orders fill at today's open, then the cone limit order
      if (pend) { delete C.pending[s]; if (bar.div) Cone.dividend(C, s, bar.div, d); if (pend.side === 'BUY' && !C.pos[s]) Cone.buy(C, s, bar.o, d, pend.info, 'next open'); else if (pend.side === 'SELL' && C.pos[s]) { const t = Cone.sell(C, s, bar.o, d, pend.reason, 'next open'); if (t) live.push(t); } }
      else if (bar.div) Cone.dividend(C, s, bar.div, d); // intraday credits today's dividend; the close-of-day step must not pay it twice
      const t = Cone.coneExit(C, s, bar.o, bar.h, bar.l, d, R); if (t) live.push(t);
      live.push(...Cone.step(C, s, bar, sigs[s][d], R)); // dailyCycle after the close (nothing left to fill)
    }
  }
  const key = (t) => [t.sym, t.e, t.x, t.reason, t.ret.toFixed(8)].join('|');
  assert.deepEqual(live.map(key).sort(), sim.trades.map(key).sort());
  assert.ok(Math.abs(C.cash - sim.account.cash) < 1e-6);
  assert.ok(sim.account.divs > 0, 'dividends are paid to held stocks');
});

test('rule switches change only what they should; the cone limit fills at the cone edge or the open', () => {
  const C = Cone.newAccount(1, 1000); C.pos.X = { q: 1, ep: 100, e: '2020-01-01', k: 0, how: 'next open', info: { lo: Array(11).fill(90), hi: Array(11).fill(110), bucket: 'b' } };
  assert.equal(Cone.coneExit(C, 'X', 100, 109, 95, '2020-01-02'), null, 'below the top: no sale');
  const t = Cone.coneExit(C, 'X', 100, 115, 95, '2020-01-02'); assert.equal(t.reason, 'above cone (took profit)'); assert.ok(Math.abs(t.xp - 110 * (1 - Cone.SLIP / 100)) < 1e-9, 'sold at the edge');
  C.pos.X = { q: 1, ep: 100, e: '2020-01-01', k: 0, how: 'x', info: { lo: Array(11).fill(90), hi: Array(11).fill(110), bucket: 'b' } };
  assert.ok(Math.abs(Cone.coneExit(C, 'X', 120, 125, 118, '2020-01-02').xp - 120 * (1 - Cone.SLIP / 100)) < 1e-9, 'gap above the cone: sold at the open');
  const sig = { call: 'buy', score: 4, trend: 'up', lean: 'up', slope: 0.2 };
  assert.ok(Cone.wantsBuy(sig)); assert.ok(!Cone.wantsBuy({ ...sig, trend: 'down' })); assert.ok(!Cone.wantsBuy(sig, Cone.rules({ minScore: 5 })));
  assert.ok(!Cone.wantsBuy({ ...sig, lean: 'down' }, Cone.rules({ skipLeanDown: true }))); assert.ok(!Cone.wantsBuy(sig, Cone.rules({ skipRegimes: ['bear'] }), 'bear'));
  // the lesson rule: 40 clear losers block a setup; it is forgiven only after 80+ trades without a clear loss
  const B = { n: 0, sum: 0, wins: 0, sq: 0 }; let u = null; for (let i = 0; i < 40; i++) u = Cone.lessonUpdate(B, -2 + (i % 2) * 0.5, false); assert.equal(u, 'block');
  for (let i = 0; i < 40; i++) u = Cone.lessonUpdate(B, 3 + (i % 2), true); assert.equal(u, 'unblock');
});

test('metrics: same basis for accounts and hold; closed + open profit = total; exposure', () => {
  const b = withIdx({ d: ['d0', 'd1', 'd2'], o: [10, 10, 11], h: [10, 10, 11], l: [10, 10, 11], c: [10, 10, 11], ac: [9, 9.5, 11] }); // a dividend before d1 raised ac/c
  const H = Met.holdAll({ X: b }, ['X'], ['d0', 'd1', 'd2'], 1000);
  const expect = (1000 * (1 - (Cone.COST + Cone.SLIP) / 100) / (10 * 0.95)) * 11; // bought at d1's open in adjusted terms, valued at d2's adjusted close
  assert.ok(Math.abs(H.ret - (expect / 1000 - 1) * 100) < 1e-9, `${H.ret}`);
  const M = Met.summary({ values: [1000, 1100, 1050], capital: 1000, trades: [{ ret: 5, pnl: 30 }, { ret: -1, pnl: -10 }], heldDays: 3, slotDays: 6 });
  assert.ok(Math.abs(M.closedPnlPct + M.openPnlPct - M.ret) < 1e-9);
  assert.equal(M.exposure, 50); assert.equal(M.win, 50); assert.equal(M.avgWin, 5); assert.equal(M.avgLoss, -1); assert.equal(M.profitFactor, 3);
  assert.ok(Math.abs(M.maxDd - (1050 / 1100 - 1) * 100) < 1e-9);
});

test('prediction accuracy counts only matured predictions', () => {
  const head = FILES_RESULTS_HEAD.join('\t');
  const row = (call, r20, mkt) => FILES_RESULTS_HEAD.map((h) => ({ market: mkt, stock: 'S', call, ret_5_pct: r20, ret_10_pct: r20, ret_20_pct: r20, inside_cone_at_10: '1', days_inside_cone_of_10: '10', index_trend: 'up' })[h] ?? '').join('\t');
  fs.writeFileSync(path.join(TMP, 'prediction_results.txt'), [head, row('buy', '2', 'x'), row('buy', '-1', 'x'), row('sell', '-3', 'x'), row('buy', '', 'x')].join('\n') + '\n');
  const t = R.predictionAccuracy(TMP, 7);
  assert.match(t, /LIVE: 3 scored predictions/); assert.match(t, /Waiting to be scored \(not included anywhere below\): 7/);
  assert.match(t, /Buy call\s+2\s+50\.0%/);
});
const FILES_RESULTS_HEAD = ['time_utc', 'market', 'stock', 'date', 'price', 'call', 'call_score', 'lean', 'trend_call', 'ret_5_pct', 'ret_10_pct', 'ret_20_pct', 'days_inside_cone_of_10', 'inside_cone_at_10', 'broke_above', 'broke_below', 'call_right', 'lean_right', 'trend_right', 'cone_mid_10', 'cone_error_10_pct', 'stock_trend', 'index_trend', 'scored_on'];

test.after(() => fs.rmSync(TMP, { recursive: true, force: true }));
