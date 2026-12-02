"""GPU work for the lab: a small sequence network (GRU) that reads each stock's last 60 daily returns plus the 10 C3
features and predicts "higher in 20 sessions". This is the kind of model a graphics card is good at – thousands of
sequences in parallel – and too slow to be worth it on a 4-core CPU, so it runs only when PyTorch can use the GPU
(compute.json torch_device = cuda) or when MOLI_DEEP_CPU=1 (small sample, slow).

Used by intelligence.py C3 as one more model in the same walk-forward test: same test years, same gap, same rules.
Memory-safe: batches of 2048 sequences (~5 MB); on a CUDA out-of-memory error it halves the batch, then falls back
to the CPU. Install PyTorch with `setup_lab.bat torch` (the GTX 1650 Ti needs the CUDA 12 build and a 528+ driver).
"""
from __future__ import annotations

import os
import time

import numpy as np

from common import compute, features, is_index

SEQ = 60
SEED = 7


def available() -> tuple[bool, str]:
    try:
        import torch  # noqa: F401
    except Exception:
        return False, "PyTorch not installed (setup_lab torch)"
    dev = compute().get("torch_device", "cpu")
    if dev == "cuda":
        import torch
        if torch.cuda.is_available():
            return True, "cuda"
        return False, "compute.json says cuda but CUDA is not available now"
    if os.environ.get("MOLI_DEEP_CPU") == "1":
        return True, "cpu"
    return False, "PyTorch runs on the CPU here – the sequence model is skipped (too slow without a GPU; MOLI_DEEP_CPU=1 forces it)"


def build(cache: dict, horizon: int = 20):
    """Per stock-day: 60 normalised returns, the 10 features, label, date, symbol (same rows as common.dataset)."""
    S, X, Y, D, K = [], [], [], [], []
    for sym, b in cache.items():
        if is_index(sym):
            continue
        Xf, y, d, ok = features(b, horizon)
        c = np.asarray(b["ac"], float)
        lr = np.diff(np.log(c), prepend=np.log(c[0]))
        idx = np.where(ok)[0]
        idx = idx[idx >= SEQ]
        if not len(idx):
            continue
        win = np.lib.stride_tricks.sliding_window_view(lr, SEQ)[idx - SEQ + 1]  # returns ending on each day (causal)
        sd = win.std(axis=1, keepdims=True) + 1e-4
        S.append((win / sd).astype("float32"))
        X.append(Xf[idx].astype("float32")); Y.append(y[idx]); D.append(d[idx]); K.append(np.full(len(idx), sym))
    if not S:
        return None
    return np.concatenate(S), np.vstack(X), np.concatenate(Y), np.concatenate(D), np.concatenate(K)


def _net(n_feat):
    import torch
    from torch import nn

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.gru = nn.GRU(1, 32, batch_first=True)
            self.head = nn.Sequential(nn.Linear(32 + n_feat, 32), nn.ReLU(), nn.Linear(32, 1))

        def forward(self, s, x):
            _, h = self.gru(s.unsqueeze(-1))
            return self.head(torch.cat([h[-1], x], 1)).squeeze(1)
    return Net()


def fit_predict(data, train_mask, test_mask, device: str, notes: list, max_train: int, epochs: int):
    """Train on train_mask rows, return P(up) for test_mask rows. Falls back to the CPU if the GPU fails."""
    import torch
    S, X, Y, _, _ = data
    rng = np.random.default_rng(SEED)
    tr = np.where(train_mask & np.isfinite(Y))[0]
    tr = rng.choice(tr, min(max_train, len(tr)), replace=False)
    te = np.where(test_mask)[0]
    mu, sd = np.nanmean(X[tr], 0), np.nanstd(X[tr], 0) + 1e-6  # scale features with TRAIN statistics only
    bs = 2048
    while True:
        try:
            torch.manual_seed(SEED)
            net = _net(X.shape[1]).to(device)
            opt = torch.optim.Adam(net.parameters(), 2e-3)
            lossf = torch.nn.BCEWithLogitsLoss()
            T = lambda a: torch.from_numpy(np.ascontiguousarray(a)).to(device)
            for _ in range(epochs):
                rng.shuffle(tr)
                net.train()
                for i in range(0, len(tr), bs):
                    j = tr[i:i + bs]
                    opt.zero_grad()
                    lossf(net(T(S[j]), T(((X[j] - mu) / sd).astype("float32"))), T(Y[j].astype("float32"))).backward()
                    opt.step()
            net.eval()
            out = []
            with torch.no_grad():
                for i in range(0, len(te), bs * 4):
                    j = te[i:i + bs * 4]
                    out.append(torch.sigmoid(net(T(S[j]), T(((X[j] - mu) / sd).astype("float32")))).cpu().numpy())
            return np.concatenate(out) if out else np.zeros(0), te
        except RuntimeError as e:
            if device == "cuda" and "out of memory" in str(e).lower() and bs > 256:
                torch.cuda.empty_cache(); bs //= 2
                notes.append(f"GPU memory full – smaller batches ({bs})")
                continue
            if device == "cuda":
                notes.append(f"sequence model failed on the GPU ({str(e).splitlines()[0][:90]}) – used the CPU with a smaller sample")
                device, max_train, epochs = "cpu", min(max_train, 100_000), 2
                continue
            raise


class SequenceModel:
    """Walk-forward helper for C3: prepare once, then probabilities for any (train cut, test year)."""

    def __init__(self, cache: dict, horizon: int, notes: list):
        ok, why = available()
        self.ok, self.why, self.notes = ok, why, notes
        self.device = why if ok else None
        self.data = build(cache, horizon) if ok else None
        if ok and self.data is None:
            self.ok, self.why = False, "no stock data"
        gpu = self.device == "cuda"
        self.max_train, self.epochs = (1_500_000, 4) if gpu else (100_000, 2)
        self.secs = 0.0

    def probs(self, cut: str, year: str, keys_sym, keys_date):
        """P(up) for the given (symbol, date) rows of the test year, trained on rows before cut."""
        S, X, Y, D, K = self.data
        t0 = time.perf_counter()
        p, te = fit_predict(self.data, D < cut, (D >= f"{year}-01-01") & (D <= f"{year}-12-31"), self.device, self.notes, self.max_train, self.epochs)
        self.secs += time.perf_counter() - t0
        look = {(K[i], D[i]): p[n] for n, i in enumerate(te)}
        base = float(np.nanmean(Y[(D < cut) & np.isfinite(Y)]))
        return np.array([look.get((s, d), base) for s, d in zip(keys_sym, keys_date)], float)
