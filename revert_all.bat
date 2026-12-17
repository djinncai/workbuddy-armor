@echo off
setlocal
cd /d "%~dp0"
echo === WB-ARMOR revert-all ===
tasklist /FI "IMAGENAME eq WorkBuddy-app.exe" 2>nul | find /I "WorkBuddy-app.exe" >nul
if not errorlevel 1 (
  echo [ERROR] WorkBuddy is running. Quit it completely and run again.
  pause
  exit /b 1
)
python "%~dp0tools\apply_l1.py" --revert
python "%~dp0tools\patch_templates.py" revert
python "%~dp0tools\patch_product_prompts.py" revert
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0uninstall.ps1"
echo.
echo DONE. WorkBuddy restored to stock.
pause
