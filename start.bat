@echo off
chcp 65001 >nul
setlocal

set "PROJECT_DIR=%~dp0"
set "PROJECT_DIR=%PROJECT_DIR:~0,-1%"
set "BOSS_PORT=8010"

cd /d "%PROJECT_DIR%" || (echo [ERROR] 项目目录不存在 & pause & exit /b 1)

echo ============================================
echo  lakejobai Web 控制台启动脚本
echo ============================================
echo.

echo [1/4] 项目目录: %PROJECT_DIR%
set "PY_CMD=python"
if exist "%PROJECT_DIR%\.venv\Scripts\python.exe" set "PY_CMD=%PROJECT_DIR%\.venv\Scripts\python.exe"
"%PY_CMD%" --version >nul 2>&1
if errorlevel 1 (
  echo [ERROR] 未找到 Python 解释器: %PY_CMD%
  pause
  exit /b 1
)
echo       解释器: %PY_CMD%
echo.

echo [2/4] 检查依赖与浏览器内核...
"%PY_CMD%" -c "import fastapi, uvicorn, yaml, bs4, lxml, websockets, playwright" 2>nul
if errorlevel 1 (
  echo [WARN] 依赖缺失，正在安装...
  "%PY_CMD%" -m pip install -e "%PROJECT_DIR%"
  if errorlevel 1 (echo [ERROR] 安装失败 & pause & exit /b 1)
)
"%PY_CMD%" -c "import sys; from core.browser_check import check_firefox_binary; d=check_firefox_binary(); print('  Firefox:', d['detail']); sys.exit(0 if d['ok'] else 1)"
if errorlevel 1 (
  echo [ERROR] Playwright Firefox 二进制缺失，请执行:
  echo   "%PY_CMD%" -m playwright install firefox
  pause
  exit /b 1
)
echo       OK
echo.

echo [3/4] 检查端口 %BOSS_PORT% 是否被占用...
set "PORT_BUSY="
for /f "tokens=5" %%P in ('netstat -aon ^| findstr /r /c:":%BOSS_PORT% .*LISTENING"') do (
  set "PORT_BUSY=1"
  taskkill /F /PID %%P >nul 2>&1
)
if defined PORT_BUSY (
  echo       端口被占用，已结束旧进程，等待端口释放...
  ping -n 3 127.0.0.1 >nul
)
echo       OK
echo.

echo [4/4] 正在启动 Web 控制台，端口 %BOSS_PORT%...
echo       如果浏览器未自动打开，请访问 http://127.0.0.1:%BOSS_PORT%
echo       关闭本窗口即停止服务（或按 Ctrl+C）
echo.

start "" http://127.0.0.1:%BOSS_PORT%/

"%PY_CMD%" -m web.main --port %BOSS_PORT%

pause
