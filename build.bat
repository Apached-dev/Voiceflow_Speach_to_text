@echo off

echo.
echo  VoiceFlow - Build EXE
echo  =====================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo  ERROR: Python not found.
    echo  Download: https://www.python.org/downloads/
    echo  Check "Add Python to PATH" during install.
    echo.
    pause
    exit /b 1
)
echo  [1/5] Python - OK

pip show groq >nul 2>&1
if errorlevel 1 (
    echo  [2/5] ERROR: Dependencies not installed.
    echo        Run install.bat first.
    pause
    exit /b 1
)
echo  [2/5] Dependencies - OK

echo  [3/5] Generating icon...
python create_icon.py
if errorlevel 1 (
    echo  ERROR: Failed to generate icon.
    pause
    exit /b 1
)

pip show pyinstaller >nul 2>&1
if errorlevel 1 (
    echo  [4/5] Installing PyInstaller...
    pip install pyinstaller
) else (
    echo  [4/5] PyInstaller - OK
)

echo  [5/5] Building... (1-2 min, do not close this window)
echo.
pyinstaller VoiceFlow.spec --clean --noconfirm

if errorlevel 1 (
    echo.
    echo  BUILD FAILED. See errors above.
    pause
    exit /b 1
)

echo.
echo  =====================
echo  DONE!
echo.
echo  Folder:  dist\VoiceFlow\
echo  Run:     dist\VoiceFlow\VoiceFlow.exe
echo.
echo  NOTE: First launch — enter your Groq API key in the dialog.
echo        Key is saved in groq_api_key.txt (enter once).
echo  =====================
echo.
pause
