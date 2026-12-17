@echo off
setlocal
cd /d "%~dp0"
set "PY=python"
python --version >nul 2>&1
if errorlevel 1 set "PY=py -3"
%PY% --version >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Python 3 not found. Install Python 3.10+ and add it to PATH.
  pause
  exit /b 1
)
echo === WB-ARMOR doctor (pre-flight) ===
%PY% "%~dp0tools\doctor.py"
if errorlevel 1 (
  echo.
  echo [ERROR] Pre-flight check failed. Fix the blockers above, then re-run.
  pause
  exit /b 1
)
echo.
echo === WB-ARMOR L1 host patch (build + install + shortcut) ===
%PY% "%~dp0tools\apply_l1.py"
if errorlevel 1 (
  echo APPLY FAILED. Run host_revert.bat to restore originals.
  pause
  exit /b 1
)
%PY% "%~dp0tools\l1_status.py"
echo.
echo Done. Restart WorkBuddy from the Desktop/Start Menu shortcut.
pause
