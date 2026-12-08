@echo off
setlocal
cd /d "%~dp0"
title AgentForge AI - Launcher

echo.
echo ==========================================
echo       AGENTFORGE AI - LOCAL EDITION
echo ==========================================
echo.

where ollama >nul 2>nul
if errorlevel 1 (
  echo ERROR: Ollama CLI was not found. Install Ollama first.
  pause
  exit /b 1
)

echo Checking Ollama models...
ollama list
echo.
echo Confirm that qwen3:4b-instruct appears above.
echo.

if not exist ".venv\Scripts\python.exe" (
  echo Creating Python virtual environment...
  py -m venv .venv
  if errorlevel 1 (
    echo ERROR: Could not create virtual environment.
    pause
    exit /b 1
  )
)

echo Installing/checking Python dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo ERROR: Dependency installation failed. Check internet and retry.
  pause
  exit /b 1
)

echo Starting AgentForge AI backend in a new window...
start "AgentForge AI Backend" ".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
timeout /t 4 >nul
start "" "http://127.0.0.1:8000/"
echo.
echo AgentForge AI is starting. Keep the backend window open.
echo API documentation: http://127.0.0.1:8000/docs
pause
