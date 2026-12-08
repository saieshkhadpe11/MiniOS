@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Create and install the local virtual environment using the README instructions.
    exit /b 1
)
".venv\Scripts\python.exe" -m streamlit run dashboard/app.py %*
exit /b %errorlevel%
