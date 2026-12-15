@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "TARGET=%~dp0Secretary.html"
setlocal EnableDelayedExpansion
rem Ignore all arguments. Resolve system tools outside the extracted folder.
set "__APPDIR__="
if not "!SystemRoot:~1,2!"==":\" goto manual
if /i not "!__APPDIR__!"=="!SystemRoot!\System32\" if /i not "!__APPDIR__!"=="!SystemRoot!\SysWOW64\" goto manual
cd /d "!__APPDIR__!" >nul 2>&1 || goto manual

call :localPath
if errorlevel 1 goto manual
if not "!ATTR:~0,1!"=="-" goto manual
start "" "!TARGET!" >nul 2>&1 || goto manual
if not defined LOCALAPPDATA exit /b 0
set "TARGET=!LOCALAPPDATA!\WeChatSecretary"
call :localPath
if errorlevel 1 exit /b 0
if /i not "!ATTR:~0,1!"=="d" exit /b 0
start "" "!SystemRoot!\explorer.exe" /select,"!TARGET!" >nul 2>&1
exit /b 0

:manual
echo Extract both files to a trusted local folder and open Secretary.html.
pause
exit /b 1

:localPath
rem Only a drive root with a local volume name. Never pass a UNC path.
set "DRIVE="
for %%D in (A B C D E F G H I J K L M N O P Q R S T U V W X Y Z) do if /i "!TARGET:~0,3!"=="%%D:\" set "DRIVE=%%D:"
if not defined DRIVE exit /b 1
"!__APPDIR__!mountvol.exe" !DRIVE!\ /L >nul 2>&1 || exit /b 1
if not "!TARGET!"=="!TARGET:"=!" exit /b 1
if not "!TARGET:~259,1!"=="" exit /b 1
set "BASE=!DRIVE!\"
set "REST=!TARGET:~3!"
set "PART="

:nextChar
if not defined REST goto component
set "CHAR=!REST:~0,1!"
set "REST=!REST:~1!"
if "!CHAR!"=="\" goto component
if "!CHAR!"=="*" exit /b 1
if "!CHAR!"=="?" exit /b 1
if "!CHAR!"==":" exit /b 1
if "!CHAR!"=="/" exit /b 1
set "PART=!PART!!CHAR!"
goto nextChar

:component
rem Refuse a missing, redirected or offline component before descending.
if not defined PART exit /b 1
if "!PART:~-1!"=="." exit /b 1
if "!PART:~-1!"==" " exit /b 1
set "ATTR="
for %%F in ("!BASE!!PART!") do set "ATTR=%%~aF"
if not defined ATTR exit /b 1
if not "!ATTR:l=!"=="!ATTR!" exit /b 1
if not "!ATTR:o=!"=="!ATTR!" exit /b 1
if not defined REST exit /b 0
if /i not "!ATTR:~0,1!"=="d" exit /b 1
set "BASE=!BASE!!PART!\"
set "PART="
goto nextChar
