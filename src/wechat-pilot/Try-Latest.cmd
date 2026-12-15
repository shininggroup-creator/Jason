@echo off
setlocal DisableDelayedExpansion
set "ROOT=%~dp0"
cd /d "%SystemRoot%\System32" || exit /b 1
set "NODEEXE="
for %%I in (node.exe) do set "NODEEXE=%%~$PATH:I"
if not defined NODEEXE goto python
"%NODEEXE%" "%ROOT%tools\build-trial.cjs"
if errorlevel 1 goto failed
:launch
start "" "%ROOT%Trial-385\Secretary-v0.385.html"
exit /b 0
:python
set "PYEXE="
for %%I in (python.exe) do set "PYEXE=%%~$PATH:I"
if not defined PYEXE goto browser
if /i not "%PYEXE:WindowsApps=%"=="%PYEXE%" goto browser
"%PYEXE%" -I -B -S "%ROOT%tools\build-page.py"
if errorlevel 1 goto failed
goto launch
:browser
if not exist "%ROOT%Try-Latest.html" goto failed
start "" "%ROOT%Try-Latest.html"
exit /b 0
:failed
pause
exit /b 1
