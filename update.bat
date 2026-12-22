@echo off
cd /d "%~dp0"
call "%~dp0stop.bat"
cd /d "%~dp0"
if not exist .git (
  echo You installed from a zip. Download the newest release from the project page, unzip it over this folder, then run install.bat.
  pause
  exit /b 0
)
if exist .git (git pull --ff-only || (echo Could not update from git. & pause & exit /b 1))
.venv\Scripts\python -m pip install --disable-pip-version-check -q -U -r requirements.txt || (pause & exit /b 1)
where npm >nul 2>&1 && (pushd frontend & call npm install & call npm run build & popd)
echo Updated. Run start.bat.
pause
