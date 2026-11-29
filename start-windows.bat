@echo off
REM ============================================================
REM  MindStudy - one-click launcher for Windows
REM  Just double-click this file.
REM  First run: creates the environment and installs packages.
REM ============================================================
setlocal
cd /d "%~dp0"
title MindStudy

echo.
echo ============================================
echo    MindStudy
echo    starting... (first run can take a few minutes)
echo ============================================
echo.

REM ---------- 1) find Python ----------
where py >nul 2>nul
if %errorlevel%==0 (
    set "PY=py -3"
) else (
    where python >nul 2>nul
    if %errorlevel%==0 (
        set "PY=python"
    ) else (
        echo [ERROR] Python was not found.
        echo         Install it from python.org and tick "Add python.exe to PATH".
        pause
        exit /b 1
    )
)

REM ---------- 2) system Python already has the packages? then no venv ----------
%PY% -c "import fastapi, sqlalchemy, pymupdf" >nul 2>nul
if %errorlevel%==0 (
    echo [1/3] Packages found on system Python - no virtual environment needed.
    goto env_ready
)

REM ---------- 2b) create virtual environment (first run only) ----------
if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating virtual environment...
    %PY% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Could not create the virtual environment.
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"

REM ---------- 3) install packages (only if missing) ----------
python -c "import fastapi, sqlalchemy, pymupdf" >nul 2>nul
if errorlevel 1 (
    echo [2/3] Installing packages... (a few minutes, needs internet)
    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Package installation failed. Check your internet connection.
        pause
        exit /b 1
    )
) else (
    echo [2/3] Packages already installed.
)

:env_ready
REM ---------- 4) settings file ----------
if not exist ".env" (
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
        echo [3/3] Created .env from .env.example
        echo       ^(change SECRET_KEY before real use - see RAHNAMA.md^)
    )
) else (
    echo [3/3] .env already exists.
)

REM ---------- 5) show addresses (for phone / other computer) ----------
if not defined PORT set PORT=8000
echo.
echo ==== addresses ====
echo    this computer :  http://localhost:%PORT%
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do (
    for /f "tokens=1" %%b in ("%%a") do echo    phone / other :  http://%%b:%PORT%
)
echo    (shortest: run "set PORT=80" before this file, then open http://localhost)
echo.
echo    demo account  :  demo / demo12345   (only if you kept the database)
echo.

REM ---------- 6) open the browser after 4 seconds ----------
start "" cmd /c "timeout /t 4 >nul & start http://localhost:%PORT%"

echo ============================================
echo    Server is running.
echo    Stop with Ctrl + C or close this window.
echo ============================================
echo.

python -m uvicorn main:app --host 0.0.0.0 --port %PORT%

echo.
echo Server stopped.
pause
