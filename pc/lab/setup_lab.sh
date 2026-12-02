#!/usr/bin/env bash
# Moli research lab setup (Mac/Linux). Optional: the trading program does NOT need this.
# 1) records your current Python packages (backup)  2) makes an isolated .venv here (your Python is not touched)
# 3) installs requirements.txt  4) checks the GPU  5) benchmarks CPU vs GPU and picks the faster one.
# `./setup_lab.sh torch` also installs PyTorch (CUDA build only if the GPU check found a working driver).
set -e
cd "$(dirname "$0")"
DATA="${MOLI_DATA:-../../moli-data}"; mkdir -p "$DATA/lab"
PY="$(command -v python3 || command -v python)" || { echo "Python 3.10+ is needed: https://www.python.org/downloads/"; exit 1; }
STAMP="$(date +%Y-%m-%d_%H%M)"
"$PY" -m pip freeze > "$DATA/lab/env-before-$STAMP.txt" 2>/dev/null || true
echo "Backed up your current Python packages to $DATA/lab/env-before-$STAMP.txt"
[ -d .venv ] || "$PY" -m venv .venv
V=.venv/bin/python
"$V" -m pip install --upgrade pip -q
"$V" -m pip install -r requirements.txt -q
"$V" gpu_check.py
if [ "$1" = "torch" ]; then
  if "$V" -c "import json,sys;sys.exit(0 if json.load(open('$DATA/lab/gpu_check.json'))['cuda_line_supported_by_driver']=='12' else 1)"; then
    read -p "Install PyTorch with CUDA 12 (about 2.5 GB)? [y/N] " a; [ "$a" = "y" ] && "$V" -m pip install torch --index-url https://download.pytorch.org/whl/cu121
  else
    read -p "No CUDA-12 driver found. Install CPU-only PyTorch (about 200 MB)? [y/N] " a; [ "$a" = "y" ] && "$V" -m pip install torch --index-url https://download.pytorch.org/whl/cpu
  fi
  "$V" gpu_check.py
fi
"$V" -m pip freeze > "$DATA/lab/env-lab.txt"
"$V" gpu_bench.py
echo "Done. Run the lab any time with:  .venv/bin/python intelligence.py"
