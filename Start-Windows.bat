@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto check
py -3 -m venv .venv
if not errorlevel 1 goto check
python -m venv .venv
if errorlevel 1 goto failed
:check
".venv\Scripts\python.exe" -c "import PIL, ijson" >nul 2>&1
if not errorlevel 1 goto launch
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
:launch
".venv\Scripts\python.exe" bot.py
pause
exit /b
:failed
echo Install Python 3.12 from python.org with the launcher and check your internet connection. Then try again.
pause
exit /b 1
