@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONNOUSERSITE=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONUTF8=1"
set "PYTHONPATH=%~dp0v2"
set "PYTHONHOME="
if not defined NRTS_PROJECTS set "NRTS_PROJECTS=%~dp0data"
if not defined NRTS_STUDIO_HOME set "NRTS_STUDIO_HOME=%~dp0."
if not defined NRTS_STUDIO_SCRATCH if defined LOCALAPPDATA set "NRTS_STUDIO_SCRATCH=%LOCALAPPDATA%\Temp"
if not defined NRTS_PYTHON set "NRTS_PYTHON=%~dp0.venv\Scripts\python.exe"
set "NRTS_RUNTIME=%~dp0runtime"
if not exist "%NRTS_PYTHON%" goto fail
"%NRTS_PYTHON%" -P -B -X utf8 -m nrts.engineering %*
if errorlevel 1 goto fail
exit /b 0
:fail
echo Run setup.cmd and check Python 3.12, Java 21 and Git. See README.md.
if "%~1"=="" pause
exit /b 1

