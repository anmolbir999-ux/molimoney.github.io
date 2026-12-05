MOLI RESEARCH LAB (optional) – GPU acceleration (Part F) and ML intelligence (Part C)
====================================================================================

The 24/7 trading program (start-windows.bat) does NOT need any of this. The lab is a separate
Python program that only READS the price cache and records the trainer writes (moli-data/), and
writes its own reports into moli-data/lab/. It never places orders and never changes the trader.

SET UP (once)
  Windows:      double-click pc\lab\setup_lab.bat
  Mac / Linux:  ./pc/lab/setup_lab.sh
  Needs Python 3.10+ (python.org). Let the trader run for a day or so first so the price cache exists.

  What setup does, in order:
   1. saves a list of your current Python packages to moli-data/lab/env-before-<date>.txt (backup)
   2. makes an isolated environment in pc/lab/.venv – your normal Python is not changed
   3. installs numpy, pandas, scikit-learn, xgboost (see DEPENDENCIES.md for why, version, licence)
   4. GPU check  -> moli-data/lab/gpu_check.txt
   5. CPU vs GPU benchmark on this project's own data -> gpu_benchmark.txt and compute.json

  No CUDA toolkit install is needed: XGBoost's GPU support only needs the normal NVIDIA driver.
  PyTorch is optional:  setup_lab.bat torch   (asks first; ~2.5 GB for the CUDA build).

GPU RULES
  - The GPU is used whenever it works and is at least 0.8x as fast as the CPU – work on the graphics card
    leaves your CPU free for your own programs. Otherwise the CPU.
  - gpu_worker.py: every 6 hours the trader gives the GPU a job (GRU models for 5/10/20/60-session horizons,
    walk-forward) -> gpu_report.txt, Records -> GPU research. The System tab says why the GPU is or isn't used.
  - If the GPU errors or runs out of memory, the lab falls back to the CPU by itself.
  - CPU threads for the lab come from the resource profile (System tab): Performance 4, Balanced 2, Low 1.
  - The trader starts the lab only when your PC is idle enough for the chosen profile, at low priority,
    and never two copies at once (lock files in moli-data/lab/).
  - Re-run the benchmark after a driver update:  .venv\Scripts\python gpu_bench.py

  WHAT THE GPU DOES: (1) XGBoost on CUDA when the benchmark shows it faster; (2) the GRU sequence network
  (deep.py) – it reads each stock's last 60 days and is tested in C3 next to the other models. It trains on up
  to 1.5 million sequences on the GPU (on the CPU it would take hours, so without a GPU it is skipped).
  GTX 1650 Ti (4 GB): batches of 2048 sequences use only a few MB; if the GPU memory is full anyway the batch
  is halved, then the CPU takes over. Setup offers the CUDA build of PyTorch (~2.5 GB) when it finds the GPU.
  Needs an NVIDIA driver 528 or newer (nvidia.com -> Drivers).

WHAT THE LAB DOES (reports appear on the web page: Records -> Intelligence / Learning)
  intelligence.py  (Part C, ~2-5 min, runs by itself once a day while the trader runs, low priority, 2 threads)
    C1 market regimes: each index's trend x volatility today, and what each regime was followed by in the past
    C2 the trader's own trades grouped by the regime they started in
    C3 can machine learning predict "higher in 20 sessions"? Logistic / random forest / gradient boosting / XGBoost
       and their average, tested walk-forward year by year (no peeking, fixed settings). The average ("ensemble") is
       kept only if it beats the best single model and the base rate on the selection years AND a final year.
    C4 drift: do recent markets look different from the training data? (PSI per feature, Page-Hinkley on errors)
    C5 calibration: when a model says 58%, how often did it happen? Plus how often the price cone held.
    C6 data problems in the price cache (bad ticks, unadjusted splits, gaps, frozen prices, symbols that stopped)
    -> moli-data/intelligence_report.txt, lab/model_registry.json (every model version + scores; never deployed)
  learning.py  (Part D; a few minutes – predictions are made in one pass per stock and cached; runs once a week)
    mistakes by category and recurring ones -> ideas for rule changes -> each idea becomes a versioned candidate ->
    tested with the trader's own account code (pc/cone.js) on one-year windows of three separate periods:
      training 2006-2014 (ideas come only from trades that started here; must not be worse here)
      validation 2015-2020 (the decision: better on average and in most years, no deeper falls, and a resampling
        test that the gain is not luck – stricter the more ideas have been tried on these years)
      final test 2021-now (sealed: run once, only for a candidate that passed validation)
    -> "confirmed" only after all three. Nothing is applied by itself: the report says what to change and you decide.
    All markets with cached prices are used (MOLI_LEARN_MARKETS=india,usa to limit; MOLI_LEARN_STOCKS=10 per market).
    The report also has every market on its own (cone vs hold vs index, time in stocks, falls, trades).
    -> moli-data/learning_report.txt, lab/rule_versions.json (IDs, dates, dataset, parameters, results, reasons)

UNDO
  Delete the folder pc\lab\.venv. Nothing else was installed.
