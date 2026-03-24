@echo off
setlocal EnableExtensions
cd /d "%~dp0"

if not defined PORT set "PORT=5000"

rem 一个 Flask 进程同时：后端 API（/api、/docs）与前端静态页（/、/css、/js）
start "RunWithMe" /D "%~dp0backend" cmd /k "set PORT=%PORT% && python app.py"

cd /d "%~dp0"
rem 等待服务监听后再打开浏览器
timeout /t 3 /nobreak >nul
start "" "http://127.0.0.1:%PORT%/docs"
start "" "http://127.0.0.1:%PORT%/"

endlocal
