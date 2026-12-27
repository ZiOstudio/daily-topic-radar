@echo off
chcp 65001>nul
setlocal
cd /d "%~dp0"
if exist "%~dp0install.py" goto run
echo [错误] 找不到 install.py，请确认是在仓库目录里双击本文件
pause
exit /b 1
:run
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 "%~dp0install.py" %*
) else (
  python "%~dp0install.py" %*
)
if errorlevel 1 (
  echo.
  echo 安装过程中有错误，请把上面的输出发给我。
  pause
)
endlocal
