@echo off
setlocal

set "ROOT=%~dp0"
set "PYTHON=%ROOT%..\.venv\Scripts\python.exe"

if not exist "%PYTHON%" (
  echo Python environment not found at %PYTHON%
  echo Create the venv in the repo root: python -m venv .venv
  pause
  exit /b 1
)

start "Hurricane App" "%PYTHON%" -m hurricane_model.api

timeout /t 2 >nul
start "Hurricane UI" http://127.0.0.1:8000/

endlocal
