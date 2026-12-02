@echo off
rem Put the graphics card to work NOW and show every step on screen (no waiting for the 6-hour schedule).
rem Watch it in Task Manager -> Performance -> GPU: switch one of the small graphs from "3D" to "Cuda" (or "Compute_0").
setlocal
cd /d "%~dp0"
if "%MOLI_DATA%"=="" set "MOLI_DATA=%~dp0..\..\moli-data"
if not exist .venv\Scripts\python.exe (
  echo The research lab is not installed yet. Running setup first...
  call setup_lab.bat
)
set "V=.venv\Scripts\python.exe"
echo.
echo === 1. Driver and graphics card (nvidia-smi) ===
where nvidia-smi >nul 2>nul && nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv || (if exist "C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe" ("C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe") else echo nvidia-smi NOT FOUND - install the NVIDIA driver from nvidia.com ^(GeForce GTX 1650 Ti, Notebook^))
echo.
echo === 2. Can Python use it? ===
%V% -c "import torch;print('PyTorch',torch.__version__,'CUDA build' if torch.version.cuda else 'CPU-ONLY build');print('GPU usable:',torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else '')" 2>nul || echo PyTorch is not installed.
%V% -c "import torch,sys;sys.exit(0 if torch.cuda.is_available() else 1)" 2>nul
if errorlevel 1 (
  echo.
  echo PyTorch cannot use the GPU. Installing the CUDA build ^(about 2.5 GB^)...
  %V% -m pip uninstall -y torch >nul 2>nul
  %V% -m pip install torch --index-url https://download.pytorch.org/whl/cu126 || %V% -m pip install torch --index-url https://download.pytorch.org/whl/cu121
)
echo.
echo === 3. Check + benchmark (decides CPU or GPU) ===
%V% gpu_check.py
%V% gpu_bench.py
echo.
echo === 4. GPU job: GRU models on the graphics card (several minutes - watch Task Manager, Cuda graph) ===
%V% gpu_worker.py
echo.
echo Done. Results: moli-data\gpu_report.txt (also on the web page: Records - GPU research).
pause
