@echo off
chcp 65001 >nul
title JinGan BtWriter - self check
cd /d "%~dp0"

if exist "..\.venv\Scripts\python.exe" (
    set "PY=..\.venv\Scripts\python.exe"
) else (
    where py >nul 2>nul && set "PY=py"
)
if not defined PY (
    echo [ERROR] Python not found.
    pause
    exit /b 1
)

echo ===== 1) machine profile check =====
%PY% "pack\scripts\_adapt_check.py" %*
echo.
echo ===== 2) end-to-end gcode check =====
%PY% "pack\scripts\_e2e_check.py" %*
echo.
echo ===== 3) consistency check =====
%PY% "pack\scripts\_consistency_check.py" %*
echo.
pause
