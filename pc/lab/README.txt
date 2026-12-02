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

UNDO
  Delete the folder pc\lab\.venv. Nothing else was installed.
