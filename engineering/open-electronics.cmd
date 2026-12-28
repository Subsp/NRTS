@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
call "%~dp0open-workbench.cmd" --entry electronics %*
exit /b %errorlevel%
