@echo off
setlocal DisableDelayedExpansion
set "ROOT=%~dp0"
cd /d "%SystemRoot%\System32" || exit /b 1
set "NODEEXE="
for %%I in (node.exe) do set "NODEEXE=%%~$PATH:I"
if not defined NODEEXE goto fallback
if not exist "%ROOT%tools\verify-tables.cjs" goto fallback
set "NODE_OPTIONS="
set "NODE_PATH="
"%NODEEXE%" "%ROOT%tools\verify-tables.cjs" --local --verify-flow
set "EXITCODE=%ERRORLEVEL%"
pause
exit /b %EXITCODE%
:fallback
echo Please open Secretary.html and select the four local CSV files.
pause
exit /b 2
