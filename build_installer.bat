@echo off
setlocal enabledelayedexpansion

echo.
echo  VoiceFlow - Build Installer
echo  ============================
echo.

if not exist "dist\VoiceFlow.exe" (
    echo  ERROR: dist\VoiceFlow.exe not found.
    echo         Run build.bat first.
    echo.
    pause
    exit /b 1
)
echo  [1/3] VoiceFlow.exe - OK

if not exist "icon.ico" (
    echo  [2/3] Generating icon...
    python create_icon.py
) else (
    echo  [2/3] icon.ico - OK
)

echo  [3/3] Building installer...
echo.

set ISCC=

if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe"       set ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe
if exist "%ProgramFiles(x86)%\Inno Setup 5\ISCC.exe" set ISCC=%ProgramFiles(x86)%\Inno Setup 5\ISCC.exe
if exist "%ProgramFiles%\Inno Setup 5\ISCC.exe"       set ISCC=%ProgramFiles%\Inno Setup 5\ISCC.exe
if exist "D:\Inno Setup 6\ISCC.exe"                   set ISCC=D:\Inno Setup 6\ISCC.exe

if "!ISCC!"=="" (
    for /f "tokens=*" %%i in ('where ISCC.exe 2^>nul') do set ISCC=%%i
)

if "!ISCC!"=="" (
    echo  ERROR: Inno Setup not found.
    echo.
    echo  Download free at: https://jrsoftware.org/isdl.php
    echo  Install, then run this script again.
    echo.
    pause
    exit /b 1
)

echo  Found: !ISCC!
echo.

if not exist "output" mkdir output

"!ISCC!" installer.iss

if errorlevel 1 (
    echo.
    echo  BUILD FAILED.
    pause
    exit /b 1
)

echo.
echo  ============================
echo  DONE!
echo.
echo  Installer: output\VoiceFlow_Setup.exe
echo  Send this file to your friends.
echo  ============================
echo.
pause
