@echo off
setlocal DisableDelayedExpansion
set "ROOT=%~dp0"
cd /d "%SystemRoot%\System32" || exit /b 1
if not exist "%ROOT%serve.py" goto missing
set "PYEXE="
for %%I in (python.exe) do set "PYEXE=%%~$PATH:I"
if not defined PYEXE goto fallback
if /i not "%PYEXE:WindowsApps=%"=="%PYEXE%" goto fallback
"%PYEXE%" -I -B -S "%ROOT%serve.py" --open-browser
if errorlevel 1 goto failed
exit /b 0
:failed
pause
exit /b 1
:missing
echo Please extract the full ZIP before launching.
pause
exit /b 2
:fallback
if not exist "%ROOT%Secretary.html" goto missing
start "" "%ROOT%Secretary.html"
exit /b %errorlevel%
