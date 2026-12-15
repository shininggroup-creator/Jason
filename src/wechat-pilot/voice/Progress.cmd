@echo off
setlocal DisableDelayedExpansion
set "ROOT=%~dp0"
cd /d "%SystemRoot%\System32" || exit /b 1
if not exist "%ROOT%voice_run.py" goto missing
if not exist "%ROOT%voice_plan.py" goto missing
if not exist "%ROOT%voice_merge.py" goto missing
set "PYEXE="
for %%I in (python.exe) do set "PYEXE=%%~$PATH:I"
if not defined PYEXE goto missing
if /i not "%PYEXE:WindowsApps=%"=="%PYEXE%" goto missing
"%PYEXE%" -E -B -S "%ROOT%voice_run.py" --mode status --summary --speed 2>nul
set "RESULT=%ERRORLEVEL%"
if "%RESULT%"=="1" echo Check the folder and Python version. No request was sent.
pause
exit /b %RESULT%
:missing
echo Extract all files first. An existing Python 3.10 or newer is needed.
pause
exit /b 2
