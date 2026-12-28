@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
if not defined NRTS_PROJECTS set "NRTS_PROJECTS=%~dp0studio-data"
if not defined NRTS_DESK_LABEL set "NRTS_DESK_LABEL=公开演练库 · 1.2.0"
call "%~dp0start.cmd" %*
exit /b %errorlevel%

