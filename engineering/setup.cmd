@echo off
setlocal
cd /d "%~dp0"
set "PYTHONPATH="
set "PYTHONHOME="
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
if not defined NRTS_PYTHON set "NRTS_PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%NRTS_PYTHON%" (
  if not "%NRTS_PYTHON%"=="%~dp0.venv\Scripts\python.exe" goto fail
  if defined NRTS_BOOTSTRAP_PYTHON (
    "%NRTS_BOOTSTRAP_PYTHON%" -I -m venv "%~dp0.venv"
  ) else (
    where py.exe >nul 2>&1
    if errorlevel 1 (
      python -I -m venv "%~dp0.venv"
    ) else (
      py -3.12 -I -m venv "%~dp0.venv"
    )
  )
  if errorlevel 1 goto fail
)
"%NRTS_PYTHON%" -I -B -c "import sys; assert sys.version_info[:2] == (3,12), 'Use Python 3.12'"
if errorlevel 1 goto fail
"%NRTS_PYTHON%" -I -B -m pip install --require-virtualenv --disable-pip-version-check --no-input -r requirements.txt
if errorlevel 1 goto fail
"%NRTS_PYTHON%" -I -B -X utf8 tools\restore.py %*
if errorlevel 1 goto fail
call start.cmd --check
if errorlevel 1 goto fail
echo Ready. Run open-workbench.cmd.
exit /b 0
:fail
echo Setup failed. See README.md for prerequisites and offline installation.
if "%~1"=="" pause
exit /b 1

