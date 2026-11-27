@echo off
chcp 65001 >nul
title Wedding RSVP & Guest Logistics - Streamlit
echo ========================================================
echo   ✦ WEDDING RSVP & GUEST LOGISTICS (STREAMLIT) ✦
echo ========================================================
echo.
cd /d "C:\Users\shubh\.gemini\antigravity\scratch\wedding_rsvp"

echo Starting Streamlit app on http://localhost:8501 ...
echo Admin PIN is: 1234
echo.

"C:\Users\shubh\OneDrive\Documents\Desktop\smartkitchenai\.venv\Scripts\streamlit.exe" run app.py --server.port 8501

pause
