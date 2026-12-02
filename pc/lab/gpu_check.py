"""Part F – GPU check. Reads only; installs nothing.

Reports: Python version, NVIDIA driver / GPU / VRAM / compute capability (via nvidia-smi), whether XGBoost and PyTorch
(if installed) can really run on the GPU, and which PyTorch CUDA build the driver could support.
Writes moli-data/lab/gpu_check.txt and gpu_check.json.  Run:  .venv\\Scripts\\python gpu_check.py
"""
from __future__ import annotations

import json
import platform
import shutil
import subprocess
import sys
import warnings
from pathlib import Path

from common import LAB, now, write_text

# Minimum NVIDIA driver for each CUDA major line (NVIDIA's published table; Linux / Windows).
# The real CUDA version a PyTorch wheel bundles is checked again by actually running a tiny job on the GPU.
DRIVER_MIN = {"12": (525.60, 528.33), "11.8": (450.80, 452.39)}


def find_smi() -> str | None:
    """nvidia-smi on PATH, or where older Windows drivers put it."""
    exe = shutil.which("nvidia-smi")
    if exe:
        return exe
    for p in (r"C:\Windows\System32\nvidia-smi.exe", r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe"):
        if Path(p).exists():
            return p
    return None


def nvidia_smi() -> dict:
    exe = find_smi()
    if not exe:
        return {"found": False, "why": "nvidia-smi not found – no NVIDIA driver installed, or not on PATH"}
    try:
        q = "name,driver_version,memory.total,memory.used,compute_cap"
        out = subprocess.run([exe, f"--query-gpu={q}", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=20)
        if out.returncode != 0:
            return {"found": False, "why": out.stderr.strip()[:300]}
        name, drv, tot, used, cc = [x.strip() for x in out.stdout.strip().splitlines()[0].split(",")]
        return {"found": True, "name": name, "driver": drv, "vram_total_mb": int(float(tot)), "vram_used_mb": int(float(used)), "compute_capability": cc}
    except Exception as e:  # driver hiccup: report, never crash
        return {"found": False, "why": str(e)[:300]}


def cuda_line_for(driver: str) -> str | None:
    """Newest CUDA major line this driver supports (None when too old or unknown)."""
    try:
        d = float(".".join(driver.split(".")[:2]))
    except ValueError:
        return None
    col = 1 if platform.system() == "Windows" else 0
    for line in ("12", "11.8"):
        if d >= DRIVER_MIN[line][col]:
            return line
    return None


def test_xgboost(gpu_present: bool) -> dict:
    try:
        import numpy as np
        import xgboost as xgb
    except Exception as e:
        return {"installed": False, "why": str(e)[:200]}
    r = {"installed": True, "version": xgb.__version__}
    if not gpu_present:
        r.update(gpu_ok=False, why="no NVIDIA GPU")
        return r
    try:  # a tiny real training run on the GPU is the only reliable test
        X = np.random.rand(2000, 8).astype("float32")
        y = (X[:, 0] > 0.5).astype(int)
        with warnings.catch_warnings(record=True) as w:  # XGBoost quietly falls back to the CPU with only a warning
            warnings.simplefilter("always")
            xgb.XGBClassifier(n_estimators=5, tree_method="hist", device="cuda").fit(X, y)
        # only XGBoost's own "no GPU, using the CPU" messages count – other warnings that mention CUDA are harmless
        fell_back = [str(x.message) for x in w if any(k in str(x.message) for k in ("No visible GPU", "changed from GPU to CPU", "not compiled with CUDA", "CUDA is not available"))]
        r["gpu_ok"] = not fell_back
        if fell_back:
            r["why"] = fell_back[0].splitlines()[-1][:300]
    except Exception as e:
        r["gpu_ok"] = False
        r["why"] = str(e).splitlines()[0][:300]
    return r


def test_torch() -> dict:
    try:
        import torch
    except Exception:
        return {"installed": False, "why": "not installed (optional – `setup_lab torch`)"}
    r = {"installed": True, "version": torch.__version__, "built_with_cuda": torch.version.cuda, "cuda_available": torch.cuda.is_available()}
    if r["cuda_available"]:
        try:
            a = torch.rand(256, 256, device="cuda")
            (a @ a).sum().item()
            r["gpu_ok"] = True
            r["device"] = torch.cuda.get_device_name(0)
            free, total = torch.cuda.mem_get_info()
            r["vram_free_mb"], r["vram_total_mb"] = free // 2**20, total // 2**20
        except Exception as e:
            r["gpu_ok"] = False
            r["why"] = str(e).splitlines()[0][:300]
    return r


def main() -> dict:
    smi = nvidia_smi()
    res = {"time": now(), "python": sys.version.split()[0], "os": f"{platform.system()} {platform.release()}", "nvidia": smi}
    res["cuda_line_supported_by_driver"] = cuda_line_for(smi["driver"]) if smi.get("found") else None
    res["xgboost"] = test_xgboost(bool(smi.get("found")))
    res["torch"] = test_torch()
    L = [f"GPU CHECK – {res['time']}", "", f"Python {res['python']} on {res['os']}"]
    if smi.get("found"):
        L.append(f"GPU: {smi['name']} · driver {smi['driver']} · VRAM {smi['vram_total_mb']} MB ({smi['vram_used_mb']} MB in use) · compute capability {smi['compute_capability']}")
        L.append(f"Driver supports CUDA {res['cuda_line_supported_by_driver'] or 'NONE (driver too old – update it from nvidia.com)'}.x builds")
    else:
        L.append(f"No usable NVIDIA GPU: {smi.get('why')} → everything runs on the CPU (that is fine).")
    x = res["xgboost"]
    L.append(f"XGBoost {x.get('version', '-')}: " + ("GPU works" if x.get("gpu_ok") else f"CPU only ({x.get('why', 'not installed')})"))
    t = res["torch"]
    L.append(f"PyTorch {t.get('version', '-')}: " + (f"GPU works ({t.get('device')}, {t.get('vram_free_mb')} MB free)" if t.get("gpu_ok") else f"CPU only ({t.get('why', 'no CUDA')})"))
    L += ["", "Next: gpu_bench.py times CPU vs GPU on this project's own work; the GPU is used whenever it works and is not much slower (it frees your CPU)."]
    write_text("gpu_check.txt", "\n".join(L) + "\n")
    (LAB / "gpu_check.json").write_text(json.dumps(res, indent=1))
    (LAB / "cuda12.flag").write_text(str(res["cuda_line_supported_by_driver"] == "12"))  # read by setup_lab.bat
    print("\n".join(L))
    return res


if __name__ == "__main__":
    main()
