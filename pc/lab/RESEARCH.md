# Library research (spec Parts E and L)

Each library is judged by one question: does it solve a real problem in *this* project (a Node.js paper trader plus an optional Python lab on an i5-10th-gen / GTX 1650 Ti laptop that must stay responsive)?

Nothing was cloned and no third-party source was copied. Everything used is installed from PyPI through `pc/lab/requirements.txt` (versions and reasons are in `DEPENDENCIES.md`).

Licences are as published in each official repository. Re-check them before any commercial use.

| Repository | Licence | What it would solve here | Decision |
|---|---|---|---|
| numpy/numpy | BSD-3-Clause | Vectorised features, regimes, PSI, metrics | **Used** (core of the lab) |
| pandas-dev/pandas | BSD-3-Clause | Table handling | **Used** (installed for convenience and future analysis; the hot paths use numpy) |
| scikit-learn/scikit-learn | BSD-3-Clause | Logistic, random forest, HistGB, metrics for the walk-forward test | **Used** in C3 |
| dmlc/xgboost | Apache-2.0 | Gradient boosting with optional CUDA from the normal pip wheel (only the NVIDIA driver is needed) | **Used** in C3, on the GPU when the benchmark says so |
| pytorch/pytorch | BSD-3-Clause style | GRU sequence models on the GPU (`deep.py`, `gpu_worker.py`) | **Used, optional**: offered by setup when a CUDA-12 driver is found (cu126 wheels support compute capability 7.5) |
| online-ml/river | BSD-3-Clause | Incremental learning, drift detectors | **Not added.** Drift uses PSI and Page-Hinkley in a few lines of numpy (`intelligence.py`). Incremental learning has no use yet: no model has shown out-of-sample skill to keep updating. Revisit if one does. |
| evidentlyai/evidently | Apache-2.0 | Drift and data-quality reports | **Not added.** It is a large dependency whose reports duplicate C4/C6; the dashboard already shows drift and anomalies without a server. |
| optuna/optuna | MIT | Hyper-parameter search | **Not added (on purpose).** Tuning on the same test years is exactly what Part E forbids. Fixed settings are used, and the learning cycle compares rule versions on development vs unseen windows. If tuning is added later, it must use only the development period plus a nested split. |
| mlflow/mlflow | Apache-2.0 | Experiment tracking, model registry | **Not added.** `model_registry.json` and `rule_versions.json` record version, date, dataset, parameters, results, decision and reason, which is what is needed. MLflow would add a tracking server/UI and a large install for one user. |
| polakowo/vectorbt | Apache-2.0 **with Commons Clause** | Fast vectorised backtests, many metrics | **Not adopted.** (1) The Commons Clause forbids selling a product or service whose value derives substantially from the software, so it blocks commercial use. (2) It would not replace the existing engine: the trader's backtests replay the same `engine.js` code that trades live (cones, calls, next-open fills, costs, learning) session by session, which a vectorised signal-matrix backtester cannot reproduce without re-implementing the strategy. (3) The metrics it would add (Sharpe, Sortino, profit factor, expectancy, recovery factor, drawdown, win rate) are now computed in `rule-lab.js` in ~10 lines. |
| plotly/plotly.py | MIT | Interactive charts | **Not added.** The dashboard draws tiny hand-written SVG charts with no libraries (a few KB). Plotly's JS bundle is ~3.5 MB, against "extremely efficient" in Part J. |
| giampaolo/psutil | BSD-3-Clause | CPU/RAM/disk monitoring | **Not added.** The resource manager lives in the Node trader (`pc/monitor.js`, Node's `os` module plus `nvidia-smi`), which is also what decides when the Python lab may run. |

## Backtesting and validation (Part E): what the project does

- **Look-ahead bias:** every prediction uses data up to that day only (`predictAt`). Tests check that changing future prices leaves past predictions, features and regimes unchanged (`pc/tests/run.js`, `pc/lab/tests/test_lab.py`). Orders fill at the next open.
- **Data leakage:** C3 trains on data ending 35 calendar days before each test year (labels reach ~28 days ahead) and scales features with training statistics only.
- **Walk-forward / time-series CV:**
  - C3 uses calendar-year folds with an expanding window.
  - D uses development windows (2006–2018) and unseen windows (2019+).
- **The same test period is not used to tune and evaluate:**
  - C3: fixed hyper-parameters; three selection years choose the model and a final year confirms it.
  - D: hypotheses come only from trades that started before 2019. Every reuse of the unseen windows is counted and flagged after 20 cycles.
- **Transaction costs, brokerage, slippage:** 0.10% per side plus 0.05% slippage, applied in the live trader, in training and in `rule-lab.js`. The learning report shows the cost share.
- **Metrics:** return, max drawdown, Sharpe, Sortino, win rate, profit factor, expected value per trade, recovery factor and costs, for production and every candidate (`learning_report.txt`); AUC, Brier skill, ECE and calibration for models (`intelligence_report.txt`).
- **Model comparison:** C3 table, the GPU research table, and the rule-version table, all against the base rate or "just hold".
- **Survivorship bias:** *not solved, only flagged.* Training uses today's top-25 stocks, which inflates "just hold" and every long strategy. Fixing it needs historical index membership, which Yahoo does not provide.
