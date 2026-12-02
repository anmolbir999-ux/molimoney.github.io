"""Part F – CPU vs GPU benchmark on the project's own work, and the decision which device the lab uses.

Workload: the Part C prediction dataset (10 causal features per stock per day from the price cache, label = higher
20 sessions later), at three sizes. XGBoost (hist) on CPU vs `device="cuda"`; a small PyTorch network too if torch is
installed. The GPU is chosen when it works and is at least 0.8× as fast as the CPU at the largest size: even at equal
speed, work done on the graphics card leaves the CPU free for your own programs. Otherwise the CPU (always the fallback). Result: moli-data/lab/gpu_benchmark.txt and compute.json.
"""
from __future__ import annotations

import json
import os
import time

import numpy as np

from common import LAB, dataset, load_cache, now, write_text

SPEEDUP_NEEDED = 0.8  # the GPU is used if it is not much slower than the CPU: work on the GPU leaves the CPU free for you
THREADS = int(os.environ.get("MOLI_LAB_THREADS", "4"))  # leave CPU for the trader, the browser and your other work


def time_xgb(X, y, device: str) -> float:
    import xgboost as xgb
    m = xgb.XGBClassifier(n_estimators=300, max_depth=6, learning_rate=0.1, tree_method="hist", device=device, n_jobs=THREADS, verbosity=0)
    t = time.perf_counter()
    m.fit(X, y)
    m.predict_proba(X[:20000])
    return time.perf_counter() - t


def time_torch(X, y, device: str) -> float:
    """One training pass of the lab's GRU sequence model (deep.py) – the workload the GPU is meant for."""
    import torch
    from deep import SEQ, _net
    torch.set_num_threads(THREADS)
    n = min(len(X), 200_000 if device == "cuda" else 50_000)
    S = np.random.default_rng(2).standard_normal((n, SEQ)).astype("float32")
    net = _net(X.shape[1]).to(device)
    opt = torch.optim.Adam(net.parameters(), 2e-3)
    loss = torch.nn.BCEWithLogitsLoss()
    Xt, yt = X[:n].astype("float32"), y[:n].astype("float32")
    t = time.perf_counter()
    for i in range(0, n, 2048):
        opt.zero_grad()
        loss(net(torch.from_numpy(S[i:i + 2048]).to(device), torch.from_numpy(np.nan_to_num(Xt[i:i + 2048])).to(device)),
             torch.from_numpy(yt[i:i + 2048]).to(device)).backward()
        opt.step()
    if device == "cuda":
        torch.cuda.synchronize()
    return (time.perf_counter() - t) / n * 100_000  # seconds per 100,000 sequences


def main() -> dict:
    check = {}
    try:
        check = json.loads((LAB / "gpu_check.json").read_text())
    except Exception:
        pass
    X, y, _, _ = dataset(load_cache())
    keep = np.isfinite(y)
    X, y = X[keep].astype("float32"), y[keep].astype("int32")
    if len(X) < 5000:
        msg = f"Not enough cached price data yet ({len(X)} rows) – let the PC trainer run a few training jobs first."
        write_text("gpu_benchmark.txt", msg + "\n")
        print(msg)
        return {}
    rng = np.random.default_rng(1)
    sizes = sorted({min(len(X), s) for s in (50_000, 200_000, len(X))})
    rows, res = [], {"time": now(), "rows_available": int(len(X)), "xgboost": {}, "torch": {}}
    xgb_gpu = (check.get("xgboost") or {}).get("gpu_ok", False)
    torch_gpu = (check.get("torch") or {}).get("gpu_ok", False)
    for n in sizes:
        idx = rng.choice(len(X), n, replace=False)
        cpu = time_xgb(X[idx], y[idx], "cpu")
        gpu = None
        if xgb_gpu:
            try:
                gpu = time_xgb(X[idx], y[idx], "cuda")
            except Exception as e:  # out of VRAM or driver error: CPU fallback, and say so
                rows.append(f"  XGBoost on GPU failed at {n:,} rows: {str(e).splitlines()[0][:160]}")
        res["xgboost"][n] = {"cpu_s": round(cpu, 2), "gpu_s": round(gpu, 2) if gpu else None}
        rows.append(f"  XGBoost, {n:>9,} rows: CPU {cpu:6.1f}s · GPU " + (f"{gpu:6.1f}s ({cpu / gpu:.1f}× faster)" if gpu else "not available"))
    if torch_gpu or (check.get("torch") or {}).get("installed"):
        try:
            tc = time_torch(X, y, "cpu")
            tg = None
            if torch_gpu:
                try:
                    tg = time_torch(X, y, "cuda")
                except Exception as e:
                    rows.append(f"  GRU on GPU failed: {str(e).splitlines()[0][:160]}")
            res["torch"][sizes[-1]] = {"cpu_s": round(tc, 2), "gpu_s": round(tg, 2) if tg else None}
            rows.append(f"  GRU sequence net, per 100,000 sequences: CPU {tc:6.1f}s · GPU " + (f"{tg:6.1f}s ({tc / tg:.1f}× faster)" if tg else "not available"))
        except Exception as e:
            rows.append(f"  PyTorch test failed: {str(e).splitlines()[0][:160]}")
    big = res["xgboost"][sizes[-1]]
    use_xgb_gpu = bool(big["gpu_s"]) and big["cpu_s"] / big["gpu_s"] >= SPEEDUP_NEEDED
    tb = res["torch"].get(sizes[-1]) or {}
    use_torch_gpu = bool(tb.get("gpu_s")) and tb["cpu_s"] / tb["gpu_s"] >= SPEEDUP_NEEDED
    comp = {"xgboost_device": "cuda" if use_xgb_gpu else "cpu", "torch_device": "cuda" if use_torch_gpu else "cpu", "decided": now(),
            "reason": (f"GPU runs at {big['cpu_s'] / big['gpu_s']:.1f}× the CPU speed at {sizes[-1]:,} rows – used, it leaves the CPU free" if use_xgb_gpu else
                       "CPU: " + ("no working GPU" if not big["gpu_s"] else f"the GPU was much slower ({big['cpu_s'] / big['gpu_s']:.1f}× the CPU speed)")),
            "threads": THREADS}
    (LAB / "compute.json").write_text(json.dumps(comp, indent=1))
    (LAB / "gpu_benchmark.json").write_text(json.dumps(res, indent=1))
    L = [f"CPU vs GPU BENCHMARK – {res['time']} – this project's own prediction dataset ({len(X):,} rows)", *rows, "",
         f"Decision: XGBoost on {comp['xgboost_device'].upper()}, PyTorch on {comp['torch_device'].upper()} – {comp['reason']}.",
         "The GPU is used whenever it is at least 0.8× as fast – that frees your CPU. If the GPU errors or runs out of memory, the lab switches to the CPU on its own.",
         f"CPU threads used by the lab: {THREADS} (MOLI_LAB_THREADS) – the trading program and your other work keep the rest."]
    write_text("gpu_benchmark.txt", "\n".join(L) + "\n", to_records=True)
    print("\n".join(L))
    return comp


if __name__ == "__main__":
    main()
