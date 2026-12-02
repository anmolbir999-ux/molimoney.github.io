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
  - The GPU is used only if the benchmark shows it at least 1.5x faster. Otherwise the CPU.
  - If the GPU errors or runs out of memory, the lab falls back to the CPU by itself.
  - The lab uses 4 CPU threads (set MOLI_LAB_THREADS=2 to leave more for your other work).
  - Re-run the benchmark after a driver update:  .venv\Scripts\python gpu_bench.py

  GTX 1650 Ti (4 GB): the prediction dataset is ~0.5 million rows x 10 numbers, about 20 MB, so it
  fits easily. For data this small the CPU is often as fast – the benchmark decides, not a guess.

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
  learning.py  (Part D, first run 5-15 min, then faster; runs by itself once a week)
    mistakes by category and recurring ones -> ideas for rule changes -> each idea becomes a versioned candidate ->
    tested against the current rules on the same past windows (before 2019 = development, 2019+ = unseen; ideas only
    come from trades before 2019) -> accepted only if better on both, in most unseen windows, without deeper falls.
    An accepted candidate is NOT applied by itself: the report says what to change and you decide.
    -> moli-data/learning_report.txt, lab/rule_versions.json (IDs, dates, dataset, parameters, results, reasons)

UNDO
  Delete the folder pc\lab\.venv. Nothing else was installed.
