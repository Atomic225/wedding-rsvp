@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
title Wedding RSVP - Automated WhatsApp Invite Sender

echo ============================================================
echo   Wedding RSVP - Automated WhatsApp Invite Sender (Rajgir)
echo ============================================================
echo.

cd /d "C:\Users\shubh\.gemini\antigravity\scratch\wedding_rsvp"

:: Locate Python (check venv first, then system python)
if exist "C:\Users\shubh\OneDrive\Documents\Desktop\smartkitchenai\.venv\Scripts\python.exe" (
    set "PY_CMD=C:\Users\shubh\OneDrive\Documents\Desktop\smartkitchenai\.venv\Scripts\python.exe"
) else (
    where python >nul 2>&1
    if %errorlevel%==0 (
        set "PY_CMD=python"
    ) else (
        echo [ERROR] Python is not found.
        pause
        exit /b 1
    )
)

:: Check Playwright and Requests
%PY_CMD% -c "import playwright, requests" >nul 2>&1
if not %errorlevel%==0 (
    echo [Setup] First-time setup: Installing Playwright and Requests...
    %PY_CMD% -m pip install --upgrade playwright requests
    echo [Setup] Installing Chromium for Playwright...
    %PY_CMD% -m playwright install chromium
    echo [Setup] Done!
    echo.
)

echo Choose a mode:
echo   [1] Dry-Run Preview (Safe - prints messages without opening WhatsApp)
echo   [2] Send Pending Invites Now (Uses local data\wedding_data.json)
echo   [3] Fetch Latest Guest List from GitHub and Send Now
echo.
set /p "CHOICE=Enter 1, 2, or 3: "

if "%CHOICE%"=="1" (
    echo.
    %PY_CMD% send_whatsapp_invites.py --dry-run
) else if "%CHOICE%"=="2" (
    echo.
    %PY_CMD% send_whatsapp_invites.py
) else if "%CHOICE%"=="3" (
    echo.
    %PY_CMD% send_whatsapp_invites.py --fetch-github
) else (
    echo Invalid choice. Exiting.
)

echo.
pause
endlocal
