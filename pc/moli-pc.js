#!/usr/bin/env node
/*
 * Moli PC trainer – runs 24/7 on a PC, paper trades the stock markets of 14 countries while they are open,
 * trains on the past when they are closed, and records EVERYTHING in .txt files you can send back for analysis.
 *
 *   node pc/moli-pc.js           run forever (Ctrl+C to stop; it resumes where it left off)
 *   node pc/moli-pc.js report    print the summary (also written to moli-data/report.txt every hour)
 *   node pc/moli-pc.js once      one pass over all markets + one training job, then exit (for testing)
 *
 * Needs Node.js 18 or newer. No other installs. Data: free Yahoo Finance prices (unofficial, can change).
 * Paper trading only – no real money, no broker connection.
 */
'use strict';
const fs = require('fs'), path = require('path'), zlib = require('zlib');
const E = require('../app/web/engine.js');
const ALL_MARKETS = require('./markets.js');
// which countries to trade: chosen in the web page (moli-data/settings.json), or MOLI_MARKETS=india,usa,… ; default all
const settingsFile = () => path.join(process.env.MOLI_DATA || path.join(__dirname, '..', 'moli-data'), 'settings.json');
const readSettings = () => { try { return JSON.parse(fs.readFileSync(settingsFile(), 'utf8')) || {}; } catch (e) { return {}; } };
function writeSettings(patch) { const j = { ...readSettings(), ...patch }; fs.mkdirSync(path.dirname(settingsFile()), { recursive: true }); fs.writeFileSync(settingsFile(), JSON.stringify(j, null, 1)); return j; }
function chosenIds() {
  if (process.env.MOLI_MARKETS) return process.env.MOLI_MARKETS.split(',');
  const j = readSettings(); if (Array.isArray(j.markets) && j.markets.length) return j.markets;
  return ALL_MARKETS.map((m) => m.id);
}
const MARKETS = []; // refreshed before every pass from the settings
const refreshMarkets = () => { const ids = chosenIds(); MARKETS.length = 0; MARKETS.push(...ALL_MARKETS.filter((m) => ids.includes(m.id))); };
refreshMarkets();

const DATA = process.env.MOLI_DATA || path.join(__dirname, '..', 'moli-data');
const STATE = path.join(DATA, 'state'), CACHE = path.join(DATA, 'cache');
const CAPITAL = 1000000;              // fallback paper money; each market sets its own (≈ US$100,000 locally) in markets.js
const capOf = (m) => (m && m.capital) || CAPITAL;
const LOOP_MIN = +(process.env.MOLI_LOOP_MIN || 10); // how often markets are checked (minutes)
const Cone = require('./cone.js'), Met = require('./metrics.js');
const { CONE_DAYS } = Cone;           // cone horizon (sessions); costs, slippage and the account's rules are in pc/cone.js
/**
 * The cone account's rules. Chosen from a test of 7 variants on 16 two-year windows (India, USA, Germany, Japan,
 * 10 stocks each, predictions made only from data up to each day – pc/experiments/cone-rules.js):
 *   selling when the call turns Sell lost money (−3.9% avg in the user's records; Sell calls were right less often
 *   than a coin flip), and holding up to 40 sessions did best: +6.7% a window vs +3.7% for the old rules.
 *   HONEST NOTE: every variant stayed far behind simply holding the same stocks (+31.6% a window) – the
 *   "hold" benchmark is recorded everywhere so this stays visible.
 */
// 2026-12-01, from the user's live records: 12 of 16 live trades were sold after ONE day for "fell below cone" (the day-1
// cone is narrow, so ordinary noise trips it; in training 48% of these exits came within 2 sessions, avg −4.4%). Test on
// 12 more windows: no cone stop-loss +15.4%/window vs +14.6% (grace periods / a wider stop: no better). Within noise, but
// not worse and it ends the day-1 churn – so the cone is now used to take profit, not as a stop. Holding: +38.5%.
// 2026-12-05: the rules moved to pc/cone.js (RULES), shared by live trading, training and the rule tester.
const RULES = Cone.RULES;
// how results are measured (pc/metrics.js); written into training_runs.txt so old and new rows are never mixed up.
// v2 (2026-12-05): total return for accounts and hold, hold pays its buying cost, cone limit orders, price index.
const METRICS_BASIS = 'v2';
for (const d of [DATA, STATE, CACHE]) fs.mkdirSync(d, { recursive: true });

// ------------------------------------------------------------------ text files (tab-separated, one line per record)
const FILES = {
  journal: ['journal.txt', null],
  trades: ['trades.txt', ['time_utc', 'market', 'account', 'stock', 'side_or_result', 'entry_date', 'entry_price', 'exit_date', 'exit_price', 'qty', 'return_pct', 'pnl', 'exit_reason', 'sessions_held', 'strategy_or_call', 'call_score', 'lean', 'trend', 'cone_slope_pct_day', 'cone_lo_10', 'cone_hi_10', 'bucket', 'filled_at']],
  mistakes: ['mistakes.txt', ['time_utc', 'market', 'account', 'stock', 'date', 'return_pct', 'what_went_wrong', 'details']],
  predictions: ['predictions.txt', ['time_utc', 'market', 'stock', 'date', 'price', 'cone_end_10', 'cone_lo_10', 'cone_hi_10', 'cone_slope_pct_day', 'call', 'call_score', 'lean', 'p_up_5', 'trend_now', 'trend_call', 'trend_p_up_20', 'signals']],
  results: ['prediction_results.txt', ['time_utc', 'market', 'stock', 'date', 'price', 'call', 'call_score', 'lean', 'trend_call', 'ret_5_pct', 'ret_10_pct', 'ret_20_pct', 'days_inside_cone_of_10', 'inside_cone_at_10', 'broke_above', 'broke_below', 'call_right', 'lean_right', 'trend_right',
    'cone_mid_10', 'cone_error_10_pct', 'stock_trend', 'index_trend', 'scored_on']],
  coneLive: ['cone_live.txt', ['time_utc', 'market', 'stock', 'session', 'live_price', 'cone_lo_today', 'cone_mid_today', 'cone_hi_today', 'where', 'pct_from_mid']],
  equity: ['equity.txt', ['date', 'market', 'brain_account', 'cone_account', 'index', 'brain_ret_pct', 'cone_ret_pct', 'index_ret_pct', 'hold_all_ret_pct']],
  tRuns: ['training_runs.txt', ['time_utc', 'market', 'from', 'to', 'brain_ret_pct', 'cone_ret_pct', 'index_ret_pct', 'hold_all_ret_pct', 'brain_trades', 'brain_win_pct', 'cone_trades', 'cone_win_pct', 'brain_mistakes', 'seconds',
    'cone_exposure_pct', 'brain_exposure_pct', 'cone_max_dd_pct', 'brain_max_dd_pct', 'hold_max_dd_pct', 'cone_sharpe', 'brain_sharpe', 'hold_sharpe', 'cone_turnover_x_per_year', 'cone_avg_win_pct', 'cone_avg_loss_pct', 'cone_profit_factor', 'cone_open_pnl_pct', 'cone_costs_pct', 'cone_dividends_pct', 'basis']],
  tTrades: ['training_trades.txt', null], // same columns as trades.txt
  tMistakes: ['training_mistakes.txt', null],
  tPreds: ['training_predictions.txt', null], // same columns as prediction_results.txt
  ltResults: ['longterm_results.txt', ['time_utc', 'study', 'what', 'period_or_case', 'measure', 'value']],
  tSummary: ['training_summary.txt', ['run', 'market', 'group', 'what', 'count', 'avg_return_pct_or_rate', 'win_pct']],
  lessons: ['lessons.txt', ['time_utc', 'market', 'lesson', 'bucket', 'trades', 'avg_return_pct', 'win_pct']],
  errors: ['errors.txt', ['time_utc', 'where', 'message']],
};
// training files: same columns, but a short run number instead of the time on every line (smaller files; the time of each
// run is in training_runs.txt)
const asRun = (head) => ['run', ...head.slice(1)];
FILES.tTrades[1] = asRun(FILES.trades[1]); FILES.tMistakes[1] = asRun(FILES.mistakes[1]); FILES.tPreds[1] = asRun(FILES.results[1]);
FILES.tRuns[1] = ['run', ...FILES.tRuns[1]];
let curRun = 0; // set by each training job
/** Numbers with only the digits that matter (big prices 2 decimals, small ones a few more) – keeps the files small. */
function short(v) {
  const a = Math.abs(v), dp = a >= 1000 ? 1 : a >= 100 ? 2 : a >= 1 ? 3 : 4;
  return String(+v.toFixed(dp));
}
const clean = (v) => (v == null || (typeof v === 'number' && !Number.isFinite(v)) ? '' : typeof v === 'number' ? short(v) : String(v).replace(/[\t\r\n]+/g, ' '));
const ROTATE_MB = +(process.env.MOLI_ROTATE_MB || 20); let recWrites = 0, ROTATE_MB_NOW = ROTATE_MB;
/**
 * When a record file passes ROTATE_MB it is compressed into moli-data/archive/<name>-<date>.txt.gz (still plain text
 * inside, ~10× smaller; open with 7-Zip, or `gzip -d`) and a fresh file starts with the same header.
 */
function rotate(f, head, why) {
  const p = path.join(DATA, f); let size = 0; try { size = fs.statSync(p).size; } catch (e) { return; }
  if (size < ROTATE_MB_NOW * 1048576 || size === 0) return;
  const dir = path.join(DATA, 'archive'); fs.mkdirSync(dir, { recursive: true });
  const out = path.join(dir, `${f.replace('.txt', '')}-${new Date().toISOString().slice(0, 16).replace(/[:T]/g, '-')}.txt.gz`);
  fs.writeFileSync(out, zlib.gzipSync(fs.readFileSync(p), { level: 9 }));
  fs.writeFileSync(p, head ? head.join('\t') + '\n' : '');
  journal(`${f} ${why || `reached ${Math.round(size / 1048576)} MB`} – compressed into archive/${path.basename(out)} (${Math.round(fs.statSync(out).size / 1024)} KB) and started fresh`);
}
const checkedHead = new Set();
// In a training worker thread (pc/train-worker.js) nothing is written directly: records, learning and stats are
// collected in SINK and applied by the main thread, so only one thread ever writes files or the shared memory.
let SINK = null;
function rec(key, row, keepRun = false) {
  if (!keepRun && key[0] === 't' && key !== 'tRuns' && FILES[key][1] && FILES[key][1][0] === 'run') row = [curRun, ...row.slice(1)];
  if (SINK) { SINK.push(['rec', key, row]); return; }
  const [f, head] = FILES[key], p = path.join(DATA, f);
  if (head && !checkedHead.has(f)) { // a file from an older version with different columns is archived, not mixed
    checkedHead.add(f);
    try { const first = fs.readFileSync(p, 'utf8').split('\n', 1)[0]; if (first && first !== head.join('\t')) { const keep = ROTATE_MB_NOW; ROTATE_MB_NOW = 0; rotate(f, head, 'had the columns of an older version'); ROTATE_MB_NOW = keep; } } catch (e) { /* new file */ }
  }
  if (!fs.existsSync(p) && head) fs.writeFileSync(p, head.join('\t') + '\n');
  fs.appendFileSync(p, row.map(clean).join('\t') + '\n');
  if (++recWrites % 500 === 0) for (const [k, [ff, hh]] of Object.entries(FILES)) if (k !== 'journal') rotate(ff, hh);
}
const nowIso = () => new Date().toISOString().slice(0, 19).replace('T', ' ');
function journal(msg) { if (SINK) { SINK.push(['journal', msg]); return; } const line = `[${nowIso()} UTC] ${msg}`; console.log(line); fs.appendFileSync(path.join(DATA, FILES.journal[0]), line + '\n'); }
function oops(where, e) { rec('errors', [nowIso(), where, e && e.message ? e.message : String(e)]); console.error(`! ${where}: ${e && e.message}`); }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const breathe = () => new Promise((r) => setImmediate(r)); // let the web page answer during long calculations
const pct = (x) => (x == null || !Number.isFinite(x) ? 'n/a' : `${x >= 0 ? '+' : ''}${x.toFixed(2)}%`);

// ------------------------------------------------------------------ state (JSON, written atomically)
// Saved memory is gzip-compressed (name.json.gz, ~8× smaller). Old uncompressed files are read once and replaced.
const BACKUP = path.join(DATA, 'backup');
function load(name, dflt) {
  const p = path.join(STATE, name), had = fs.existsSync(p + '.gz') || fs.existsSync(p);
  try { return JSON.parse(zlib.gunzipSync(fs.readFileSync(p + '.gz')).toString('utf8')); } catch (e) { /* try the old format */ }
  try { return JSON.parse(fs.readFileSync(p, 'utf8')); } catch (e) { /* damaged or new */ }
  if (had) { // the file exists but cannot be read: recover from the newest daily backup instead of starting from zero
    for (const day of (fs.existsSync(BACKUP) ? fs.readdirSync(BACKUP) : []).sort().reverse()) {
      try { const v = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(BACKUP, day, name + '.gz'))).toString('utf8'));
        fs.appendFileSync(path.join(DATA, 'errors.txt'), `${new Date().toISOString().replace('T', ' ').slice(0, 19)}\trecovery\t${name} was damaged – restored the backup from ${day}\n`);
        return v; } catch (e) { /* try an older one */ }
    }
  }
  return dflt;
}
/** Once a day: copy the state folder (small, compressed) to backup/<date>/ and keep the last 7 days. */
function backupState() {
  const day = new Date().toISOString().slice(0, 10), dir = path.join(BACKUP, day);
  if (fs.existsSync(dir)) return false;
  fs.mkdirSync(dir, { recursive: true });
  for (const f of fs.readdirSync(STATE)) if (f.endsWith('.gz')) fs.copyFileSync(path.join(STATE, f), path.join(dir, f));
  const days = fs.readdirSync(BACKUP).sort();
  for (const old of days.slice(0, Math.max(0, days.length - 7))) fs.rmSync(path.join(BACKUP, old), { recursive: true, force: true });
  return true;
}
function save(name, obj) {
  const p = path.join(STATE, name);
  fs.writeFileSync(p + '.gz.tmp', zlib.gzipSync(JSON.stringify(obj), { level: 6 })); fs.renameSync(p + '.gz.tmp', p + '.gz');
  try { fs.unlinkSync(p); } catch (e) { /* no old file */ }
}
const learn = load('learn.json', { buckets: {}, blocked: {} });   // what the cone account learned (shared by training and live)
const stats = load('stats.json', { started: new Date().toISOString(), live: {}, training: { runs: 0 }, preds: {}, tpreds: {} });
const saveShared = () => { save('learn.json', learn); save('stats.json', stats); };

// ------------------------------------------------------------------ Yahoo prices
let lastReq = 0;
async function yahoo(sym, query) {
  for (let attempt = 0; attempt < 4; attempt++) {
    const wait = lastReq + 350 - Date.now(); if (wait > 0) await sleep(wait); lastReq = Date.now();
    try {
      const r = await fetch(`https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(sym)}?${query}`, { headers: { 'User-Agent': 'Mozilla/5.0' }, signal: AbortSignal.timeout(30000) }); // never hang a market check
      if (r.status === 429) { await sleep(60000 * (attempt + 1)); continue; }
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const j = await r.json(), x = j.chart && j.chart.result && j.chart.result[0];
      if (!x) throw new Error('no data');
      return x;
    } catch (e) { if (attempt === 3) throw new Error(`${sym}: ${e.message}`); await sleep(3000 * (attempt + 1)); }
  }
}
const localDate = (ms, gmtoff) => new Date(ms + gmtoff * 1000).toISOString().slice(0, 10);
/** Daily bars in the exchange's own calendar; today's unfinished candle is dropped while the market is open. */
function toBars(x) {
  const q = x.indicators.quote[0], ac = (x.indicators.adjclose || [{}])[0].adjclose || q.close, off = x.meta.gmtoffset || 0;
  const b = { d: [], o: [], h: [], l: [], c: [], v: [], ac: [] };
  (x.timestamp || []).forEach((ts, i) => {
    if ([q.open[i], q.high[i], q.low[i], q.close[i]].some((v) => v == null || !(v > 0))) return;
    const d = localDate(ts * 1000, off);
    if (b.d.length && b.d[b.d.length - 1] === d) return;
    b.d.push(d); b.o.push(q.open[i]); b.h.push(q.high[i]); b.l.push(q.low[i]); b.c.push(q.close[i]); b.v.push(q.volume[i] || 0); b.ac.push(ac[i] == null ? q.close[i] : ac[i]);
  });
  const p = x.meta.currentTradingPeriod && x.meta.currentTradingPeriod.regular, now = Date.now() / 1000;
  if (p && now >= p.start && now < p.end && b.d.length && b.d[b.d.length - 1] === localDate(Date.now(), off)) Object.keys(b).forEach((k) => b[k].pop());
  const divs = {}, splits = [], ev = x.events || {};
  Object.values(ev.dividends || {}).forEach((v) => { divs[localDate(v.date * 1000, off)] = v.amount; });
  Object.values(ev.splits || {}).forEach((v) => splits.push({ ts: v.date, ratio: v.numerator / v.denominator }));
  return { bars: b, divs, splits };
}
/**
 * Last 5 years of daily bars, updated INCREMENTALLY: the full 5 years are downloaded only every 30 days or when a new
 * dividend/split changes the adjusted prices; otherwise just the last month is fetched and merged into the local copy
 * (moli-data/daily/). ~50× less data per daily cycle. Overlapping days take Yahoo's newest values (late corrections).
 */
const DAILY = path.join(DATA, 'daily'); fs.mkdirSync(DAILY, { recursive: true });
async function daily(sym) {
  const f = path.join(DAILY, sym.replace(/[^A-Za-z0-9.^-]/g, '_') + '.json.gz');
  const full = async () => { const d = toBars(await yahoo(sym, 'range=5y&interval=1d&events=div%2Csplit')); d.fullAt = Date.now(); fs.writeFileSync(f, zlib.gzipSync(JSON.stringify(d))); return d; };
  let old = null; try { old = JSON.parse(zlib.gunzipSync(fs.readFileSync(f)).toString('utf8')); } catch (e) { return full(); }
  if (!old.fullAt || Date.now() - old.fullAt > 30 * 864e5 || !old.bars.d.length) return full();
  const nw = toBars(await yahoo(sym, 'range=1mo&interval=1d&events=div%2Csplit'));
  if (!nw.bars.d.length) return old;
  const B = old.bars, N = nw.bars, i0 = B.d.indexOf(N.d[0]);
  // a new dividend or split re-scales every older adjusted price → the old copy is stale, download everything again
  const newEvent = Object.keys(nw.divs).some((d) => !(d in (old.divs || {}))) || nw.splits.some((x) => !(old.splits || []).some((y) => y.ts === x.ts));
  const k = B.d.indexOf(N.d[N.d.length > 1 ? N.d.length - 2 : 0]); // an overlapping day: same adjustment factor?
  const drift = k >= 0 ? Math.abs((N.ac[N.d.length > 1 ? N.d.length - 2 : 0] / N.c[N.d.length > 1 ? N.d.length - 2 : 0]) / (B.ac[k] / B.c[k]) - 1) : 1;
  if (newEvent || i0 < 0 || drift > 1e-3) return full();
  for (const key of Object.keys(B)) B[key] = B[key].slice(0, i0).concat(N[key]); // keep history, replace the overlap
  const cut = new Date(Date.now() - 5.1 * 365 * 864e5).toISOString().slice(0, 10), j = B.d.findIndex((d) => d >= cut);
  if (j > 0) for (const key of Object.keys(B)) B[key] = B[key].slice(j);
  old.divs = { ...old.divs, ...nw.divs }; old.splits = old.splits || [];
  fs.writeFileSync(f, zlib.gzipSync(JSON.stringify(old)));
  return old;
}
/** Long history for training, cached on disk and refreshed weekly. */
const sig = (v) => (v ? +v.toPrecision(6) : v); // 6 significant digits is plenty for daily prices
async function history(sym) {
  const base = path.join(CACHE, sym.replace(/[^A-Za-z0-9.^-]/g, '_')), f = base + '.json.gz';
  try { fs.unlinkSync(base + '.json'); } catch (e) { /* old uncompressed cache */ }
  try { const st = fs.statSync(f); if (Date.now() - st.mtimeMs < 7 * 864e5) return JSON.parse(zlib.gunzipSync(fs.readFileSync(f)).toString('utf8')); } catch (e) { /* refresh */ }
  // (range=max returns MONTHLY bars on Yahoo, so ask for an explicit daily date range instead)
  let d;
  try { d = toBars(await yahoo(sym, `period1=0&period2=${Math.floor(Date.now() / 1000)}&interval=1d&events=div%2Csplit`)); }
  catch (e) { try { return JSON.parse(zlib.gunzipSync(fs.readFileSync(f)).toString('utf8')); } catch (x) { throw e; } } // Yahoo down: use the older copy
  const b = d.bars, gap = b.d.length > 50 ? (Date.parse(b.d[b.d.length - 1]) - Date.parse(b.d[0])) / 864e5 / b.d.length : 99;
  if (gap > 4) throw new Error(`${sym}: history is not daily`);
  for (const k of ['o', 'h', 'l', 'c', 'ac']) b[k] = b[k].map(sig);
  fs.writeFileSync(f, zlib.gzipSync(JSON.stringify(d), { level: 9 })); return d;
}
async function marketStatus(m) {
  const x = await yahoo(m.index, 'range=5d&interval=1d'), p = x.meta.currentTradingPeriod.regular, now = Date.now() / 1000;
  return { open: now >= p.start && now < p.end, start: p.start, end: p.end, gmtoff: x.meta.gmtoffset || 0, last: toBars(x).bars.d.slice(-1)[0] };
}

// ------------------------------------------------------------------ the cone account (trades the graph prediction cone + buy/sell call)
// Buy at the next open when the indicator call is Buy (≥4 of 5 checks) AND the 2-week trend cone points up, unless
// that kind of setup has been learned to lose. Sell when the price closes below the cone's lower edge (prediction
// failed), above its upper edge (take the profit), when the call turns Sell, or after 20 sessions.
const newCone = (n, cap = CAPITAL) => Cone.newAccount(n, cap);
const coneValue = Cone.value;
/** What went wrong with a losing cone trade, in words. */
function coneLesson(t) {
  const w = [];
  if (t.reason === 'fell below cone') w.push(`price broke below the cone's lower edge on session ${t.k} – the upward cone was wrong`);
  if (t.reason === 'call turned Sell') w.push('the indicator call flipped to Sell soon after the Buy');
  if (t.reason === 'time limit') w.push(`the move never came within ${RULES.holdMax} sessions`);
  if (t.info.lean === 'down') w.push("Moli's read leaned down at entry");
  if (t.reason === 'trend turned down') w.push('the trend turned down soon after the buy');
  if (t.info.trend === 'side') w.push('the stock was moving sideways (no clear trend) at entry');
  if (t.info.slope < 0.05) w.push('the cone was only slightly upward');
  if (!w.length) w.push('normal losing trade');
  return w.join('; ');
}
/** Feed a closed cone trade into what the account learns; may create or remove a "skip this setup" lesson. */
function learnFrom(mid, t, source) {
  if (SINK) { SINK.push(['learn', mid, t, source]); return; }
  const k = `${mid}::${t.info.bucket}`, B = learn.buckets[k] || (learn.buckets[k] = { n: 0, sum: 0, wins: 0, sq: 0 });
  // judge a setup only on clear evidence (pc/cone.js lessonUpdate: 40+ trades AND t below −2; forgiven after 80+ with t above −1).
  // (The old rule – 20 trades averaging below −0.5% – flipped back and forth: 117 skips and 56 un-skips in 5 hours.)
  const u = Cone.lessonUpdate(B, t.ret, !!learn.blocked[k]), avg = B.sum / B.n;
  if (u === 'block') { learn.blocked[k] = true; rec('lessons', [nowIso(), mid, 'SKIP this setup from now on', t.info.bucket, B.n, avg, (B.wins / B.n) * 100]); journal(`${mid}: learned to skip "${t.info.bucket}" (${B.n} trades averaged ${pct(avg)}) – from ${source}`); }
  else if (u === 'unblock') { delete learn.blocked[k]; rec('lessons', [nowIso(), mid, 'use this setup again', t.info.bucket, B.n, avg, (B.wins / B.n) * 100]); journal(`${mid}: un-learned the skip for "${t.info.bucket}" (now ${pct(avg)} over ${B.n})`); }
}
function tradeRow(mid, account, t) {
  return [nowIso(), mid, account, t.sym, t.ret > 0 ? 'WIN' : 'LOSS', t.e, t.ep, t.x, t.xp, t.q, t.ret, t.pnl, t.reason, t.k, t.info.call || t.info.strategy || '', t.info.score, t.info.lean, t.info.trend,
    t.info.slope, t.info.lo ? t.info.lo[CONE_DAYS] : '', t.info.hi ? t.info.hi[CONE_DAYS] : '', t.info.bucket || '', t.how || ''];
}
/** One session for one stock (pc/cone.js step) with live lessons; bars = raw bars, i = the session, divs = dividends. */
function coneStep(C, sym, bars, i, sig, divs, mid) {
  const d = bars.d[i];
  return Cone.step(C, sym, { d, o: bars.o[i], h: bars.h[i], l: bars.l[i], c: bars.c[i], ac: bars.ac[i], div: divs && divs[d] }, sig, RULES, { isBlocked: (k) => learn.blocked[`${mid}::${k}`] });
}

// ------------------------------------------------------------------ live: daily cycle after each market closes
/** Keep saved memory small: old shadow/practice trades are not needed again (the live ones are in trades.txt). */
function trimState(S) {
  if (S.brain) for (const T of Object.values(S.brain.tickers || {})) {
    for (const t of Object.values(T.shadows || {})) if (t.trades.length > 40) t.trades = t.trades.slice(-40);
    if (T.sim && T.sim.trades.length > 40) T.sim.trades = T.sim.trades.slice(-40);
    if (T.live && T.live.trades.length > 300) T.live.trades = T.live.trades.slice(-300);
  }
  if (S.brain) { S.brain.sim = []; if (S.brain.learning && S.brain.learning.events && S.brain.learning.events.length > 100) S.brain.learning.events = S.brain.learning.events.slice(-100); }
  if (S.loggedTrades && S.loggedTrades.length > 2000) S.loggedTrades = S.loggedTrades.slice(-2000);
  return S;
}
function marketState(m) {
  return load(`${m.id}.json`, { brain: null, cone: null, preds: [], lastDaily: null, loggedTrades: [], loggedMistakes: [], live: { day: null, lastLog: {} } });
}
async function dailyCycle(m) {
  const S = marketState(m), t0 = Date.now();
  const idx = await daily(m.index), data = {}, missing = [];
  for (const s of m.stocks) { try { const d = await daily(s); if (d.bars.d.length > 300) data[s] = d; else missing.push(s); } catch (e) { missing.push(s); } }
  const syms = Object.keys(data); if (!syms.length) throw new Error('no stock data');
  const last = idx.bars.d[idx.bars.d.length - 1];
  // 1) the brain account – the app's learning engine (normal style: picks strategies per stock, learns rules, never repeats a mistake)
  // accounts started with the old 1,000,000-for-every-currency money (too little in Korea/Japan) restart with the new amount
  if (S.brain && S.capital !== capOf(m) && !(stats.live[m.id] && (stats.live[m.id].brainN || stats.live[m.id].coneN))) {
    journal(`${m.name}: restarting the paper accounts with ${capOf(m).toLocaleString('en')} ${m.ccy} (≈ US$100,000) instead of ${(S.capital || CAPITAL).toLocaleString('en')}`);
    S.brain = null; S.cone = null; S.idx0 = null; S.hold = null;
  }
  // returns are measured against the money each account actually started with (accounts kept because they had live trades
  // still run on their old amount – dividing by the new amount showed India −88% and USA +900%)
  S.capital = (S.cone && S.cone.capital) || (S.brain && S.brain.cfg && S.brain.cfg.capital) || capOf(m);
  if (!S.brain) S.brain = E.newState({ tickers: syms, capital: capOf(m), stopAtr: 3, riskPct: 0, slippage: 0.05, warmYears: 2 }, localDate(Date.now(), 0));
  S.brain.cfg.tickers = S.brain.cfg.tickers.filter((s) => data[s]);
  E.run(S.brain, data, idx, Date.now());
  const seen = new Set(S.loggedTrades);
  for (const [s, T] of Object.entries(S.brain.tickers)) for (const t of T.live.trades) {
    if (!t.x) continue; const key = `${s}|${t.e}|${t.x}`; if (seen.has(key)) continue; seen.add(key); S.loggedTrades.push(key);
    rec('trades', tradeRow(m.id, 'brain', { sym: s, e: t.e, ep: t.ep, x: t.x, xp: t.xp, q: t.q, ret: t.ret, pnl: t.pnl, reason: t.r, k: t.bars, info: { strategy: E.STRATEGIES[t.s] ? E.STRATEGIES[t.s].label : t.s, lean: '', trend: '' }, how: t.live ? 'live price' : 'next open' }));
    const L = stats.live[m.id] = stats.live[m.id] || { brainN: 0, brainWins: 0, brainSum: 0, coneN: 0, coneWins: 0, coneSum: 0 }; L.brainN++; L.brainSum += t.ret; if (t.ret > 0) L.brainWins++;
    if (t.ret < -1) rec('mistakes', [nowIso(), m.id, 'brain', s, t.x, t.ret, E.diagnose(t).join('; '), `strategy ${t.s}, exit ${t.r}, held ${t.bars} sessions`]);
  }
  if (S.loggedTrades.length > 5000) S.loggedTrades = S.loggedTrades.slice(-5000);
  const mseen = new Set(S.loggedMistakes);
  for (const x of S.brain.learning.mistakes || []) if (!mseen.has(x.id)) { S.loggedMistakes.push(x.id); rec('mistakes', [nowIso(), m.id, 'brain-memory', x.sym, x.date, x.ret, 'memory: this stock + strategy is skipped when the same warning signs return (other stocks are not affected)', `${x.s} with ${x.keys.join('+') || 'no warning signs'}`]); }
  // 2) predictions for every stock at this close
  const preds = {};
  for (const s of syms) {
    await breathe();
    try {
      const P = E.predict(data[s].bars, { nifty: idx.bars, trendFallback: true }); if (!P) continue; preds[s] = P;
      if (S.preds.some((x) => x.sym === s && x.d === P.asOf)) continue;
      const b0 = data[s].bars, f0 = b0.ac[b0.ac.length - 1] / b0.c[b0.c.length - 1];
      S.preds.push({ sym: s, d: P.asOf, px: P.price / f0, lo: P.proj.loPath.map((v) => v / f0), hi: P.proj.hiPath.map((v) => v / f0), mid: P.proj.path.map((v) => v / f0), call: P.call && P.call.call, score: P.call && P.call.score, lean: P.outlook.lean, tc: P.trend && P.trend.call, tr: P.trend && P.trend.now, itr: idxTrend(idx.bars, P.asOf) });
      rec('predictions', [nowIso(), m.id, s, P.asOf, P.price / f0, P.proj.end / f0, P.proj.lo / f0, P.proj.hi / f0, P.proj.slopePct, P.call && P.call.call, P.call && P.call.score, P.outlook.lean, P.outlook.p5, P.trend && P.trend.now, P.trend && P.trend.call, P.trend && P.trend.pUp, P.active.map((a) => a.label).join(', ')]);
    } catch (e) { oops(`predict ${s}`, e); }
  }
  // 3) score predictions whose outcome is now known (20 sessions later)
  S.preds = S.preds.filter((x) => {
    const b = data[x.sym] && data[x.sym].bars; if (!b) return true;
    const i = b.d.indexOf(x.d); if (i < 0) return b.d[b.d.length - 1] < x.d || false;
    if (i + 20 >= b.d.length) return true;
    scorePrediction('results', 'preds', m.id, x, b, i); return false;
  });
  (stats.pendingPreds = stats.pendingPreds || {})[m.id] = S.preds.length; // live predictions not yet 20 sessions old
  // 4) the cone account, session by session since it last ran (missed days are caught up with past predictions)
  if (!S.cone) { S.cone = newCone(syms.length, capOf(m)); S.cone.lastDate = last; S.cone.start = last; }
  const days = idx.bars.d.filter((d) => d > S.cone.lastDate && d <= last);
  const past = {}; for (const s of syms) { try { past[s] = E.predictSeries(data[s].bars, days.filter((d) => d !== last)); } catch (e) { past[s] = {}; } } // = predictAt for each day
  for (const d of days) {
    await breathe();
    for (const s of syms) {
      const b = data[s].bars, i = b.d.indexOf(d); if (i < 0) continue;
      let P = d === last ? preds[s] : null;
      if (!P) P = past[s][d] || null;
      for (const t of coneStep(S.cone, s, b, i, Cone.signal(P), data[s].divs, m.id)) logCone(m.id, t, 'live');
    }
    S.cone.lastDate = d;
  }
  if (!days.length) for (const s of syms) { const g = Cone.signal(preds[s]), b = data[s].bars; if (g && !S.cone.pos[s] && !S.cone.pending[s] && Cone.wantsBuy(g, RULES) && !(RULES.lessons && learn.blocked[`${m.id}::${Cone.bucketOf(g)}`])) S.cone.pending[s] = { side: 'BUY', info: Cone.coneInfo(g, b.ac[b.ac.length - 1] / b.c[b.c.length - 1], RULES) }; }
  // 5) daily account values
  const priceOf = (s) => data[s] && data[s].bars.c[data[s].bars.c.length - 1];
  // benchmark account: every stock bought equally at the first close here and simply held – total return (adjusted prices,
  // so dividends count, like the accounts' dividends) and one buying cost, the same basis as pc/metrics.js
  const acLast = (s) => data[s].bars.ac[data[s].bars.ac.length - 1];
  if (!S.hold) S.hold = { start: last, basis: 'ac', p0: Object.fromEntries(syms.map((s) => [s, acLast(s)])) };
  if (S.hold.basis !== 'ac') { // older states stored raw closes: convert them to adjusted prices of that day
    for (const s of Object.keys(S.hold.p0)) { const b = data[s] && data[s].bars, i = b ? b.d.indexOf(S.hold.start) : -1; if (i >= 0) S.hold.p0[s] *= b.ac[i] / b.c[i]; }
    S.hold.basis = 'ac';
  }
  const hk = Object.keys(S.hold.p0).filter((s) => data[s]), holdNow = hk.length ? (hk.reduce((x, s) => x + acLast(s) / S.hold.p0[s], 0) / hk.length) * (1 - (Cone.COST + Cone.SLIP) / 100) : 1;
  const CAP = S.capital, BCAP = S.brain.invested || CAP, bv = S.brain.equity.length ? S.brain.equity[S.brain.equity.length - 1][1] : CAP, cv = coneValue(S.cone, priceOf), iv = idx.bars.c[idx.bars.c.length - 1];
  S.idx0 = S.idx0 || iv;
  rec('equity', [last, m.id, bv, cv, iv, (bv / BCAP - 1) * 100, (cv / CAP - 1) * 100, (iv / S.idx0 - 1) * 100, (holdNow - 1) * 100]);
  // chart data for the web page: last 80 sessions + the newest prediction (cone, call, trend) per stock, in real prices
  S.charts = {};
  for (const s of syms) {
    const b = data[s].bars, P = preds[s], n = b.d.length, k = Math.max(0, n - 80), f = b.ac[n - 1] / b.c[n - 1], r2 = (v) => Math.round(v * 100) / 100;
    S.charts[s] = { d: b.d.slice(k), o: b.o.slice(k).map(r2), h: b.h.slice(k).map(r2), l: b.l.slice(k).map(r2), c: b.c.slice(k).map(r2),
      p: P ? { lo: P.proj.loPath.map((v) => r2(v / f)), hi: P.proj.hiPath.map((v) => r2(v / f)), mid: P.proj.path.map((v) => r2(v / f)), slope: P.proj.slopePct, call: P.call && P.call.call, score: P.call && P.call.score,
        parts: P.call ? P.call.parts.filter((x) => x[1]).map((x) => x[0]) : [], trend: P.trend && P.trend.now, tAge: P.trend && P.trend.age, tUp: P.trend && P.trend.pUp, lean: P.outlook.lean } : null };
  }
  S.summary = { capital: CAP, brainCap: BCAP, hold: (holdNow - 1) * 100, holdSince: S.hold.start, last, brain: bv, cone: cv, idx: iv, idx0: S.idx0, holding: Object.keys(S.cone.pos).length, brainHolding: Object.values(S.brain.tickers).filter((t) => t.live.qty > 0).length };
  S.lastDaily = last;
  save(`${m.id}.json`, trimState(S)); saveShared();
  const orders = Object.entries(S.cone.pending).map(([s, o]) => `${o.side === 'BUY' ? 'buy' : 'sell'} ${s}`);
  journal(`${m.name}: closed ${last}. Brain account ${pct((bv / BCAP - 1) * 100)}, cone account ${pct((cv / CAP - 1) * 100)}, index ${pct((iv / S.idx0 - 1) * 100)} since start. ${orders.length ? 'Next open: ' + orders.join(', ') + '.' : 'No new cone orders.'}${missing.length ? ` (no data: ${missing.join(', ')})` : ''} [${Math.round((Date.now() - t0) / 1000)}s]`);
}
// training writes a SAMPLE of its lines (default 10%, MOLI_TRAIN_SAMPLE=1 for all) – the full picture is in
// training_runs.txt and training_summary.txt, built from every trade and prediction. Live records are always complete.
const TRAIN_SAMPLE = Math.min(1, Math.max(0, +(process.env.MOLI_TRAIN_SAMPLE || 0.1)));
const sampled = (source) => source === 'live' || Math.random() < TRAIN_SAMPLE;
let runAgg = null; // per training run: counts by exit reason, setup and prediction type
function aggAdd(group, key, ret, ok) {
  if (!runAgg) return; const g = runAgg[group] = runAgg[group] || {}, A = g[key] = g[key] || { n: 0, sum: 0, wins: 0 };
  A.n++; A.sum += ret; if (ok) A.wins++;
}
function logCone(mid, t, source) {
  if (source !== 'live') { aggAdd('exit', t.reason, t.ret, t.ret > 0); aggAdd('setup', t.info.bucket, t.ret, t.ret > 0); }
  if (sampled(source)) rec(source === 'live' ? 'trades' : 'tTrades', tradeRow(mid, 'cone', t));
  if (source === 'live') { const L = stats.live[mid] = stats.live[mid] || { brainN: 0, brainWins: 0, brainSum: 0, coneN: 0, coneWins: 0, coneSum: 0 }; L.coneN++; L.coneSum += t.ret; if (t.ret > 0) L.coneWins++; }
  if (t.ret < -1 && sampled(source)) rec(source === 'live' ? 'mistakes' : 'tMistakes', [nowIso(), mid, 'cone', t.sym, t.x, t.ret, coneLesson(t), `bucket ${t.info.bucket}; entry ${t.e} at ${t.ep.toFixed(2)}, cone at entry ${t.info.lo[CONE_DAYS].toFixed(2)}–${t.info.hi[CONE_DAYS].toFixed(2)} for session 10`]);
  learnFrom(mid, t, source === 'live' ? 'live trading' : 'training');
}
/** The index's own trend (up / side / down, the same definition as a stock's) on day d – market conditions at prediction time. */
const idxTrendCache = new WeakMap();
function idxTrend(ib, d) {
  let T = idxTrendCache.get(ib);
  if (!T) { const c = ib.ac || ib.c; T = { st: E.trendStates(c, E.sma(c, 50), E.sma(c, 200)), at: new Map(ib.d.map((x, i) => [x, i])) }; idxTrendCache.set(ib, T); }
  const i = T.at.get(d); return (i != null && T.st[i]) || '';
}
/** Score one prediction against what happened: cone, call, lean and trend. f converts adjusted to raw prices. */
function scorePrediction(file, statKey, mid, x, b, i) { // x.lo/x.hi/x.px are real (unadjusted) prices
  const f = 1;
  const at = (k) => b.c[i + k], p0 = b.c[i], r = (k) => (at(k) / p0 - 1) * 100;
  let inside = 0, above = 0, below = 0;
  for (let k = 1; k <= CONE_DAYS; k++) { const lo = x.lo[k] / f, hi = x.hi[k] / f, c = at(k); if (c < lo) below = 1; else if (c > hi) above = 1; else inside++; }
  const in10 = at(CONE_DAYS) >= x.lo[CONE_DAYS] / f && at(CONE_DAYS) <= x.hi[CONE_DAYS] / f;
  const callRight = x.call === 'buy' ? r(20) > 0 : x.call === 'sell' ? r(20) <= 0 : null;
  const leanRight = x.lean === 'up' ? r(5) > 0 : x.lean === 'down' ? r(5) <= 0 : null;
  const trendRight = x.tc === 'up' ? r(20) > 0 : x.tc === 'down' ? r(20) <= 0 : null;
  if (file === 'tPreds') {
    aggAdd('prediction', `call_${x.call}|trend_${x.tr || '?'}|lean_${x.lean}`, r(20), r(20) > 0);
    aggAdd('cone', 'price inside cone at session 10', in10 ? 1 : 0, in10);
    if (Math.random() >= TRAIN_SAMPLE) { scoreStats(statKey, mid, x, in10, inside, r(20), callRight); return; }
  }
    const m10 = x.mid && x.mid[CONE_DAYS], err = m10 ? (at(CONE_DAYS) / m10 - 1) * 100 : null; // where the price ended vs the cone's middle
  rec(file, [nowIso(), mid, x.sym, x.d, x.px, x.call, x.score, x.lean, x.tc, r(5), r(10), r(20), inside, in10 ? 1 : 0, above, below, callRight == null ? '' : callRight ? 1 : 0, leanRight == null ? '' : leanRight ? 1 : 0, trendRight == null ? '' : trendRight ? 1 : 0,
    m10, err, x.tr || '', x.itr || '', b.d[i + 20]]);
  scoreStats(statKey, mid, x, in10, inside, r(20), callRight);
}
function scoreStats(statKey, mid, x, in10, inside, r20, callRight) {
  if (SINK) { SINK.push(['score', statKey, mid, { call: x.call }, in10, inside, r20, callRight]); return; }
  const S = stats[statKey][mid] = stats[statKey][mid] || { n: 0, in10: 0, inside: 0, buyN: 0, buyRight: 0, sellN: 0, sellRight: 0, up20: 0 };
  S.n++; S.in10 += in10 ? 1 : 0; S.inside += inside; S.up20 += r20 > 0 ? 1 : 0;
  if (x.call === 'buy') { S.buyN++; S.buyRight += callRight ? 1 : 0; } else if (x.call === 'sell') { S.sellN++; S.sellRight += callRight ? 1 : 0; }
}

// ------------------------------------------------------------------ live: while a market is open
async function intraday(m, st) {
  const S = marketState(m); if (!S.cone || !S.brain) return;
  const today = localDate(Date.now(), st.gmtoff), live = {}, day = {};
  // today's open, high and low so far (from the 5-minute bars) and the latest price
  for (const s of S.brain.cfg.tickers) {
    try {
      const x = await yahoo(s, 'range=1d&interval=5m&events=div'), p = x.meta.regularMarketPrice, t = x.meta.regularMarketTime;
      if (!(p > 0 && t && localDate(t * 1000, st.gmtoff) === today)) continue;
      live[s] = p;
      const q = (x.indicators && x.indicators.quote && x.indicators.quote[0]) || {}, ts = x.timestamp || [];
      let o = null, h = p, l = p;
      ts.forEach((tt, i) => { if (localDate(tt * 1000, st.gmtoff) !== today) return; if (o == null && q.open && q.open[i] > 0) o = q.open[i]; if (q.high && q.high[i] > 0) h = Math.max(h, q.high[i]); if (q.low && q.low[i] > 0) l = Math.min(l, q.low[i]); });
      let div = 0; for (const v of Object.values((x.events && x.events.dividends) || {})) if (localDate(v.date * 1000, st.gmtoff) === today) div = v.amount;
      day[s] = { o: o || p, h, l, div };
    } catch (e) { /* skip */ }
  }
  if (!Object.keys(live).length) return;
  const filled = [];
  S.live.day = today;
  // 1) queued orders (decided at the last close) fill at TODAY'S OPEN – the same price the backtests use (before
  //    2026-12-05 they filled at whatever the live price was when the trader first looked, so live ≠ backtest)
  const opens = Object.fromEntries(Object.entries(day).map(([s, v]) => [s, v.o]));
  const r = E.fillNow(S.brain, opens, today); r.done.forEach((x) => filled.push(`brain ${x.side.toLowerCase()} ${x.sym} @ ${x.p.toFixed(2)} (open)`));
  for (const s of Object.keys(S.cone.pos)) if (day[s] && day[s].div) Cone.dividend(S.cone, s, day[s].div, today); // ex-date today: paid to yesterday's holders (once)
  for (const [s, o] of Object.entries(S.cone.pending)) {
    if (!day[s]) continue; delete S.cone.pending[s];
    if (o.side === 'BUY' && !S.cone.pos[s]) { if (Cone.buy(S.cone, s, day[s].o, today, o.info, 'open')) filled.push(`cone buy ${s} @ ${day[s].o.toFixed(2)} (open)`); }
    else if (o.side === 'SELL' && S.cone.pos[s]) { const t = Cone.sell(S.cone, s, day[s].o, today, o.reason, 'open'); if (t) { logCone(m.id, t, 'live'); filled.push(`cone sell ${s} (${o.reason}) ${pct(t.ret)}`); } }
  }
  // 2) the cone limit order (pc/cone.js coneExit): a held stock whose price reached today's top edge of its cone is sold
  //    at that edge (or at the open if it opened above) – exactly the rule the backtests replay with the day's high
  for (const s of Object.keys(S.cone.pos)) {
    if (!day[s] || S.cone.pending[s]) continue;
    const t = Cone.coneExit(S.cone, s, day[s].o, day[s].h, day[s].l, today, RULES, 'cone limit (live)');
    if (t) { logCone(m.id, t, 'live'); filled.push(`cone sell ${s} (${t.reason}) ${pct(t.ret)}`); }
  }
  // where each live price sits in yesterday's cone
  for (const s of Object.keys(live)) {
    const x = S.preds.filter((p) => p.sym === s).sort((a, b) => (a.d < b.d ? 1 : -1))[0]; if (!x) continue;
    const lo = x.lo[1], hi = x.hi[1], mid = (lo + hi) / 2, p = live[s], where = p < lo ? 'BELOW cone' : p > hi ? 'ABOVE cone' : 'inside';
    const prev = S.live.lastLog[s] || {};
    if (where !== prev.where || Date.now() - (prev.t || 0) > 30 * 60e3) {
      rec('coneLive', [nowIso(), m.id, s, today, p, lo, mid, hi, where, (p / mid - 1) * 100]);
      if (prev.where && where !== prev.where && where !== 'inside') journal(`${m.name}: ${s} moved ${where} today (${p.toFixed(2)}; cone ${lo.toFixed(2)}–${hi.toFixed(2)})`);
      S.live.lastLog[s] = { where, t: Date.now() };
    }
  }
  if (filled.length) journal(`${m.name} (open): ${filled.join(', ')}`);
  save(`${m.id}.json`, trimState(S)); saveShared();
}

// ------------------------------------------------------------------ training on the past (runs whenever there is spare time)
let trainTurn = 0;
const nextRun = () => { stats.runSeq = Math.max(stats.runSeq || 0, stats.training.runs || 0) + 1; return stats.runSeq; };
function trainStats(mid, r) {
  if (SINK) { SINK.push(['train', mid, r]); return; }
  const T = stats.training; T.runs++; T[mid] = T[mid] || { runs: 0, brainSum: 0, coneSum: 0, idxSum: 0, brainTrades: 0, coneTrades: 0, coneWins: 0 };
  // runs measured on the current basis (METRICS_BASIS) are kept apart from older ones, so averages never mix two bases
  const X = r.basis === METRICS_BASIS ? (T[mid][METRICS_BASIS] = T[mid][METRICS_BASIS] || { runs: 0, brainSum: 0, coneSum: 0, idxSum: 0, brainTrades: 0, coneTrades: 0, coneWins: 0, basis: METRICS_BASIS }) : T[mid];
  if (X !== T[mid]) T[mid].runs++; // the total still counts every run
  X.runs++; X.brainSum += r.brain; X.coneSum += r.cone; X.idxSum += r.idx || 0; X.holdSum = (X.holdSum || 0) + (r.hold || 0); X.holdN = (X.holdN || 0) + (r.hold == null ? 0 : 1);
  X.brainTrades += r.bt; X.coneTrades += r.ct; X.coneWins += r.cw;
  for (const k of ['coneExp', 'brainExp', 'coneDd', 'holdDd', 'brainDd']) if (r[k] != null && Number.isFinite(r[k])) { X[k + 'Sum'] = (X[k + 'Sum'] || 0) + r[k]; X[k + 'N'] = (X[k + 'N'] || 0) + 1; }
  saveShared();
}
/** Worker side: run one training job and return everything it would have written. */
async function trainInWorker(job) {
  SINK = []; const m = ALL_MARKETS.find((x) => x.id === job.market);
  let ran = false; try { ran = await trainingJob(m, job.run); } catch (e) { SINK.push(['error', e.message]); }
  const out = SINK; SINK = null; return { ran, out };
}
/** Main side: apply a worker's results in order (records, learning, stats, journal). */
function applyWorker(res) {
  for (const e of res.out) {
    if (e[0] === 'rec') rec(e[1], e[2], true);
    else if (e[0] === 'journal') journal(e[1]);
    else if (e[0] === 'learn') learnFrom(e[1], e[2], e[3]);
    else if (e[0] === 'score') scoreStats(...e.slice(1));
    else if (e[0] === 'train') trainStats(e[1], e[2]);
    else if (e[0] === 'error') oops('training (worker)', new Error(e[1]));
  }
  saveShared();
}
// ------------------------------------------------------------------ training pool: uses several CPU cores at once
// i5-10th gen = 4 cores / 8 threads → 3 training threads; the main thread stays free for live trading and the page.
const os = require('os');
const POOL = Math.max(1, +(process.env.MOLI_WORKERS || Math.min(4, Math.floor((os.cpus() || []).length / 2) - 1) || 1));
const pool = { workers: [], busy: new Set() };
function startPool() {
  if (pool.workers.length || POOL < 2) return;
  const { Worker } = require('worker_threads');
  for (let i = 0; i < POOL; i++) {
    const w = new Worker(path.join(__dirname, 'train-worker.js'), { env: { ...process.env, MOLI_DATA: DATA } });
    w.on('error', (e) => oops('training thread', e));
    pool.workers.push(w);
  }
  journal(`Training uses ${POOL} CPU threads in parallel (MOLI_WORKERS to change)`);
}
// ------------------------------------------------------------------ Part G: resource manager
// Your work comes first. Every 15 s the governor measures how much CPU OTHER programs use (whole PC minus this program)
// and how much RAM is free, then decides how many training threads may run and whether the research lab may start.
// Three profiles (chosen on the System tab, saved in settings.json). Interactive work (the page, live market checks) is
// never throttled – only training on the past and the lab, which can always wait.
const PROFILES = {
  performance: { label: 'Performance', workers: POOL, slowAt: 90, stopAt: 101, minFreeGb: 0.5, labThreads: 4, labIdleBelow: 101, why: 'all training threads, the lab whenever it is due' },
  balanced: { label: 'Balanced', workers: Math.min(2, POOL), slowAt: 50, stopAt: 80, minFreeGb: 1.5, labThreads: 2, labIdleBelow: 40, why: 'fewer threads when you are busy, the lab only when the PC is fairly idle' },
  low: { label: 'Low resource', workers: 1, slowAt: 20, stopAt: 40, minFreeGb: 3, labThreads: 1, labIdleBelow: 15, why: 'one thread, paused while you use the PC, the lab only when it is idle' },
};
let PROFILE = PROFILES[readSettings().profile] ? readSettings().profile : 'balanced';
const gov = { sampler: require('./monitor.js').makeSampler(), at: 0, other: 0, freeGb: null, limit: 1, why: '' };
/** How many training threads may run now (0 = wait). Measured at most every 15 s. */
function governor() {
  if (Date.now() - gov.at < 15e3) return gov.limit;
  gov.at = Date.now();
  const x = gov.sampler(); if (!x) return gov.limit;
  gov.other = gov.other ? gov.other * 0.6 + x.other * 0.4 : x.other; gov.freeGb = x.freeGb; // smoothed over ~1 minute
  const P = PROFILES[PROFILE], max = Math.max(1, Math.min(P.workers, pool.workers.length || 1) - (ctl.labRunning && PROFILE !== 'performance' ? 1 : 0));
  if (x.freeGb < P.minFreeGb) { gov.limit = 0; gov.why = `only ${x.freeGb.toFixed(1)} GB RAM free`; }
  else if (gov.other >= P.stopAt) { gov.limit = 0; gov.why = `other programs use ${gov.other.toFixed(0)}% CPU`; }
  else if (gov.other >= P.slowAt) { gov.limit = 1; gov.why = `other programs use ${gov.other.toFixed(0)}% CPU – 1 thread`; }
  else { gov.limit = max; gov.why = ''; }
  return gov.limit;
}
// Training rate cap. Since predictions are made in one pass (E.predictSeries) a training run takes ~1–2 s instead of
// ~100 s; without a cap the trainer would repeat thousands of near-identical random windows an hour, filling the disk and
// keeping the CPU busy for no new information. Default 60 runs an hour (about the old rate); MOLI_TRAIN_PER_HOUR to change.
const TRAIN_PER_HOUR = Math.max(1, +(process.env.MOLI_TRAIN_PER_HOUR || 60)), trainStarts = [];
function trainAllowed() {
  const now = Date.now(); while (trainStarts.length && now - trainStarts[0] > 3600e3) trainStarts.shift();
  if (trainStarts.length >= TRAIN_PER_HOUR) return false;
  trainStarts.push(now); return true;
}
const trainWaitMs = () => (trainStarts.length ? Math.max(1000, 3600e3 / TRAIN_PER_HOUR - (Date.now() - trainStarts[trainStarts.length - 1])) : 0);
/** Give idle threads a job (a different market each), up to what the governor allows; resolves when ANY job finishes. */
function poolStep() {
  const jobs = [], limit = governor();
  for (const w of pool.workers) {
    if (pool.busy.size >= limit) break;
    if (!pool.busy.has(w) && MARKETS.length && trainWaitMs() > 1000) break; // spread runs evenly over the hour
    if (!pool.busy.has(w) && MARKETS.length && !trainAllowed()) break;
    if (pool.busy.has(w) || !MARKETS.length) continue;
    pool.busy.add(w);
    const m = MARKETS[trainTurn++ % MARKETS.length], run = nextRun();
    jobs.push(new Promise((ok) => { w.once('message', (res) => { pool.busy.delete(w); try { applyWorker(res); } catch (e) { oops('training results', e); } ok(res.ran); }); w.postMessage({ market: m.id, run }); }));
  }
  return jobs;
}
let inflight = [];
async function trainingJob(forced, runNo) {
  if (!MARKETS.length) return false;
  const m = forced || MARKETS[trainTurn++ % MARKETS.length], t0 = Date.now();
  ctl.busy = `Training on ${m.name}'s past`;
  curRun = runNo || nextRun(); runAgg = {};
  let idx = await history(m.index); const data = {};
  for (const s of m.stocks) { try { const d = await history(s); if (d.bars.d.length > 800) data[s] = d; } catch (e) { /* skip */ } }
  const syms = Object.keys(data); if (syms.length < 3) return false;
  // a random 2-year window with at least 2 years of history before it
  let D = idx.bars.d; const i0 = Math.max(520, ...syms.map((s) => D.indexOf(data[s].bars.d[300]))), i1 = D.length - 540;
  if (i1 <= i0) return false;
  const a = D[i0 + Math.floor(Math.random() * (i1 - i0))], z = D[Math.min(D.length - 25, D.indexOf(a) + 500)];
  // keep ~5 years before the window (enough for every indicator) and nothing far after it – faster, same results
  const from = D[Math.max(0, D.indexOf(a) - 1300)], upto = D[Math.min(D.length - 1, D.indexOf(z) + 25)];
  const cut = (x) => { const k0 = x.bars.d.findIndex((d) => d >= from); let k1 = x.bars.d.length; while (k1 > 0 && x.bars.d[k1 - 1] > upto) k1--; const o = { ...x, bars: {} }; for (const key in x.bars) o.bars[key] = x.bars[key].slice(Math.max(0, k0), k1); return o; };
  idx = cut(idx); for (const s of syms) data[s] = cut(data[s]);
  D = idx.bars.d; const ai = D.indexOf(a);
  // (1) the brain account on this window
  const cfg = { tickers: syms, capital: capOf(m), stopAtr: 3, riskPct: 0, slippage: 0.05, warmYears: 2 };
  const bst = E.evaluate(cfg, E.NORMAL_PRESET, data, idx, a, z, []);
  const ps = E.periodStats(bst, a, z), bt = [];
  for (const [s, T] of Object.entries(bst.tickers)) for (const t of T.live.trades) if (t.x) {
    bt.push(t); aggAdd('brain exit', t.r, t.ret, t.ret > 0);
    if (Math.random() < TRAIN_SAMPLE) rec('tTrades', tradeRow(m.id, 'brain', { sym: s, e: t.e, ep: t.ep, x: t.x, xp: t.xp, q: t.q, ret: t.ret, pnl: t.pnl, reason: t.r, k: t.bars, info: { strategy: E.STRATEGIES[t.s] ? E.STRATEGIES[t.s].label : t.s, lean: '', trend: '' }, how: 'next open' }));
    if (t.ret < -1 && Math.random() < TRAIN_SAMPLE) rec('tMistakes', [nowIso(), m.id, 'brain', s, t.x, t.ret, E.diagnose(t).join('; '), `strategy ${t.s}, exit ${t.r}, held ${t.bars} sessions`]);
  }
  // (2) the cone account on the same window: predictions made only from data up to each day, then the SAME account code
  //     as live trading and the rule tester (pc/cone.js). It decides at the close of `a` and first trades at the next open.
  const zi = D.indexOf(z), DW = D.slice(ai, zi + 1), sigs = {}, bars = {};
  for (const s of syms) { const b = data[s].bars; sigs[s] = {}; bars[s] = { ...b, idx: Object.fromEntries(b.d.map((d, i) => [d, i])), divs: data[s].divs || {} }; }
  // predictions for every day of the window in one pass per stock (E.predictSeries: identical to predictAt each day)
  const PS = {}; for (const s of syms) { await breathe(); if (stopping || ctl.paused) return false; try { PS[s] = E.predictSeries(data[s].bars, DW); } catch (e) { PS[s] = {}; } }
  for (let j = ai; j <= zi; j++) {
    const d = D[j]; if (j % 50 === 0) { await breathe(); if (stopping || ctl.paused) return false; } // an interrupted run is not recorded (no half results)
    for (const s of syms) {
      const b = data[s].bars, i = bars[s].idx[d]; if (i === undefined) continue;
      const P = PS[s][d] || null;
      sigs[s][d] = Cone.signal(P);
      // every 10th session also score the prediction itself
      if (P && j % 10 === 0 && i + 20 < b.d.length) { const f = b.ac[i] / b.c[i]; scorePrediction('tPreds', 'tpreds', m.id, { sym: s, d, px: P.price / f, lo: P.proj.loPath.map((v) => v / f), hi: P.proj.hiPath.map((v) => v / f), mid: P.proj.path.map((v) => v / f), call: P.call && P.call.call, score: P.call && P.call.score, lean: P.outlook.lean, tc: null, tr: P.trend && P.trend.now, itr: idxTrend(idx.bars, d) }, b, i); }
    }
  }
  const sim = Cone.simulate(RULES, sigs, bars, syms, DW, { capital: capOf(m) }), C = sim.account, ct = sim.trades;
  for (const t of ct) logCone(m.id, t, 'training');
  const cm = Met.summary({ values: sim.values, capital: C.capital, trades: ct, costs: C.costs, divs: C.divs, traded: C.traded, heldDays: sim.heldDays, slotDays: sim.slotDays });
  // benchmarks on the same dates, stocks, money and basis (pc/metrics.js): hold all (total return, buying cost) and the price index
  const hm = Met.holdAll(bars, syms, DW, capOf(m)), im = Met.indexReturn(idx.bars, DW);
  // the brain account's measures on the same basis (its dividends are already in its value)
  const brows = bst.equity.filter((r) => r[0] >= a && r[0] <= z), zIdx = DW.length - 1;
  let bHeld = 0; for (const t of bt) bHeld += t.bars || 0;
  for (const T of Object.values(bst.tickers)) for (const t of T.live.trades) if (!t.x && t.e >= a) { const k = DW.indexOf(t.e); if (k >= 0) bHeld += zIdx - k; }
  const bm = brows.length > 1 ? Met.summary({ values: brows.slice(1).map((r) => r[1]), capital: brows[0][1], trades: bt, heldDays: bHeld, slotDays: syms.length * zIdx }) : null;
  const holdRet = hm ? hm.ret : null, coneRet = cm.ret, idxRet = im ? im.ret : null;
  const win = (arr) => (arr.length ? (arr.filter((t) => t.ret > 0).length / arr.length) * 100 : null);
  // one compact summary of EVERY trade and prediction of this run (lines in the other training files are a sample)
  for (const [group, keys] of Object.entries(runAgg || {})) for (const [key, A] of Object.entries(keys)) rec('tSummary', [curRun, m.id, group, key, A.n, A.sum / A.n, (A.wins / A.n) * 100]);
  runAgg = null;
  rec('tRuns', [curRun, nowIso(), m.id, a, z, ps.ret, coneRet, idxRet, holdRet, bt.length, win(bt), ct.length, win(ct), (bst.learning.mistakes || []).length, Math.round((Date.now() - t0) / 1000),
    cm.exposure, bm && bm.exposure, cm.maxDd, bm ? bm.maxDd : ps.dd, hm && hm.maxDd, cm.sharpe, bm && bm.sharpe, hm && hm.sharpe, cm.turnover, cm.avgWin, cm.avgLoss, cm.profitFactor, cm.openPnlPct, cm.costsPct, cm.divsPct, METRICS_BASIS]);
  trainStats(m.id, { brain: ps.ret, cone: coneRet, idx: idxRet, hold: holdRet, bt: bt.length, ct: ct.length, cw: ct.filter((t) => t.ret > 0).length,
    coneExp: cm.exposure, brainExp: bm && bm.exposure, coneDd: cm.maxDd, holdDd: hm && hm.maxDd, brainDd: bm ? bm.maxDd : ps.dd, basis: METRICS_BASIS });
  journal(`Training ${m.name} ${a} → ${z}: brain ${pct(ps.ret)}, cone ${pct(coneRet)} (in stocks ${Math.round(cm.exposure)}% of the time), just holding all ${pct(holdRet)}, price index ${pct(idxRet)} · ${bt.length + ct.length} trades · ${Math.round((Date.now() - t0) / 1000)}s`);
  return true;
}

// ------------------------------------------------------------------ report (report.txt)
function report() {
  const L = [], f = (n, d) => (d ? `${Math.round((n / d) * 100)}%` : 'n/a');
  L.push(`MOLI PC TRAINER – REPORT   (written ${nowIso()} UTC, running since ${stats.started.slice(0, 16).replace('T', ' ')} UTC)`);
  const du = (d) => { let n = 0; try { for (const f of fs.readdirSync(d, { withFileTypes: true })) n += f.isDirectory() ? du(path.join(d, f.name)) : fs.statSync(path.join(d, f.name)).size; } catch (e) { /* ignore */ } return n; };
  L.push(`Paper trading only. Send this folder (all .txt files) to Claude for analysis. Space used: ${(du(DATA) / 1048576).toFixed(1)} MB (records ${(du(DATA) / 1048576 - du(STATE) / 1048576 - du(CACHE) / 1048576).toFixed(1)}, memory ${(du(STATE) / 1048576).toFixed(1)}, price cache ${(du(CACHE) / 1048576).toFixed(1)}).`, '');
  L.push('LIVE PAPER ACCOUNTS (since each market started here)');
  L.push(['market', 'last close', 'brain acct', 'cone acct', 'just hold all 25', 'index', 'brain trades (win)', 'cone trades (win)', 'cone holding'].join('\t'));
  for (const m of MARKETS) {
    const S = load(`${m.id}.json`, null), s = S && S.summary, l = stats.live[m.id] || {};
    if (!s) { L.push(`${m.id}\t(not started yet)`); continue; }
    L.push([m.id, s.last, pct((s.brain / (s.brainCap || s.capital || CAPITAL) - 1) * 100), pct((s.cone / (s.capital || CAPITAL) - 1) * 100), pct(s.hold), pct((s.idx / s.idx0 - 1) * 100), `${l.brainN || 0} (${f(l.brainWins, l.brainN)})`, `${l.coneN || 0} (${f(l.coneWins, l.coneN)})`, s.holding].join('\t'));
  }
  const predBlock = (title, key) => {
    L.push('', title, ['market', 'scored', 'cone held at day 10 (want ~90%)', 'avg days inside cone /10', 'Buy calls right', 'Sell calls right', 'price rose (base rate)'].join('\t'));
    for (const m of MARKETS) { const S = stats[key][m.id]; if (!S) continue; L.push([m.id, S.n, f(S.in10, S.n), (S.inside / S.n).toFixed(1), `${f(S.buyRight, S.buyN)} of ${S.buyN}`, `${f(S.sellRight, S.sellN)} of ${S.sellN}`, f(S.up20, S.n)].join('\t')); }
  };
  predBlock('LIVE PREDICTIONS (cone + call, scored 20 sessions later)', 'preds');
  predBlock('TRAINING PREDICTIONS (past data, no look-ahead)', 'tpreds');
  L.push('', `TRAINING RUNS: ${stats.training.runs}  (2-year windows; "just hold all" = buy every stock equally and do nothing – the bar to beat)`);
  const av = (X, k) => (X[k + 'N'] ? pct(X[k + 'Sum'] / X[k + 'N']) : 'n/a'), avp = (X, k) => (X[k + 'N'] ? `${Math.round(X[k + 'Sum'] / X[k + 'N'])}%` : 'n/a');
  L.push(`Measured on basis ${METRICS_BASIS} (pc/metrics.js): accounts and hold = total return incl. dividends, same costs; index = price only. "in stocks" = share of the time the account held stocks.`,
    ['market', 'runs', 'avg brain', 'avg cone', 'avg just hold all', 'avg price index', 'cone in stocks', 'brain in stocks', 'hold at cone\'s exposure (est.)', 'cone max fall', 'brain max fall', 'hold max fall', 'cone trades (win)'].join('\t'));
  for (const m of MARKETS) { const X = stats.training[m.id] && stats.training[m.id][METRICS_BASIS]; if (!X || !X.runs) continue;
    const hold = X.holdN ? X.holdSum / X.holdN : null, ce = X.coneExpN ? X.coneExpSum / X.coneExpN : null;
    L.push([m.id, X.runs, pct(X.brainSum / X.runs), pct(X.coneSum / X.runs), hold == null ? 'n/a' : pct(hold), pct(X.idxSum / X.runs), avp(X, 'coneExp'), avp(X, 'brainExp'), hold != null && ce != null ? pct((hold * ce) / 100) : 'n/a', av(X, 'coneDd'), av(X, 'brainDd'), av(X, 'holdDd'), `${X.coneTrades} (${f(X.coneWins, X.coneTrades)})`].join('\t')); }
  L.push('', 'Older runs (before the 2026-12-05 basis change: hold was price-only minus 0.3%, the cone ignored dividends, live and training rules differed):', ['market', 'runs', 'avg brain', 'avg cone', 'avg just hold all', 'avg index', 'cone trades (win)'].join('\t'));
  for (const m of MARKETS) { const X = stats.training[m.id], O = X && X[METRICS_BASIS], n = X ? X.runs - (O ? O.runs : 0) : 0; if (!X || n <= 0) continue; L.push([m.id, n, pct(X.brainSum / n), pct(X.coneSum / n), X.holdN ? pct(X.holdSum / X.holdN) : 'n/a', pct(X.idxSum / n), `${X.coneTrades} (${f(X.coneWins, X.coneTrades)})`].join('\t')); }
  const bk = Object.entries(learn.buckets).filter(([, b]) => b.n >= 10).sort((a, b) => a[1].sum / a[1].n - b[1].sum / b[1].n);
  L.push('', 'CONE SETUPS – worst and best (all trades, live + training)', ['market::setup', 'trades', 'avg return', 'win', 'skipped?'].join('\t'));
  for (const [k, b] of (bk.length <= 20 ? bk : [...bk.slice(0, 10), ...bk.slice(-10)])) L.push([k, b.n, pct(b.sum / b.n), f(b.wins, b.n), learn.blocked[k] ? 'SKIPPED' : ''].join('\t'));
  L.push('', `LONG-TERM INVESTING LAB: see longterm_summary.txt (updated ${stats.labAt ? stats.labAt.slice(0, 16).replace('T', ' ') + ' UTC' : 'soon'}) – SIP vs lump sum, panic-selling, spreading across countries, fees, missing the best days, stocks + gold.`);
  L.push('', 'FILES: journal.txt (everything in words) · trades.txt · mistakes.txt · predictions.txt · prediction_results.txt · prediction_accuracy.txt · cone_live.txt · equity.txt · training_runs.txt · training_trades.txt · training_mistakes.txt · training_predictions.txt · lessons.txt · errors.txt');
  const txt = L.join('\n') + '\n';
  fs.writeFileSync(path.join(DATA, 'report.txt'), txt);
  return txt;
}

// ------------------------------------------------------------------ long-term investing lab (pc/longterm.js), refreshed daily
let labText = null;
/** Optional Python research lab (pc/lab): if its .venv exists, run a lab script in a separate low-priority process with 2
 * threads – intelligence.py daily (Part C), learning.py weekly (Part D). Never awaited: trading and the page carry on;
 * the lab only writes reports. One lab script at a time. */
const LAB_JOBS = [{ script: 'intelligence.py', key: 'intelAt', every: 864e5, label: 'Machine-learning lab', file: 'intelligence_report.txt', tab: 'Intelligence' },
  { script: 'learning.py', key: 'learnAt', every: 7 * 864e5, label: 'Learning cycle', file: 'learning_report.txt', tab: 'Learning' }];
const GPU_JOB = { script: 'gpu_worker.py', key: 'gpuAt', every: 6 * 3600e3, label: 'GPU research', file: 'gpu_report.txt', tab: 'GPU research' };
const labPy = () => path.join(__dirname, 'lab', '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
function readLab(f) { try { return JSON.parse(fs.readFileSync(path.join(DATA, 'lab', f), 'utf8')); } catch (e) { return null; } }
/** Why the graphics card is (not) being used – shown on the System tab, in plain words. */
function gpuStatus() {
  const chk = readLab('gpu_check.json'), comp = readLab('compute.json'), g = require('./monitor.js').gpuInfo();
  if (!fs.existsSync(labPy())) return { used: false, why: g ? `Your ${g.name} is idle: the trading program itself runs on the CPU. Double-click pc\\lab\\setup_lab.bat once (answer Y to PyTorch) and the GPU gets work every 6 hours.` : 'No NVIDIA GPU found, and the research lab is not installed.' };
  if (chk && !(chk.nvidia || {}).found) return { used: false, why: `The lab cannot see an NVIDIA GPU: ${(chk.nvidia || {}).why || '?'}. Install the latest driver from nvidia.com, then run setup_lab.bat again.` };
  if (!(chk && chk.torch && chk.torch.gpu_ok)) return { used: !!(comp && comp.xgboost_device === 'cuda'), why: `PyTorch cannot use the GPU yet (${chk && chk.torch ? (chk.torch.why || (chk.torch.installed ? 'CPU-only build installed' : 'not installed')) : 'not checked'}). Run pc\\lab\\setup_lab.bat again and answer Y to PyTorch with CUDA.` + (comp && comp.xgboost_device === 'cuda' ? ' XGBoost already uses the GPU in the daily lab run.' : '') };
  return { used: true, why: `Used by the lab: GRU sequence models every 6 hours${comp && comp.xgboost_device === 'cuda' ? ', XGBoost in the daily run' : ''}. Last GPU run: ${stats.gpuAt ? stats.gpuAt.slice(0, 16).replace('T', ' ') + ' UTC' : 'not yet'}${ctl.gpuRunning ? ' – running now' : ''}.` };
}
function spawnLab(J, threads, flag) {
  stats[J.key] = new Date().toISOString(); saveShared(); ctl[flag] = J.script;
  const cp = require('child_process').spawn(labPy(), [path.join(__dirname, 'lab', J.script)], { cwd: path.join(__dirname, 'lab'), stdio: 'ignore', windowsHide: true,
    env: { ...process.env, MOLI_DATA: DATA, MOLI_LAB_THREADS: threads, OMP_NUM_THREADS: threads } });
  try { os.setPriority(cp.pid, os.constants.priority.PRIORITY_LOW); } catch (e) { /* not allowed – runs at normal priority */ }
  cp.on('error', (e) => { ctl[flag] = false; oops(J.label, e); });
  cp.on('exit', (code) => { ctl[flag] = false; if (code === 0) journal(`${J.label} updated – see ${J.file} or Records → ${J.tab}`); else if (code === 4) journal(`${J.label}: another copy was already running – skipped`); else oops(J.label, new Error(`exited with code ${code}`)); });
}
function runLabJobs() {
  if (!fs.existsSync(labPy())) return;
  const P = PROFILES[PROFILE]; governor();
  const ramOk = gov.freeGb == null || gov.freeGb >= P.minFreeGb + 1;
  // GPU job: the graphics card does the work, the CPU only feeds it → allowed unless you are using the PC heavily
  const comp = readLab('compute.json');
  if (!ctl.gpuRunning && ramOk && comp && comp.torch_device === 'cuda' && gov.other < P.stopAt && (!stats.gpuAt || Date.now() - Date.parse(stats.gpuAt) > GPU_JOB.every)) spawnLab(GPU_JOB, '1', 'gpuRunning');
  // CPU-heavy lab jobs: only when the PC is idle enough for the chosen profile
  if (ctl.labRunning || !ramOk || gov.other >= P.labIdleBelow) return;
  const J = LAB_JOBS.find((j) => !stats[j.key] || Date.now() - Date.parse(stats[j.key]) > j.every); if (!J) return;
  spawnLab(J, process.env.MOLI_LAB_THREADS || String(P.labThreads), 'labRunning');
}

async function runLongTerm() {
  ctl.busy = 'Long-term investing lab';
  const r = await require('./longterm.js').runLab(history);
  const p = path.join(DATA, FILES.ltResults[0]); try { fs.unlinkSync(p); } catch (e) { /* first run */ } // latest results only
  for (const row of r.rows) rec('ltResults', [nowIso(), ...row]);
  fs.writeFileSync(path.join(DATA, 'longterm_summary.txt'), r.text); labText = r.text;
  stats.labAt = new Date().toISOString(); saveShared();
  journal('Long-term investing lab updated – see longterm_summary.txt or the Long-term tab');
}

// ------------------------------------------------------------------ web page (http://localhost:8765)
const statusCache = {}; // market id → { open, last, checked }
const uiCache = {};     // market id → slim copy of the market state for the page
function slim(m) {
  let mt = 0; // the saved memory is <market>.json.gz (older versions: .json)
  for (const f of [`${m.id}.json.gz`, `${m.id}.json`]) { try { mt = fs.statSync(path.join(STATE, f)).mtimeMs; break; } catch (e) { /* try the next name */ } }
  if (!mt) return null;
  if (uiCache[m.id] && uiCache[m.id].mt === mt) return uiCache[m.id];
  const S = marketState(m);
  return (uiCache[m.id] = { mt, summary: S.summary || null, charts: S.charts || {}, pending: S.cone ? S.cone.pending : {}, pos: S.cone ? S.cone.pos : {}, cash: S.cone ? S.cone.cash : null, live: S.live ? S.live.lastLog : {} });
}
function tail(file, n, filter) {
  try { const lines = fs.readFileSync(path.join(DATA, file), 'utf8').trim().split('\n'); const head = lines[0].split('\t'); return lines.slice(1).filter((l) => !filter || filter(l)).slice(-n).map((l) => Object.fromEntries(l.split('\t').map((v, i) => [head[i], v]))); } catch (e) { return []; }
}
function startServer() {
  const http = require('http'), port = +(process.env.MOLI_PORT || 8765);
  const send = (res, code, body, type = 'application/json') => { res.writeHead(code, { 'Content-Type': type + '; charset=utf-8', 'Cache-Control': 'no-store' }); res.end(typeof body === 'string' ? body : JSON.stringify(body)); };
  const srv = http.createServer((req, res) => {
    try {
      const u = new URL(req.url, 'http://x');
      // only this page may change settings: a website open in another tab must not be able to pause or reconfigure the trainer
      if (req.method === 'POST' && req.headers.origin && !/^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(req.headers.origin)) return send(res, 403, { error: 'forbidden origin' });
      if (u.pathname === '/') return send(res, 200, fs.readFileSync(path.join(__dirname, 'ui.html'), 'utf8'), 'text/html');
      if (u.pathname === '/api/hw') { // Part J/G: measured only when the System tab asks
        return send(res, 200, { ...require('./monitor.js').sample(DATA), profile: PROFILE, profiles: Object.fromEntries(Object.entries(PROFILES).map(([k, v]) => [k, { label: v.label, why: v.why }])),
          governor: { otherCpu: gov.other, limit: gov.limit, why: gov.why }, gpuStatus: gpuStatus(), tasks: { gpuJob: ctl.gpuRunning || null, now: ctl.busy, trainingThreads: POOL > 1 ? pool.workers.length : 1, trainingBusy: POOL > 1 ? pool.busy.size : (ctl.training ? 1 : 0), lab: ctl.labRunning || null, paused: ctl.paused, training: ctl.training } });
      }
      if (u.pathname === '/api/dash') return send(res, 200, dashData());
      if (u.pathname === '/api/health') { // for scripts / monitoring: 200 when fine, 503 when something needs a look
        const d = dashData(), lateMs = ctl.nextCheck ? Date.now() - Date.parse(ctl.nextCheck) : 0, ok = d.health.level !== 'problems' && lateMs < 30 * 60e3;
        return send(res, ok ? 200 : 503, { ok, level: d.health.level, errors24: d.health.errors24, paused: ctl.paused, busy: ctl.busy, nextCheck: ctl.nextCheck, checkLateMin: Math.max(0, Math.round(lateMs / 60e3)), uptimeH: process.uptime() / 3600 });
      }
      if (u.pathname === '/api/review') { const p = u.searchParams.get('p'); if (!['daily', 'weekly', 'monthly'].includes(p)) return send(res, 404, { error: 'p = daily | weekly | monthly' });
        try { return send(res, 200, fs.readFileSync(path.join(DATA, `review_${p}.txt`), 'utf8'), 'text/plain'); } catch (e) { return send(res, 200, 'Not written yet – reviews are rebuilt every hour.', 'text/plain'); } }
      if (u.pathname === '/api/overview') {
        const chosen = new Set(MARKETS.map((m) => m.id));
        return send(res, 200, { started: stats.started, now: new Date().toISOString(), trainingRuns: stats.training.runs, skipped: Object.keys(learn.blocked).length, ctl, dataDir: DATA,
          markets: ALL_MARKETS.map((m) => { const x = chosen.has(m.id) ? slim(m) : null; return { id: m.id, name: m.name, ccy: m.ccy, chosen: chosen.has(m.id), stocks: m.stocks.length, train: (stats.training[m.id] && stats.training[m.id][METRICS_BASIS] && stats.training[m.id][METRICS_BASIS].runs ? stats.training[m.id][METRICS_BASIS] : stats.training[m.id]) || null, tp: stats.tpreds[m.id] || null, status: statusCache[m.id] || null, summary: x && x.summary, pending: x ? Object.entries(x.pending).map(([k, o]) => `${o.side === 'BUY' ? 'buy' : 'sell'} ${k}`) : [], holding: x ? Object.keys(x.pos) : [] }; }) });
      }
      if (u.pathname === '/api/market') {
        const m = ALL_MARKETS.find((x) => x.id === u.searchParams.get('id')); if (!m) return send(res, 404, { error: 'unknown market' });
        const x = slim(m) || { charts: {}, pending: {}, pos: {}, live: {} };
        return send(res, 200, { id: m.id, name: m.name, ccy: m.ccy, summary: x.summary, charts: x.charts, pending: x.pending, pos: x.pos, live: x.live, cash: x.cash,
          trades: tail('trades.txt', 40, (l) => l.split('\t')[1] === m.id), lessons: tail('lessons.txt', 20, (l) => l.split('\t')[1] === m.id), stats: { live: stats.preds[m.id] || null, training: stats.tpreds[m.id] || null, runs: stats.training[m.id] || null } });
      }
      if (u.pathname === '/api/report') return send(res, 200, report(), 'text/plain');
      if (u.pathname === '/api/equity') { const id = u.searchParams.get('id'); return send(res, 200, tail('equity.txt', 4000, (l) => l.split('\t')[1] === id)); }
      if (u.pathname === '/api/longterm-data') return send(res, 200, tail('longterm_results.txt', 5000));
      if (u.pathname === '/api/longterm') { let t = labText; try { t = t || fs.readFileSync(path.join(DATA, 'longterm_summary.txt'), 'utf8'); } catch (e) { /* not run yet */ } return send(res, 200, t || 'The long-term lab runs within a few minutes of starting (it downloads long price histories first).', 'text/plain'); }
      const txtFiles = () => fs.readdirSync(DATA).filter((f) => f.endsWith('.txt')).sort();
      const archFiles = () => { try { return fs.readdirSync(path.join(DATA, 'archive')).filter((f) => f.endsWith('.txt.gz')).sort().map((f) => 'archive/' + f); } catch (e) { return []; } };
      if (u.pathname === '/api/files') return send(res, 200, [...txtFiles(), ...archFiles()].map((f) => { const st = fs.statSync(path.join(DATA, f)); return { name: f, kb: Math.round(st.size / 1024), modified: st.mtime.toISOString() }; }));
      if (u.pathname === '/api/file' && archFiles().includes(u.searchParams.get('name'))) { const n = u.searchParams.get('name'); res.writeHead(200, { 'Content-Type': 'application/gzip', 'Content-Disposition': `attachment; filename="${path.basename(n)}"` }); return fs.createReadStream(path.join(DATA, n)).pipe(res); }
      if (u.pathname === '/api/text' || u.pathname === '/api/file') {
        const name = u.searchParams.get('name'); if (!txtFiles().includes(name)) return send(res, 404, { error: 'no such file' });
        if (u.pathname === '/api/file') { res.writeHead(200, { 'Content-Type': 'text/plain; charset=utf-8', 'Content-Disposition': `attachment; filename="${name}"` }); return fs.createReadStream(path.join(DATA, name)).pipe(res); }
        const n = Math.min(2000, +(u.searchParams.get('n') || 200)), lines = fs.readFileSync(path.join(DATA, name), 'utf8').trimEnd().split('\n');
        const head = FILES[Object.keys(FILES).find((k) => FILES[k][0] === name)]; // tab-separated files keep their header line
        return send(res, 200, (head && head[1] ? [lines[0], ...lines.slice(Math.max(1, lines.length - n))] : lines.slice(-n)).join('\n'), 'text/plain');
      }
      if (u.pathname === '/api/bundle') { // every record in ONE .txt file (each file capped to its last 30,000 lines)
        const day = new Date().toISOString().slice(0, 10);
        res.writeHead(200, { 'Content-Type': 'text/plain; charset=utf-8', 'Content-Disposition': `attachment; filename="moli-records-${day}.txt"` });
        res.write(`MOLI PC TRAINER – ALL RECORDS – ${nowIso()} UTC\nEach section is one file from the moli-data folder (tab-separated). Send this to Claude for analysis.\n\n`);
        for (const f of ['report.txt', ...txtFiles().filter((x) => x !== 'report.txt')]) {
          const lines = fs.readFileSync(path.join(DATA, f), 'utf8').trimEnd().split('\n'), cut = lines.length > 30001;
          res.write(`\n===== ${f} (${lines.length} lines${cut ? ', last 30,000 shown' : ''}) =====\n`);
          res.write((cut ? [lines[0], ...lines.slice(-30000)] : lines).join('\n') + '\n');
        }
        return res.end();
      }
      if (u.pathname === '/api/control' && req.method === 'POST') {
        let body = ''; req.on('data', (c) => { body += c; if (body.length > 1e4) req.destroy(); });
        req.on('end', () => { try { const a = JSON.parse(body).action;
          if (a === 'pause') { ctl.paused = true; writeSettings({ paused: true }); journal('Paused from the web page – no trading or training until resumed.'); }
          else if (a === 'resume') { ctl.paused = false; ctl.busy = 'Resuming…'; writeSettings({ paused: false }); journal('Resumed from the web page.'); }
          else if (a === 'train-off') { ctl.training = false; writeSettings({ training: false }); journal('Training on the past switched off from the web page.'); }
          else if (a === 'train-on') { ctl.training = true; writeSettings({ training: true }); journal('Training on the past switched on from the web page.'); }
          else if (a === 'check') { ctl.checkNow = true; journal('Market check requested from the web page.'); }
          else if (a === 'gpu-now') { const comp = readLab('compute.json'); if (!fs.existsSync(labPy())) return send(res, 409, { error: 'The research lab is not installed: double-click pc\\lab\\gpu_now.bat' }); if (ctl.gpuRunning) return send(res, 409, { error: 'The GPU job is already running' }); if (!comp || comp.torch_device !== 'cuda') return send(res, 409, { error: 'PyTorch cannot use the GPU yet – double-click pc\\lab\\gpu_now.bat to fix it and see why' }); spawnLab(GPU_JOB, '1', 'gpuRunning'); journal('GPU job started from the web page.'); }
          else if (typeof a === 'string' && a.startsWith('profile:') && PROFILES[a.slice(8)]) { PROFILE = a.slice(8); gov.at = 0; writeSettings({ profile: PROFILE }); journal(`Resource profile: ${PROFILES[PROFILE].label} – ${PROFILES[PROFILE].why}.`); }
          else return send(res, 400, { error: 'unknown action' });
          send(res, 200, { ok: true, ctl });
        } catch (e) { send(res, 400, { error: e.message }); } });
        return;
      }
      if (u.pathname === '/api/settings' && req.method === 'POST') {
        let body = ''; req.on('data', (c) => { body += c; if (body.length > 1e5) req.destroy(); });
        req.on('end', () => { try { const j = JSON.parse(body), ids = (j.markets || []).filter((id) => ALL_MARKETS.some((m) => m.id === id));
          if (!ids.length) return send(res, 400, { error: 'pick at least one country' });
          writeSettings({ markets: ids }); refreshMarkets(); journal(`Countries chosen in the web page: ${ids.join(', ')}`); send(res, 200, { ok: true, markets: ids });
        } catch (e) { send(res, 400, { error: e.message }); } });
        return;
      }
      send(res, 404, { error: 'not found' });
    } catch (e) { oops('web', e); send(res, 500, { error: e.message }); }
  });
  srv.on('error', (e) => { oops('web server', e); if (e.code === 'EADDRINUSE') journal(`Port ${port} is used by another program – set MOLI_PORT to another number to see the page.`); });
  srv.listen(port, '127.0.0.1', () => {
    journal(`Web page: http://localhost:${port} (opening it in your browser)`);
    openBrowser(`http://localhost:${port}`);
  });
}

// ------------------------------------------------------------------ main loop
let stopping = false;
/** Part J: everything the dashboard needs in one small, cached answer (the heavy work was done by review.js and the lab). */
let dashCache = { at: 0, v: null };
function dashData() {
  if (Date.now() - dashCache.at < 60e3 && dashCache.v) return dashCache.v;
  const rj = (f) => { try { return JSON.parse(fs.readFileSync(path.join(DATA, f), 'utf8')); } catch (e) { return null; } };
  const day = new Date(Date.now() - 864e5).toISOString().replace('T', ' ').slice(0, 19);
  let errors24 = 0; try { errors24 = fs.readFileSync(path.join(DATA, FILES.errors[0]), 'utf8').split('\n').filter((l) => l.slice(0, 19) >= day && /^\d{4}-/.test(l)).length; } catch (e) { /* none */ }
  const reg = rj('lab/model_registry.json'), rv = rj('lab/rule_versions.json'), lastModel = reg && reg.length ? reg[reg.length - 1] : null;
  dashCache = { at: Date.now(), v: {
    health: { errors24, level: errors24 > 20 ? 'problems' : errors24 > 3 ? 'warnings' : 'ok', started: stats.started, nextCheck: ctl.nextCheck },
    mode: ctl.paused ? 'paused' : ctl.training ? 'trading + training on the past' : 'trading only', profile: PROFILES[PROFILE].label,
    markets: MARKETS.length, gpu: gpuStatus(), labInstalled: fs.existsSync(path.join(__dirname, 'lab', '.venv')),
    reviews: reviews || rj('lab/reviews.json'), intel: rj('lab/intelligence.json'), compute: rj('lab/compute.json'),
    model: lastModel && { version: lastModel.version, time: lastModel.time, chosen: lastModel.chosen, kept: lastModel.ensemble_kept, useful: lastModel.useful,
      folds: lastModel.folds.map((f) => ({ year: f.year, scores: Object.fromEntries(Object.entries(f.scores).map(([k, s]) => [k, { auc: s.auc, skill: s.skill }])) })) },
    rules: rv && { production: rv.production, versions: rv.versions.slice(-20).map((v) => ({ id: v.id, created: v.created, change: v.change, decision: v.decision, reason: v.reason, results: v.results })) },
  } };
  return dashCache.v;
}
let reviews = null; // Part I: daily/weekly/monthly reviews (review.js), rebuilt hourly
const ctl = { paused: !!readSettings().paused, training: readSettings().training !== false, checkNow: false, busy: 'starting', nextCheck: null };
async function nap(ms) { const end = Date.now() + ms; while (Date.now() < end && !stopping && !ctl.checkNow) await sleep(1000); }
process.on('SIGINT', () => { if (stopping) process.exit(0); stopping = true; journal('Stopping after the current step (Ctrl+C again to quit now)…'); });
async function pass() {
  refreshMarkets();
  for (const m of [...MARKETS]) {
    if (stopping || ctl.paused) return;
    ctl.busy = `Checking ${m.name}`;
    if (!MARKETS.includes(m)) continue; // unticked in the web page meanwhile
    try {
      const st = await marketStatus(m), S = marketState(m);
      statusCache[m.id] = { open: st.open, last: st.last, checked: new Date().toISOString(), opens: st.start, closes: st.end, gmtoff: st.gmtoff };
      // a market that is open but hasn't had its setup for the last close yet (e.g. Moli was started mid-session):
      // run that first – today's unfinished candle is left out – so it can trade live straight away
      if (st.last && st.last !== S.lastDaily) await dailyCycle(m);
      if (st.open) await intraday(m, st);
    } catch (e) { oops(m.id, e); }
  }
}
/**
 * Only one Moli may use a data folder: two copies writing the same files corrupt each other's records (this happened –
 * errors.txt showed "address already in use"). A second copy just opens the running one's page and exits (code 3).
 */
function takeLock() {
  const lock = path.join(DATA, '.moli.lock');
  try { const pid = +fs.readFileSync(lock, 'utf8'); if (pid && pid !== process.pid) { process.kill(pid, 0); return false; } } catch (e) { /* no lock, or that process is gone */ }
  fs.writeFileSync(lock, String(process.pid));
  const free = () => { try { if (+fs.readFileSync(lock, 'utf8') === process.pid) fs.unlinkSync(lock); } catch (e) { /* already gone */ } };
  process.on('exit', free);
  return true;
}
function openBrowser(url) {
  if (process.env.MOLI_NO_BROWSER) return;
  const cmd = process.platform === 'win32' ? `start "" "${url}"` : process.platform === 'darwin' ? `open "${url}"` : `xdg-open "${url}"`;
  require('child_process').exec(cmd, () => { /* no browser available */ });
}
async function main() {
  const cmd = process.argv[2];
  if (cmd === 'report') { process.stdout.write(report()); return; }
  if (!takeLock()) {
    console.log(`Moli is already running on this data folder – opening its page instead (http://localhost:${process.env.MOLI_PORT || 8765}).`);
    openBrowser(`http://localhost:${process.env.MOLI_PORT || 8765}`); setTimeout(() => process.exit(3), 1500); return;
  }
  // one-time: compress memory saved by older versions, drop the old uncompressed price cache (re-downloaded compressed)
  let freed = 0;
  for (const f of fs.readdirSync(STATE).filter((x) => x.endsWith('.json'))) { const p = path.join(STATE, f), n = fs.statSync(p).size; const o = load(f, null); if (o) { save(f, o); freed += n - fs.statSync(p + '.gz').size; } }
  for (const f of fs.readdirSync(CACHE).filter((x) => x.endsWith('.json'))) { const p = path.join(CACHE, f); freed += fs.statSync(p).size; fs.unlinkSync(p); }
  if (freed > 1048576) journal(`Saved ${Math.round(freed / 1048576)} MB by compressing old data`);
  journal(`Moli PC trainer started – ${MARKETS.length} markets (${MARKETS.map((m) => m.id).join(', ')}), data folder ${DATA}`);
  if (cmd !== 'once') { startServer(); startPool(); }
  let lastReport = 0;
  do {
    const until = Date.now() + LOOP_MIN * 60e3; ctl.checkNow = false; ctl.nextCheck = new Date(until).toISOString();
    if (!ctl.paused) await pass();
    if (Date.now() - lastReport > 3600e3 || cmd === 'once') { try { report(); lastReport = Date.now(); } catch (e) { oops('report', e); } try { if (backupState()) journal('Daily backup of the account state saved in moli-data/backup (last 7 days kept)'); } catch (e) { oops('backup', e); } try { reviews = require('./review.js').writeReviews(DATA, MARKETS); } catch (e) { oops('reviews', e); }
      const today = new Date().toISOString().slice(0, 10); if (stats.accDay !== today || cmd === 'once') { try { require('./review.js').predictionAccuracy(DATA, Object.values(stats.pendingPreds || {}).reduce((a, x) => a + x, 0)); stats.accDay = today; } catch (e) { oops('prediction accuracy', e); } } }
    if (!ctl.paused && (!stats.labAt || Date.now() - Date.parse(stats.labAt) > 864e5)) { try { await runLongTerm(); } catch (e) { oops('long-term lab', e); } }
    if (!ctl.paused && cmd !== 'once') { try { runLabJobs(); } catch (e) { oops('research lab', e); } }
    // spare time until the next market check → train on the past (Pause / Training off / Check now from the web page)
    do {
      if (stopping || ctl.checkNow) break;
      if (ctl.paused) { ctl.busy = 'Paused'; await nap(3000); continue; }
      if (!ctl.training) { ctl.busy = 'Waiting for the next market check (training off)'; await nap(5000); continue; }
      ctl.busy = 'Training on the past'; let ran = false;
      if (governor() === 0 && !(pool.workers.length && pool.busy.size)) { ctl.busy = `Training waits – ${gov.why} (${PROFILES[PROFILE].label} mode)`; await nap(15000); continue; }
      if (pool.workers.length) { // parallel: keep every thread busy, wake up whenever one finishes (or after 5 s to check controls)
        inflight.push(...poolStep());
        ctl.busy = `Training on the past (${pool.busy.size} thread${pool.busy.size === 1 ? '' : 's'}${gov.why ? ' – ' + gov.why : ''})`;
        const done = await Promise.race([Promise.race(inflight.map((p) => p.then((r) => ({ r, p })))), sleep(5000).then(() => null)]);
        if (done) { inflight = inflight.filter((p) => p !== done.p); ran = true; } else ran = true;
      } else if (cmd === 'once' || (trainWaitMs() <= 1000 && trainAllowed())) {
        try { ran = await trainingJob(); } catch (e) { oops('training', e); }
      } else { ctl.busy = `Training paced: up to ${TRAIN_PER_HOUR} runs an hour`; await nap(Math.min(30000, trainWaitMs())); ran = true; }
      if (!ran) { ctl.busy = 'Waiting'; await nap(20000); }
    } while (cmd !== 'once' && Date.now() < until);
    if (cmd === 'once') { report(); break; }
  } while (!stopping);
  for (const w of pool.workers) w.terminate();
  saveShared(); journal('Stopped.');
}
if (require.main === module && !process.env.MOLI_WORKER) main().catch((e) => { oops('main', e); process.exit(1); });
module.exports = { intraday, dailyCycle, trainingJob, trainInWorker, report, marketState, MARKETS, daily, history, load, save, backupState, toBars };
