# -*- mode: python ; coding: utf-8 -*-
import sys, os
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

_py_dir = os.path.dirname(sys.executable)
_py_ver = f"{sys.version_info.major}{sys.version_info.minor}"
_py_dll = os.path.join(_py_dir, f"python{_py_ver}.dll")

_datas = collect_data_files('pystray')

a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=[(_py_dll, '.')],
    datas=_datas,
    hiddenimports=[
        'sounddevice',
        'scipy.signal',
        'scipy.io.wavfile',
        'scipy.io',
        'numpy',
        'pyperclip',
        'pynput.keyboard._win32',
        'pynput.mouse._win32',
        'pystray',
        'pystray._win32',
        'PIL',
        'PIL.Image',
        'PIL.ImageDraw',
        'groq',
        'httpx',
        'anyio',
        'sniffio',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['matplotlib', 'cv2', 'pandas', 'IPython', 'jupyter',
              'faster_whisper', 'ctranslate2', 'torch'],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='VoiceFlow',
    icon='icon.ico',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
