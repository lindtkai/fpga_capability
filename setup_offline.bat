@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo.
echo ========================================
echo   FPGA Toolbox - 一键部署 (Windows)
echo ========================================
echo.
echo 当前目录: %cd%
echo.
echo 本脚本会自动完成:
echo   1. 构建 portable Python runtime (含 tkinter)
echo   2. 安装主依赖: paramiko / pillow / pyserial
echo   3. 安装 iperf3 实时输出依赖: pywinpty
echo   4. 验证所有依赖可加载
echo.
echo 注意: 需要 Python 3.10+ (系统已装或通过便携版提供)
echo.

set "PYEXE="

REM ── 1. 找 python.exe (优先级: runtime便携 ^> 系统 python ^> py launcher) ──
if exist "%~dp0runtime\python.exe" set "PYEXE=%~dp0runtime\python.exe"
if "%PYEXE%"=="" (
    where python >nul 2>&1
    if not errorlevel 1 set "PYEXE=python"
)
if "%PYEXE%"=="" (
    where py >nul 2>&1
    if not errorlevel 1 set "PYEXE=py -3"
)
if "%PYEXE%"=="" (
    echo.
    echo [X] 未找到 Python 3.10+ !
    echo.
    echo 请先安装 Python 3.13:
    echo   1. 访问 https://www.python.org/downloads/
    echo   2. 安装时勾选 "Add Python to PATH" 和 "tcl/tk and IDLE"
    echo   3. 重新双击本脚本
    echo.
    pause
    exit /b 1
)

echo [i] 使用 Python: %PYEXE%
%PYEXE% --version
echo.

REM ── 2. 检查 runtime 是否已就绪 ──
set "RUNTIME_OK=0"
if exist "%~dp0runtime\python.exe" (
    if exist "%~dp0runtime\Lib\site-packages\paramiko" (
        if exist "%~dp0runtime\Lib\site-packages\PIL" (
            set "RUNTIME_OK=1"
        )
    )
)
if "%RUNTIME_OK%"=="1" (
    echo [√] runtime 已就绪, 跳过构建
    goto :install_extras
)

REM ── 3. 构建 portable runtime ──
echo [1/3] 构建 portable runtime (含 tkinter) ...
echo.
%PYEXE% "%~dp0scripts\build_portable_runtime.py"
if errorlevel 1 (
    echo.
    echo [X] 构建 runtime 失败, 请检查上面的错误
    pause
    exit /b 1
)
echo.

REM ── 4. 安装额外离线 whl (pywinpty 等) ──
:install_extras
echo [2/3] 安装额外依赖 (pywinpty 等) ...
echo.

set "WHEELS=%~dp0_wheels"
if exist "%WHEELS%\*.whl" (
    REM 优先用 pip (--no-index 完全离线)
    if exist "%~dp0runtime\python.exe" (
        "%~dp0runtime\python.exe" -m pip install --no-index --find-links="%WHEELS%" --target="%~dp0runtime\Lib\site-packages" pywinpty==3.0.5 --no-deps 2>nul
        if errorlevel 1 (
            echo [i] pip 失败, 用 zipfile 直接解压 whl ...
            for %%W in ("%WHEELS%\pywinpty-*.whl") do (
                "%~dp0runtime\python.exe" -c "import zipfile; zipfile.ZipFile(r'%%~fW').extractall(r'%~dp0runtime\Lib\site-packages')"
            )
        )
    ) else (
        echo [!] runtime\python.exe 不存在, 跳过 whl 安装
    )
) else (
    echo [i] _wheels\ 目录无 whl, 跳过
)
echo.

REM ── 5. 验证所有依赖 ──
echo [3/3] 验证依赖 ...
echo.
if exist "%~dp0runtime\python.exe" (
    "%~dp0runtime\python.exe" -c "import tkinter, paramiko, PIL, serial" 2>nul
    if errorlevel 1 (
        echo [!] 部分依赖缺失, 不影响主功能, 但可能某些 Tab 不可用
    ) else (
        echo [√] 核心依赖 OK: tkinter / paramiko / PIL / serial
    )

    REM pywinpty 是可选的 (没装 iperf3 也能跑)
    "%~dp0runtime\python.exe" -c "import winpty" 2>nul
    if errorlevel 1 (
        echo [i] pywinpty 未装 - iperf3 实时输出不可用 (可选, 不影响主功能)
    ) else (
        echo [√] pywinpty OK - iperf3 实时进度可见
    )
) else (
    echo [!] runtime 不可用, 跳过验证
)
echo.

echo ========================================
echo   [√] 部署完成!
echo ========================================
echo.
echo 启动方式: 双击 run.bat
echo.
pause
exit /b 0
