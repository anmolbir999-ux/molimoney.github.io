# Moli Trader – Phase 1 audit

**Snapshot audited:** commit `12155db`, 2026-12-02, before any spec work. 91 files: `app/web/engine.js` 1,484 lines, `app/web/app.js` 2,250, `pc/moli-pc.js` 770, `pc/ui.html` 300, `pc/longterm.js` 178, plus `algo/` (Python).

**Input:** the master specification and the user's records `moli-records-2026-12-02.txt` (1,008 training runs, 18 live trades).

**Status** (right-hand column): what has happened since, as of 2026-12-02 (PRs #33–#37).

---

## 1. Architecture – what the project really is

| Spec assumption | Reality at audit |
|---|---|
| A Python trading system | The 24/7 trader is **Node.js 18+, no npm dependencies** (`pc/moli-pc.js`). It reuses the app's engine (`app/web/engine.js`, pure functions, UMD). Python existed only in `algo/`, a separate teaching/backtest toolkit (pandas, numpy, yfinance, matplotlib). |
| 25 markets | **14 markets** (`pc/markets.js`), top ~25 stocks each, ≈ US$100k paper money per market in local currency. |
| Cloud storage | **None.** Everything is local files in `moli-data/` (state `.json.gz`, price cache `.json.gz`, records `.txt`). The code lives in a **public** GitHub repo. |
| AI summarisation / AI mistake identification | **None.** Mistake diagnosis is rule-based (`E.diagnose`, warning signs `extended`, `below_200`, `low_volume`, `market_down`, `high_vol`). The user pastes record files into Claude by hand. |
| ML models | Only a logistic `trendForecast` and a Monte Carlo price cone (`projection`, `CONE_Z` 1.8). |

**Components:**
- **App** (Android WebView, v27): paper trading, brain, training, predictions, Beat the Nifty, momentum rotation, honest tests.
- **PC trainer:**
  - Every 10 min: market status from Yahoo `currentTradingPeriod`; live fills when open; daily cycle after each close.
  - Spare time: training on random 2-year windows in `worker_threads` (POOL = min(4, cpus/2 − 1)).
  - Long-term investing lab, once a day.
  - Web page on `127.0.0.1:8765`.
  - Single-instance lock file.
- **Two accounts per market:**
  - **Brain:** a strategy per stock, mistake memory.
  - **Cone:** Buy call + rising 2-week cone + trend not down; sells above the cone, on trend down, or after 40 sessions.
  - Benchmark: "just hold all 25".

## 2. Functionality – what the records show

- **Over 1,008 training runs, "just hold all 25" beat both trading accounts in all 14 countries.** No cone/brain rule variant has beaten holding the same stocks.
- **Buy calls have no edge:** price was higher after a Buy call exactly as often as the base rate.
- **Cone calibration is OK:** ~89–90% held at session 10 after the z 1.64 → 1.8 change.
- **Survivorship bias:** training uses *today's* top 25 stocks, which inflates "just hold" and every long strategy. It can't be fixed with Yahoo data (no historical index membership), only flagged.
- **CRITICAL BUG – capital display:**
  - In `dailyCycle`, `S.capital = capOf(m)` ran every day. Markets whose accounts were kept on the old 1,000,000 (because they had live trades) were then measured against the new ≈ US$100k amount.
  - Result: India showed **−88%**, USA **+900%**, China +38.9%, Brazil +81.8%. These numbers were meaningless.
- **Earlier EADDRINUSE errors** came from two copies running before the lock file existed (already fixed then).

## 3. Missing functionality (vs the spec)

At audit time, none of these existed:
- regime detection (beyond trend states and the 200-day filter)
- ensemble models
- drift detection
- calibration reports (only cone coverage and call vs base rate)
- anomaly detection on the price data
- model versioning / registry
- a structured improvement cycle
- resource profiles; CPU/RAM/GPU monitoring
- daily / weekly / monthly reports
- health checks; state backups and recovery
- unit tests for the PC trainer
- any GPU use

## 4. Performance

| Bottleneck | Impact |
|---|---|
| `predictAt` recomputes indicators over the full history for every session, O(n²) | The biggest cost of training and rule tests |
| Daily cycle re-downloads 5 years of daily bars for ~350 symbols every day | Slow, wasteful, rate-limit risk |
| `/api/text` and `/api/bundle` read whole large files | Spikes with big records |
| Whole state re-gzipped on every save | Small but constant |
| Measured | Page latency ~244 ms. Process CPU not measured correctly at audit time: `pgrep` matched the `timeout` wrapper, not the trader. |

## 5. Security

| Finding | Severity |
|---|---|
| `algo/live_kite.py --live` can place **real Zerodha orders**. That conflicts with the spec's Part M (no real-money trading). | **High** (policy) |
| POST endpoints (`/api/control`, `/api/settings`) had no Origin check. Bound to 127.0.0.1 only, but any website open in the browser could pause or reconfigure the trainer (CSRF). | Medium |
| Repo is public. The Android keystore is not committed (gitignored), but its weak password ("android") appears in the public handoff doc. | Low |
| No API keys or secrets found in the repo. Yahoo needs none. | OK |
| Graphify community labelling sent function names (not code) to Claude. | Info |
| Yahoo requests had no timeout: a stalled connection could hang a market check. | Medium (reliability) |

## 6. Dependencies

- **Node trader:** none (only Node 18+).
- **`algo/`:** yfinance, pandas, numpy, matplotlib, requests; optional statsmodels and kiteconnect.
- **Not present:** a Python environment for ML, and any GPU stack.
- Spec rule: back up the Python environment before changing anything, and don't install CUDA or PyTorch blindly.
- **VectorBT:** its licence is Apache-2.0 + Commons Clause, which blocks commercial use.

## 7. Proposed architecture and roadmap

Keep the Node trader as the single, dependency-free core. Add an **optional, isolated Python research lab** (`pc/lab/`, its own `.venv`) that only *reads* the trader's data and writes reports. The trader starts it at low priority. Nothing in the lab can place trades or change the trader's rules on its own.

| Order | Part | Plan |
|---|---|---|
| 1 | F – GPU | Isolated venv with pip-freeze backup; GPU check; CPU vs GPU benchmark on the project's own data; CPU fallback |
| 2 | C – ML intelligence | Regimes, strategy by regime, walk-forward ensemble (kept only if it wins out of sample), drift, calibration, anomalies |
| 3 | D – self-learning | Mistakes → hypotheses → versioned candidates → dev/unseen tests → accept/reject, never auto-applied |
| 4 | I, J | Reviews; lightweight dashboard on the existing page |
| 5 | G | Resource profiles plus a governor so the user's own work comes first |
| 6 | H, K, M, E, L | Incremental data, backups, tests, real orders off, validation metrics, library research |
| — | Fix first | The capital-display bug |

---

## Status since the audit

| Finding | Status |
|---|---|
| Capital-display bug | **Fixed** (PR #34): returns use each account's own starting capital |
| `live_kite.py` real orders | **Disabled** (PR #35): `REAL_ORDERS_DISABLED`, checked twice; a test fails if broker code appears in `pc/` or `app/`; see `SAFETY.md` |
| CSRF on POST endpoints | **Fixed** (PR #35): non-localhost Origin is refused |
| Yahoo request hangs | **Fixed** (PR #35): 30 s timeout, stale-cache fallback |
| Daily 5-year re-download | **Fixed** (PR #35): incremental 1-month updates, verified identical to a full download |
| Regimes, ensemble, drift, calibration, anomalies | **Added** (PR #34): `pc/lab/intelligence.py`. Result: no model has out-of-sample skill (AUC ≈ 0.5), so the ensemble was rejected. It found real bad ticks in old Indian Yahoo data. |
| Improvement cycle, model versioning | **Added** (PRs #34, #36): `learning.py`, `rule_versions.json`, `model_registry.json`. First run: 3 ideas, all rejected; just holding beat the rules in 83% of windows. |
| Reports, dashboard, resource manager | **Added** (PR #34) |
| Backups, health check, tests | **Added** (PR #35): 8 Node + 12 Python tests |
| GPU use | **Added** (PRs #33, #35, #37): XGBoost CUDA, GRU models every 6 h, `gpu_now.bat`. **Not yet confirmed working on the user's PC.** |
| `predictAt` O(n²) | **Open.** Mitigated for the learning cycle by caching predictions; the trader's training still pays it |
| `/api/text` and `/api/bundle` read whole files | **Open** (files are rotated at 20 MB, which limits the damage) |
| Survivorship bias | **Open:** flagged in every report; needs historical index membership |
| Keystore password in the public doc | **Open:** recommend a new keystore with a strong password, kept out of the repo |
