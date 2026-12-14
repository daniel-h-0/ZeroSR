@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "out=shots\turn-%RANDOM%-%RANDOM%"
if exist "%out%" goto failed
live.exe --window-shots "%out%\540p" --size 540 --scene 2 || goto failed
live.exe --window-shots "%out%\720p" --size 720 --scene 2 || goto failed
echo Saved both comparisons in %out%.
popd
if /i not "%~1"=="--quiet" pause
exit /b 0

:failed
echo Capture stopped. See the message above.
popd
if /i not "%~1"=="--quiet" pause
exit /b 1
