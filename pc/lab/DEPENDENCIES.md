# Dependencies of the research lab (pc/lab)

Recorded per the project spec (Part L): every new dependency, why it is needed, version and licence.
All are installed into an isolated virtual environment `pc/lab/.venv`; the main PC trainer (Node.js) needs none of them.

| Package | Min version | Licence | Why it is needed | Considered and not added |
|---|---|---|---|---|
| numpy | 1.26 | BSD-3-Clause | array maths for features, metrics, drift statistics | – |
| pandas | 2.1 | BSD-3-Clause | time-series handling of price histories and records | – |
| scikit-learn | 1.4 | BSD-3-Clause | baseline models (logistic regression, random forest, gradient boosting), metrics, calibration | – |
| xgboost | 2.0 | Apache-2.0 | gradient-boosted trees; the one workload here that can use the GTX 1650 Ti (`device="cuda"`) | – |
| torch (optional) | 2.x | BSD-3-Clause style | small neural network for the ensemble test; only if the GPU check passes and you opt in | installed only with `setup_lab torch` |

Evaluated, not added (no demonstrated need yet):
- **River / Evidently** – drift is measured with PSI and a Page-Hinkley test written with numpy (a few dozen lines);
  both libraries are large and would add many transitive dependencies for that.
- **VectorBT** – Apache-2.0 *with Commons Clause* (restricts selling the software); the existing engine already does
  walk-forward, costs and slippage. Revisit only if a needed feature is missing.
- **MLflow / Optuna** – useful once experiments are frequent; for now every result is written to plain .txt/.json in
  `moli-data/lab/`. Reconsider in Part D (self-learning lab).
- **Plotly** – the web page draws its own lightweight SVG charts; Plotly.js is ~3.5 MB.
- **psutil** – Part G (resource manager); Node's `os` module covers CPU/RAM; GPU via `nvidia-smi`.

Versions actually installed are written to `moli-data/lab/env-lab.txt` by the setup script, and the previous state of
your Python to `moli-data/lab/env-before-*.txt`.
