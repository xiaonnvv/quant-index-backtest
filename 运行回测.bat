@echo off
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 goto nopython

echo 正在跑回测，读取本地缓存的数据...
python main.py %*
if errorlevel 1 goto failed

echo.
echo 跑完了，图表在 output\charts，结果在 output\metrics.json。
goto end

:nopython
echo 没找到 python 命令，请先安装 Python 并把 python 加进 PATH。
goto end

:failed
echo 运行失败，先看上面的报错，常见原因是依赖没装。

:end
pause
