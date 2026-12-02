"""GPU research job: started by the trader every 6 hours (low priority) when PyTorch can use the graphics card.

The graphics card trains GRU sequence models (deep.py) that the CPU cannot handle in reasonable time:
for each horizon (5, 10, 20 and 60 sessions) a walk-forward test on the last two complete years plus this year,
trained on everything before (with a gap), compared with the base rate. Results accumulate in
moli-data/lab/gpu_results.json and moli-data/gpu_report.txt (Records → GPU research), so it can be seen over time
whether any horizon shows skill that lasts. Research only – nothing here trades.

All work runs on the GPU; the CPU only feeds batches. Without a usable GPU it exits immediately (code 0) and says why.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import time

import numpy as np

from common import LAB, load_cache, now, single_instance, write_text
from deep import SequenceModel, available
from intelligence import scores

HORIZONS = [5, 10, 20, 60]
GAP_DAYS = {5: 14, 10: 21, 20: 35, 60: 100}


def main():
    ok, why = available()
    if not ok or why != "cuda":
        write_text("gpu_report.txt", f"GPU RESEARCH – {now()}\n\nNot run: {why if not ok else 'PyTorch is using the CPU, not the GPU'}.\n"
                   "Fix: double-click pc\\lab\\setup_lab.bat and answer Y when it offers PyTorch for your NVIDIA GPU.\n", to_records=True)
        print(why)
        return
    t0 = time.time()
    cache = load_cache()
    years = sorted({d[:4] for b in cache.values() for d in b["d"][-800:]})[-3:]
    hist = []
    try:
        hist = json.loads((LAB / "gpu_results.json").read_text())
    except Exception:
        pass
    run = {"time": now(), "results": []}
    import torch
    L = [f"GPU RESEARCH – {now()}  (research only)", "",
         f"Graphics card: {torch.cuda.get_device_name(0)}. GRU sequence models on each stock's last 60 days + 10 features,",
         "trained only on data before each test year (with a gap), tested on the year after. Brier skill > 0 = better than",
         "the base rate; AUC 0.5 = no ranking ability.", "",
         f"  {'horizon':>8} " + " ".join(f"{y:>16}" for y in years)]
    for h in HORIZONS:
        notes = []
        sm = SequenceModel(cache, h, notes)
        if not sm.ok:
            continue
        S, X, Y, D, K = sm.data
        cells = []
        for y in years:
            cut = (dt.date(int(y), 1, 1) - dt.timedelta(days=GAP_DAYS[h])).isoformat()
            te = np.where((D >= f"{y}-01-01") & (D <= f"{y}-12-31") & np.isfinite(Y))[0]
            if len(te) < 2000:
                cells.append("–")
                continue
            p = sm.probs(cut, y, K[te], D[te])
            base = float(np.nanmean(Y[(D < cut) & np.isfinite(Y)]))
            sc = scores(p, Y[te].astype(int), base)
            run["results"].append({"horizon": h, "year": y, "n": int(len(te)), **sc})
            cells.append(f"{sc['skill'] * 100:+5.1f}%·{sc['auc']:.3f}")
        L.append(f"  {h:>5} d  " + " ".join(f"{c:>16}" for c in cells) + (f"   ({'; '.join(notes)})" if notes else ""))
        torch.cuda.empty_cache()
    hist.append(run)
    (LAB / "gpu_results.json").write_text(json.dumps(hist[-200:], indent=1))
    res = run["results"]
    good = [r for r in res if r["skill"] > 0.005 and r["auc"] > 0.52]
    L += ["", f"Verdict: {len(good)} of {len(res)} horizon-years beat the base rate by a meaningful margin." +
          (" Not consistent across years – treat as noise." if 0 < len(good) < len(res) else (" None – no skill." if not good else " Consistent – worth a closer look in the learning cycle.")),
          f"Runs so far: {len(hist)}. GPU time this run: {time.time() - t0:.0f} s."]
    write_text("gpu_report.txt", "\n".join(L) + "\n", to_records=True)
    print("\n".join(L))


if __name__ == "__main__":
    if not single_instance("gpu_worker"):
        print("gpu_worker.py is already running – not starting a second copy.")
        sys.exit(4)
    main()
