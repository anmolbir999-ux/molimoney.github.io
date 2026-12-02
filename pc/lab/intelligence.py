"""Part C – ML intelligence for the Moli research lab. Research only: nothing here trades or changes the trader.

C1 regimes      – each market's index: trend (price vs 200-day average and its slope) × volatility (20-day, as a
                  percentile of its own past), plus unusual conditions (deep fall, extreme volatility, huge day).
C2 strategies   – the trader's own trades (live + training records) grouped by the regime on the entry day.
C3 ensemble     – walk-forward test of logistic / random forest / hist-GB / XGBoost and their average on "is the
                  stock higher 20 sessions later?". The ensemble is kept only if it beats the best single model AND
                  the base rate on the selection years and again on a final year it never influenced.
C4 drift        – PSI per feature (recent 60 days vs the year before) and a Page-Hinkley test on model errors.
C5 calibration  – predicted vs observed in 10 bins, Brier score, ECE; cone coverage from the trader's records.
C6 anomalies    – data problems in the price cache (duplicates, gaps, bad prices, extreme moves, volume spikes,
                  stale prices, symbols that stopped updating).

Writes moli-data/intelligence_report.txt (shown on the web page, Records → Intelligence) and moli-data/lab/*.
Run:  pc\\lab\\.venv\\Scripts\\python pc\\lab\\intelligence.py      (about 1–3 minutes on 4 CPU threads)
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import math
import os
import time
import warnings

import numpy as np

from common import DATA, FEATURES, LAB, compute, dataset, is_index, load_cache, now, write_text

THREADS = int(os.environ.get("MOLI_LAB_THREADS", "4"))
HORIZON = 20
GAP_DAYS = 35            # calendar days dropped between train and test: a 20-session label reaches ~28 days ahead
TRAIN_CAP, TEST_CAP = 300_000, 120_000
SEED = 7
INDEX_OF = {"india": "^NSEI", "usa": "^GSPC", "japan": "^N225", "uk": "^FTSE", "germany": "^GDAXI", "france": "^FCHI",
            "switzerland": "^SSMI", "hongkong": "^HSI", "china": "000001.SS", "korea": "^KS11", "australia": "^AXJO",
            "singapore": "^STI", "canada": "^GSPTSE", "brazil": "^BVSP"}
warnings.filterwarnings("ignore")


def pct(x, d=1):
    return "–" if x is None or not np.isfinite(x) else f"{x * 100:.{d}f}%"


def tstat(a):
    a = np.asarray(a, float)
    return float(a.mean() / (a.std(ddof=1) / math.sqrt(len(a)))) if len(a) > 2 and a.std(ddof=1) > 0 else float("nan")


# ═════════════════════════════════════════════════ C1 regimes ═══════════════════════════════════════════════════════
def regime_series(b: dict) -> dict:
    """Regime label for every day, using only data up to that day."""
    c = np.asarray(b["ac"], float)
    n = len(c)
    s200 = np.full(n, np.nan)
    if n >= 200:
        cs = np.cumsum(np.insert(c, 0, 0))
        s200[199:] = (cs[200:] - cs[:-200]) / 200
    slope = np.full(n, np.nan)
    slope[20:] = s200[20:] / s200[:-20] - 1
    lr = np.diff(np.log(c), prepend=np.log(c[0]))
    vol = np.full(n, np.nan)
    for i in range(20, n):
        vol[i] = lr[i - 19:i + 1].std() * math.sqrt(252)
    # volatility percentile against its own past only (expanding window, at least 1 year of history)
    vp = np.full(n, np.nan)
    hist = []
    for i in range(n):
        if np.isfinite(vol[i]):
            if len(hist) >= 250:
                vp[i] = np.searchsorted(np.sort(hist[-2520:]), vol[i]) / min(len(hist), 2520)
            hist.append(vol[i])
    trend = np.where(~np.isfinite(slope), "", np.where((c > s200) & (slope > 0), "up", np.where((c < s200) & (slope < 0), "down", "sideways")))
    vlab = np.where(~np.isfinite(vp), "", np.where(vp < 0.33, "calm", np.where(vp > 0.8, "stormy", "normal")))
    peak = np.maximum.accumulate(c)
    return {"d": np.asarray(b["d"]), "trend": trend, "vol": vlab, "vp": vp, "volatility": vol, "dd": c / peak - 1, "lr": lr, "c": c, "s200": s200}


def regime_on(rs: dict, date: str) -> str:
    i = int(np.searchsorted(rs["d"], date, side="right")) - 1
    if i < 0 or not rs["trend"][i] or not rs["vol"][i]:
        return ""
    return f"{rs['trend'][i]}/{rs['vol'][i]}"


def c1_regimes(cache):
    out, L = {}, ["C1  MARKET REGIMES TODAY (each market's index, only data up to the last close)", ""]
    L.append(f"  {'market':12} {'last close':10} {'trend':9} {'volatility':18} {'below 1-yr high':15} unusual")
    for m, sym in INDEX_OF.items():
        if sym not in cache:
            continue
        rs = regime_series(cache[sym])
        out[m] = rs
        i = len(rs["d"]) - 1
        unusual = []
        dd1y = rs["c"][i] / rs["c"][max(0, i - 251):i + 1].max() - 1
        if dd1y < -0.2:
            unusual.append("bear market (>20% below 1-yr high)")
        if np.isfinite(rs["vp"][i]) and rs["vp"][i] > 0.95:
            unusual.append("extreme volatility (top 5% of its history)")
        sd = rs["lr"][max(1, i - 250):i].std()
        if sd > 0 and abs(rs["lr"][i]) > 4 * sd:
            unusual.append(f"huge last day ({rs['lr'][i] * 100:+.1f}%)")
        vtxt = f"{rs['vol'][i] or '?'} ({pct(rs['volatility'][i], 0)}/yr)"
        L.append(f"  {m:12} {rs['d'][i]:10} {rs['trend'][i] or '?':9} {vtxt:18} {pct(dd1y):15} {'; '.join(unusual) or '-'}")
    # how each regime has behaved historically (index's next 20 sessions), pooled over all markets
    agg = {}
    for rs in out.values():
        c = rs["c"]
        for i in range(len(c) - HORIZON):
            k = f"{rs['trend'][i]}/{rs['vol'][i]}"
            if "/" in k and rs["trend"][i] and rs["vol"][i]:
                agg.setdefault(k, []).append(c[i + HORIZON] / c[i] - 1)
    L += ["", "  What each regime was followed by in the past (index, next 20 sessions, all markets pooled – days overlap,",
          "  so treat small differences as noise):", f"  {'regime':18} {'days':>7} {'avg next 20':>12} {'higher after 20':>16}"]
    for k in sorted(agg, key=lambda k: (k.split("/")[0], k)):
        a = np.array(agg[k])
        L.append(f"  {k:18} {len(a):7,} {pct(a.mean(), 2):>12} {pct((a > 0).mean()):>16}")
    L += ["  Trend: up = above a rising 200-day average, down = below a falling one, else sideways.",
          "  Volatility: calm = bottom third of its own history, stormy = top 20%."]
    return out, L


# ═════════════════════════════════════════════ C2 strategy by regime ════════════════════════════════════════════════
def read_tsv(name):
    p = DATA / name
    if not p.exists():
        return []
    with p.open(encoding="utf-8", errors="replace") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def c2_strategies(regimes):
    L = ["C2  THE TRADER'S OWN TRADES, BY MARKET REGIME ON THE ENTRY DAY", ""]
    rows = [(r, "live") for r in read_tsv("trades.txt")] + [(r, "training") for r in read_tsv("training_trades.txt")]
    groups, used = {}, 0
    for r, src in rows:
        rs = regimes.get(r.get("market"))
        try:
            ret = float(r["return_pct"]) / 100
        except (KeyError, TypeError, ValueError):
            continue
        if rs is None or not r.get("entry_date"):
            continue
        reg = regime_on(rs, r["entry_date"])
        if not reg:
            continue
        used += 1
        acct = r.get("account", "?")
        groups.setdefault((acct, reg), []).append(ret)
        groups.setdefault((acct, "ALL"), []).append(ret)
    if not used:
        return {}, L + ["  No trades in the records yet."]
    L.append(f"  {used:,} closed trades (training_trades.txt is a 10% sample). t = how sure the average is not luck (|t| > 2).")
    L.append(f"  {'account':8} {'regime':18} {'trades':>7} {'avg':>8} {'win':>7} {'t':>6}")
    res = {}
    for (acct, reg) in sorted(groups, key=lambda k: (k[0], k[1] != "ALL", k[1])):
        a = np.array(groups[(acct, reg)])
        if len(a) < 10:
            continue
        t = tstat(a)
        res[f"{acct}|{reg}"] = {"n": len(a), "avg": float(a.mean()), "win": float((a > 0).mean()), "t": t}
        flag = "" if len(a) < 30 else "  ← reliably losing" if t < -2 else ("  ← reliably winning" if t > 2 else "")
        L.append(f"  {acct:8} {reg:18} {len(a):7,} {pct(a.mean(), 2):>8} {pct((a > 0).mean()):>7} {t:6.1f}{flag}")
    L += ["  Reading it: a strategy that only wins in up/calm markets is riding the market, not predicting it.",
          "  Compare with C1's regime table: if trades in a regime earn less than the index did, holding was better."]
    return res, L


# ═════════════════════════════════════════════ C3 walk-forward ensemble ═════════════════════════════════════════════
def make_models():
    from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return {
        "logistic (baseline)": lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=300)),
        "random forest": lambda: RandomForestClassifier(n_estimators=120, max_depth=10, min_samples_leaf=200, n_jobs=THREADS, random_state=SEED),
        "hist gradient boosting": lambda: HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=500, random_state=SEED),
        "xgboost": "xgb",
    }


def fit_xgb(X, y, notes):
    import xgboost as xgb
    dev = compute().get("xgboost_device", "cpu")
    kw = dict(n_estimators=300, max_depth=5, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8, min_child_weight=50,
              tree_method="hist", n_jobs=THREADS, random_state=SEED, verbosity=0)
    try:
        return xgb.XGBClassifier(device=dev, **kw).fit(X, y)
    except Exception as e:  # GPU out of memory / driver error → CPU, and say so
        if dev != "cpu":
            notes.append(f"XGBoost on GPU failed ({str(e).splitlines()[0][:100]}) – used the CPU instead")
            return xgb.XGBClassifier(device="cpu", **kw).fit(X, y)
        raise


def scores(p, y, base):
    from sklearn.metrics import roc_auc_score
    p = np.clip(p, 1e-6, 1 - 1e-6)
    brier = float(np.mean((p - y) ** 2))
    brier_base = float(np.mean((base - y) ** 2))
    return {"auc": float(roc_auc_score(y, p)) if 0 < y.mean() < 1 else float("nan"), "acc": float(((p > 0.5) == y).mean()),
            "brier": brier, "skill": 1 - brier / brier_base if brier_base > 0 else float("nan"),
            "logloss": float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))}


def c3_ensemble(X, y, d, syms, rng, cache):
    notes = []
    from deep import SequenceModel
    seq = SequenceModel(cache, HORIZON, notes)
    years = sorted({s[:4] for s in d})
    # test years: the last four complete-label years (enough history before the first one)
    test_years = [yr for yr in years if (d < f"{yr}-01-01").sum() > 50_000][-4:]
    if len(test_years) < 2:
        return None, ["C3  ENSEMBLE: not enough history yet (need several years of cached prices)."], notes
    folds = []
    builders = make_models()
    for yr in test_years:
        start = dt.date(int(yr), 1, 1)
        cut = (start - dt.timedelta(days=GAP_DAYS)).isoformat()
        tr = np.where(d < cut)[0]
        te = np.where((d >= f"{yr}-01-01") & (d <= f"{yr}-12-31"))[0]
        if len(te) < 2000:
            continue
        tr = rng.choice(tr, min(TRAIN_CAP, len(tr)), replace=False)
        te = rng.choice(te, min(TEST_CAP, len(te)), replace=False)
        base = float(y[tr].mean())
        probs, t0 = {}, time.perf_counter()
        for name, mk in builders.items():
            m = fit_xgb(X[tr], y[tr], notes) if mk == "xgb" else mk().fit(X[tr], y[tr])
            probs[name] = m.predict_proba(X[te])[:, 1]
        if seq.ok:  # the GPU model: same rows, same cut-off, same test year
            probs["sequence net (GRU)"] = seq.probs(cut, yr, syms[te], d[te])
        models = [k for k in probs]
        probs["ENSEMBLE (average)"] = np.mean([probs[k] for k in models], axis=0)
        probs["base rate only"] = np.full(len(te), base)
        folds.append({"year": yr, "n_train": len(tr), "n_test": len(te), "base": base, "test_up": float(y[te].mean()),
                      "s": {k: scores(p, y[te], base) for k, p in probs.items()}, "probs": probs, "y": y[te], "d": d[te],
                      "secs": time.perf_counter() - t0})
    names = list(folds[0]["s"])
    sel, final = folds[:-1], folds[-1]

    def mean_of(fs, k, metric):
        return float(np.mean([f["s"][k][metric] for f in fs]))

    singles = [k for k in names if k not in ("ENSEMBLE (average)", "base rate only")]
    best_single = min(singles, key=lambda k: mean_of(sel, k, "brier"))
    ens = "ENSEMBLE (average)"
    keep = (mean_of(sel, ens, "brier") < mean_of(sel, best_single, "brier") and mean_of(sel, ens, "skill") > 0
            and final["s"][ens]["brier"] < final["s"][best_single]["brier"] and final["s"][ens]["skill"] > 0)
    chosen = ens if keep else best_single
    useful = final["s"][chosen]["skill"] > 0 and mean_of(sel, chosen, "skill") > 0
    L = ["C3  CAN MACHINE LEARNING PREDICT 'HIGHER IN 20 SESSIONS'?  (walk-forward, no peeking)", "",
         f"  Data: {len(X):,} stock-days, 10 features ({', '.join(FEATURES)})." + (f" Plus a GRU sequence network on the last 60 days, on the {seq.device.upper()} ({seq.secs:.0f} s)." if seq.ok else f" Sequence network (GPU): skipped – {seq.why}."),
         f"  Each test year is predicted by models trained only on data ending {GAP_DAYS} days before it. Fixed settings – nothing is tuned",
         f"  on the test years. Years {', '.join(f['year'] for f in sel)} choose the model; {final['year']} is a final check it never influenced.", "",
         f"  {'model':24} " + " ".join(f"{f['year']:>13}" for f in folds) + "   (Brier skill vs base rate · AUC)"]
    for k in names:
        L.append(f"  {k:24} " + " ".join(f"{f['s'][k]['skill'] * 100:+6.1f}%·{f['s'][k]['auc']:.3f}" for f in folds))
    L += ["  Brier skill > 0 = better than always saying the base rate; AUC 0.5 = no ranking ability.",
          f"  Share of stock-days that were higher 20 sessions later in each test year: " + ", ".join(f"{f['year']} {pct(f['test_up'], 0)}" for f in folds), "",
          f"  Best single model on the selection years: {best_single}.",
          f"  Ensemble kept: {'YES – it beat the best single model and the base rate on both the selection years and the final year' if keep else 'NO – it did not beat the best single model (and the base rate) on both the selection years and the final year'}.",
          f"  Verdict: {'some skill out of sample – still research only, nothing in the trader uses it' if useful else 'NO reliable skill out of sample – do not trade on these predictions'}."]
    reg = []
    try:
        reg = json.loads((LAB / "model_registry.json").read_text())
    except Exception:
        pass
    entry = {"version": len(reg) + 1, "time": now(), "target": f"higher after {HORIZON} sessions", "features": FEATURES,
             "rows": int(len(X)), "folds": [{"year": f["year"], "n_train": f["n_train"], "n_test": f["n_test"],
                                              "scores": f["s"]} for f in folds],
             "best_single": best_single, "ensemble_kept": bool(keep), "chosen": chosen, "useful": bool(useful),
             "deployed": False, "note": "research only – the trader never loads these models", "xgboost_device": compute().get("xgboost_device", "cpu")}
    reg.append(entry)
    (LAB / "model_registry.json").write_text(json.dumps(reg, indent=1, default=float))
    L.append(f"  Saved as model version {entry['version']} in moli-data/lab/model_registry.json (deployed: no).")
    return {"folds": folds, "chosen": chosen, "keep": keep, "final": final}, L, notes


# ═════════════════════════════════════════════════ C4 drift ═════════════════════════════════════════════════════════
def psi(ref, cur, bins=10):
    edges = np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)))
    if len(edges) < 3:
        return 0.0
    edges[0], edges[-1] = -np.inf, np.inf
    a = np.histogram(ref, edges)[0] / len(ref)
    b = np.histogram(cur, edges)[0] / len(cur)
    a, b = np.clip(a, 1e-4, None), np.clip(b, 1e-4, None)
    return float(np.sum((b - a) * np.log(b / a)))


def page_hinkley(x, delta=0.01, lam=2.0):
    """First index where the mean of x has risen (errors increasing), else None."""
    mean, cum, mn = 0.0, 0.0, 0.0
    for i, v in enumerate(x):
        mean += (v - mean) / (i + 1)
        cum += v - mean - delta
        mn = min(mn, cum)
        if cum - mn > lam:
            return i
    return None


def c4_drift(X, d, ens):
    L = ["C4  DRIFT – are today's markets unlike the data the models learned from?", ""]
    last = max(d)
    cur_from = (dt.date.fromisoformat(last) - dt.timedelta(days=60)).isoformat()
    ref_from = (dt.date.fromisoformat(cur_from) - dt.timedelta(days=365)).isoformat()
    cur, ref = X[d >= cur_from], X[(d >= ref_from) & (d < cur_from)]
    out = {}
    if len(cur) > 500 and len(ref) > 2000:
        L.append(f"  Population stability (PSI) of each feature: last 60 days ({cur_from} → {last}) vs the year before.")
        for j, f in enumerate(FEATURES):
            v = psi(ref[:, j], cur[:, j])
            out[f] = v
            L.append(f"  {f:14} {v:6.3f}  {'BIG shift' if v > 0.25 else 'some shift' if v > 0.1 else 'stable'}")
        big = [f for f, v in out.items() if v > 0.25]
        L.append(f"  → {'Markets now look different on: ' + ', '.join(big) + '. Models trained on the past may be less reliable now.' if big else 'No big shifts: recent markets look like the training data.'}")
    if ens:
        f = ens["final"]
        k = ens["chosen"]
        err = ((f["probs"][k] > 0.5) != f["y"]).astype(float)
        days = np.unique(f["d"])
        daily = np.array([err[f["d"] == x].mean() for x in days])
        hit = page_hinkley(daily)
        L.append(f"  Page-Hinkley test on the {k} model's daily error rate in {f['year']}: " +
                 (f"errors rose noticeably from about {days[hit]} – a sign the model went stale." if hit is not None else "no lasting rise in errors."))
        L.append("  (Stocks move together, so one day's errors are not independent – this is an early-warning light, not proof.)")
    return out, L


# ═════════════════════════════════════════════════ C5 calibration ═══════════════════════════════════════════════════
def c5_calibration(ens, regimes):
    L = ["C5  CALIBRATION – when a model says 60%, does it happen about 60% of the time?", ""]
    out = {}
    if ens:
        f = ens["final"]
        for k in dict.fromkeys((ens["chosen"], "logistic (baseline)")):
            p, y = f["probs"][k], f["y"]
            edges = np.quantile(p, np.linspace(0, 1, 11))
            idx = np.clip(np.searchsorted(edges, p, side="right") - 1, 0, 9)
            rows, ece = [], 0.0
            for b in range(10):
                m = idx == b
                if m.sum():
                    rows.append((p[m].mean(), y[m].mean(), int(m.sum())))
                    ece += m.mean() * abs(p[m].mean() - y[m].mean())
            out[k] = {"ece": ece, "brier": float(np.mean((p - y) ** 2)), "bins": rows}
            L.append(f"  {k} on {f['year']} (10 equal-size groups): Brier {out[k]['brier']:.4f} · ECE {ece * 100:.1f} points")
            L.append("    said   happened   stock-days")
            for a, b_, n in rows:
                L.append(f"    {a * 100:4.0f}%   {b_ * 100:6.0f}%   {n:9,}")
        L.append("  ECE = average gap between what was said and what happened. A narrow range of 'said' values means the model")
        L.append("  can barely tell stocks apart – that is the honest answer, not a confidence figure to trade on.")
    tp = read_tsv("training_predictions.txt") + read_tsv("prediction_results.txt")
    inside = [r for r in tp if r.get("inside_cone_at_10") in ("0", "1")]
    if inside:
        a = np.array([r["inside_cone_at_10"] == "1" for r in inside], float)
        L += ["", f"  The trader's price cone (made for ~90% of prices to stay inside after 10 sessions): {pct(a.mean())} stayed inside ({len(a):,} predictions)."]
        by = {}
        for r in inside:
            rs = regimes.get(r.get("market"))
            reg = regime_on(rs, r.get("date", "")) if rs else ""
            if reg:
                by.setdefault(reg, []).append(r["inside_cone_at_10"] == "1")
        for reg in sorted(by):
            if len(by[reg]) >= 50:
                L.append(f"    {reg:18} {pct(np.mean(by[reg])):>7} inside ({len(by[reg]):,})")
        out["cone_inside"] = float(a.mean())
        buys = [r for r in tp if r.get("call") == "buy" and r.get("ret_20_pct") not in (None, "")]
        alls = [r for r in tp if r.get("ret_20_pct") not in (None, "")]
        if len(buys) > 30:
            hb = np.mean([float(r["ret_20_pct"]) > 0 for r in buys])
            ha = np.mean([float(r["ret_20_pct"]) > 0 for r in alls])
            L.append(f"  Buy calls higher after 20 sessions: {pct(hb)} vs {pct(ha)} for every prediction (the base rate) – "
                     f"{'an edge' if hb - ha > 0.02 else 'no real edge'}.")
    return out, L


# ═════════════════════════════════════════════════ C6 anomalies ═════════════════════════════════════════════════════
def c6_anomalies(cache):
    L = ["C6  DATA PROBLEMS IN THE PRICE CACHE", ""]
    newest = max(b["d"][-1] for b in cache.values())
    per = {}
    for sym, b in cache.items():
        d = list(b["d"])
        c = np.asarray(b["c"], float)
        ac = np.asarray(b["ac"], float)
        v = np.asarray(b.get("v") or [0] * len(c), float)
        issues = []
        if len(set(d)) != len(d):
            issues.append(f"{len(d) - len(set(d))} duplicate dates")
        if any(d[i] >= d[i + 1] for i in range(len(d) - 1)):
            issues.append("dates out of order")
        if (c <= 0).any() or not np.isfinite(c).all():
            issues.append(f"{int((c <= 0).sum() + (~np.isfinite(c)).sum())} zero/negative/missing prices")
        dd = np.array([np.datetime64(x) for x in d])
        gaps = np.diff(dd).astype(int)
        big = np.where(gaps > 14)[0]  # holidays (Golden Week, Lunar New Year) can close a market for ~10 days
        if len(big):
            g = int(big[np.argmax(gaps[big])])
            issues.append(f"{len(big)} gaps over 2 weeks (longest {gaps[g]} days after {d[g]})")
        with np.errstate(divide="ignore", invalid="ignore"):
            r = np.diff(np.log(np.where(ac > 0, ac, np.nan)))
        ticks = []  # a huge move that is mostly undone the next day = likely a bad price, not a real crash
        for i in range(250, len(r) - 1):
            sd = np.nanstd(r[i - 250:i])
            if sd > 0 and abs(r[i]) > 8 * sd and r[i] * r[i + 1] < 0 and abs(r[i + 1]) > 0.8 * abs(r[i]):
                ticks.append(f"{d[i + 1]} {r[i] * 100:+.0f}% then {r[i + 1] * 100:+.0f}%")
        jumps = [i for i in range(len(r)) if np.isfinite(r[i]) and abs(r[i]) > 0.4]  # >±40% in a day: unadjusted split?
        if ticks:
            issues.append(f"{len(ticks)} suspicious ticks (e.g. {', '.join(ticks[-2:])})")
        if jumps:
            issues.append(f"{len(jumps)} one-day moves over 40% (e.g. {d[jumps[-1] + 1]}) – check for an unadjusted split")
        if v.sum() > 0:
            va = np.convolve(v, np.ones(20) / 20, "full")[:len(v)]
            zero = int((v[-60:] == 0).sum())
            if zero > 30 and not is_index(sym):
                issues.append(f"no volume on {zero} of the last 60 days")
        run, longest = 1, 1
        for i in range(1, len(c)):
            run = run + 1 if c[i] == c[i - 1] else 1
            longest = max(longest, run)
        if longest >= 10:
            issues.append(f"price unchanged for {longest} sessions in a row (stale data?)")
        if (np.datetime64(newest) - dd[-1]).astype(int) > 7:
            issues.append(f"stopped updating on {d[-1]} (newest data elsewhere: {newest})")
        if issues:
            per[sym] = issues
    L.append(f"  Checked {len(cache)} symbols. {len(per)} have something worth a look:" if per else f"  Checked {len(cache)} symbols: no problems found.")
    for sym in sorted(per, key=lambda s: -len(per[s]))[:25]:
        L.append(f"  {sym:14} " + "; ".join(per[sym]))
    if len(per) > 25:
        L.append(f"  … and {len(per) - 25} more (full list in moli-data/lab/anomalies.json)")
    L.append("  Real crashes are not flagged: only moves undone the next day, 40%+ jumps, long gaps, frozen prices and missing data.")
    (LAB / "anomalies.json").write_text(json.dumps(per, indent=1))
    return per, L


# ═════════════════════════════════════════════════════ main ═════════════════════════════════════════════════════════
def main():
    t0 = time.time()
    rng = np.random.default_rng(SEED)
    cache = load_cache()
    if not cache:
        write_text("intelligence_report.txt", "No price cache yet – let the PC trainer run first.\n", to_records=True)
        print("No price cache yet.")
        return
    regimes, L1 = c1_regimes(cache)
    _, L2 = c2_strategies(regimes)
    X, y, d, syms = dataset(cache, HORIZON)
    lab = np.isfinite(y)
    ens, L3, notes = c3_ensemble(X[lab], y[lab].astype(int), d[lab], syms[lab], rng, cache)
    drift, L4 = c4_drift(X, d, ens)
    cal, L5 = c5_calibration(ens, regimes)
    anomalies, L6 = c6_anomalies(cache)
    stocks = sum(1 for s in cache if not is_index(s))
    head = [f"MOLI INTELLIGENCE REPORT – {now()}  (research only: nothing here places trades or changes the trader)", "",
            f"Data: {stocks} stocks + {len(cache) - stocks} indices/FX/gold from the trader's price cache. Compute: XGBoost on "
            f"{compute().get('xgboost_device', 'cpu').upper()} ({compute().get('reason', '')}), {THREADS} CPU threads.",
            "Caution: the stock list is TODAY's largest companies, so the past looks better than it was (survivorship bias).",
            *notes]
    body = []
    for part in (L1, L2, L3, L4, L5, L6):
        body += ["", "─" * 110, *part]
    body += ["", f"Finished in {time.time() - t0:.0f} s."]
    text = "\n".join(head + body) + "\n"
    write_text("intelligence_report.txt", text, to_records=True)
    summary = {"time": now(), "seconds": round(time.time() - t0), "regimes_today": {m: {"regime": regime_on(rs, rs["d"][-1]), "date": str(rs["d"][-1]), "vol_pct": float(rs["volatility"][-1]),
                                 "below_1y_high": float(rs["c"][-1] / rs["c"][-252:].max() - 1)} for m, rs in regimes.items()},
               "drift_psi": drift, "anomaly_symbols": len(anomalies),
               "model": None if not ens else {"chosen": ens["chosen"], "ensemble_kept": ens["keep"],
                                              "final_year": ens["final"]["year"], "final_scores": ens["final"]["s"][ens["chosen"]]},
               "calibration": {k: {"ece": v["ece"], "brier": v["brier"], "bins": [[float(a), float(b), n] for a, b, n in v["bins"]]} for k, v in cal.items() if isinstance(v, dict)},
               "cone_inside": cal.get("cone_inside")}
    (LAB / "intelligence.json").write_text(json.dumps(summary, indent=1, default=float))
    print(text)


if __name__ == "__main__":
    import sys
    from common import single_instance
    if not single_instance("intelligence"):
        print("intelligence.py is already running (moli-data/lab/.intelligence.lock) – not starting a second copy.")
        sys.exit(4)
    main()
