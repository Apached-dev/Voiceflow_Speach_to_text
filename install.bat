@echo off
chcp 65001 >nul
echo Installing VoiceFlow dependencies...
pip install sounddevice scipy numpy pyperclip pyautogui pynput pillow pystray groq
echo.
echo Done! Run start.bat
pause
