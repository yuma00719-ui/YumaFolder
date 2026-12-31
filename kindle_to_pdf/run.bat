@echo off
cd /d "%~dp0"
if not exist .venv\installed (
    py -3 -m venv .venv || goto :error
    .venv\Scripts\python -m pip install -r requirements.txt || goto :error
    type nul > .venv\installed
)
.venv\Scripts\python main.py %*
pause
exit /b
:error
echo Setup failed. Please check that Python 3 is installed.
pause
exit /b 1
