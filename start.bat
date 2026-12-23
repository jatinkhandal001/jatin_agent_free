@echo off
cd /d "%~dp0"
if not exist .venv py -3 -m venv .venv
call .venv\Scripts\activate
pip install -q -r requirements.txt
where node >nul 2>nul
if %errorlevel%==0 (
    cd frontend
    if not exist node_modules call npm install
    call npm run build
    cd ..
)
python run.py
pause
