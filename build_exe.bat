@echo off
cd /d "%~dp0"
call .venv\Scripts\activate
pip install pyinstaller
if not exist frontend\dist (
    where node >nul 2>nul
    if errorlevel 1 (
        echo Node.js is required to build the frontend.
        exit /b 1
    )
    cd frontend
    if not exist node_modules call npm install
    call npm run build
    cd ..
)
pyinstaller --noconsole --onefile --name OmniAgent --add-data "frontend\dist;frontend\dist" run.py
echo Your app is dist\OmniAgent.exe
pause
