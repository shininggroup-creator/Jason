@echo off
setlocal DisableDelayedExpansion
set "ROOT=%~dp0"
cd /d "%SystemRoot%\System32" || exit /b 1
set "NODEEXE="
for %%I in (node.exe) do set "NODEEXE=%%~$PATH:I"
if not defined NODEEXE goto browser
"%NODEEXE%" "%ROOT%tools\build-trial.cjs"
if errorlevel 1 goto failed
start "" "%ROOT%Trial-317\Secretary-v0.317.html"
exit /b 0
:browser
if not exist "%ROOT%Try-Latest.html" goto failed
start "" "%ROOT%Try-Latest.html"
exit /b 0
:failed
pause
exit /b 1
