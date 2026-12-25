@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not defined FRIDAY_KLASORU if exist "%~dp0core\friday_agent.py" set "FRIDAY_KLASORU=%~dp0."
if not defined FRIDAY_KLASORU if exist "C:\Murat-MAYK\core\friday_agent.py" set "FRIDAY_KLASORU=C:\Murat-MAYK"
if not defined FRIDAY_KLASORU goto missing
if not exist "%FRIDAY_KLASORU%\.venv\Scripts\pythonw.exe" goto missing
start "" "%FRIDAY_KLASORU%\.venv\Scripts\pythonw.exe" -m code_chat
popd
exit /b 0

:missing
echo FRIDAY kurulumu bulunamadi. Once FRIDAY'i bir kez calistirin (C:\Murat-MAYK).
pause
popd
exit /b 1
