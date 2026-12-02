// Automated tests for the PC trainer's critical data and evaluation functions (Part K).
// Run:  node --test pc/tests/        (Node 18+, no dependencies, no network – synthetic prices only)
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
  const s = MON.makeSampler(); s(); let x = 0; for (let i = 0; i < 2e6; i++) x += Math.sqrt(i);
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

test.after(() => fs.rmSync(TMP, { recursive: true, force: true }));
