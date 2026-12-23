@echo off
setlocal
pushd "%~dp0..\.." || exit /b 1
if not exist build\arena mkdir build\arena
if not exist build\arena goto failed

rem Use the current x64 developer shell or discover the local MSVC installation.
if /i "%VSCMD_ARG_TGT_ARCH%"=="x64" goto compile
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if not exist "%VSWHERE%" goto missing
for /f "tokens=* usebackq" %%I in (`"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSTOOLS=%%I"
if not defined VSTOOLS goto missing
call "%VSTOOLS%\VC\Auxiliary\Build\vcvars64.bat" >nul || goto failed
:compile
cl /nologo /std:c++17 /O2 /EHsc /MT /utf-8 /W3 /wd4996 /I. tools\arena\live.cpp /Fobuild\arena.obj /Febuild\arena\live.exe /link /SUBSYSTEM:CONSOLE /OPT:REF /OPT:ICF d3d11.lib dxgi.lib d3dcompiler.lib d2d1.lib dwrite.lib user32.lib advapi32.lib shell32.lib windowscodecs.lib ole32.lib mfplat.lib mfreadwrite.lib mfuuid.lib propsys.lib || goto failed

for %%F in (lab live history history_weights area_weights art_area_weights phase_weights resolve_weights matched_weights lines line_weights turn recurrent_camera recurrent recurrent_weights stroke_weights) do copy /y "shaders\%%F.hlsl" build\arena\ >nul || goto failed
for %%F in (tools\arena\crossing.hlsl tools\arena\sweep.hlsl tools\arena\Benchmark.cmd tools\arena\Capture.cmd tools\arena\README.md networks\ZeroSR15.z15 networks\ZeroSR20.z20 networks\Sintel15.z15 networks\Sintel20.z20 vulkan\grid.hlsl networks\Grid15.g15 networks\Grid20.g20 networks\Grid15Lite.g15 networks\Grid20Lite.g20 networks\GRID.md networks\NOTICE.txt networks\SINTEL.md) do copy /y "%%F" build\arena\ >nul || goto failed
echo Ready: build\arena\live.exe
popd
exit /b 0

:missing
echo Install the Visual Studio C++ desktop tools with the Windows SDK, or use an x64 developer prompt.
:failed
popd
exit /b 1
