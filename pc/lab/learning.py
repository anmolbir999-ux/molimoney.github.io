"""Part D – the self-learning cycle for the cone account's rules. Research only: it never changes the trader by itself.

 1  collect   the trader's paper trades and mistakes (live + training records)
 2-4 mistakes  categorise them and find recurring patterns
 5  hypotheses turn each pattern into a concrete rule change ("skip buys in down/stormy markets", …)
 6  versions  give every change a version ID, parameters, date and dataset reference
 7-8 test     run production and every candidate on the SAME past windows (rule-lab.js, no look-ahead):
              development windows (before 2019) and unseen windows (2019 onwards)
 9-10 decide  accept a candidate only if it beats production on development AND unseen windows, in most unseen
              windows, without a deeper fall. Patterns are mined ONLY from trades that started before 2019, so the unseen
              windows never helped to create the idea they test.
 11 record    every decision and reason in moli-data/lab/rule_versions.json + learning_report.txt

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

DEV_END = "2019-01-01"          # patterns come only from trades before this; windows after it are "unseen"
WINDOW = 500                    # sessions per test window (~2 years)
MARKETS = os.environ.get("MOLI_LEARN_MARKETS", "india,usa,japan,germany").split(",")
STOCKS = int(os.environ.get("MOLI_LEARN_STOCKS", "10"))
ACCEPT_GAIN = 1.0               # unseen windows: at least +1 percentage point per window on average…
ACCEPT_SHARE = 0.6              # …better in at least 60% of the unseen windows…
ACCEPT_DD = 2.0                 # …and the worst fall not deeper by more than 2 points
REG = LAB / "rule_versions.json"
NODE = shutil.which("node")


def node_json(code: str):
    return json.loads(subprocess.run([NODE, "-e", code], capture_output=True, text=True, cwd=HERE, check=True).stdout)


def production_rules() -> dict:
    return node_json("const s=require('fs').readFileSync('../moli-pc.js','utf8');const m=s.match(/const RULES = (\\{[^}]*\\})/);"
                     "console.log(JSON.stringify(eval('('+m[1]+')')))")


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
    if len(H) < 2:  # nothing stood out: still test one exploratory change so the cycle learns something
        add({"holdMax": int(prod.get("holdMax", 40) * 1.5)}, "exploratory (no clear pattern): hold longer – every past test found holding beat trading")
    return H[:6]


# ─────────────────────────────────────────── 7–10 test and decide ───────────────────────────────────────────────────
def windows_for(cache, markets):
    """Fixed windows per market (same every cycle, so cached predictions are reused): 2 development, 2 unseen."""
    W = []
    for m in markets:
        idx = cache.get(INDEX_OF[m["id"]])
        if not idx:
            continue
        d = [x for x in idx["d"] if x >= "2006-01-01"]
        dev = [x for x in d if x < DEV_END]
        new = [x for x in d if x >= DEV_END]
        if len(dev) > 2 * WINDOW + 300:
            W += [{"market": m["id"], "from": dev[i], "to": dev[i + WINDOW], "set": "development"} for i in (300, len(dev) - WINDOW - 1)]
        if len(new) > WINDOW + 50:
            W += [{"market": m["id"], "from": new[i], "to": new[i + WINDOW], "set": "unseen"} for i in (0, len(new) - WINDOW - 1)]
    return W


def decide(cid, rows):
    def diffs(setname, key="ret"):
        return np.array([r["res"][cid][key] - r["res"]["production"][key] for r in rows if r["set"] == setname], float)
    dev, new, dd = diffs("development"), diffs("unseen"), diffs("unseen", "maxDd")
    m = {"dev_gain": float(dev.mean()) if len(dev) else None, "unseen_gain": float(new.mean()) if len(new) else None,
         "unseen_better_share": float((new > 0).mean()) if len(new) else None, "unseen_dd_change": float(dd.mean()) if len(dd) else None,
         "windows": len(rows)}
    if not len(new) or not len(dev):
        return "rejected", "not enough windows to test", m
    if m["dev_gain"] <= 0:
        return "rejected", f"worse on development windows ({m['dev_gain']:+.2f} pts per window)", m
    if m["unseen_gain"] < ACCEPT_GAIN:
        return "rejected", f"not enough better on unseen windows ({m['unseen_gain']:+.2f} pts per window, needs +{ACCEPT_GAIN})", m
    if m["unseen_better_share"] < ACCEPT_SHARE:
        return "rejected", f"better in only {m['unseen_better_share'] * 100:.0f}% of unseen windows (needs {ACCEPT_SHARE * 100:.0f}%)", m
    if m["unseen_dd_change"] < -ACCEPT_DD:
        return "rejected", f"deeper falls on unseen windows ({m['unseen_dd_change']:+.1f} pts)", m
    return "accepted", "better on development and unseen windows, in most windows, without deeper falls", m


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
               for m in all_m if m["id"] in MARKETS]
    markets = [m for m in markets if len(m["stocks"]) >= 5 and m["index"] in cache]
    W = windows_for(cache, markets)
    seq = len(reg["versions"])
    done = {vid(v["params"]): v for v in reg["versions"] if v.get("parent") == pid}
    skipped = [(h, done[vid(h["params"])]) for h in H if vid(h["params"]) in done]
    H = [h for h in H if vid(h["params"]) not in done]  # never re-test an idea on the same unseen windows
    cands = {}
    for h in H:
        seq += 1
        h["id"] = f"R{seq:03d}"
        cands[h["id"]] = h
    reg_dates = {m: {d: regime_on(rs, d) for d in rs["d"][-6000:]} for m, rs in regimes.items()}
    job = {"cacheDir": str(CACHE), "predDir": str(LAB / "pred-cache"), "markets": markets, "windows": W, "regimes": reg_dates,
           "versions": {"production": prod, **{k: v["params"] for k, v in cands.items()}}}
    (LAB / "learning_job.json").write_text(json.dumps(job))
    out = LAB / "learning_result.json"
    p = subprocess.Popen([NODE, str(HERE / "rule-lab.js"), str(LAB / "learning_job.json"), str(out)], cwd=HERE, stderr=subprocess.PIPE, text=True)
    try:
        os.setpriority(os.PRIO_PROCESS, p.pid, 19)
    except (AttributeError, OSError):
        pass  # Windows: setup/auto-run already starts the lab at low priority
    _, err = p.communicate()
    if p.returncode != 0:
        write_text("learning_report.txt", f"The rule test failed:\n{err[-2000:]}\n", to_records=True)
        return
    rows = json.loads(out.read_text())["windows"]
    reg["unseen_uses"] = reg.get("unseen_uses", 0) + 1
    newest = max(b["d"][-1] for b in cache.values())
    dataset = {"cache_newest_date": newest, "markets": [m["id"] for m in markets], "stocks_per_market": STOCKS,
               "windows": [{k: w[k] for k in ("market", "set", "from", "to")} for w in W], "pattern_trades_before": DEV_END, "pattern_trades": n_pat}
    L = [f"MOLI LEARNING REPORT – {now()}  (research only: accepted changes are NOT applied automatically)", "",
         f"Production rules {pid}: {json.dumps(prod)}", *[""] , *L1, "",
         "5    IDEAS FROM THE PATTERNS (only from cone trades that started before " + DEV_END + f": {n_pat:,} trades)"]
    for h in H:
        L.append(f"  {h['id']}: {json.dumps(h['change'])} – {h['why']}")
    for h, v in skipped:
        L.append(f"  (already tested as {v['id']} on {v['created'][:10]}: {v['decision']} – not re-tested, so the unseen windows stay unseen)")
    if not H:
        L.append("  No new ideas this time – only the production rules are re-measured.")
    L += ["", f"7-8  TEST: the same {len(W)} past windows of ~2 years for every version ({', '.join(m['id'] for m in markets)}, {STOCKS} stocks each)",
          f"  {'window':36} {'hold':>7} {'production':>11} " + " ".join(f"{k:>8}" for k in cands)]
    for r in rows:
        L.append(f"  {r['market'] + ' ' + r['set'][:3] + ' ' + r['from'] + '→' + r['to']:36} {r['hold']:6.1f}% {r['res']['production']['ret']:10.1f}% "
                 + " ".join(f"{r['res'][k]['ret']:7.1f}%" for k in cands))
    L += ["", "9-11 DECISIONS (accept only if better on development AND unseen windows, in most unseen windows, no deeper falls)"]
    acc = []
    for k, h in cands.items():
        decision, why, m = decide(k, rows)
        entry = {"id": k, "created": now(), "parent": pid, "params": h["params"], "change": h["change"], "hypothesis": h["why"],
                 "dataset": dataset, "results": m, "decision": decision, "reason": why, "applied": False}
        reg["versions"].append(entry)
        L.append(f"  {k} {decision.upper():9} {json.dumps(h['change'])}: {why}. Development {m['dev_gain']:+.2f}, unseen {m['unseen_gain']:+.2f} pts/window.")
        if decision == "accepted":
            acc.append(entry)
    reg["history"].append({"time": now(), "production": pid, "tested": list(cands), "accepted": [a["id"] for a in acc]})
    reg["production"] = {"id": pid, "params": prod}
    REG.write_text(json.dumps(reg, indent=1))
    # Part E: full metrics on the UNSEEN windows (averaged per window)
    def avg(v, k):
        a = [r["res"][v].get(k) for r in rows if r["set"] == "unseen" and r["res"][v].get(k) is not None]
        return float(np.mean(a)) if a else float("nan")
    L += ["", "VALIDATION METRICS on the unseen windows (average per ~2-year window; costs 0.10% + 0.05% slippage per side included)",
          f"  {'version':12} {'return':>8} {'max fall':>9} {'Sharpe':>7} {'Sortino':>8} {'win':>6} {'profit f.':>9} {'exp./trade':>10} {'recovery':>9} {'costs':>7} {'trades':>7}"]
    for v in ["production", *cands]:
        L.append(f"  {v:12} {avg(v, 'ret'):7.1f}% {avg(v, 'maxDd'):8.1f}% {avg(v, 'sharpe'):7.2f} {avg(v, 'sortino'):8.2f} {avg(v, 'win'):5.0f}% "
                 f"{avg(v, 'profitFactor'):9.2f} {avg(v, 'avgTrade'):9.2f}% {avg(v, 'recovery'):9.2f} {avg(v, 'costsPct'):6.2f}% {avg(v, 'trades'):7.0f}")
    hold_u = [r["hold"] for r in rows if r["set"] == "unseen"]
    L.append(f"  {'just hold':12} {np.mean(hold_u) if hold_u else float('nan'):7.1f}%   (same stocks, bought at the start of each window)")
    hold_beat = np.mean([r["hold"] > r["res"]["production"]["ret"] for r in rows]) if rows else float("nan")
    L += ["", f"  Simply holding the same stocks beat the production rules in {hold_beat * 100:.0f}% of the windows."]
    if acc:
        best = max(acc, key=lambda a: a["results"]["unseen_gain"])
        L += [f"  WAITING FOR YOU: {best['id']} passed every test. To use it, set RULES in pc/moli-pc.js to {json.dumps(best['params'])}",
              "  (new switches like skipRegimes need a small code change – ask Claude). Nothing was changed automatically."]
    else:
        L.append("  No candidate passed – production rules stay as they are.")
    if reg["unseen_uses"] > 20:
        L.append(f"  Caution: the unseen windows have now been used {reg['unseen_uses']} times – after many cycles they are no longer truly unseen.")
    L += ["", f"Every version, its parameters, dataset, results and the reason it was accepted or rejected: moli-data/lab/rule_versions.json.",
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
