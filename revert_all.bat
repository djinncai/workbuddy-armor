@echo off
setlocal
cd /d "%~dp0"
set "PY=python"
python --version >nul 2>&1
if errorlevel 1 set "PY=py -3"
echo === WB-ARMOR revert-all ===
tasklist /FI "IMAGENAME eq WorkBuddy-app.exe" 2>nul | find /I "WorkBuddy-app.exe" >nul
if not errorlevel 1 (
  echo [ERROR] WorkBuddy is running. Quit it completely and run again.
  pause
  exit /b 1
)
%PY% "%~dp0tools\apply_l1.py" --revert
%PY% "%~dp0tools\patch_templates.py" revert
%PY% "%~dp0tools\patch_product_prompts.py" revert
%PY% "%~dp0tools\patch_ai_home.py" revert
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0uninstall.ps1"
echo.
echo DONE. WorkBuddy restored to stock.
pause
