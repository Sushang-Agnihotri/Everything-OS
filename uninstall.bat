@echo off
cd /d "%~dp0"
if exist .venv\Scripts\python.exe call "%~dp0stop.bat"
cd /d "%~dp0"
del /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\EverythingOS.cmd" 2>nul
if exist .venv rmdir /s /q .venv
if exist frontend\node_modules rmdir /s /q frontend\node_modules
echo Program packages removed.
echo.
echo Your data (tasks, settings, saved keys, output files) is in %USERPROFILE%\.everything-os
set /p A=Type DELETE to erase it permanently, or press Enter to keep it: 
if "%A%"=="DELETE" (rmdir /s /q "%USERPROFILE%\.everything-os" & echo Data deleted.) else echo Data kept.
pause
