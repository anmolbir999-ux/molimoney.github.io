// Part I – structured reviews of the paper trading (daily, weekly, monthly), built only from the local record files.
// No cloud API calls, no credentials: it reads moli-data/*.txt and the lab's JSON files and writes review_<period>.txt
// plus review_<period>.json (used by the dashboard). Run by the trader every hour (cheap: a few files read once).
'use strict';
const fs = require('fs'), path = require('path');
const E = require('../app/web/engine.js');

/** The categories of one mistake line: the diagnosis for live brain losses, the warning signs for remembered ones. */
function categories(r) {
  if (r.account === 'brain-memory') {
    const w = ((r.details || '').split(' with ')[1] || '').split('+').filter((x) => x && x !== 'no warning signs');
    return w.length ? w.map((k) => (E.FEATURES[k] && E.FEATURES[k].lesson) || k) : ['No warning sign – a normal losing trade'];
  }
  return (r.what_went_wrong || '?').split('; ').filter(Boolean);
}

/** Read a tab-separated record file as objects (only lines whose first column ≥ since, when given). */
function tsv(DATA, name, since, dateCol) {
  let t; try { t = fs.readFileSync(path.join(DATA, name), 'utf8'); } catch (e) { return []; }
  const lines = t.split('\n'), head = lines[0].split('\t'), out = [];
  const di = dateCol ? head.indexOf(dateCol) : 0;
  for (let i = 1; i < lines.length; i++) {
    if (!lines[i]) continue;
    const c = lines[i].split('\t');
    if (since && (c[di] || '') < since) continue;
    const o = {}; head.forEach((h, k) => { o[h] = c[k]; }); out.push(o);
  }
  return out;
}
const readJson = (f) => { try { return JSON.parse(fs.readFileSync(f, 'utf8')); } catch (e) { return null; } };
const num = (x) => { const v = parseFloat(x); return Number.isFinite(v) ? v : null; };
const pct = (v, d = 2) => (v == null || !Number.isFinite(v) ? '–' : `${v >= 0 ? '+' : ''}${v.toFixed(d)}%`);
const sum = (a) => a.reduce((s, x) => s + x, 0);
const tstat = (a) => { const n = a.length; if (n < 3) return NaN; const m = sum(a) / n, sd = Math.sqrt(sum(a.map((x) => (x - m) ** 2)) / (n - 1)); return sd > 0 ? m / (sd / Math.sqrt(n)) : NaN; };

/** Largest fall from a peak in a list of account values (in %, negative). */
function maxDrawdown(vals) { let peak = -Infinity, dd = 0; for (const v of vals) { if (!(v > 0)) continue; peak = Math.max(peak, v); dd = Math.min(dd, v / peak - 1); } return dd * 100; }

function groupTrades(rows, key) {
  const g = {};
  for (const r of rows) { const k = key(r) || '?'; (g[k] = g[k] || []).push(r); }
  return Object.entries(g).map(([k, a]) => { const rets = a.map((r) => num(r.return_pct)).filter((x) => x != null);
    return { k, n: a.length, wins: rets.filter((x) => x > 0).length, avg: rets.length ? sum(rets) / rets.length : null, pnl: sum(a.map((r) => num(r.pnl) || 0)), t: tstat(rets) }; })
    .sort((a, b) => b.n - a.n);
}

/**
 * Build one review. period: 'daily' | 'weekly' | 'monthly'. markets: [{ id, name, ccy }]. Returns { text, json }.
 */
function buildReview(DATA, period, markets) {
  const days = { daily: 1, weekly: 7, monthly: 30 }[period] || 7;
  const now = new Date(), since = new Date(now - days * 864e5).toISOString().slice(0, 10);
  const prevSince = new Date(now - 2 * days * 864e5).toISOString().slice(0, 10);
  const nameOf = Object.fromEntries(markets.map((m) => [m.id, m])), J = { period, since, made: now.toISOString() };
  const trades = tsv(DATA, 'trades.txt', since, 'exit_date').filter((r) => r.side_or_result !== 'BUY');
  const wins = trades.filter((r) => num(r.return_pct) > 0), losses = trades.filter((r) => num(r.return_pct) <= 0);
  const L = [`MOLI ${period.toUpperCase()} REVIEW – ${now.toISOString().slice(0, 16).replace('T', ' ')} UTC – live paper trades closed since ${since}`,
    'Paper money only. Each market trades in its own currency (≈ US$100,000 per account), so money is shown per market.', ''];

  // 1–4 totals
  J.total = trades.length; J.profitable = wins.length; J.unprofitable = losses.length;
  L.push(`1-4  TRADES: ${trades.length} closed · ${wins.length} profitable · ${losses.length} unprofitable` +
    (trades.length ? ` · win rate ${(wins.length / trades.length * 100).toFixed(0)}% · average ${pct(sum(trades.map((r) => num(r.return_pct) || 0)) / trades.length)}` : ''));
  const pnlBy = {}; for (const r of trades) pnlBy[r.market] = (pnlBy[r.market] || 0) + (num(r.pnl) || 0);
  if (Object.keys(pnlBy).length) L.push('     Net simulated P&L: ' + Object.entries(pnlBy).map(([m, v]) => `${m} ${v >= 0 ? '+' : ''}${Math.round(v).toLocaleString('en')} ${(nameOf[m] || {}).ccy || ''}`).join(' · '));
  J.pnl = pnlBy;

  // 5–6 accounts and drawdown per market (equity.txt: one line per market per close)
  const eq = tsv(DATA, 'equity.txt', since), eqAll = tsv(DATA, 'equity.txt'), byM = {};
  for (const r of eq) (byM[r.market] = byM[r.market] || []).push(r);
  L.push('', '5-6  BY MARKET (account change over the period · largest fall from a peak since the account started · trades)');
  L.push(`     ${'market'.padEnd(12)} ${'cone acct'.padStart(10)} ${'brain acct'.padStart(10)} ${'index'.padStart(8)} ${'max fall cone'.padStart(14)} ${'trades'.padStart(7)} ${'win'.padStart(5)}`);
  J.markets = {};
  for (const [m, rows] of Object.entries(byM)) {
    const all = eqAll.filter((r) => r.market === m), a = rows[0], z = rows[rows.length - 1];
    const ch = (k) => (num(a[k]) && num(z[k]) ? (num(z[k]) / num(a[k]) - 1) * 100 : null);
    const tr = trades.filter((r) => r.market === m), w = tr.filter((r) => num(r.return_pct) > 0).length;
    const ddC = maxDrawdown(all.map((r) => num(r.cone_account))), ddB = maxDrawdown(all.map((r) => num(r.brain_account)));
    if (!tr.length && !ch('cone_account') && !ch('brain_account')) { J.idle = (J.idle || 0) + 1; continue; }
    J.markets[m] = { cone: ch('cone_account'), brain: ch('brain_account'), index: ch('index'), ddCone: ddC, ddBrain: ddB, trades: tr.length, wins: w, sinceStart: { cone: num(z.cone_ret_pct), brain: num(z.brain_ret_pct), index: num(z.index_ret_pct), hold: num(z.hold_all_ret_pct) } };
    L.push(`     ${m.padEnd(12)} ${pct(ch('cone_account')).padStart(10)} ${pct(ch('brain_account')).padStart(10)} ${pct(ch('index')).padStart(8)} ${pct(ddC, 1).padStart(14)} ${String(tr.length).padStart(7)} ${tr.length ? (w / tr.length * 100).toFixed(0) + '%' : '–'}`.padEnd(5));
  }
  if (!Object.keys(byM).length) L.push('     No closes recorded in this period yet.');
  if (J.idle) L.push(`     (${J.idle} more market(s) had no trades and no change.)`);
  const ranked = Object.entries(J.markets).filter(([, v]) => v.cone != null).sort((a, b) => b[1].cone - a[1].cone);
  if (ranked.length > 1) { J.best = ranked[0][0]; J.worst = ranked[ranked.length - 1][0]; L.push(`     Best: ${J.best} (${pct(ranked[0][1].cone)}) · worst: ${J.worst} (${pct(ranked[ranked.length - 1][1].cone)}) – cone account over the period.`); }

  // 7 by strategy
  L.push('', '7    BY STRATEGY (brain account: the strategy that opened the trade; cone account: one rule set)');
  J.strategies = groupTrades(trades, (r) => (r.account === 'cone' ? 'cone rules' : r.strategy_or_call));
  for (const g of J.strategies) L.push(`     ${g.k.slice(0, 26).padEnd(26)} ${String(g.n).padStart(5)} trades · win ${(g.wins / g.n * 100).toFixed(0).padStart(3)}% · avg ${pct(g.avg)}`);
  if (!J.strategies.length) L.push('     No closed trades in this period.');

  // 8–9 mistakes
  const mis = tsv(DATA, 'mistakes.txt', since, 'date'), cats = {};
  for (const r of mis) for (const c of categories(r)) (cats[c] = cats[c] || []).push(r);
  J.mistakes = Object.fromEntries(Object.entries(cats).map(([c, a]) => [c, a.length]));
  L.push('', `8    MISTAKE CATEGORIES (${mis.length} losing trades; one trade can have several warning signs)`);
  Object.entries(cats).sort((a, b) => b[1].length - a[1].length).slice(0, 8).forEach(([c, a]) => L.push(`     ${String(a.length).padStart(4)} × ${c}`));
  const misAll = tsv(DATA, 'mistakes.txt'), rep = {};
  for (const r of misAll) for (const c of categories(r)) { const k = `${r.stock} · ${c}`; rep[k] = (rep[k] || 0) + 1; }
  const recurring = Object.entries(rep).filter(([, n]) => n >= 3).sort((a, b) => b[1] - a[1]).slice(0, 8);
  J.recurring = recurring;
  L.push('', '9    RECURRING MISTAKES (same stock, same mistake, 3+ times since the start)');
  recurring.forEach(([k, n]) => L.push(`     ${String(n).padStart(3)} × ${k}`));
  if (!recurring.length) L.push('     None yet.');

  // 10 model performance changes: this period vs the one before (live prediction scoring), lab versions
  const scored = (from, to) => { const r = tsv(DATA, 'prediction_results.txt', from, 'time_utc').filter((x) => !to || x.time_utc < to);
    const buys = r.filter((x) => x.call === 'buy' && x.ret_20_pct !== ''), up = r.filter((x) => x.ret_20_pct !== '');
    const cone = r.filter((x) => x.inside_cone_at_10 === '0' || x.inside_cone_at_10 === '1');
    return { n: r.length, buyRight: buys.length ? buys.filter((x) => num(x.ret_20_pct) > 0).length / buys.length : null,
      base: up.length ? up.filter((x) => num(x.ret_20_pct) > 0).length / up.length : null, cone: cone.length ? cone.filter((x) => x.inside_cone_at_10 === '1').length / cone.length : null }; };
  const cur = scored(since), prev = scored(prevSince, since);
  J.model = { cur, prev };
  const f = (v) => (v == null ? '–' : (v * 100).toFixed(0) + '%');
  L.push('', '10   MODEL PERFORMANCE (predictions scored in this period vs the period before)',
    `     Buy calls higher after 20 sessions: ${f(cur.buyRight)} (before ${f(prev.buyRight)}) · base rate ${f(cur.base)} (before ${f(prev.base)})`,
    `     Price cone held after 10 sessions (target ~90%): ${f(cur.cone)} (before ${f(prev.cone)}) · ${cur.n} predictions scored`);
  const mr = readJson(path.join(DATA, 'lab', 'model_registry.json')), rv = readJson(path.join(DATA, 'lab', 'rule_versions.json'));
  if (mr && mr.length) { const a = mr[mr.length - 1], fin = a.folds[a.folds.length - 1], s = fin.scores[a.chosen];
    L.push(`     ML lab model v${a.version} (${a.time}): ${a.chosen}, ${fin.year} AUC ${s.auc.toFixed(3)}, skill vs base rate ${(s.skill * 100).toFixed(1)}% – ${a.useful ? 'some skill' : 'no reliable skill'}; ensemble ${a.ensemble_kept ? 'kept' : 'rejected'}.`);
    if (mr.length > 1) { const b = mr[mr.length - 2], fb = b.folds[b.folds.length - 1].scores[b.chosen]; L.push(`     Previous model v${b.version}: AUC ${fb.auc.toFixed(3)} → change ${(s.auc - fb.auc >= 0 ? '+' : '') + (s.auc - fb.auc).toFixed(3)}.`); } }
  if (rv && rv.versions && rv.versions.length) { const acc = rv.versions.filter((v) => v.decision === 'accepted' && !v.applied), rej = rv.versions.filter((v) => v.decision === 'rejected');
    J.ruleVersions = { tested: rv.versions.length, accepted: acc.map((v) => v.id), rejected: rej.length };
    L.push(`     Rule versions tested: ${rv.versions.length} · accepted and waiting for you: ${acc.map((v) => v.id).join(', ') || 'none'} · rejected: ${rej.length}.`); }

  // 11 suggested experiments (rules of thumb from what the records show)
  const S = [];
  if (cur.buyRight != null && cur.base != null && cur.buyRight - cur.base < 0.02) S.push('Buy calls are no better than the base rate – test entries that do not depend on the call (e.g. trend-only, or simply holding with a 200-day filter).');
  if (cur.cone != null && cur.cone < 0.85) S.push(`The cone held only ${f(cur.cone)} – test a wider cone (coneZ 2.0) in the learning cycle.`);
  const holdBeat = Object.values(J.markets).filter((v) => v.sinceStart.hold != null && v.sinceStart.cone != null && v.sinceStart.hold > v.sinceStart.cone).length;
  if (holdBeat) S.push(`Simply holding all 25 beat the cone account in ${holdBeat} of ${Object.keys(J.markets).length} markets since the start – the bar any rule change must clear.`);
  const top = Object.entries(cats).sort((a, b) => b[1].length - a[1].length)[0];
  if (top && top[1].length >= 5) S.push(`Most common mistake "${top[0]}" (${top[1].length}×) – let the learning cycle try a rule that avoids it.`);
  const intel = readJson(path.join(DATA, 'lab', 'intelligence.json'));
  if (intel && intel.drift_psi) { const big = Object.entries(intel.drift_psi).filter(([, v]) => v > 0.25).map(([k]) => k); if (big.length) S.push(`Markets drifted on ${big.join(', ')} – retrain/re-test before trusting older results.`); }
  if (J.ruleVersions && J.ruleVersions.accepted.length) S.push(`Review accepted rule version(s) ${J.ruleVersions.accepted.join(', ')} in learning_report.txt and decide whether to apply them.`);
  if (!S.length) S.push('Nothing stands out yet – let more trades accumulate.');
  J.suggestions = S;
  L.push('', '11   SUGGESTED EXPERIMENTS', ...S.map((s) => '     • ' + s));

  // training (spare-time) runs in the period
  const tr = tsv(DATA, 'training_runs.txt', since, 'time_utc');
  if (tr.length) { const a = (k) => sum(tr.map((r) => num(r[k]) || 0)) / tr.length;
    J.training = { runs: tr.length, cone: a('cone_ret_pct'), brain: a('brain_ret_pct'), hold: a('hold_all_ret_pct'), index: a('index_ret_pct') };
    L.push('', `TRAINING ON THE PAST in this period: ${tr.length} two-year runs · average cone ${pct(J.training.cone)} · brain ${pct(J.training.brain)} · just holding ${pct(J.training.hold)} · index ${pct(J.training.index)} per run.`); }
  L.push('', 'Tools: MLflow / Evidently / River were evaluated and not added – the lab keeps its own version registry, PSI drift and Page-Hinkley in a few lines of numpy, and nothing here needs a server or cloud account (see pc/lab/DEPENDENCIES.md).');
  return { text: L.join('\n') + '\n', json: J };
}

/** Monthly history for the comparison chart: last value per month per market from equity.txt. */
function monthlyHistory(DATA) {
  const rows = tsv(DATA, 'equity.txt'), last = {};
  for (const r of rows) { const k = `${r.date.slice(0, 7)}|${r.market}`; last[k] = r; }
  const out = {};
  for (const [k, r] of Object.entries(last)) { const [mo, m] = k.split('|'); (out[mo] = out[mo] || {})[m] = { cone: num(r.cone_ret_pct), brain: num(r.brain_ret_pct), index: num(r.index_ret_pct), hold: num(r.hold_all_ret_pct) }; }
  return out;
}

function writeReviews(DATA, markets) {
  const out = {}; fs.mkdirSync(path.join(DATA, 'lab'), { recursive: true });
  for (const p of ['daily', 'weekly', 'monthly']) {
    const r = buildReview(DATA, p, markets);
    fs.writeFileSync(path.join(DATA, `review_${p}.txt`), r.text);
    out[p] = r.json;
  }
  out.history = monthlyHistory(DATA);
  fs.writeFileSync(path.join(DATA, 'lab', 'reviews.json'), JSON.stringify(out));
  return out;
}

module.exports = { categories, buildReview, writeReviews, maxDrawdown, monthlyHistory };
