@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe (call "%~dp0install.bat" /quiet || exit /b 1)
start "" /d "%~dp0backend" "%~dp0.venv\Scripts\pythonw.exe" -m eos
echo Everything OS is starting. Your browser will open in a moment.
