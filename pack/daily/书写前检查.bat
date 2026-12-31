@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"
echo May write $1=255
echo Disconnect InkCraft from the plotter first.
".venv\Scripts\python.exe" -X utf8 precheck.py --fix
if errorlevel 1 goto failed
if not defined JG_NO_PAUSE pause
exit /b 0
:failed
echo Not ready. No launch. See error above.
if not defined JG_NO_PAUSE pause
exit /b 1
