@echo off
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 goto nopython

echo 正在跑参数敏感性扫描，均线组合和动量窗口各跑一遍，比单次回测慢一些...
python main.py --scan
if errorlevel 1 goto failed

echo.
echo 扫描图在 output\charts\scan.png。
goto end

:nopython
echo 没找到 python 命令，请先安装 Python 并把 python 加进 PATH。
goto end

:failed
echo 运行失败，先看上面的报错。

:end
pause
