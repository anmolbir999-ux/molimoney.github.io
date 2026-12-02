# Dependencies of the research lab (pc/lab)

Recorded per the project spec (Part L): every new dependency, why it is needed, version and licence.
All are installed into an isolated virtual environment `pc/lab/.venv`; the main PC trainer (Node.js) needs none of them.

| Package | Min version | Licence | Why it is needed | Considered and not added |
|---|---|---|---|---|
| numpy | 1.26 | BSD-3-Clause | array maths for features, metrics, drift statistics | – |
| pandas | 2.1 | BSD-3-Clause | time-series handling of price histories and records | – |
| scikit-learn | 1.4 | BSD-3-Clause | baseline models (logistic regression, random forest, gradient boosting), metrics, calibration | – |
| xgboost | 2.0 | Apache-2.0 | gradient-boosted trees; the one workload here that can use the GTX 1650 Ti (`device="cuda"`) | – |
| torch (optional) | 2.x | BSD-3-Clause style | the GRU sequence model (`deep.py`) – the lab's GPU workload; offered by setup only when an NVIDIA GPU with a CUDA-12 driver is found (cu126 wheels, which include the GTX 1650 Ti's sm_75; cu121 as fallback) | asked before installing; `setup_lab torch` installs the CPU build when there is no GPU |

Evaluated, not added (no demonstrated need yet):
- **River / Evidently** – drift is measured with PSI and a Page-Hinkley test written with numpy (a few dozen lines);
  both libraries are large and would add many transitive dependencies for that.
- **VectorBT** – Apache-2.0 *with Commons Clause* (restricts selling the software); the existing engine already does
  walk-forward, costs and slippage. Revisit only if a needed feature is missing.
- **MLflow / Optuna** – useful once experiments are frequent; for now every result is written to plain .txt/.json in
  `moli-data/lab/`. Reconsider in Part D (self-learning lab).
- **Plotly** – the web page draws its own lightweight SVG charts; Plotly.js is ~3.5 MB.
- **psutil** – not needed: the resource manager lives in the Node trader (`pc/monitor.js`, Node's `os` module for CPU/RAM, `nvidia-smi` for the GPU), and it decides when the Python lab may start.

Versions actually installed are written to `moli-data/lab/env-lab.txt` by the setup script, and the previous state of
your Python to `moli-data/lab/env-before-*.txt`.
