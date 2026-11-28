@echo off
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 goto nopython

echo 正在安装 requirements.txt 里的依赖...
python -m pip install -r requirements.txt
if errorlevel 1 goto failed

echo.
echo 依赖装好了，可以双击 运行回测.bat 开始。
goto end

:nopython
echo 没找到 python 命令，请先安装 Python 并把 python 加进 PATH。
goto end

:failed
echo 安装失败，检查网络，或者换成国内镜像源再试。

:end
pause
