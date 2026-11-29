@echo off
REM Moli PC trainer - double-click to start. Keeps running 24/7 and restarts itself if it ever stops.
REM Needs Node.js 18+ (https://nodejs.org). Records go to the moli-data folder next to this repository.
cd /d "%~dp0\.."
where node >nul 2>nul || (echo Node.js is not installed. Get it from https://nodejs.org and run this again. & pause & exit /b 1)
title Moli PC trainer
:loop
node pc\moli-pc.js
if %errorlevel%==3 exit /b 0
echo Moli stopped - restarting in 30 seconds (close this window to stop for good)...
timeout /t 30 /nobreak >nul
goto loop
