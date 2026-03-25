"""
VoiceFlow — диагностика проблем
Запусти: python diagnose.py
"""
import sys

print("=" * 50)
print("VoiceFlow — Диагностика")
print("=" * 50)

# 1. Python версия
print(f"\n[1] Python: {sys.version}")
if sys.version_info < (3, 9):
    print("    ⚠️  Рекомендуется Python 3.9+")
else:
    print("    ✅ OK")

# 2. Зависимости
print("\n[2] Зависимости:")
deps = ["sounddevice", "numpy", "scipy", "faster_whisper",
        "pyperclip", "pynput", "tkinter"]
missing = []
for dep in deps:
    try:
        __import__(dep)
        print(f"    ✅ {dep}")
    except ImportError:
        print(f"    ❌ {dep} — НЕ УСТАНОВЛЕН")
        missing.append(dep)

if missing:
    print(f"\n    Запусти: pip install {' '.join(missing)}")

# 3. Микрофоны
print("\n[3] Аудио устройства:")
try:
    import sounddevice as sd
    devices = sd.query_devices()
    default_in = sd.default.device[0]

    input_found = False
    for i, d in enumerate(devices):
        if d["max_input_channels"] > 0:
            marker = "→ " if i == default_in else "  "
            print(f"    {marker}[{i}] {d['name']}  "
                  f"(каналов: {d['max_input_channels']}, "
                  f"SR: {int(d['default_samplerate'])} Hz)")
            input_found = True

    if not input_found:
        print("    ❌ Ни одного микрофона не найдено!")
        print("       Проверь, подключён ли микрофон.")
    else:
        print(f"\n    Текущий дефолтный вход: [{default_in}] "
              f"{devices[default_in]['name']}")

except Exception as e:
    print(f"    ❌ Ошибка sounddevice: {e}")

# 4. Тест записи 1 секунда
print("\n[4] Тест записи (1 сек):")
try:
    import sounddevice as sd
    import numpy as np

    print("    Записываю...", end=" ", flush=True)
    audio = sd.rec(16000, samplerate=16000, channels=1,
                   dtype="float32")
    sd.wait()
    rms = float(np.sqrt(np.mean(audio ** 2)))
    print(f"RMS = {rms:.5f}")
    if rms < 0.0001:
        print("    ⚠️  Очень тихо — возможно, не тот микрофон или он заглушён")
    else:
        print("    ✅ Запись работает")
except Exception as e:
    print(f"    ❌ Ошибка: {e}")

# 5. Whisper модель
print("\n[5] Whisper модель 'medium':")
try:
    from faster_whisper import WhisperModel
    import os

    cache = os.path.expanduser("~/.cache/huggingface/hub")
    model_dirs = []
    if os.path.exists(cache):
        for d in os.listdir(cache):
            if "whisper" in d.lower():
                model_dirs.append(d)

    if model_dirs:
        print(f"    ✅ Найдено в кэше: {', '.join(model_dirs)}")
    else:
        print("    ⚠️  Модель не найдена в кэше — при первом запуске")
        print("       скачается ~1.5 GB. Нужен интернет.")
except Exception as e:
    print(f"    ❌ {e}")

# 6. PortAudio
print("\n[6] PortAudio (нужен для sounddevice):")
try:
    import sounddevice as sd
    info = sd.query_hostapis()
    for h in info:
        print(f"    ✅ {h['name']}")
except Exception as e:
    print(f"    ❌ PortAudio ошибка: {e}")
    print("       Попробуй: pip install sounddevice --upgrade")

# 7. Windows микрофон — разрешения
print("\n[7] Windows: разрешения микрофона:")
try:
    import ctypes
    if sys.platform == "win32":
        print("    ⚠️  Убедись, что в Параметры → Конфиденциальность →")
        print("       Микрофон → разрешён доступ для настольных приложений")
    else:
        print(f"    ℹ️  Платформа: {sys.platform} (не Windows)")
        print("       ctypes.windll (вставка текста) работает только на Windows!")
except Exception as e:
    print(f"    {e}")

print("\n" + "=" * 50)
print("Диагностика завершена.")
print("=" * 50)
input("\nНажми Enter для выхода...")
