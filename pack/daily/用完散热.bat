@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
echo Disconnect InkCraft from the plotter first.
".venv\Scripts\python.exe" -X utf8 precheck.py --cool
if errorlevel 1 goto failed
pause
exit /b 0
:failed
echo Not ready. No launch. See error above.
pause
exit /b 1
