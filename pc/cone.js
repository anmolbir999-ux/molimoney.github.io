// The cone account's rules and money handling, in ONE place.
// Used by the live trader (pc/moli-pc.js: daily cycle and intraday checks), by training on the past (same file) and by
// the rule tester (pc/lab/rule-lab.js). Before 2026-12-05 these were three separate copies that had drifted apart (live
// took profit at live prices and skipped "learned" setups; training and the rule tester did neither), so the backtests
// did not measure the strategy that was actually paper-trading. Paper trading only – nothing here can place real orders.
'use strict';
const E = require('../app/web/engine.js');

const COST = 0.10, SLIP = 0.05;   // % per side: fees/taxes and slippage (generic, not country-exact)
const CONE_DAYS = 10;             // cone horizon (sessions)

/**
 * Production rules. Research versions (pc/lab/learning.py) are copies with some switches changed; they are NEVER applied
 * automatically – a person edits this object.
 *  sellOnSellCall   sell when the call turns Sell                      (off: Sell calls were right less often than a coin flip)
 *  sellBelowCone    sell when the price breaks below the cone          (off: the narrow day-1 cone made it a noise stop)
 *  sellAboveCone    take profit when the price reaches the cone's top
 *  coneLimit        the take-profit is a resting limit order at the top edge of that session's cone: it fills at that
 *                   edge (or at the open if the stock opens above it). Live trading checks it during the session with the
 *                   day's high so far; backtests with the day's high – the same rule. (false = old close-based rule:
 *                   close above the cone → sell at the next open)
 *  sellOnTrendDown  sell when the stock's trend turns down
 *  holdMax          sell after this many sessions
 *  coneZ            cone width used for the account's decisions
 *  lessons          skip setups that have clearly lost money (t below −2 over 40+ trades). Live: the lessons learned from all
 *                   live and training trades. Backtests: only lessons learned earlier in the same test (no look-ahead).
 *  minScore, skipRegimes, skipLeanDown: research switches (default = no effect)
 */
const RULES = { sellOnSellCall: false, sellBelowCone: false, sellAboveCone: true, coneLimit: true, sellOnTrendDown: true, holdMax: 40, coneZ: 1.8,
  lessons: true, minScore: 0, skipRegimes: [], skipLeanDown: false };
const rules = (V) => ({ ...RULES, ...(V || {}) });

const r5 = (v) => (v == null || !Number.isFinite(v) ? v : +v.toPrecision(5));
/** The part of a prediction (E.predict / E.predictAt, adjusted prices) the account uses; 5 significant digits. */
function signal(P) {
  if (!P) return null;
  return { call: P.call ? P.call.call : null, score: P.call ? P.call.score : null, trend: (P.trend && P.trend.now) || '?', lean: P.outlook.lean,
    lo: P.proj.loPath.slice(0, CONE_DAYS + 1).map(r5), hi: P.proj.hiPath.slice(0, CONE_DAYS + 1).map(r5), mid: P.proj.path.slice(0, CONE_DAYS + 1).map(r5),
    slope: +P.proj.slopePct.toPrecision(4), price: r5(P.price) };
}
const bucketOf = (s) => `score${s.score == null ? '?' : s.score}|cone_${s.slope > 0 ? 'up' : 'down'}|trend_${s.trend || '?'}|lean_${s.lean}`;
/** The buy rule: Buy call + cone pointing up + the stock not in a downtrend (+ research filters). */
function wantsBuy(s, R = RULES, regime = '') {
  return !!(s && s.call === 'buy' && s.slope > 0 && s.trend !== 'down' && (s.score == null || s.score >= (R.minScore || 0))
    && !(R.skipLeanDown && s.lean === 'down') && !(R.skipRegimes || []).includes(regime || ''));
}
/** The cone in REAL traded prices (predictions use dividend-adjusted prices: divide by f = adjusted/real that day). */
function coneInfo(s, f = 1, R = RULES) {
  const z = R.coneZ / (E.CONE_Z || 1.64), w = (v, k) => s.mid[k] * Math.pow(v / s.mid[k], z) / f;
  return { score: s.score, call: s.call, lean: s.lean, trend: s.trend, slope: s.slope, lo: s.lo.map(w), hi: s.hi.map(w), price: s.price == null ? null : s.price / f, bucket: bucketOf(s) };
}

function newAccount(n, cap) {
  return { cash: cap, capital: cap, slice: cap / n, pos: {}, pending: {}, lastDate: null, equity: [], start: null, costs: 0, divs: 0, traded: 0 };
}
function buy(C, sym, px, date, info, how) {
  const p = px * (1 + SLIP / 100), q = Math.floor(Math.min(C.slice, C.cash) / (p * (1 + COST / 100)));
  if (q <= 0) return null;
  C.cash -= q * p * (1 + COST / 100);
  C.costs = (C.costs || 0) + q * px * (COST + SLIP) / 100; C.traded = (C.traded || 0) + q * px;
  return (C.pos[sym] = { q, ep: p, e: date, info, k: 0, how });
}
function sell(C, sym, px, date, reason, how, k) {
  const H = C.pos[sym]; if (!H) return null;
  const p = px * (1 - SLIP / 100), net = H.q * p * (1 - COST / 100), cost0 = H.q * H.ep * (1 + COST / 100);
  C.cash += net; C.costs = (C.costs || 0) + H.q * px * (COST + SLIP) / 100; C.traded = (C.traded || 0) + H.q * px;
  delete C.pos[sym];
  return { sym, q: H.q, e: H.e, ep: H.ep, x: date, xp: p, ret: ((net + (H.dv || 0)) / cost0 - 1) * 100, pnl: net + (H.dv || 0) - cost0, divs: H.dv || 0,
    reason, k: k == null ? H.k : k, info: H.info, how: `${H.how}→${how}` };
}
/** A dividend paid to stocks held at the previous close (ex-date d). Counted once per ex-date, however often it is seen. */
function dividend(C, sym, amount, d) {
  const H = C.pos[sym]; if (!H || !(amount > 0) || !(H.e < d) || H.dvd === d) return 0;
  const v = H.q * amount; C.cash += v; C.divs = (C.divs || 0) + v; H.dv = (H.dv || 0) + v; H.dvd = d; return v;
}
/**
 * The cone limit order during session d (k = H.k + 1). o/h/l = the session's open and its high/low so far.
 * Returns the closed trade or null. Used live (prices so far today) and in backtests (the whole day's bar).
 */
function coneExit(C, sym, o, h, l, d, R = RULES, how = 'cone limit') {
  const H = C.pos[sym]; if (!H || !R.coneLimit) return null;
  const k = H.k + 1; if (k > CONE_DAYS) return null;
  const top = H.info.hi[k], bot = H.info.lo[k];
  if (R.sellAboveCone && h >= top) return sell(C, sym, Math.max(o, top), d, 'above cone (took profit)', how, k);
  if (R.sellBelowCone && l <= bot) return sell(C, sym, Math.min(o, bot), d, 'fell below cone', how, k);
  return null;
}
/**
 * One session for one stock: dividend, orders fill at the open, the cone limit order, then decisions at the close.
 * bar = { d, o, h, l, c, ac, div }; s = signal made at d's close (or null). opt.isBlocked(bucket), opt.regime.
 * Returns the trades closed in this session.
 */
function step(C, sym, bar, s, R = RULES, opt = {}) {
  const out = [], d = bar.d;
  if (bar.div) dividend(C, sym, bar.div, d);
  const pend = C.pending[sym];
  if (pend) {
    delete C.pending[sym];
    if (pend.side === 'BUY' && !C.pos[sym]) buy(C, sym, bar.o, d, pend.info, 'next open');
    else if (pend.side === 'SELL' && C.pos[sym]) { const t = sell(C, sym, bar.o, d, pend.reason, 'next open'); if (t) out.push(t); }
  }
  const t = coneExit(C, sym, bar.o, bar.h, bar.l, d, R); if (t) out.push(t);
  const H = C.pos[sym];
  if (H) {
    H.k++;
    const c = bar.c, k = H.k;
    let why = null;
    if (!R.coneLimit && R.sellBelowCone && k <= CONE_DAYS && c < H.info.lo[k]) why = 'fell below cone';
    else if (!R.coneLimit && R.sellAboveCone && k <= CONE_DAYS && c > H.info.hi[k]) why = 'above cone (took profit)';
    else if (R.sellOnSellCall && s && s.call === 'sell') why = 'call turned Sell';
    else if (R.sellOnTrendDown && s && s.trend === 'down') why = 'trend turned down';
    else if (k >= R.holdMax) why = 'time limit';
    if (why) C.pending[sym] = { side: 'SELL', reason: why };
  } else if (!C.pending[sym] && wantsBuy(s, R, opt.regime) && !(R.lessons && opt.isBlocked && opt.isBlocked(bucketOf(s)))) {
    C.pending[sym] = { side: 'BUY', info: coneInfo(s, bar.ac / bar.c, R) };
  }
  return out;
}
const value = (C, priceOf) => C.cash + Object.entries(C.pos).reduce((a, [s, H]) => a + H.q * (priceOf(s) || H.ep), 0);

/**
 * The "skip this setup" lesson rule (shared by live learning and backtests). B = running stats of one setup.
 * Judge a setup only on clear evidence: 40+ trades AND an average loss that is unlikely to be luck (t below −2); forgive it
 * after 80+ trades when t is above −1. Returns 'block', 'unblock' or null.
 */
function lessonUpdate(B, ret, isBlocked) {
  B.n++; B.sum += ret; B.sq = (B.sq || 0) + ret * ret; if (ret > 0) B.wins++;
  const avg = B.sum / B.n, sd = Math.sqrt(Math.max(1e-9, B.sq / B.n - avg * avg)), t = avg / (sd / Math.sqrt(B.n));
  if (!isBlocked && B.n >= 40 && avg < -0.5 && t < -2) return 'block';
  if (isBlocked && B.n >= 80 && t > -1) return 'unblock';
  return null;
}

/**
 * Replay the account over sessions D (backtests). bars[s] = { d, o, h, l, c, ac, idx: {date: i}, divs }; sigs[s][date] = signal.
 * Lessons (R.lessons) are learned only from trades closed earlier in this replay – no look-ahead.
 * Returns { trades, values, invested, heldDays, slotDays, account }.
 */
function simulate(V, sigs, bars, syms, D, opt = {}) {
  const R = rules(V), C = newAccount(syms.length, opt.capital || 1e6), learnt = {}, blocked = {}, trades = [], values = [], invested = [];
  let heldDays = 0, slotDays = 0;
  for (const d of D) {
    for (const s of syms) {
      const b = bars[s], i = b.idx[d]; if (i === undefined) continue;
      const bar = { d, o: b.o[i], h: b.h[i], l: b.l[i], c: b.c[i], ac: b.ac[i], div: b.divs && b.divs[d] };
      const sig = sigs[s] ? sigs[s][d] : null;
      for (const t of step(C, s, bar, sig, R, { regime: (opt.regime || {})[d], isBlocked: (k) => blocked[k] })) {
        t.sym = s; trades.push(t);
        if (R.lessons) { const B = learnt[t.info.bucket] || (learnt[t.info.bucket] = { n: 0, sum: 0, wins: 0, sq: 0 }), u = lessonUpdate(B, t.ret, !!blocked[t.info.bucket]); if (u === 'block') blocked[t.info.bucket] = true; else if (u === 'unblock') delete blocked[t.info.bucket]; }
      }
    }
    let inv = 0; for (const s in C.pos) { const b = bars[s], i = b.idx[d]; inv += C.pos[s].q * (i !== undefined ? b.c[i] : C.pos[s].ep); }
    heldDays += Object.keys(C.pos).length; slotDays += syms.length;
    values.push(C.cash + inv); invested.push(inv);
  }
  return { trades, values, invested, heldDays, slotDays, account: C, blocked: Object.keys(blocked) };
}

module.exports = { COST, SLIP, CONE_DAYS, RULES, rules, signal, bucketOf, wantsBuy, coneInfo, newAccount, buy, sell, dividend, coneExit, step, value, lessonUpdate, simulate };
