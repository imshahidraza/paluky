@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto install
set "PY="
for %%V in (3.13 3.12 3.11 3.10) do if not defined PY py -%%V -c "pass" >nul 2>&1 && set "PY=py -%%V"
if not defined PY python -c "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>&1 && set "PY=python"
if not defined PY goto nopython
%PY% -m venv .venv || goto failed

:install
if exist ".venv\installed.txt" fc /b requirements.txt ".venv\installed.txt" >nul 2>&1 && goto run
echo Setting up Paluky. The first time takes a few minutes...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto failed
copy /y requirements.txt ".venv\installed.txt" >nul

:run
".venv\Scripts\python.exe" -m paluky %*
if errorlevel 1 pause
exit /b

:nopython
echo Paluky needs Python 3.10, 3.11, 3.12 or 3.13.
echo Get it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
pause
exit /b 1

:failed
echo Setup didn't finish. Check your internet connection and run start.bat again.
pause
exit /b 1
