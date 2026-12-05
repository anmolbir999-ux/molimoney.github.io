// One set of performance measures for every account and benchmark (live trader, training, rule tester), so they are
// always compared on the same basis. Paper money; risk-free rate 0; 252 sessions a year.
//
// Basis (since 2026-12-05):
//  - every account and "hold all" are TOTAL return: dividends count (cone/brain get them in cash, hold via adjusted prices)
//  - every account pays 0.10% cost + 0.05% slippage per side; "hold all" pays them once, when buying
//  - open positions are valued at the last close without a selling cost (the same for accounts and hold)
//  - the index is a PRICE index (Yahoo has no dividend-including index), so it understates what an index fund earned
'use strict';
const { COST, SLIP } = require('./cone.js');

const mean = (a) => (a.length ? a.reduce((s, x) => s + x, 0) / a.length : 0);

/** Max drawdown (negative %, 0 if none) of a value series. */
function maxDrawdown(values) {
  let peak = -Infinity, dd = 0;
  for (const v of values) { peak = Math.max(peak, v); if (peak > 0) dd = Math.min(dd, v / peak - 1); }
  return dd * 100;
}

/**
 * values: account value at each session's close, starting from `capital` before the first session.
 * trades: closed trades { ret (% incl. costs), pnl }. Optional: open (value of open positions now), costs, divs, traded
 * (bought + sold value), heldDays/slotDays (stock-sessions held / available).
 */
function summary({ values, capital, trades = [], costs = 0, divs = 0, traded = 0, heldDays = null, slotDays = null, invested = null }) {
  const n = values.length, end = n ? values[n - 1] : capital, ret = (end / capital - 1) * 100;
  const daily = values.map((v, i) => v / (i ? values[i - 1] : capital) - 1), m = mean(daily);
  const sd = Math.sqrt(mean(daily.map((x) => (x - m) ** 2))), down = Math.sqrt(mean(daily.map((x) => Math.min(0, x) ** 2)));
  const wins = trades.filter((t) => t.ret > 0), losses = trades.filter((t) => t.ret <= 0);
  const gain = wins.reduce((a, t) => a + t.pnl, 0), loss = -losses.reduce((a, t) => a + t.pnl, 0);
  const closedPnl = trades.reduce((a, t) => a + t.pnl, 0), years = n / 252, maxDd = maxDrawdown([capital, ...values]);
  return {
    ret, annual: n ? ((end / capital) ** (1 / Math.max(years, 1 / 252)) - 1) * 100 : 0, maxDd,
    sharpe: sd > 0 ? (m / sd) * Math.sqrt(252) : 0, sortino: down > 0 ? (m / down) * Math.sqrt(252) : 0,
    trades: trades.length, win: trades.length ? (wins.length / trades.length) * 100 : 0,
    avgWin: wins.length ? mean(wins.map((t) => t.ret)) : 0, avgLoss: losses.length ? mean(losses.map((t) => t.ret)) : 0,
    avgTrade: trades.length ? mean(trades.map((t) => t.ret)) : 0, // expectancy per trade, %
    profitFactor: loss > 0 ? gain / loss : gain > 0 ? 99 : 0, recovery: maxDd < 0 ? ret / -maxDd : 0,
    closedPnlPct: (closedPnl / capital) * 100, openPnlPct: ((end - capital - closedPnl) / capital) * 100, // open = everything not yet realised
    exposure: slotDays ? (heldDays / slotDays) * 100 : invested ? mean(invested.map((x, i) => x / values[i])) * 100 : null,
    turnover: years > 0 ? (traded / capital) / years : 0, // bought + sold value per year, in multiples of the starting money
    costsPct: (costs / capital) * 100, divsPct: (divs / capital) * 100, sessions: n,
  };
}

/**
 * "Hold all": the same stocks, equal money in each, bought at the open of D[1] (the first session an account could
 * trade) and held to the close of the last day; total return (adjusted prices), one buying cost.
 * bars[s] = { d, o, c, ac, idx }. Returns the summary plus `perStock`.
 */
function holdAll(bars, syms, D, capital = 1e6) {
  const start = D[1], slice = capital / syms.length, units = {}, last = {};
  for (const s of syms) {
    const b = bars[s], i = b.idx[start]; if (i === undefined) continue;
    const oAdj = b.o[i] * (b.ac[i] / b.c[i]); units[s] = (slice * (1 - (COST + SLIP) / 100)) / oAdj;
  }
  const held = Object.keys(units); if (!held.length) return null;
  const cash = capital - slice * held.length, values = [];
  for (const d of D.slice(1)) { let v = cash; for (const s of held) { const b = bars[s], i = b.idx[d]; if (i !== undefined) last[s] = b.ac[i]; v += units[s] * (last[s] || 0); } values.push(v); }
  const out = summary({ values, capital, costs: slice * held.length * (COST + SLIP) / 100, traded: slice * held.length, heldDays: held.length, slotDays: held.length });
  out.exposure = (held.length / syms.length) * 100;
  return out;
}

/** Index price return over D (from the close of D[0], when an account starts, to the last close). */
function indexReturn(idx, D) {
  const i0 = idx.idx ? idx.idx[D[0]] : idx.d.indexOf(D[0]), i1 = idx.idx ? idx.idx[D[D.length - 1]] : idx.d.indexOf(D[D.length - 1]);
  if (i0 == null || i1 == null || i0 < 0 || i1 < 0) return null;
  const vals = []; for (let i = i0 + 1; i <= i1; i++) vals.push(idx.c[i]);
  return { ret: (idx.c[i1] / idx.c[i0] - 1) * 100, maxDd: maxDrawdown([idx.c[i0], ...vals]) };
}

module.exports = { summary, holdAll, indexReturn, maxDrawdown };
