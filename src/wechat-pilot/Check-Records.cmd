@echo off
setlocal DisableDelayedExpansion
set "ROOT=%~dp0"
cd /d "%SystemRoot%\System32" || exit /b 1
if not exist "%ROOT%voice\check_records.py" goto missing
if not exist "%ROOT%voice\copy_integrity.py" goto missing
if not exist "%ROOT%voice\voice_merge.py" goto missing
if not exist "%ROOT%Secretary.html" goto missing
if not exist "%ROOT%tools\verify-tables.cjs" goto missing
if not exist "%ROOT%voice\record_report.py" goto missing
if not exist "%ROOT%voice\check_copy.py" goto missing
set "PYEXE="
for %%I in (python.exe) do set "PYEXE=%%~$PATH:I"
if not defined PYEXE goto missing
if /i not "%PYEXE:WindowsApps=%"=="%PYEXE%" goto missing
"%PYEXE%" -I -B -S -c "import sys;sys.exit(0 if sys.version_info >= (3,10) else 1)" 2>nul
if errorlevel 1 goto missing
"%PYEXE%" -I -B -S "%ROOT%voice\check_records.py" --pick 2>nul
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
:missing
echo Extract the entire package. An existing Python 3.10 or newer is required.
pause
exit /b 1
