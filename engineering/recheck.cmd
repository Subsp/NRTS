@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONPATH=%~dp0v2"
set "DESK_RUNTIME=%~dp0runtime"
set "NRTS_RUNTIME=%~dp0runtime"
set "NRTS_STORAGE=%~dp0local-tests"
set "NRTS_STUDIO_HOME=%~dp0."
set "NRTS_PROJECTS=%~dp0local-tests\projects"
set "NRTS_OPENSYSML=%~dp0runtime\sysml.exe"
set "NRTS_SYSML=%~dp0runtime\nrts\sysmlv2.exe"
set "NRTS_LIB=%~dp0runtime\nrts\library"
set "NRTS_TEST_APOLLO_ROOT=%~dp0examples\apollo"
set "NRTS_REGISTER_DIR=%~dp0examples\register"
set "SYSMLV2_CACHE_DIR=%~dp0local-tests\compiler-cache"
set "PYTHONNOUSERSITE=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONUTF8=1"
set "PYTHONHOME="
if not defined NRTS_PYTHON set "NRTS_PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%NRTS_STORAGE%\temp" mkdir "%NRTS_STORAGE%\temp"
set "TMP=%NRTS_STORAGE%\temp"
set "TEMP=%TMP%"
set "PATH=%PATH%;%ProgramFiles%\Git\cmd"
"%NRTS_PYTHON%" -I -B -X utf8 tools\restore.py --check
if errorlevel 1 exit /b 1
"%NRTS_PYTHON%" -P -B -X utf8 -m unittest discover -s tests -v
exit /b %errorlevel%

