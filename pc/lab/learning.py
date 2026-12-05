"""Part D – the self-learning cycle for the cone account's rules. Research only: it never changes the trader by itself.

 1  collect   the trader's paper trades and mistakes (live + training records)
 2-4 mistakes  categorise them and find recurring patterns
 5  hypotheses turn each pattern into a concrete rule change ("skip buys in down/stormy markets", …)
 6  versions  give every change a version ID, parameters, date and dataset reference
 7-8 test     run production and every candidate with the SAME account code as the live trader (pc/cone.js via
              rule-lab.js, no look-ahead) on one-year windows of three separate periods (validation scheme 2, 2026-12-05):
                training    2006–2014  ideas are mined ONLY from trades that started here; a candidate must not be worse here
                validation  2015–2020  the decision: better on average, in most years, without deeper falls, AND a
                                       resampling test that the gain is not luck – stricter the more ideas have been tried
                final test  2021–now   sealed: run ONCE per candidate that passed validation, never used to choose anything
 9-10 decide  passed validation + passed the final test = "confirmed"; passed validation only = "failed final test"
 11 record    every decision and reason in moli-data/lab/rule_versions.json + learning_report.txt

Before scheme 2 the cycle used two fixed "unseen" windows per market for every idea in every cycle, so after a few
cycles a candidate could pass by luck (R002 "hold 60 sessions" was accepted that way). Scheme-1 decisions are kept in
the registry but not trusted: their ideas are re-tested under scheme 2.

An accepted version is NOT applied automatically – the report says exactly what to change in pc/moli-pc.js, and you decide.
Run:  pc\\lab\\.venv\\Scripts\\python pc\\lab\\learning.py      (first run ~20–40 min at low priority; later runs reuse cached predictions and take minutes)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import time

import numpy as np

from common import CACHE, HERE, LAB, load_cache, now, write_text
from intelligence import INDEX_OF, read_tsv, regime_on, regime_series, tstat

SCHEME = 2
TRAIN_START, TRAIN_END, VALID_END = "2006-01-01", "2015-01-01", "2021-01-01"
DEV_END = TRAIN_END             # patterns come only from trades that started before this
MIN_SESSIONS = 120              # a (partial) year needs this many sessions to count as a window
MARKETS = [m for m in os.environ.get("MOLI_LEARN_MARKETS", "").split(",") if m]  # empty = every market with cached prices
STOCKS = int(os.environ.get("MOLI_LEARN_STOCKS", "10"))
ACCEPT_GAIN = 0.5               # validation years: at least +0.5 percentage points per year on average…
ACCEPT_SHARE = 0.6              # …better in at least 60% of the validation years…
ACCEPT_DD = 2.0                 # …the worst fall not deeper by more than 2 points…
ALPHA = 0.05                    # …and the resampling test: P(gain ≤ 0) below ALPHA / (ideas ever tested on these years)
FINAL_SHARE = 0.5               # final test: better on average and in at least half of the final years
AUDIT_IDEAS = [                 # carried over from the 2026-12-05 audit: re-tested once under scheme 2
    ({"holdMax": 60}, "R002 from scheme 1: hold up to 60 sessions instead of 40 (accepted by the old test – re-checked)"),
    ({"sellAboveCone": False}, "audit: never take profit at the cone's top (72% of exits were the time limit anyway)"),
    ({"sellAboveCone": False, "holdMax": 250}, "audit: sell only when the trend turns down (or after a year) – stays invested longer"),
    ({"coneLimit": False}, "audit: the old close-based take-profit instead of the cone limit order"),
    ({"lessons": False}, "audit: does skipping 'learned' bad setups help at all?"),
]
REG = LAB / "rule_versions.json"
NODE = shutil.which("node")


def node_json(code: str):
    return json.loads(subprocess.run([NODE, "-e", code], capture_output=True, text=True, cwd=HERE, check=True).stdout)


def production_rules() -> dict:
    return node_json("console.log(JSON.stringify(require('../cone.js').RULES))")


def vid(params: dict) -> str:
    return hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()[:8]


# ─────────────────────────────────────────── 1–4 collect, categorise, patterns ──────────────────────────────────────
# warning signs the brain account remembers (app/web/engine.js FEATURES) in words
SIGNS = {"market_down": "Buying while the whole market is in a downtrend", "extended": "Chasing a stretched price",
         "low_volume": "Signal without volume confirmation", "high_vol": "Entering in a turbulent, high-volatility phase",
         "below_200": "Buying a stock in its own long-term downtrend"}


def categories(r) -> list[str]:
    """Same as categories() in pc/review.js: the diagnosis for live losses, the warning signs for remembered ones."""
    if r.get("account") == "brain-memory":
        w = [x for x in ((r.get("details") or "").split(" with ") + [""])[1].split("+") if x and x != "no warning signs"]
        return [SIGNS.get(k, k) for k in w] or ["No warning sign – a normal losing trade"]
    return [x for x in (r.get("what_went_wrong") or "?").split("; ") if x]


def mistakes_section():
    rows = read_tsv("mistakes.txt") + read_tsv("training_mistakes.txt")
    L = ["1-4  MISTAKES: what went wrong, and what keeps happening", ""]
    if not rows:
        return {}, L + ["  No mistakes recorded yet."]
    cats = {}
    for r in rows:
        try:
            ret = float(r.get("return_pct") or "nan")
        except ValueError:
            ret = float("nan")
        for c in categories(r):
            cats.setdefault(c, []).append((r.get("market", "?"), r.get("stock", "?"), ret))
    L.append(f"  {len(rows):,} losing trades (training_mistakes.txt is a sample; one trade can have several warning signs).")
    L.append(f"  {'category':42} {'count':>7} {'share':>7} {'avg loss':>9}")
    for c, v in sorted(cats.items(), key=lambda kv: -len(kv[1]))[:12]:
        rets = np.array([x[2] for x in v], float)
        L.append(f"  {c[:42]:42} {len(v):7,} {len(v) / len(rows) * 100:6.1f}% {np.nanmean(rets):8.2f}%")  # share of losing trades
    rec = {}
    for c, v in cats.items():
        for mk, st, _ in v:
            rec[(st, c)] = rec.get((st, c), 0) + 1
    top = sorted(((n, st, c) for (st, c), n in rec.items() if n >= 5), reverse=True)[:10]
    if top:
        L += ["", "  Recurring: the same stock making the same mistake again and again"]
        L += [f"  {st:14} {n:4}×  {c[:70]}" for n, st, c in top]
    return {c: len(v) for c, v in cats.items()}, L


def patterns(regimes):
    """Cone-account trades that STARTED before DEV_END, grouped every useful way."""
    rows = [r for r in read_tsv("trades.txt") + read_tsv("training_trades.txt")
            if r.get("account") == "cone" and r.get("entry_date", "9") < DEV_END]
    g = {}
    for r in rows:
        try:
            ret = float(r["return_pct"])
        except (KeyError, ValueError, TypeError):
            continue
        rs = regimes.get(r.get("market"))
        keys = [("exit", r.get("exit_reason", "")), ("score", r.get("call_score", "")), ("lean", r.get("lean", ""))]
        if rs:
            keys.append(("regime", regime_on(rs, r["entry_date"])))
        for k in keys:
            if k[1]:
                g.setdefault(k, []).append(ret)
    stats = {k: {"n": len(v), "avg": float(np.mean(v)), "t": tstat(v)} for k, v in g.items() if len(v) >= 10}
    return len(rows), stats


# ─────────────────────────────────────────── 5–6 hypotheses → versions ──────────────────────────────────────────────
def hypotheses(prod, stats):
    H = []

    def add(change, why):
        p = {**prod, **change}
        if all(vid(p) != vid(h["params"]) for h in H) and vid(p) != vid(prod):
            H.append({"params": p, "change": change, "why": why})

    for change, why in AUDIT_IDEAS:
        add(change, why)
    bad = lambda s: s["n"] >= 30 and s["avg"] < 0 and s["t"] < -2
    for (kind, val), s in sorted(stats.items(), key=lambda kv: kv[1]["t"]):
        if not bad(s):
            continue
        if kind == "regime":
            add({"skipRegimes": [val]}, f"cone trades started in {val} markets lost {s['avg']:.2f}% on average (n={s['n']}, t={s['t']:.1f})")
        elif kind == "lean" and val == "down":
            add({"skipLeanDown": True}, f"buys while the outlook leaned down lost {s['avg']:.2f}% (n={s['n']}, t={s['t']:.1f})")
        elif kind == "score" and val.isdigit():
            add({"minScore": int(val) + 1}, f"buys at call score {val} lost {s['avg']:.2f}% (n={s['n']}, t={s['t']:.1f})")
        elif kind == "exit" and "trend" in val:
            add({"sellOnTrendDown": False}, f"selling when the trend turned down locked in {s['avg']:.2f}% losses (n={s['n']}, t={s['t']:.1f}) – maybe holding on is better")
    tl, tp = stats.get(("exit", "time limit")), stats.get(("exit", "above cone (took profit)"))
    if tl and tp and tl["n"] >= 30 and tl["avg"] > tp["avg"]:
        add({"sellAboveCone": False}, f"trades held to the time limit made {tl['avg']:.2f}% vs {tp['avg']:.2f}% when taking profit at the cone's top – profit-taking may cut winners short")
    if tl and tl["n"] >= 30 and tl["avg"] > 0 and tl["t"] > 2:
        add({"holdMax": int(prod.get("holdMax", 40) * 1.5)}, f"trades held to the time limit still made {tl['avg']:.2f}% (t={tl['t']:.1f}) – try holding longer")
    return H[:10]


# ─────────────────────────────────────────── 7–10 test and decide ───────────────────────────────────────────────────
def windows_for(cache, markets):
    """One-year (calendar) windows per market, labelled training / validation / final. The same every cycle, so cached
    predictions are reused; the final-test windows are only ever run for candidates that already passed validation."""
    W = []
    for m in markets:
        idx = cache.get(m["index"])
        if not idx:
            continue
        years = {}
        for d in idx["d"]:
            if d >= TRAIN_START:
                years.setdefault(d[:4], []).append(d)
        for y, ds in sorted(years.items()):
            if len(ds) < MIN_SESSIONS:
                continue
            st = "training" if ds[0] < TRAIN_END else "validation" if ds[0] < VALID_END else "final"
            W.append({"market": m["id"], "from": ds[0], "to": ds[-1], "set": st})
    return W


def p_not_better(diffs, rounds=4000, seed=7):
    """Resampling test: the share of resampled averages (windows drawn with replacement) that are ≤ 0."""
    if len(diffs) < 3:
        return 1.0
    rng = np.random.default_rng(seed)
    means = rng.choice(diffs, size=(rounds, len(diffs)), replace=True).mean(axis=1)
    return float((means <= 0).mean())


def diffs_of(cid, rows, setname, key="ret"):
    return np.array([r["res"][cid][key] - r["res"]["production"][key] for r in rows if r["set"] == setname], float)


def decide(cid, rows, tries):
    tr, va, dd = diffs_of(cid, rows, "training"), diffs_of(cid, rows, "validation"), diffs_of(cid, rows, "validation", "maxDd")
    p = p_not_better(va)
    m = {"train_gain": float(tr.mean()) if len(tr) else None, "valid_gain": float(va.mean()) if len(va) else None,
         "valid_better_share": float((va > 0).mean()) if len(va) else None, "valid_dd_change": float(dd.mean()) if len(dd) else None,
         "p_not_better": p, "p_needed": ALPHA / max(1, tries), "valid_windows": int(len(va)), "train_windows": int(len(tr))}
    if len(va) < 3 or len(tr) < 3:
        return "rejected", "not enough windows to test", m
    if m["train_gain"] < 0:
        return "rejected", f"worse on the training years ({m['train_gain']:+.2f} pts per year)", m
    if m["valid_gain"] < ACCEPT_GAIN:
        return "rejected", f"not enough better on the validation years ({m['valid_gain']:+.2f} pts per year, needs +{ACCEPT_GAIN})", m
    if m["valid_better_share"] < ACCEPT_SHARE:
        return "rejected", f"better in only {m['valid_better_share'] * 100:.0f}% of the validation years (needs {ACCEPT_SHARE * 100:.0f}%)", m
    if m["valid_dd_change"] < -ACCEPT_DD:
        return "rejected", f"deeper falls in the validation years ({m['valid_dd_change']:+.1f} pts)", m
    if p >= m["p_needed"]:
        return "rejected", (f"the gain could be luck: {p * 100:.1f}% of resampled averages were not better (needs below "
                            f"{m['p_needed'] * 100:.2f}% because {tries} ideas have been tried on these years)"), m
    return "passed validation", "better on the training and validation years, in most years, no deeper falls, unlikely to be luck", m


def final_verdict(cid, rows):
    f = diffs_of(cid, rows, "final")
    m = {"final_gain": float(f.mean()) if len(f) else None, "final_better_share": float((f > 0).mean()) if len(f) else None, "final_windows": int(len(f))}
    if not len(f):
        return "passed validation", "no final-test years available yet", m
    if m["final_gain"] > 0 and m["final_better_share"] >= FINAL_SHARE:
        return "confirmed", f"also better on the sealed final years ({m['final_gain']:+.2f} pts per year)", m
    return "failed final test", f"not better on the sealed final years ({m['final_gain']:+.2f} pts per year, better in {m['final_better_share'] * 100:.0f}%)", m


def run_lab(job_name, job):
    (LAB / f"{job_name}.json").write_text(json.dumps(job))
    out = LAB / f"{job_name}_result.json"
    p = subprocess.Popen([NODE, str(HERE / "rule-lab.js"), str(LAB / f"{job_name}.json"), str(out)], cwd=HERE, stderr=subprocess.PIPE, text=True)
    try:
        os.setpriority(os.PRIO_PROCESS, p.pid, 19)
    except (AttributeError, OSError):
        pass  # Windows: setup/auto-run already starts the lab at low priority
    _, err = p.communicate()
    if p.returncode != 0:
        raise RuntimeError(err[-2000:])
    return json.loads(out.read_text())["windows"]


def avg_of(rows, v, k, sets):
    a = [r["res"][v].get(k) if v in r["res"] else r.get(k) for r in rows if r["set"] in sets]
    a = [x for x in a if x is not None]
    return float(np.mean(a)) if a else float("nan")


def metrics_table(rows, versions, sets, title):
    L = ["", title,
         f"  {'version':12} {'return':>7} {'a year':>7} {'max fall':>8} {'Sharpe':>6} {'Sortino':>7} {'win':>5} {'avg win':>8} {'avg loss':>8} "
         f"{'p.factor':>8} {'exp/trd':>7} {'in stocks':>9} {'turnover':>8} {'costs':>6} {'trades':>6}"]
    for v in versions:
        g = lambda k: avg_of(rows, v, k, sets)
        L.append(f"  {v:12} {g('ret'):6.1f}% {g('annual'):6.1f}% {g('maxDd'):7.1f}% {g('sharpe'):6.2f} {g('sortino'):7.2f} {g('win'):4.0f}% "
                 f"{g('avgWin'):7.2f}% {g('avgLoss'):7.2f}% {g('profitFactor'):8.2f} {g('avgTrade'):6.2f}% {g('exposure'):8.0f}% {g('turnover'):7.1f}x {g('costsPct'):5.2f}% {g('trades'):6.0f}")
    hm = [r["holdM"] for r in rows if r["set"] in sets and r.get("holdM")]
    if hm:
        L.append(f"  {'hold all':12} {np.mean([h['ret'] for h in hm]):6.1f}% {np.mean([h['annual'] for h in hm]):6.1f}% {np.mean([h['maxDd'] for h in hm]):7.1f}% "
                 f"{np.mean([h['sharpe'] for h in hm]):6.2f} {np.mean([h['sortino'] for h in hm]):7.2f}   (same stocks, money and dates; always 100% in stocks)")
    ix = [r["index"] for r in rows if r["set"] in sets and r.get("index") is not None]
    if ix:
        L.append(f"  {'index':12} {np.mean(ix):6.1f}%          {np.mean([r['indexDd'] for r in rows if r['set'] in sets and r.get('indexDd') is not None]):7.1f}%"
                 "   (price index – no dividends, so it understates an index fund)")
    return L


def market_table(rows, markets):
    """Phase 8: each market on its own (validation years) – production cone vs hold vs index."""
    L = ["", "PER MARKET (validation years 2015–2020, production rules; one-year windows averaged)",
         f"  {'market':12} {'years':>5} {'cone':>7} {'hold all':>8} {'index':>7} {'cone fall':>9} {'hold fall':>9} {'in stocks':>9} "
         f"{'hold at same exposure*':>22} {'trades/yr':>9} {'win':>5} {'hold won':>8}"]
    for m in markets:
        R = [r for r in rows if r["market"] == m["id"] and r["set"] == "validation" and r.get("holdM")]
        if not R:
            continue
        cone = np.mean([r["res"]["production"]["ret"] for r in R]); hold = np.mean([r["hold"] for r in R])
        expo = np.mean([r["res"]["production"]["exposure"] for r in R]); ix = [r["index"] for r in R if r.get("index") is not None]
        L.append(f"  {m['id']:12} {len(R):5} {cone:6.1f}% {hold:7.1f}% {np.mean(ix) if ix else float('nan'):6.1f}% "
                 f"{np.mean([r['res']['production']['maxDd'] for r in R]):8.1f}% {np.mean([r['holdM']['maxDd'] for r in R]):8.1f}% {expo:8.0f}% "
                 f"{hold * expo / 100:21.1f}% {np.mean([r['res']['production']['trades'] for r in R]):9.0f} {np.mean([r['res']['production']['win'] for r in R]):4.0f}% "
                 f"{np.mean([r['hold'] > r['res']['production']['ret'] for r in R]) * 100:7.0f}%")
    L.append("  * ESTIMATE: holding's return × the share of time the cone account was in stocks. If the cone is below this, its")
    L.append("    timing loses money on top of the time it spends in cash; if above, its timing adds something.")
    return L


def main():
    t0 = time.time()
    if not NODE:
        write_text("learning_report.txt", "Node.js not found – the learning cycle reuses the trader's engine and needs Node.js 18+.\n", to_records=True)
        return
    reg = {"versions": [], "history": [], "unseen_uses": 0}
    try:
        reg = json.loads(REG.read_text())
    except Exception:
        pass
    prod = production_rules()
    pid = "P-" + vid(prod)
    cache = load_cache()
    regimes = {m: regime_series(cache[s]) for m, s in INDEX_OF.items() if s in cache}
    cats, L1 = mistakes_section()
    n_pat, stats = patterns(regimes)
    H = hypotheses(prod, stats)
    all_m = node_json("console.log(JSON.stringify(require('../markets.js')))")
    markets = [{"id": m["id"], "index": m["index"], "stocks": [s for s in m["stocks"] if re.sub(r"[^A-Za-z0-9.^-]", "_", s) in cache][:STOCKS]}
               for m in all_m if not MARKETS or m["id"] in MARKETS]
    markets = [m for m in markets if len(m["stocks"]) >= 5 and m["index"] in cache]
    W = windows_for(cache, markets)
    seq = len(reg["versions"])
    s2 = [v for v in reg["versions"] if v.get("scheme") == SCHEME]
    done = {vid(v["params"]): v for v in s2 if v.get("parent") == pid}
    skipped = [(h, done[vid(h["params"])]) for h in H if vid(h["params"]) in done]
    H = [h for h in H if vid(h["params"]) not in done]  # an idea is tested once per production version
    cands = {}
    for h in H:
        seq += 1
        h["id"] = f"R{seq:03d}"
        cands[h["id"]] = h
    tries = len(s2) + len(cands)  # every idea ever tried on the validation years makes the luck test stricter
    reg_dates = {m: {d: regime_on(rs, d) for d in rs["d"][-6000:]} for m, rs in regimes.items()}
    base = {"cacheDir": str(CACHE), "predDir": str(LAB / "pred-cache"), "markets": markets, "regimes": reg_dates}
    try:
        rows = run_lab("learning_job", {**base, "windows": [w for w in W if w["set"] != "final"],
                                        "versions": {"production": prod, **{k: v["params"] for k, v in cands.items()}}})
    except RuntimeError as e:
        write_text("learning_report.txt", f"The rule test failed:\n{e}\n", to_records=True)
        return
    newest = max(b["d"][-1] for b in cache.values())
    dataset = {"cache_newest_date": newest, "markets": [m["id"] for m in markets], "stocks_per_market": STOCKS, "scheme": SCHEME,
               "periods": {"training": [TRAIN_START, TRAIN_END], "validation": [TRAIN_END, VALID_END], "final": [VALID_END, newest]},
               "windows": len(W), "pattern_trades_before": DEV_END, "pattern_trades": n_pat}
    decisions = {}
    for k in cands:
        decisions[k] = decide(k, rows, tries)
    passed = [k for k, d in decisions.items() if d[0] == "passed validation"]
    final_rows = []
    if passed:  # the sealed final test – only for candidates that passed validation, once each
        try:
            final_rows = run_lab("final_job", {**base, "windows": [w for w in W if w["set"] == "final"],
                                               "versions": {"production": prod, **{k: cands[k]["params"] for k in passed}}})
        except RuntimeError as e:
            final_rows = []
            L1 += ["", f"  The final test failed to run: {str(e)[-300:]}"]
        reg["final_uses"] = reg.get("final_uses", 0) + 1
        for k in passed:
            v, why, fm = final_verdict(k, final_rows)
            decisions[k] = (v, why, {**decisions[k][2], **fm})
    reg["validation_uses"] = reg.get("validation_uses", 0) + 1
    L = [f"MOLI LEARNING REPORT – {now()}  (research only: nothing is ever applied automatically)", "",
         f"Production rules {pid} (pc/cone.js RULES): {json.dumps(prod)}",
         f"Validation scheme {SCHEME}: training years {TRAIN_START[:4]}–{int(TRAIN_END[:4]) - 1}, validation {TRAIN_END[:4]}–{int(VALID_END[:4]) - 1}, "
         f"final test {VALID_END[:4]}–{newest[:4]} (sealed). {len(markets)} markets × up to {STOCKS} stocks, one-year windows.",
         "Same basis everywhere (pc/metrics.js): total return incl. dividends, 0.10% cost + 0.05% slippage per side, open positions at the last close.",
         "", *L1, "", "5    IDEAS (patterns only from cone trades that started before " + DEV_END + f": {n_pat:,} trades; plus the audit's ideas)"]
    for h in H:
        L.append(f"  {h['id']}: {json.dumps(h['change'])} – {h['why']}")
    for h, v in skipped:
        L.append(f"  (already tested as {v['id']} on {v['created'][:10]}: {v['decision']} – not re-tested)")
    if not H:
        L.append("  No new ideas this time – only the production rules are re-measured.")
    L += metrics_table(rows, ["production", *cands], {"validation"}, "7-8  VALIDATION YEARS 2015–2020 (average per one-year window)")
    L += metrics_table(rows, ["production"], {"training"}, "     TRAINING YEARS 2006–2014, production only (average per one-year window)")
    L += market_table(rows, markets)
    L += ["", f"9-11 DECISIONS ({tries} ideas tried on these validation years so far under scheme {SCHEME})"]
    acc = []
    for k, h in cands.items():
        decision, why, m = decisions[k]
        entry = {"id": k, "created": now(), "parent": pid, "scheme": SCHEME, "params": h["params"], "change": h["change"], "hypothesis": h["why"],
                 "dataset": dataset, "results": m, "decision": decision, "reason": why, "applied": False}
        reg["versions"].append(entry)
        L.append(f"  {k} {decision.upper():18} {json.dumps(h['change'])}: {why}. "
                 f"Training {m['train_gain'] if m['train_gain'] is not None else float('nan'):+.2f}, validation {m['valid_gain'] if m['valid_gain'] is not None else float('nan'):+.2f} pts/year "
                 f"(better in {(m['valid_better_share'] or 0) * 100:.0f}% of years; luck test {m['p_not_better'] * 100:.1f}%).")
        if decision == "confirmed":
            acc.append(entry)
    if final_rows:
        L += metrics_table(final_rows, ["production", *passed], {"final"}, f"     SEALED FINAL TEST {VALID_END[:4]}–{newest[:4]} (only the {len(passed)} candidate(s) that passed validation)")
    reg["history"].append({"time": now(), "production": pid, "scheme": SCHEME, "tested": list(cands), "passed_validation": passed, "confirmed": [a["id"] for a in acc]})
    reg["production"] = {"id": pid, "params": prod}
    REG.write_text(json.dumps(reg, indent=1))
    hold_beat = np.mean([r["hold"] > r["res"]["production"]["ret"] for r in rows if r.get("hold") is not None]) if rows else float("nan")
    L += ["", f"  Simply holding the same stocks beat the production rules in {hold_beat * 100:.0f}% of the training and validation years."]
    if acc:
        best = max(acc, key=lambda a: a["results"]["valid_gain"])
        L += [f"  WAITING FOR YOU: {best['id']} passed training, validation and the sealed final test. To use it, change RULES in pc/cone.js to",
              f"  {json.dumps(best['params'])}  – nothing was changed automatically."]
    else:
        L.append("  No candidate passed every test – production rules stay as they are.")
    L.append(f"  The validation years have been used by {reg['validation_uses']} cycles; the final test by {reg.get('final_uses', 0)}.")
    L += ["", "Every version, its parameters, dataset, results and the reason for the decision: moli-data/lab/rule_versions.json.",
          f"Finished in {time.time() - t0:.0f} s."]
    text = "\n".join(L) + "\n"
    write_text("learning_report.txt", text, to_records=True)
    print(text)


if __name__ == "__main__":
    import sys
    from common import single_instance
    if not single_instance("learning"):
        print("learning.py is already running (moli-data/lab/.learning.lock) – not starting a second copy.")
        sys.exit(4)
    main()
