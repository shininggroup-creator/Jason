@echo off
setlocal DisableDelayedExpansion
set "ROOT=%~dp0"
cd /d "%SystemRoot%\System32" || exit /b 1
set "NODEEXE="
for %%I in (node.exe) do set "NODEEXE=%%~$PATH:I"
if not defined NODEEXE goto missing
"%NODEEXE%" "%ROOT%tools\trial-313.cjs"
if errorlevel 1 goto failed
start "" "%ROOT%Trial-313\Secretary-v0.313.html"
exit /b 0
:missing
echo This trial needs an existing Node.js 18 or newer. The original Secretary.html still works offline.
:failed
pause
exit /b 1
