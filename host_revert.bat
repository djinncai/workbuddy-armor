@echo off
setlocal
cd /d "%~dp0"
echo === WB-ARMOR L1 host revert ===
tasklist /FI "IMAGENAME eq WorkBuddy-app.exe" 2>nul | find /I "WorkBuddy-app.exe" >nul
if not errorlevel 1 (
  echo WorkBuddy is running. Quit it completely first, then run this again.
  pause
  exit /b 1
)
python "%~dp0tools\apply_l1.py" --revert
python "%~dp0tools\l1_status.py"
pause
