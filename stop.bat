@echo off
chcp 65001 >nul
setlocal

cd /d "%~dp0"
set "BOSS_PORT=8010"

echo ============================================
echo  lakejobai Web 控制台 - 停止
echo ============================================
echo.

echo [1/2] 尝试 CLI 停止 (lakejob server --stop)...
lakejob server --stop >nul 2>&1

echo [2/2] 释放端口 %BOSS_PORT%...
set "PORT_BUSY="
for /f "tokens=5" %%P in ('netstat -aon ^| findstr /r /c:":%BOSS_PORT% .*LISTENING"') do (
  set "PORT_BUSY=1"
  taskkill /F /PID %%P >nul 2>&1
)
if defined PORT_BUSY (echo       已结束占用端口的进程) else (echo       端口未被占用)

echo.
echo 完成。
echo.
pause
