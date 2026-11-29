/*
 * Long-term investing lab – questions that real price history can answer (unlike day-to-day predictions):
 *   1. SIP / spreading in vs investing a lump sum      4. what fees cost over 10–20 years
 *   2. what panic-selling after a 20% fall cost          5. what missing the best days cost
 *   3. India alone vs spreading across countries (₹)     6. 70% stocks / 30% gold, rebalanced yearly, vs 100% stocks
 * Index prices exclude dividends (≈1–2% a year) – the same for every strategy, so the comparisons stay fair, but real
 * returns would be a little higher. Results are history, not a promise.
 */
'use strict';
const MARKETS = [ // long histories: India uses the Sensex (1997+, the Nifty only starts in 2007 on Yahoo)
  { id: 'india', name: 'India (Sensex)', sym: '^BSESN' }, { id: 'usa', name: 'USA (S&P 500)', sym: '^GSPC' },
  { id: 'japan', name: 'Japan (Nikkei 225)', sym: '^N225' }, { id: 'germany', name: 'Germany (DAX)', sym: '^GDAXI' },
  { id: 'uk', name: 'UK (FTSE 100)', sym: '^FTSE' }, { id: 'hongkong', name: 'Hong Kong (Hang Seng)', sym: '^HSI' },
];
const FX = { usa: 'INR=X', japan: 'JPYINR=X', germany: 'EURINR=X' }; // rupees per unit of that currency
const GOLD = 'GC=F';                                                 // gold in US$ per ounce → converted to ₹

/** Month-end closes {m: 'YYYY-MM', v} from daily bars {d, c}. */
function monthly(b) {
  const out = []; for (let i = 0; i < b.d.length; i++) { const m = b.d[i].slice(0, 7); if (out.length && out[out.length - 1].m === m) out[out.length - 1].v = b.c[i]; else out.push({ m, v: b.c[i] }); }
  return out.slice(0, -1); // drop the current, unfinished month
}
const cagr = (a, b, years) => (Math.pow(b / a, 1 / years) - 1) * 100;
const pctl = (arr, q) => { const s = arr.slice().sort((x, y) => x - y); return s[Math.max(0, Math.min(s.length - 1, Math.round(q * (s.length - 1))))]; };
function maxDD(vals) { let pk = -Infinity, dd = 0; for (const v of vals) { pk = Math.max(pk, v); dd = Math.min(dd, v / pk - 1); } return dd * 100; }
/** Annual return of a SIP: monthly payments `pay[k]` at months k, final value V at month n (bisection on the IRR). */
function sipIrr(n, V) {
  let lo = -0.99, hi = 1.5;
  const f = (r) => { const mr = Math.pow(1 + r, 1 / 12) - 1; let fv = 0; for (let k = 0; k < n; k++) fv += Math.pow(1 + mr, n - k); return fv - V; };
  for (let it = 0; it < 80; it++) { const mid = (lo + hi) / 2; if (f(mid) > 0) hi = mid; else lo = mid; }
  return ((lo + hi) / 2) * 100;
}

// 1 ─ lump sum vs spreading the same money over 12 months, and long SIPs
function sipStudy(M, name) {
  const rows = [], out = {};
  for (const H of [5, 10, 15]) {
    const n = H * 12; if (M.length < n + 13) continue;
    let lumpWins = 0, cnt = 0; const gaps = [], sip = [];
    for (let s = 0; s + n < M.length; s++) {
      const end = M[s + n].v, lump = (12 * end) / M[s].v; let dca = 0; for (let k = 0; k < 12; k++) dca += end / M[s + k].v;
      cnt++; if (lump > dca) lumpWins++; gaps.push((lump / dca - 1) * 100);
      let units = 0; for (let k = 0; k < n; k++) units += 1 / M[s + k].v; sip.push(sipIrr(n, units * end));
    }
    out[H] = { cnt, lumpWins: (lumpWins / cnt) * 100, gapMed: pctl(gaps, 0.5), sipMed: pctl(sip, 0.5), sipWorst: Math.min(...sip), sipBest: Math.max(...sip), sipNeg: (sip.filter((x) => x < 0).length / sip.length) * 100 };
    rows.push(['sip_vs_lump', name, `${H}y`, 'lump_sum_won_pct', out[H].lumpWins], ['sip_vs_lump', name, `${H}y`, 'lump_vs_spread_median_pct', out[H].gapMed],
      ['sip_vs_lump', name, `${H}y`, 'sip_median_return_pa', out[H].sipMed], ['sip_vs_lump', name, `${H}y`, 'sip_worst_return_pa', out[H].sipWorst],
      ['sip_vs_lump', name, `${H}y`, 'sip_best_return_pa', out[H].sipBest], ['sip_vs_lump', name, `${H}y`, 'sip_lost_money_pct_of_starts', out[H].sipNeg], ['sip_vs_lump', name, `${H}y`, 'start_months_tested', cnt]);
  }
  return { rows, out };
}

// 2 ─ panic selling: sell after a 20% fall from the peak; buy back (a) when the price is back where you sold, or
//     (b) when it is back above its 200-day average. Compared with simply holding.
function panicStudy(b, name) {
  const c = b.c, n = c.length, years = (Date.parse(b.d[n - 1]) - Date.parse(b.d[0])) / 3.156e10, rows = [], res = {};
  const s200 = []; let acc = 0; for (let i = 0; i < n; i++) { acc += c[i]; if (i >= 200) acc -= c[i - 200]; s200.push(i >= 199 ? acc / 200 : null); }
  for (const [key, back] of [['buy back at the sell price', (i, sold) => c[i] >= sold], ['buy back above 200-day avg', (i) => s200[i] && c[i] > s200[i]]]) {
    let cash = null, units = 1, peak = c[0], sold = 0, panics = 0, outDays = 0;
    for (let i = 1; i < n; i++) {
      if (cash == null) { peak = Math.max(peak, c[i]); if (c[i] <= peak * 0.8) { cash = units * c[i] * 0.999; sold = c[i]; units = 0; panics++; } }
      else { outDays++; if (back(i, sold)) { units = (cash * 0.999) / c[i]; cash = null; peak = c[i]; } }
    }
    const final = cash != null ? cash : units * c[n - 1];
    res[key] = { cagr: cagr(c[0], final, years), panics, outPct: (outDays / n) * 100 };
  }
  const hold = cagr(c[0], c[n - 1], years);
  rows.push(['panic_selling', name, `${b.d[0].slice(0, 4)}-${b.d[n - 1].slice(0, 4)}`, 'hold_return_pa', hold]);
  for (const [k, v] of Object.entries(res)) rows.push(['panic_selling', name, k, 'return_pa', v.cagr], ['panic_selling', name, k, 'times_panicked', v.panics], ['panic_selling', name, k, 'pct_of_days_out_of_market', v.outPct]);
  return { rows, hold, res };
}

// 3 ─ India alone vs equal parts India + USA + Japan + Germany, all in rupees, rebalanced every January
function diversifyStudy(series, fx) {
  const toInr = (id) => { const M = series[id]; if (!FX[id]) return M; const F = new Map(fx[id].map((x) => [x.m, x.v])); return M.filter((x) => F.has(x.m)).map((x) => ({ m: x.m, v: x.v * F.get(x.m) })); };
  const ids = ['india', 'usa', 'japan', 'germany'].filter((id) => series[id] && (id === 'india' || fx[id]));
  const S = Object.fromEntries(ids.map((id) => [id, new Map(toInr(id).map((x) => [x.m, x.v]))]));
  const months = [...S.india.keys()].filter((m) => ids.every((id) => S[id].has(m))).sort();
  if (months.length < 60) return { rows: [] };
  let mix = 1, w = Object.fromEntries(ids.map((id) => [id, 1 / ids.length])); const india = [1], port = [1];
  for (let k = 1; k < months.length; k++) {
    const m = months[k], p = months[k - 1]; let v = 0;
    for (const id of ids) v += w[id] * (S[id].get(m) / S[id].get(p));
    for (const id of ids) w[id] = (w[id] * (S[id].get(m) / S[id].get(p))) / v; // weights drift with prices…
    mix *= v; if (m.endsWith('-01')) for (const id of ids) w[id] = 1 / ids.length; // …and are reset every January
    port.push(mix); india.push(S.india.get(m) / S.india.get(months[0]));
  }
  const yrs = months.length / 12, worst12 = (a) => Math.min(...a.slice(12).map((v, i) => (v / a[i] - 1) * 100));
  const label = `${months[0]} to ${months[months.length - 1]}, in ₹`, out = { india: { cagr: cagr(1, india[india.length - 1], yrs), dd: maxDD(india), w12: worst12(india) }, mix: { cagr: cagr(1, port[port.length - 1], yrs), dd: maxDD(port), w12: worst12(port) }, ids, label };
  const rows = [];
  for (const [k, n] of [['india', 'India alone'], ['mix', `Equal parts ${ids.join(' + ')}`]]) rows.push(['diversification', n, label, 'return_pa', out[k].cagr], ['diversification', n, label, 'worst_fall_pct', out[k].dd], ['diversification', n, label, 'worst_12_months_pct', out[k].w12]);
  return { rows, out };
}

// 4 ─ fees: ₹1 lakh once, or ₹10,000 a month, for 10 and 20 years on the market's real path, at different yearly fees
function feeStudy(M, name) {
  const rows = [], out = {};
  for (const H of [10, 20]) {
    const n = H * 12; if (M.length < n + 1) continue; const seg = M.slice(M.length - 1 - n);
    for (const fee of [0.1, 0.5, 1, 2]) {
      const drag = Math.pow(1 - fee / 100, 1 / 12); let lump = 100000, sip = 0;
      for (let k = 1; k <= n; k++) { const g = seg[k].v / seg[k - 1].v; lump *= g * drag; sip = (sip + 10000) * g * drag; }
      (out[H] = out[H] || {})[fee] = { lump, sip };
      rows.push(['fees', name, `${H}y to ${seg[n].m}`, `fee_${fee}pct_lump_1lakh_becomes`, lump], ['fees', name, `${H}y to ${seg[n].m}`, `fee_${fee}pct_sip_10k_month_becomes`, sip]);
    }
  }
  return { rows, out };
}

// 5 ─ missing the best days: full history, staying in cash on the N best days
function bestDaysStudy(b, name) {
  const c = b.c, n = c.length, years = (Date.parse(b.d[n - 1]) - Date.parse(b.d[0])) / 3.156e10, r = [];
  for (let i = 1; i < n; i++) r.push(c[i] / c[i - 1]);
  const sorted = r.map((x, i) => [x, i]).sort((a, z) => z[0] - a[0]), rows = [], out = {};
  for (const N of [0, 5, 10, 20, 30]) {
    const skip = new Set(sorted.slice(0, N).map((x) => x[1])); let v = 1; r.forEach((x, i) => { if (!skip.has(i)) v *= x; });
    out[N] = cagr(1, v, years); rows.push(['missing_best_days', name, `${b.d[0].slice(0, 4)}-${b.d[n - 1].slice(0, 4)}`, N ? `missed_best_${N}_days_return_pa` : 'stayed_in_return_pa', out[N]]);
  }
  return { rows, out };
}

// 6 ─ 70% Indian stocks / 30% gold (₹), rebalanced every January, vs 100% stocks and vs never rebalancing
function rebalanceStudy(india, gold, inr) {
  const F = new Map(inr.map((x) => [x.m, x.v])), G = new Map(gold.filter((x) => F.has(x.m)).map((x) => [x.m, x.v * F.get(x.m)])), I = new Map(india.map((x) => [x.m, x.v]));
  const months = [...I.keys()].filter((m) => G.has(m)).sort(); if (months.length < 60) return { rows: [] };
  const run = (rebal, ws) => { let a = ws, g = 1 - ws; const vals = [1];
    for (let k = 1; k < months.length; k++) { a *= I.get(months[k]) / I.get(months[k - 1]); g *= G.get(months[k]) / G.get(months[k - 1]); const v = a + g; vals.push(v); if (rebal && months[k].endsWith('-01')) { a = v * ws; g = v * (1 - ws); } }
    return vals; };
  const yrs = months.length / 12, label = `${months[0]} to ${months[months.length - 1]}, in ₹`, out = {}, rows = [];
  for (const [k, n, rb, ws] of [['stocks', '100% Indian stocks', false, 1], ['mix', '70% stocks / 30% gold, rebalanced yearly', true, 0.7], ['drift', '70/30, never rebalanced', false, 0.7]]) {
    const v = run(rb, ws); out[k] = { cagr: cagr(1, v[v.length - 1], yrs), dd: maxDD(v) };
    rows.push(['rebalancing', n, label, 'return_pa', out[k].cagr], ['rebalancing', n, label, 'worst_fall_pct', out[k].dd]);
  }
  return { rows, out, label };
}

const f1 = (x) => (x == null || !Number.isFinite(x) ? 'n/a' : `${x >= 0 ? '+' : ''}${x.toFixed(1)}%`);
const inr = (x) => '₹' + Math.round(x).toLocaleString('en-IN');
/**
 * Run every study. history(sym) → { bars: {d, c, …} } (daily). Returns { rows (tab-separated records), text (plain words) }.
 */
async function runLab(history) {
  const daily = {}, series = {}, fx = {}, rows = [], T = [];
  for (const m of MARKETS) { try { daily[m.id] = (await history(m.sym)).bars; series[m.id] = monthly(daily[m.id]); } catch (e) { /* skip a market without data */ } }
  for (const [id, sym] of Object.entries(FX)) { try { fx[id] = monthly((await history(sym)).bars); } catch (e) { /* no FX → that market is left out */ } }
  let gold = null; try { gold = monthly((await history(GOLD)).bars); } catch (e) { /* no gold */ }
  T.push('LONG-TERM INVESTING LAB – what real history says (index prices without dividends; history, not a promise)', '');

  T.push('1) LUMP SUM vs SPREADING IN (12 monthly parts) and long SIPs');
  for (const m of MARKETS) { if (!series[m.id]) continue; const r = sipStudy(series[m.id], m.name); rows.push(...r.rows);
    for (const [H, o] of Object.entries(r.out)) T.push(`   ${m.name}, ${H} years (${o.cnt} start months): lump sum won ${o.lumpWins.toFixed(0)}% of the time (typical gap ${f1(o.gapMed)}); a ${H}-year SIP made ${f1(o.sipMed)}/yr typically, ${f1(o.sipWorst)} at worst, ${f1(o.sipBest)} at best; lost money in ${o.sipNeg.toFixed(0)}% of starts`); }
  T.push('   → Investing at once usually wins (markets rise more often than not); spreading in mainly protects against bad timing. Long SIPs rarely lost money.', '');

  T.push('2) PANIC-SELLING after a 20% fall');
  for (const m of MARKETS) { if (!daily[m.id]) continue; const r = panicStudy(daily[m.id], m.name); rows.push(...r.rows);
    T.push(`   ${m.name}: holding ${f1(r.hold)}/yr · ${Object.entries(r.res).map(([k, v]) => `${k}: ${f1(v.cagr)}/yr (${v.panics} panics, out ${v.outPct.toFixed(1)}% of days)`).join(' · ')}`); }
  T.push('   → Compare each line with holding: the gap is what fear cost (or saved) over the whole history.', '');

  const dv = diversifyStudy(series, fx); rows.push(...dv.rows);
  if (dv.out) T.push(`3) INDIA ALONE vs SPREAD ACROSS ${dv.out.ids.length} COUNTRIES (${dv.out.label})`, `   India alone: ${f1(dv.out.india.cagr)}/yr, worst fall ${f1(dv.out.india.dd)}, worst 12 months ${f1(dv.out.india.w12)}`, `   Equal parts ${dv.out.ids.join(' + ')}: ${f1(dv.out.mix.cagr)}/yr, worst fall ${f1(dv.out.mix.dd)}, worst 12 months ${f1(dv.out.mix.w12)}`, '   → Spreading usually trades a little return for smaller falls; currency moves (a weaker rupee) also help foreign holdings.', '');

  T.push('4) FEES – the same market path, different yearly fees');
  for (const m of MARKETS.filter((x) => ['india', 'usa'].includes(x.id))) { if (!series[m.id]) continue; const r = feeStudy(series[m.id], m.name); rows.push(...r.rows);
    const FEES = [0.1, 0.5, 1, 2]; // (numeric object keys don't keep this order, so list them)
    for (const [H, o] of Object.entries(r.out)) T.push(`   ${m.name}, last ${H} years: ₹1 lakh once → ${FEES.map((fee) => `${fee}% fee ${inr(o[fee].lump)}`).join(', ')}; ₹10,000/month → ${FEES.map((fee) => `${fee}% ${inr(o[fee].sip)}`).join(', ')}`); }
  T.push('   → A 1–2% yearly fee quietly takes a large share of long-term gains; index funds/ETFs often charge 0.05–0.2%.', '');

  T.push('5) MISSING THE BEST DAYS (staying in cash on them)');
  for (const m of MARKETS) { if (!daily[m.id]) continue; const r = bestDaysStudy(daily[m.id], m.name); rows.push(...r.rows);
    T.push(`   ${m.name}: stayed in ${f1(r.out[0])}/yr · missed best 5 ${f1(r.out[5])} · 10 ${f1(r.out[10])} · 20 ${f1(r.out[20])} · 30 ${f1(r.out[30])}`); }
  T.push('   → The best days often come right after the worst ones – being out of the market to "avoid" falls tends to miss them.', '');

  if (series.india && gold && fx.usa) { const r = rebalanceStudy(series.india, gold, fx.usa); rows.push(...r.rows);
    if (r.out) T.push(`6) 70% STOCKS / 30% GOLD (${r.label})`, `   100% Indian stocks: ${f1(r.out.stocks.cagr)}/yr, worst fall ${f1(r.out.stocks.dd)}`, `   70/30 rebalanced every January: ${f1(r.out.mix.cagr)}/yr, worst fall ${f1(r.out.mix.dd)}`, `   70/30 never rebalanced: ${f1(r.out.drift.cagr)}/yr, worst fall ${f1(r.out.drift.dd)}`, '   → Mixing in an asset that moves differently (gold) can soften falls; rebalancing keeps the mix from drifting. Gold had an unusually strong run in this period – don\'t expect the extra return to repeat; the smaller falls are the more reliable part.', ''); }
  T.push('Not financial advice. Check costs, taxes and your own situation before investing real money.');
  return { rows, text: T.join('\n') + '\n' };
}
module.exports = { runLab, monthly, sipIrr, maxDD };
