@echo off
REM ============================================================
REM  MindStudy - create or update the .env file
REM  Double-click this file. It asks for nothing unless you pass a key.
REM ============================================================
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title MindStudy - settings

where py >nul 2>nul
if %errorlevel%==0 (
    set "PY=py -3"
) else (
    where python >nul 2>nul
    if %errorlevel%==0 (
        set "PY=python"
    ) else (
        echo [ERROR] Python was not found. Install it from python.org first.
        pause
        exit /b 1
    )
)

%PY% setup_env.py %*
if errorlevel 1 (
    pause
    exit /b 1
)

echo.
if not exist ".env" (
    echo [ERROR] .env was not created. Look at the messages above.
    pause
    exit /b 1
)
echo Created: %CD%\.env
echo Opening it in Notepad - check it, then close Notepad.
start notepad .env
pause
