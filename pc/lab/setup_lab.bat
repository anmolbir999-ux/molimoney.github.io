@echo off
rem Moli research lab setup (Windows). Optional: the trading program does NOT need this.
rem 1) records your current Python packages (backup)  2) makes an isolated .venv here (your Python is not touched)
rem 3) installs requirements.txt  4) checks the GPU  5) benchmarks CPU vs GPU and picks the faster one.
rem With an NVIDIA GPU it offers PyTorch (CUDA 12) so the lab's sequence model runs on the graphics card.
rem "setup_lab.bat torch" installs CPU-only PyTorch when there is no GPU.
setlocal EnableDelayedExpansion
cd /d "%~dp0"
if "%MOLI_DATA%"=="" set "MOLI_DATA=%~dp0..\..\moli-data"
if not exist "%MOLI_DATA%\lab" mkdir "%MOLI_DATA%\lab"
where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
%PY% --version >nul 2>nul || (echo Python 3.10+ is needed: https://www.python.org/downloads/ & pause & exit /b 1)
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd_HHmm"') do set STAMP=%%i
%PY% -m pip freeze > "%MOLI_DATA%\lab\env-before-%STAMP%.txt" 2>nul
echo Backed up your current Python packages to %MOLI_DATA%\lab\env-before-%STAMP%.txt
if not exist .venv %PY% -m venv .venv
set "V=.venv\Scripts\python.exe"
%V% -m pip install --upgrade pip -q
%V% -m pip install -r requirements.txt -q || (echo Install failed - see the message above. & pause & exit /b 1)
%V% gpu_check.py
set CUDA12=False
if exist "%MOLI_DATA%\lab\cuda12.flag" set /p CUDA12=<"%MOLI_DATA%\lab\cuda12.flag"
%V% -c "import torch" >nul 2>nul && set HAVETORCH=1
if "%CUDA12%"=="True" if not defined HAVETORCH (
  set /p A=NVIDIA GPU found. Install PyTorch with CUDA 12 ^(about 2.5 GB^) so the lab's sequence model can use it? [Y/n] 
  if /i not "!A!"=="n" (
    %V% -m pip install torch --index-url https://download.pytorch.org/whl/cu126 || %V% -m pip install torch --index-url https://download.pytorch.org/whl/cu121
    %V% gpu_check.py
  )
)
if not "%CUDA12%"=="True" if /i "%1"=="torch" (
  set /p A=No CUDA-12 GPU driver found. Install CPU-only PyTorch ^(about 200 MB^)? [y/N] 
  if /i "!A!"=="y" %V% -m pip install torch --index-url https://download.pytorch.org/whl/cpu
  %V% gpu_check.py
)
%V% -m pip freeze > "%MOLI_DATA%\lab\env-lab.txt"
%V% gpu_bench.py
echo Done. Run the lab any time with:  .venv\Scripts\python intelligence.py
pause
