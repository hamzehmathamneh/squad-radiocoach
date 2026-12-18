@echo off
setlocal
title Squad RadioCoach
cd /d "%~dp0"
set "ENV=%USERPROFILE%\.radio-coach\venv2"
fc /b requirements.txt "%ENV%\ready.txt" >nul 2>&1 && goto run

echo Setting up. This happens on the first start and after some updates. It needs internet.
if exist "%ENV%\Scripts\python.exe" goto install
set "PY="
for %%v in (3.13 3.12 3.11) do if not defined PY (py -%%v -c "" >nul 2>&1 && set "PY=py -%%v")
if not defined PY (
  echo.
  echo Python 3.11, 3.12 or 3.13 is needed. Get it from https://www.python.org/downloads/ and start this again.
  pause
  exit /b 1
)
%PY% -m venv "%ENV%" || goto failed
:install
"%ENV%\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto failed
copy /y requirements.txt "%ENV%\ready.txt" >nul

:run
start "" "%ENV%\Scripts\pythonw.exe" gui.py %*
exit /b

:failed
echo.
echo Setup did not finish. Check your internet connection and start this again.
pause
exit /b 1
