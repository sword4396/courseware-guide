@echo off
rem ============================================================
rem  Courseware -> Study Guide
rem
rem  Double-click this file. It starts a local server and opens
rem  the browser; drag a .pptx or .pdf onto the page.
rem
rem  If python is not found, edit the PY line below and put the
rem  full path to your python.exe.
rem ============================================================
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONIOENCODING=utf-8

set "PY=python"
"%PY%" -c "import sys" >nul 2>&1
if errorlevel 1 (
  set "PY=py -3"
  py -3 -c "import sys" >nul 2>&1
)
rem fell back to the python bundled with DeepSeek Harness, if present
if errorlevel 1 (
  if exist "%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe" (
    set "PY=%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
  )
)
"%PY%" -c "import sys" >nul 2>&1
if errorlevel 1 (
  echo [x] Python not found.
  echo     Install Python 3.9+ with "Add python.exe to PATH",
  echo     or edit this file and set PY to the full path.
  pause
  exit /b 1
)

echo.
echo   Starting local app, the browser will open in a moment...
echo   Close this window to stop it.
echo.
"%PY%" "src\server.py"
pause
