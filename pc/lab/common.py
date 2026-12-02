"""Shared helpers for the Moli research lab: paths, the price cache written by the PC trainer, features, compute device.

Everything here is read-only towards the trading program: the lab reads moli-data/cache and the .txt records, and writes
only into moli-data/lab/ (plus *_report.txt files in moli-data/ so they appear on the web page and in the bundle).
"""
from __future__ import annotations

import datetime as _dt
import gzip
import json
import os
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("MOLI_DATA") or HERE.parent.parent / "moli-data")
LAB = DATA / "lab"
CACHE = DATA / "cache"
LAB.mkdir(parents=True, exist_ok=True)


def now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def write_text(name: str, text: str, to_records: bool = False) -> Path:
    """Write a report into moli-data/lab/ (and a copy into moli-data/ so the web page and bundle show it)."""
    p = LAB / name
    p.write_text(text, encoding="utf-8")
    if to_records:
        (DATA / name).write_text(text, encoding="utf-8")
    return p


# ── one copy at a time (the trader may start a lab script while you run one by hand) ────────────────────────────────
def single_instance(name: str, max_hours: float = 3.0) -> bool:
    """Take moli-data/lab/.<name>.lock; False if another copy holds a fresh one (older than max_hours = crashed, take it)."""
    import atexit
    import time as _t
    lock = LAB / f".{name}.lock"
    try:
        if _t.time() - lock.stat().st_mtime < max_hours * 3600:
            return False
    except FileNotFoundError:
        pass
    lock.write_text(str(os.getpid()))
    atexit.register(lambda: lock.unlink(missing_ok=True))
    return True


# ── compute device (decided by gpu_bench.py, CPU unless the GPU was measurably faster) ─────────────────────────────
def compute() -> dict:
    try:
        return json.loads((LAB / "compute.json").read_text())
    except Exception:  # never benchmarked, or unreadable: CPU
        return {"xgboost_device": "cpu", "torch_device": "cpu", "reason": "no benchmark yet – CPU"}


def xgb_device() -> str:
    return compute().get("xgboost_device", "cpu")


# ── price cache (written by pc/moli-pc.js: <symbol>.json.gz = {bars: {d,o,h,l,c,v,ac}, divs, splits}) ──────────────
def load_cache(limit: int | None = None) -> dict[str, dict]:
    out = {}
    files = sorted(CACHE.glob("*.json.gz"))
    for f in files[: limit or len(files)]:
        try:
            j = json.loads(gzip.decompress(f.read_bytes()))
            b = j.get("bars", j)
            if len(b.get("d", [])) > 300:
                out[f.name[:-8]] = b  # file name = symbol with characters like '&' or '=' turned into '_'
        except Exception:
            continue  # a half-written or foreign file: skip it
    return out


def is_index(sym: str) -> bool:
    """Indices (^NSEI…, Shanghai 000001.SS), exchange rates (INR_X…) and gold (GC_F) – not stocks."""
    return sym.startswith("^") or sym == "000001.SS" or sym.endswith(("_X", "_F"))


FEATURES = ["ret5", "ret20", "ret60", "vs_sma20", "vs_sma50", "vs_sma200", "sma50_slope", "rsi14", "vol20", "volume_ratio"]


def _sma(a: np.ndarray, n: int) -> np.ndarray:
    out = np.full(a.shape, np.nan)
    if len(a) >= n:
        c = np.cumsum(np.insert(a, 0, 0.0))
        out[n - 1:] = (c[n:] - c[:-n]) / n
    return out


def _rsi(c: np.ndarray, n: int = 14) -> np.ndarray:
    d = np.diff(c, prepend=c[0])
    up, dn = np.clip(d, 0, None), np.clip(-d, 0, None)
    au, ad = np.full(c.shape, np.nan), np.full(c.shape, np.nan)
    if len(c) > n:
        au[n], ad[n] = up[1:n + 1].mean(), dn[1:n + 1].mean()
        for i in range(n + 1, len(c)):
            au[i] = (au[i - 1] * (n - 1) + up[i]) / n
            ad[i] = (ad[i - 1] * (n - 1) + dn[i]) / n
    with np.errstate(divide="ignore", invalid="ignore"):
        return 100 - 100 / (1 + au / np.where(ad == 0, np.nan, ad))


def features(b: dict, horizon: int = 20):
    """Causal features for every day (only data up to that day) and the label: higher `horizon` sessions later?"""
    c = np.asarray(b["ac"], float)
    v = np.asarray(b.get("v") or [0] * len(c), float)
    n = len(c)
    s20, s50, s200 = _sma(c, 20), _sma(c, 50), _sma(c, 200)
    lr = np.diff(np.log(c), prepend=np.log(c[0]))
    vol = np.sqrt(np.maximum(_sma(lr * lr, 20) - _sma(lr, 20) ** 2, 0))
    va = _sma(v, 20)

    def lag(a, k):
        out = np.full(n, np.nan)
        out[k:] = a[:-k]
        return out

    with np.errstate(divide="ignore", invalid="ignore"):
        X = np.column_stack([
            c / lag(c, 5) - 1, c / lag(c, 20) - 1, c / lag(c, 60) - 1,
            c / s20 - 1, c / s50 - 1, c / s200 - 1, s50 / lag(s50, 20) - 1,
            (_rsi(c) - 50) / 50, vol, np.where(va > 0, v / va, np.nan),
        ])
    y = np.full(n, np.nan)
    y[: n - horizon] = (c[horizon:] > c[:-horizon]).astype(float)
    dates = np.asarray(b["d"])
    ok = np.isfinite(X).all(axis=1)
    return X, y, dates, ok


def dataset(cache: dict[str, dict], horizon: int = 20, stocks_only: bool = True):
    """Pool every stock's (features, label, date, symbol) rows; rows without a known future are kept with y = nan."""
    Xs, ys, ds, ss = [], [], [], []
    for sym, b in cache.items():
        if stocks_only and is_index(sym):
            continue
        X, y, d, ok = features(b, horizon)
        Xs.append(X[ok]); ys.append(y[ok]); ds.append(d[ok]); ss.append(np.full(ok.sum(), sym))
    if not Xs:
        return np.zeros((0, len(FEATURES))), np.zeros(0), np.zeros(0, dtype="<U10"), np.zeros(0, dtype="<U16")
    return np.vstack(Xs), np.concatenate(ys), np.concatenate(ds), np.concatenate(ss)
