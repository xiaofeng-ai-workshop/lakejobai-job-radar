@echo off
chcp 936 >nul
setlocal EnableDelayedExpansion

REM 日志：每次运行覆盖，便于查看最新过程
set "LOG=%TEMP%\venv-fix.log"
echo.>"%LOG%" 2>nul

goto :main

REM ===== 子程序：同时输出到控制台和日志 =====
:tee
set "msg=%~1"
echo %msg%
echo %msg%>>"%LOG%"
goto :eof

REM ===== 子程序：多镜像依次尝试 pip install =====
REM %1 = 额外参数(如 --upgrade pip)   %2 = 可选 requirements 文件路径
:pip_run
set "EXTRA=%~1"
set "REQFILE=%~2"
set "OK=0"
for %%M in (
  "https://pypi.tuna.tsinghua.edu.cn/simple"
  "https://mirrors.aliyun.com/pypi/simple/"
  "https://pypi.org/simple"
) do (
  if !OK!==0 (
    for /f "tokens=3 delims=/" %%h in ("%%~M") do set "MHOST=%%h"
    call :tee "[pip] 尝试镜像: %%M"
    if defined REQFILE (
      ("%VENV%\Scripts\python.exe" -m pip install %EXTRA% -r "%REQFILE%" -i "%%~M" --trusted-host "!MHOST!" !PROXY_ARG!) >>"%LOG%" 2>&1
    ) else (
      ("%VENV%\Scripts\python.exe" -m pip install %EXTRA% -i "%%~M" --trusted-host "!MHOST!" !PROXY_ARG!) >>"%LOG%" 2>&1
    )
    if !errorlevel!==0 (
      set "OK=1"
      call :tee "[pip] 成功 (镜像: %%M)"
    ) else (
      call :tee "[pip] 该镜像失败，尝试下一个（详见日志）"
    )
  )
)
if !OK!==0 (
  call :tee "[错误] pip 安装失败，所有镜像均不可用（检查网络 / 代理 / 证书）"
  exit /b 1
)
exit /b 0

:main
REM ===== 1. 参数 =====
set "PROJ=%~1"
if "%PROJ%"=="" set "PROJ=%CD%"
set "AUTO_YES="
set "CLI_PROXY="
if /I "%~2"=="-y" set "AUTO_YES=1"
if /I "%~3"=="-p" set "CLI_PROXY=%~4"
for %%i in ("%PROJ%") do set "PROJ=%%~fi"

call :tee "============================================"
call :tee "  venv 一键修复脚本"
call :tee "  目标项目: %PROJ%"
call :tee "  运行日志: %LOG%"
call :tee "============================================"

if not exist "%PROJ%\" (
    call :tee "[错误] 目录不存在: %PROJ%"
    goto :fail
)

REM ===== 2. 定位全局 python（排除 Win10 商店占位 WindowsApps）=====
set "GLOBAL_PY="
for /f "delims=" %%i in ('where python 2^>nul') do (
    echo %%i | findstr /I "WindowsApps" >nul
    if errorlevel 1 (
        if not defined GLOBAL_PY set "GLOBAL_PY=%%i"
    )
)
if not defined GLOBAL_PY (
    call :tee "[错误] 未在 PATH 找到 python，请先安装 Python 并加入 PATH"
    goto :fail
)
for /f "delims=" %%v in ('"%GLOBAL_PY%" --version 2^>^&1') do set "GLOBAL_VER=%%v"
call :tee "[全局 Python] %GLOBAL_PY%"
call :tee "[版本] %GLOBAL_VER%"

REM ===== 3. 定位 venv 目录（支持 .venv / venv）=====
set "VENV="
if exist "%PROJ%\.venv\Scripts\python.exe" set "VENV=%PROJ%\.venv"
if not defined VENV if exist "%PROJ%\venv\Scripts\python.exe" set "VENV=%PROJ%\venv"
if not defined VENV (
    call :tee "[信息] 未发现已有 venv，将创建 .venv"
    set "VENV=%PROJ%\.venv"
) else (
    call :tee "[已有 venv] %VENV%"
)

REM ===== 4. 定位 requirements =====
set "REQ=%PROJ%\requirements.txt"
if not exist "%REQ%" (
    call :tee "[信息] 未找到 %REQ%，跳过依赖安装"
)

REM ===== 5. 代理参数（命令行 -p 优先，否则取环境变量）=====
set "PROXY_ARG="
if defined CLI_PROXY (
    set "PROXY_ARG=--proxy %CLI_PROXY%"
    call :tee "[代理] 使用命令行代理: %CLI_PROXY%"
) else (
    if defined HTTPS_PROXY (
        set "PROXY_ARG=--proxy %HTTPS_PROXY%"
        call :tee "[代理] 使用环境变量 HTTPS_PROXY"
    ) else if defined HTTP_PROXY (
        set "PROXY_ARG=--proxy %HTTP_PROXY%"
        call :tee "[代理] 使用环境变量 HTTP_PROXY"
    )
)

REM ===== 6. 判断是否需要重建 =====
set "NEED_REBUILD=1"
if exist "%VENV%\Scripts\python.exe" (
    "%VENV%\Scripts\python.exe" --version >nul 2>&1
    if !errorlevel!==0 (
        call :tee "[检查] 已有 venv 可运行，仅升级 pip 与依赖"
        set "NEED_REBUILD=0"
    ) else (
        call :tee "[检查] 已有 venv 已损坏，需要重建"
    )
)

REM ===== 7. 确认（除非 -y）=====
if !NEED_REBUILD!==1 (
    if not defined AUTO_YES (
        call :tee ""
        call :tee "  即将执行:"
        call :tee "    1. 删除旧 venv: %VENV%"
        call :tee "    2. 用 %GLOBAL_VER% 重建 venv"
        if exist "%REQ%" call :tee "    3. 安装依赖: %REQ%"
        call :tee ""
        set /p "CONFIRM=确认继续? (Y/N): "
        if /I not "!CONFIRM!"=="Y" (
            call :tee "已取消"
            set "RESULT=1"
            goto :done
        )
    )
)

REM ===== 8. 删除损坏/旧的 venv =====
if exist "%VENV%" (
    call :tee "[操作] 删除旧 venv ..."
    rmdir /s /q "%VENV%"
    if exist "%VENV%" (
        call :tee "[错误] 无法删除旧 venv，可能被占用，请关闭 IDE/终端后重试"
        goto :fail
    )
)

REM ===== 9. 用全局 Python 重建 venv =====
call :tee "[操作] 用 %GLOBAL_VER% 重建 venv ..."
"%GLOBAL_PY%" -m venv "%VENV%"
if errorlevel 1 (
    call :tee "[错误] venv 重建失败"
    goto :fail
)

REM ===== 10. 确保 venv 内有 pip（ensurepip 兜底）=====
"%VENV%\Scripts\python.exe" -m pip --version >nul 2>&1
if errorlevel 1 (
    call :tee "[信息] venv 内无 pip，执行 ensurepip 引导"
    "%VENV%\Scripts\python.exe" -m ensurepip --upgrade
    if errorlevel 1 (
        call :tee "[错误] ensurepip 引导失败"
        goto :fail
    )
)

REM ===== 11. 升级 pip =====
call :tee "[操作] 升级 pip ..."
call :pip_run "--upgrade pip" ""
if errorlevel 1 goto :fail

REM ===== 12. 安装依赖 =====
if exist "%REQ%" (
    call :tee "[操作] 安装依赖 ..."
    call :pip_run "" "%REQ%"
    if errorlevel 1 goto :fail
)

REM ===== 13. 验证 =====
call :tee "[验证] venv python 版本:"
"%VENV%\Scripts\python.exe" --version

goto :done

:fail
call :tee "[!!!] 脚本异常结束，请查看上方信息或日志 %LOG%"
set "RESULT=FAIL"
goto :done

:done
if not defined RESULT (
    call :tee "============================================"
    call :tee "  完成: venv 已重建于 %VENV%"
    call :tee "  运行日志: %LOG%"
    call :tee "============================================"
)
endlocal
echo.
echo 按任意键退出...
pause >nul
goto :eof
