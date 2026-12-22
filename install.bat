@echo off
setlocal
cd /d "%~dp0"
echo Installing Everything OS...
set PY=
for %%c in ("py -3" "python") do if not defined PY (%%~c -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" >nul 2>&1 && set "PY=%%~c")
if not defined PY (
  echo Python 3.11 or newer is required. Install it from https://www.python.org/downloads/
  echo or run: winget install Python.Python.3.12
  goto fail
)
if not exist .venv\Scripts\python.exe (%PY% -m venv .venv || goto fail)
echo Downloading Python packages...
.venv\Scripts\python -m pip install --disable-pip-version-check -q -r requirements.txt || goto fail
if not exist frontend\dist\index.html (
  where npm >nul 2>&1 || (echo The interface is not built and Node.js is missing. Install it from https://nodejs.org & goto fail)
  pushd frontend
  call npm install || (popd & goto fail)
  call npm run build || (popd & goto fail)
  popd
)
echo.
echo Installed. No AI model was downloaded; set one up inside the app under Settings.
echo Run start.bat to open Everything OS.
if not "%~1"=="/quiet" pause
exit /b 0
:fail
echo.
echo Installation did not finish. See the message above.
if not "%~1"=="/quiet" pause
exit /b 1
