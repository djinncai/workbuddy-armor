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
echo === WB-ARMOR apply-all (L1 host + templates + product prompts + SOUL/skill) ===
net session >nul 2>&1
if errorlevel 1 echo [warn] Not elevated - if writing Program Files fails, right-click this bat and pick "Run as administrator".
tasklist /FI "IMAGENAME eq WorkBuddy-app.exe" 2>nul | find /I "WorkBuddy-app.exe" >nul
if not errorlevel 1 (
  echo [ERROR] WorkBuddy is running. Quit it completely ^(tray - Quit^) and run again.
  pause
  exit /b 1
)
%PY% "%~dp0tools\apply_l1.py"
if errorlevel 1 goto fail
%PY% "%~dp0tools\patch_templates.py" apply
if errorlevel 1 goto fail
%PY% "%~dp0tools\patch_product_prompts.py" apply
if errorlevel 1 goto fail
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
if errorlevel 1 goto fail
echo.
echo DONE. Start WorkBuddy from the Desktop/Start Menu shortcut, then run:
echo   %PY% tools\verify_armor.py
pause
exit /b 0
:fail
echo.
echo APPLY FAILED. Run revert_all.bat to restore.
pause
exit /b 1
