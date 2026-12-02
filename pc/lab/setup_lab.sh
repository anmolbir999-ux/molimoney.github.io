#!/usr/bin/env bash
# Moli research lab setup (Mac/Linux). Optional: the trading program does NOT need this.
# 1) records your current Python packages (backup)  2) makes an isolated .venv here (your Python is not touched)
# 3) installs requirements.txt  4) checks the GPU  5) benchmarks CPU vs GPU and picks the faster one.
# With an NVIDIA GPU it offers PyTorch (CUDA 12) so the lab's sequence model runs on the graphics card.
# `./setup_lab.sh torch` installs CPU-only PyTorch when there is no GPU.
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
CUDA12=$("$V" -c "import json;print(json.load(open('$DATA/lab/gpu_check.json'))['cuda_line_supported_by_driver']=='12')")
if [ "$CUDA12" = "True" ] && ! "$V" -c "import torch" 2>/dev/null; then
  read -p "NVIDIA GPU found. Install PyTorch with CUDA 12 (~2.5 GB) so the lab's sequence model can use it? [Y/n] " a
  if [ "$a" != "n" ]; then "$V" -m pip install torch --index-url https://download.pytorch.org/whl/cu126 || "$V" -m pip install torch --index-url https://download.pytorch.org/whl/cu121; "$V" gpu_check.py; fi
elif [ "$1" = "torch" ]; then
  read -p "No CUDA-12 GPU driver found. Install CPU-only PyTorch (~200 MB)? [y/N] " a; [ "$a" = "y" ] && "$V" -m pip install torch --index-url https://download.pytorch.org/whl/cpu
  "$V" gpu_check.py
fi
"$V" -m pip freeze > "$DATA/lab/env-lab.txt"
"$V" gpu_bench.py
echo "Done. Run the lab any time with:  .venv/bin/python intelligence.py"
