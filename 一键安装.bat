@echo off
chcp 65001 >nul
title JinGan BtWriter - InkCraft one-click install
cd /d "%~dp0"

echo ============================================
echo   JinGan BtWriter - InkCraft install
echo ============================================
echo.

set "INKROOT=%~1"
if "%INKROOT%"=="" set "INKROOT=%INKCRAFT_ROOT%"

REM Prefer the InkCraft venv python if present next to this script's parent
set "PY="
if exist "..\.venv\Scripts\python.exe" set "PY=..\.venv\Scripts\python.exe"
if not defined PY if exist "%INKROOT%\.venv\Scripts\python.exe" set "PY=%INKROOT%\.venv\Scripts\python.exe"
if not defined PY (
    where py >nul 2>nul && set "PY=py"
)
if not defined PY (
    echo [ERROR] Python not found. Install Python 3.10+ first.
    pause
    exit /b 1
)

echo Using: %PY%
if not "%INKROOT%"=="" (
    %PY% "pack\scripts\install_all.py" --inkcraft "%INKROOT%"
) else (
    %PY% "pack\scripts\install_all.py"
)
echo.
pause
