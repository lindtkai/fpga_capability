@echo off
chcp 65001 >nul 2>&1
set FPGA_TOOLBOX_NO_ELEVATE=1
cd /d "%~dp0"
call run.bat %*
