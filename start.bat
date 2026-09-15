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
python --version >nul 2>&1
if errorlevel 1 (
  echo [ERROR] 未找到 python，请将 python 加入环境变量 PATH
  pause
  exit /b 1
)
echo       OK
echo.

echo [2/4] 检查依赖...
python -c "import fastapi, uvicorn, yaml, bs4, lxml, websockets, playwright" 2>nul
if errorlevel 1 (
  echo [WARN] 依赖缺失，正在安装...
  python -m pip install -e "%PROJECT_DIR%"
  if errorlevel 1 (echo [ERROR] 安装失败 & pause & exit /b 1)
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

python -m web.main --port %BOSS_PORT%

pause
