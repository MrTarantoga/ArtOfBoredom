@echo off
rem Start Bob on Windows: start.bat   or   start.bat status
setlocal
cd /d "%~dp0"
if "%BOB_MODEL%"=="" set BOB_MODEL=qwen3:0.6b
if /i "%~1"=="status" (python bob.py status & exit /b)
where ollama >nul 2>&1 || (echo Ollama is missing. Install it from https://ollama.com/download & exit /b 1)
ollama list >nul 2>&1 || (echo Starting Ollama ... & start "" /B ollama serve & timeout /t 5 /nobreak >nul)
ollama list | findstr /b /c:"%BOB_MODEL% " >nul || ollama pull %BOB_MODEL%
python bob.py %*
