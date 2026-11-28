@echo off
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 goto nopython

echo 正在重新拉取行情数据，需要联网，等一两分钟...
python main.py --refresh %*
if errorlevel 1 goto failed

echo.
echo 数据已更新，回测也跑完了，结果在 output 目录。
goto end

:nopython
echo 没找到 python 命令，请先安装 Python 并把 python 加进 PATH。
goto end

:failed
echo 拉取或回测失败，先看上面的报错。

:end
pause
