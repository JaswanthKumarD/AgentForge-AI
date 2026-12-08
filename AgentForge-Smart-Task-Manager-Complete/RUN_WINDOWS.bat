@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\activate.bat (
  py -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload --port 8001
pause
