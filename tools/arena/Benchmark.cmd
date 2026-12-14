@echo off
setlocal
pushd "%~dp0" || exit /b 1
live.exe --benchmark
set "result=%errorlevel%"
echo.
if not "%result%"=="0" echo Benchmark failed. See the message above.
popd
if /i not "%~1"=="--quiet" pause
exit /b %result%
