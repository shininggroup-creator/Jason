@echo off
setlocal DisableDelayedExpansion
set "ROOT=%~dp0"
cd /d "%SystemRoot%\System32" || exit /b 1
if not exist "%ROOT%tools\check_backup.py" goto missing
set "PYEXE="
for %%I in (python.exe) do set "PYEXE=%%~$PATH:I"
if not defined PYEXE goto fallback
if /i not "%PYEXE:WindowsApps=%"=="%PYEXE%" goto fallback
"%PYEXE%" -I -B -S "%ROOT%tools\check_backup.py"
if errorlevel 1 goto failed
pause
exit /b 0
:failed
pause
exit /b 1
:missing
echo Please extract the full ZIP before launching.
pause
exit /b 2
:fallback
echo Python unavailable. Check backup status inside WeChat.
pause
exit /b 1
