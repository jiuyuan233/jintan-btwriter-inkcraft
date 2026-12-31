@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONOPTIMIZE="
set "PYTHONDONTWRITEBYTECODE=1"
set "APP=%INKCRAFT_ROOT%"
if not "%~1"=="" set "APP=%~1"
if /I "%~1"=="--inkcraft" set "APP=%~2"
if /I "%~1"=="--inkcraft" if "%~2"=="" goto missing
if not defined APP for %%D in ("..\inkcraft-windows" "inkcraft-windows" ".." "%USERPROFILE%\Documents\miyu\inkcraft-windows" "%USERPROFILE%\Downloads\inkcraft-windows" "%USERPROFILE%\Desktop\inkcraft-windows" "%USERPROFILE%\Documents\inkcraft-windows") do if not defined APP if exist "%%~fD\.venv\Scripts\python.exe" if exist "%%~fD\backend\inkcraft\__init__.py" set "APP=%%~fD"
if not defined APP goto missing
for %%D in ("%APP%") do set "APP=%%~fD"
set "PY=%APP%\.venv\Scripts\python.exe"
if not exist "%PY%" goto missing
if not exist "%APP%\backend\inkcraft\__init__.py" goto missing
"%PY%" -X utf8 "pack\scripts\_adapt_check.py" --inkcraft "%APP%"
if errorlevel 1 goto failed
"%PY%" -X utf8 "pack\scripts\_e2e_check.py" --inkcraft "%APP%"
if errorlevel 1 goto failed
"%PY%" -X utf8 "pack\scripts\_consistency_check.py" --inkcraft "%APP%"
if errorlevel 1 goto failed
"%PY%" -X utf8 "pack\scripts\stem_check.py" --inkcraft "%APP%" --installed
if errorlevel 1 goto failed
echo [OK] Offline checks complete. No printer commands sent.
if not defined JG_NO_PAUSE pause
exit /b 0
:missing
echo Install InkCraft 2.3 first. Drag its folder onto this BAT file.
:failed
echo [FAILED] Check the message above.
if not defined JG_NO_PAUSE pause
exit /b 1
