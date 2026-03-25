"""
VoiceFlow — минималистичный виджет
Зажми Ctrl+Space → говори → отпусти
"""

import threading, tempfile, os, sys, time, math, ctypes, ctypes.wintypes, json
import tkinter as tk
import numpy as np
import sounddevice as sd
import scipy.io.wavfile as wav
import pyperclip
import pystray
from PIL import Image, ImageDraw
from pynput import keyboard as pynput_kb
from groq import Groq

# ── Один экземпляр приложения ─────────────────────────────
_MUTEX = ctypes.windll.kernel32.CreateMutexW(None, False, "VoiceFlow_Instance_4F3A2B1C")
if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
    ctypes.windll.user32.MessageBoxW(
        0,
        "VoiceFlow уже запущен.\nПроверьте значок в трее панели задач.",
        "VoiceFlow",
        0x40,  # MB_ICONINFORMATION
    )
    sys.exit(0)

# ── Версия и авто-обновление ─────────────────────────────
APP_VERSION = "1.0"
GITHUB_REPO = "Apached-dev/Voiceflow_Speach_to_text"

# ── Настройки ────────────────────────────────────────────
MODEL_SIZE  = "medium"
SAMPLE_RATE = 16000
FPS         = 60

W, H       = 196, 44
EQ_W       = 112
EQ_X       = (W - EQ_W) // 2
WC, HC     = W / 2, H / 2

BTN_OFFSET = 22
BTN_R      = 11
LANG_CX    = EQ_X + EQ_W + BTN_OFFSET
LANG_CY    = H // 2
MIC_CX     = EQ_X - BTN_OFFSET
MIC_CY     = H // 2

SCALE_REST  = 0.82
SCALE_HOVER = 1.0
HOVER_SPEED = 0.11

BARS    = 24
MIN_H   = 2
SPACING = EQ_W / BARS
BAR_W   = 1
# ─────────────────────────────────────────────────────────

# ── API-ключ Groq ─────────────────────────────────────────
def _key_path():
    base = os.path.dirname(os.path.abspath(getattr(sys, 'executable', __file__)))
    return os.path.join(base, 'groq_api_key.txt')

def _load_api_key():
    key = os.environ.get('GROQ_API_KEY', '').strip()
    if key:
        return key
    path = _key_path()
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            key = f.read().strip()
        if key:
            return key
    return None

def _save_api_key(key):
    try:
        with open(_key_path(), 'w', encoding='utf-8') as f:
            f.write(key)
    except Exception:
        pass

# ── Конфиг (горячая клавиша + статистика) ────────────────
_CONF_DEFAULTS = {
    "hotkey_mods": ["ctrl"],
    "hotkey_key":  "space",
    "usage_date":  "",
    "usage_seconds": 0.0,
}
config = dict(_CONF_DEFAULTS)

def _conf_path():
    base = os.path.dirname(os.path.abspath(getattr(sys, 'executable', __file__)))
    return os.path.join(base, 'voiceflow_config.json')

def _load_config():
    global config
    config = dict(_CONF_DEFAULTS)
    try:
        p = _conf_path()
        if os.path.exists(p):
            with open(p, 'r', encoding='utf-8') as f:
                config.update(json.load(f))
    except Exception:
        pass

def _save_config():
    try:
        with open(_conf_path(), 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

# ── Трекинг использования Groq (7200 сек/день бесплатно) ─
GROQ_DAILY_LIMIT = 7200.0

def _add_usage(seconds):
    today = time.strftime("%Y-%m-%d")
    if config.get("usage_date") != today:
        config["usage_date"]    = today
        config["usage_seconds"] = 0.0
    config["usage_seconds"] = config.get("usage_seconds", 0.0) + seconds
    _save_config()
    _update_tray_title()

def _remaining_seconds():
    today = time.strftime("%Y-%m-%d")
    if config.get("usage_date") != today:
        return GROQ_DAILY_LIMIT
    return max(0.0, GROQ_DAILY_LIMIT - config.get("usage_seconds", 0.0))

def _update_tray_title():
    try:
        rem = _remaining_seconds()
        h, m = int(rem // 3600), int((rem % 3600) // 60)
        _tray_icon.title = f"VoiceFlow  —  осталось {h}ч {m}м"
    except Exception:
        pass

# ── Состояние ────────────────────────────────────────────
recording    = False
audio_chunks = []
model        = None   # экземпляр Groq-клиента
model_ready  = False
held_mods        = set()   # модификаторы сейчас зажаты
key_held         = False   # основная клавиша зажата
recording_hotkey = [False] # режим записи новой комбинации
recorded_hotkey  = [None]  # (frozenset(mods), key_name) после записи
rms_buf      = [0.0]
state        = "loading"
language     = ["ru"]
error_msg    = [None]
hover_t      = [0.0]   # 0 = покой, 1 = hover
mic_h        = [0.0]   # hover над кнопкой микрофона
lang_h       = [0.0]   # hover над кнопкой языка
line_alpha   = [0.0]   # плавное появление финальной линии (0→1)
settle_t     = [0.0]   # 0→1: анимация "сборки" баров в линию
flash_t      = [0.0]   # 1→0: вспышка рамки после успешной вставки
update_info  = [None]  # {"version": "1.1", "url": "..."} если есть обновление

# ── Трансформация (только масштаб тачбара) ───────────────
def _s():   return SCALE_REST + (SCALE_HOVER - SCALE_REST) * hover_t[0]
def tx(x):  return WC + (x - WC) * _s()
def ty(y):  return HC + (y - HC) * _s()
def ts(v):  return v  * _s()

# ── Микрофон ─────────────────────────────────────────────
def _find_mic():
    try:
        d = sd.default.device[0]
        devs = sd.query_devices()
        if 0 <= d < len(devs) and devs[d]["max_input_channels"] > 0:
            return d
        for i, dev in enumerate(devs):
            if dev["max_input_channels"] > 0:
                return i
    except Exception:
        pass
    return None

def _list_mics():
    try:
        return [(i, d["name"][:32])
                for i, d in enumerate(sd.query_devices())
                if d["max_input_channels"] > 0]
    except Exception:
        return []

MIC_DEVICE = [_find_mic()]

# ── Вставка текста ────────────────────────────────────────
def _paste(text):
    def _do():
        pyperclip.copy(text)
        time.sleep(0.35)
        u = ctypes.windll.user32
        u.keybd_event(0x11, 0, 0, 0);      time.sleep(0.04)
        u.keybd_event(0x56, 0, 0, 0);      time.sleep(0.04)
        u.keybd_event(0x56, 0, 0x0002, 0); time.sleep(0.04)
        u.keybd_event(0x11, 0, 0x0002, 0)
    threading.Thread(target=_do, daemon=True).start()

# ══════════════════════════════════════════════════════════
#  Главное окно — тачбар (opacity всегда 0.96)
# ══════════════════════════════════════════════════════════
root = tk.Tk()
root.overrideredirect(True)
root.wm_attributes("-topmost", True)
root.wm_attributes("-alpha", 0.96)
root.wm_attributes("-toolwindow", True)
root.wm_attributes("-transparentcolor", "#080808")
root.configure(bg="#080808")

# ── Начальная позиция: по центру экрана над панелью задач ─
def _start_pos():
    try:
        rc = ctypes.wintypes.RECT()
        ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(rc), 0)
        wx = (rc.left + rc.right  - W) // 2
        wy =  rc.bottom - H - 16
    except Exception:
        wx = 200; wy = 200
    return wx, wy

_sx, _sy = _start_pos()
root.geometry(f"{W}x{H}+{_sx}+{_sy}")

canvas = tk.Canvas(root, width=W, height=H, bg="#080808", highlightthickness=0)
canvas.pack()

# ══════════════════════════════════════════════════════════
#  Отдельное окно для кнопок — своя alpha, независимая
# ══════════════════════════════════════════════════════════
btn_win = tk.Toplevel(root)
btn_win.overrideredirect(True)
btn_win.wm_attributes("-topmost", True)
btn_win.wm_attributes("-alpha", 0.0)
btn_win.wm_attributes("-toolwindow", True)
btn_win.wm_attributes("-transparentcolor", "#080808")
btn_win.configure(bg="#080808")
btn_win.geometry(f"{W}x{H}+{_sx}+{_sy}")

btn_cv = tk.Canvas(btn_win, width=W, height=H, bg="#080808", highlightthickness=0)
btn_cv.pack()

# ── Перетаскивание (оба окна двигаются вместе) ───────────
_dx = _dy = 0
def _drag_start(e): global _dx, _dy; _dx, _dy = e.x, e.y
def _drag_move(e):
    x = root.winfo_x() + e.x - _dx
    y = root.winfo_y() + e.y - _dy
    root.geometry(f"+{x}+{y}")
    btn_win.geometry(f"+{x}+{y}")

for cv in (canvas, btn_cv):
    cv.bind("<ButtonPress-1>", _drag_start)
    cv.bind("<B1-Motion>",     _drag_move)

# ── Hover (polling по позиции мыши) ──────────────────────
def _hovered():
    try:
        mx = root.winfo_pointerx() - root.winfo_rootx()
        my = root.winfo_pointery() - root.winfo_rooty()
        return 0 <= mx < W and 0 <= my < H
    except Exception:
        return False

# ── Клики на кнопках ─────────────────────────────────────
def _btn_click(e):
    if hover_t[0] < 0.2:
        return
    if abs(e.x - tx(LANG_CX)) <= ts(BTN_R)+4 and abs(e.y - ty(LANG_CY)) <= ts(BTN_R)+4:
        language[0] = "en" if language[0] == "ru" else "ru"
    elif abs(e.x - tx(MIC_CX)) <= ts(BTN_R)+4 and abs(e.y - ty(MIC_CY)) <= ts(BTN_R)+4:
        _mic_menu(e.x_root, e.y_root)

btn_cv.bind("<ButtonRelease-1>", _btn_click)

def _mic_menu(xr, yr):
    mics = _list_mics()
    if not mics:
        return
    m = tk.Menu(root, tearoff=0, bg="#111", fg="#fff",
                activebackground="#2a2a2a", font=("Arial", 9))
    m.add_command(label="Микрофон:", state="disabled", foreground="#555")
    m.add_separator()
    for idx, name in mics:
        mark = "✓  " if idx == MIC_DEVICE[0] else "    "
        m.add_command(label=f"{mark}{name}", command=lambda i=idx: _set_mic(i))
    m.tk_popup(xr, yr)

def _set_mic(idx):
    MIC_DEVICE[0] = idx
    try:
        print(f"[VoiceFlow] Микрофон → [{idx}] {sd.query_devices()[idx]['name']}")
    except Exception:
        pass

def _ctx_menu(e):
    m = tk.Menu(root, tearoff=0, bg="#111", fg="#fff",
                activebackground="#222", font=("Arial", 9))
    m.add_command(label="VoiceFlow", state="disabled")
    m.add_separator()
    m.add_command(label="Настройки", command=_open_settings)
    m.add_separator()
    m.add_command(label="Выход", command=lambda: os._exit(0))
    m.tk_popup(e.x_root, e.y_root)

canvas.bind("<ButtonPress-3>", _ctx_menu)

# ══════════════════════════════════════════════════════════
#  Рисование тачбара
# ══════════════════════════════════════════════════════════
amps     = [0.0] * BARS
amp_tgt  = [0.0] * BARS
phase    = 0.0
border_h = 4.0

def _rrect(cv, x0, y0, x1, y1, r, fill, outline):
    pts = [x0+r,y0, x1-r,y0, x1,y0, x1,y0+r,
           x1,y1-r, x1,y1, x1-r,y1, x0+r,y1,
           x0,y1, x0,y1-r, x0,y0+r, x0,y0]
    cv.create_polygon(pts, smooth=True, fill=fill, outline=outline, width=1)

def _circle(cv, cx, cy, r, fill, outline, width=1):
    """Идеально круглый круг через 72-точечный полигон."""
    n   = 72
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        pts.extend([cx + r * math.cos(a), cy + r * math.sin(a)])
    cv.create_polygon(pts, smooth=True, fill=fill, outline=outline, width=width)

def _draw_frame(cy):
    px, py = 4, 8
    ft = flash_t[0]
    flash_t[0] = max(0.0, ft - 0.045)          # затухает ~22 кадра = 0.37 сек
    # Рамка: #303030 → #d0d0d0 при вспышке
    ov  = int(0x30 + (0xd0 - 0x30) * ft)
    # Фон: #111111 → #1a1a1a при вспышке
    bv  = int(0x11 + (0x1a - 0x11) * ft)
    _rrect(canvas,
           tx(EQ_X-px), ty(cy)-ts(border_h+py),
           tx(EQ_X+EQ_W+px), ty(cy)+ts(border_h+py),
           r=max(ts(14), 2),
           fill=f"#{bv:02x}{bv:02x}{bv:02x}",
           outline=f"#{ov:02x}{ov:02x}{ov:02x}")

# ══════════════════════════════════════════════════════════
#  Рисование кнопок (на отдельном окне)
# ══════════════════════════════════════════════════════════
def _draw_mic_icon(cx, cy, scale=1.0):
    s = _s() * scale
    w = max(1, round(s * 1.3))
    btn_cv.create_oval(cx-2.8*s, cy-6*s, cx+2.8*s, cy+0.5*s,
                       outline="#aaaaaa", width=w, fill="")
    btn_cv.create_arc(cx-5*s, cy-3.5*s, cx+5*s, cy+3.5*s,
                      start=0, extent=-180, style=tk.ARC, outline="#aaaaaa", width=w)
    btn_cv.create_line(cx, cy+3.5*s, cx, cy+6*s, fill="#aaaaaa", width=w)
    btn_cv.create_line(cx-3.5*s, cy+6*s, cx+3.5*s, cy+6*s,
                       fill="#aaaaaa", width=w, capstyle=tk.ROUND)

BTN_SCALE_MAX = 0.28   # на сколько вырастает кнопка при наведении (28%)

def _draw_buttons():
    btn_cv.delete("all")

    # Радиус с учётом hover каждой кнопки
    r_lang = ts(BTN_R) * (1.0 + BTN_SCALE_MAX * lang_h[0])
    r_mic  = ts(BTN_R) * (1.0 + BTN_SCALE_MAX * mic_h[0])

    lang_scale = 1.0 + BTN_SCALE_MAX * lang_h[0]
    mic_scale  = 1.0 + BTN_SCALE_MAX * mic_h[0]

    # Язык
    lx, ly = tx(LANG_CX), ty(LANG_CY)
    _circle(btn_cv, lx, ly, r_lang,
            fill="#252525" if language[0]=="ru" else "#1a1a2e",
            outline="#666666", width=1)
    font_size = max(6, int(ts(7) * lang_scale))
    btn_cv.create_text(lx, ly, text=language[0].upper(),
                       fill="#dddddd", font=("Arial", font_size, "bold"))

    # Микрофон
    no_mic = MIC_DEVICE[0] is None
    mx, my = tx(MIC_CX), ty(MIC_CY)
    _circle(btn_cv, mx, my, r_mic,
            fill="#1e1212" if no_mic else "#252525",
            outline="#883333" if no_mic else "#666666", width=1)
    _draw_mic_icon(mx, my, scale=mic_scale)

# ══════════════════════════════════════════════════════════
#  Анимационный цикл
# ══════════════════════════════════════════════════════════
def animate():
    global phase, amps, amp_tgt, border_h

    canvas.delete("all")
    phase += 1
    cy    = H / 2
    max_h = H / 2 - 12

    # hover_t — одна скорость в обе стороны
    target = 1.0 if _hovered() else 0.0
    hover_t[0] += (target - hover_t[0]) * HOVER_SPEED

    # Тачбар — opacity всегда 0.96, не меняется
    # Кнопки — плавный fade через alpha отдельного окна
    btn_win.wm_attributes("-alpha", min(0.96, hover_t[0] * 0.96))

    # Hover над каждой кнопкой отдельно
    BTN_SPEED = 0.35
    if hover_t[0] > 0.1:
        try:
            mx = root.winfo_pointerx() - root.winfo_rootx()
            my = root.winfo_pointery() - root.winfo_rooty()
            r  = ts(BTN_R) + 6
            over_mic  = abs(mx - tx(MIC_CX))  <= r and abs(my - ty(MIC_CY))  <= r
            over_lang = abs(mx - tx(LANG_CX)) <= r and abs(my - ty(LANG_CY)) <= r
        except Exception:
            over_mic = over_lang = False
    else:
        over_mic = over_lang = False
    mic_h[0]  += ((1.0 if over_mic  else 0.0) - mic_h[0])  * BTN_SPEED
    lang_h[0] += ((1.0 if over_lang else 0.0) - lang_h[0]) * BTN_SPEED

    # ── Эквалайзер ──
    if state == "recording":
        rms = min(0.75, rms_buf[0] * 100 + 0.08)
        for i in range(BARS):
            t   = i / (BARS - 1)
            env = 0.4 + 0.6 * math.sin(t * math.pi)
            s   = (abs(math.sin(phase*0.09 + i*0.6)) +
                   abs(math.sin(phase*0.17 + i*1.1)) * 0.6 +
                   abs(math.sin(phase*0.05 + i*0.3)) * 0.4)
            amp_tgt[i] = rms * max_h * env * s
    elif state == "processing":
        for i in range(BARS):
            amp_tgt[i] = 2 + 4 * abs(math.sin(phase*0.12 - i*0.28))
    else:
        for i in range(BARS):
            amp_tgt[i] = MIN_H

    # Оседание баров
    ease = 0.22 if state == "recording" else 0.12
    for i in range(BARS):
        amps[i] += (amp_tgt[i] - amps[i]) * ease

    cur_max   = max(amps) if amps else 2.0
    border_h += (max(cur_max, 2.0) - border_h) * 0.15

    # settle_t: 0→1 — анимация "сборки" баров в линию (только при переходе processing→idle)
    if state in ("recording", "processing"):
        settle_t[0] = 0.0
    elif any(abs(a - MIN_H) > 0.3 for a in amps) or settle_t[0] < 1.0:
        settle_t[0] = min(1.0, settle_t[0] + 0.07)   # ~14 кадров = 0.23 сек

    # Белая линия — появляется когда сборка завершена
    is_gathered = settle_t[0] >= 1.0 and state not in ("recording", "processing")
    if is_gathered:
        line_alpha[0] += (1.0 - line_alpha[0]) * 0.03
    else:
        line_alpha[0] = 0.0

    # ── Рисуем тачбар ──
    _draw_frame(cy)
    tcy = ty(cy)

    # ── Полоска использования под тачбаром ───────────────
    _upct  = min(1.0, (GROQ_DAILY_LIMIT - _remaining_seconds()) / GROQ_DAILY_LIMIT)
    _uy    = ty(cy) + ts(border_h + 8) + 5          # ниже фрейма + зазор 5px
    _ulx   = tx(EQ_X - 4) + 4
    _urx   = tx(EQ_X + EQ_W + 4) - 4
    # Трек
    canvas.create_line(_ulx, _uy, _urx, _uy,
                       fill="#383838", width=3, capstyle=tk.ROUND)
    # Заливка
    if _upct > 0.005:
        _ufx = _ulx + (_urx - _ulx) * _upct
        _a   = 0.55 + 0.45 * hover_t[0]             # тусклее в покое, ярче при hover
        if _upct < 0.6:
            _ucol = f"#{int(60*_a):02x}{int(120*_a):02x}{int(240*_a):02x}"  # синяя
        elif _upct < 0.85:
            _ucol = f"#{int(240*_a):02x}{int(140*_a):02x}{int(20*_a):02x}"  # янтарная
        else:
            _ucol = f"#{int(230*_a):02x}{int(50*_a):02x}{int(50*_a):02x}"   # красная
        canvas.create_line(_ulx, _uy, _ufx, _uy,
                           fill=_ucol, width=3, capstyle=tk.ROUND)

    if is_gathered:
        a  = line_alpha[0]
        v  = int(255 * a)
        canvas.create_line(tx(EQ_X+4), tcy, tx(EQ_X+EQ_W-4), tcy,
                           fill=f"#{v:02x}{v:02x}{v:02x}",
                           width=max(1,ts(3)), capstyle=tk.ROUND)
    else:
        st  = settle_t[0]                       # 0→1 прогресс сборки
        # ease-out: быстрый старт, мягкое завершение
        st2 = 1.0 - (1.0 - st) ** 2
        cx_center = tx(EQ_X + EQ_W / 2)        # центр эквалайзера

        for i, h in enumerate(amps):
            base_x = tx(EQ_X + i * SPACING + SPACING / 2)
            # X сходится к центру по мере settle_t
            x  = base_x + (cx_center - base_x) * st2
            h  = max(min(h, border_h), MIN_H)
            # Высота сжимается к MIN_H с ускорением к концу
            eff_h = MIN_H + (h - MIN_H) * max(0.0, 1.0 - st * 1.4)
            th = ts(max(eff_h, MIN_H))

            if state == "recording":
                b   = int(200 + 55 * min(1.0, h/max_h))
                col = f"#{b:02x}{b:02x}{b:02x}"
            elif state == "processing":
                base = int(80 + 70*abs(math.sin(phase*0.15 - i*0.3)))
                col  = f"#{base:02x}{base:02x}{base:02x}"
            else:
                # Цвет: тёмный → белый по мере сборки
                v   = int(72 + 183 * st2)
                col = f"#{v:02x}{v:02x}{v:02x}"
            canvas.create_line(x, tcy-th, x, tcy+th,
                               fill=col, width=BAR_W, capstyle=tk.ROUND)

    if state == "loading":
        canvas.create_text(tx(EQ_X+EQ_W/2), tcy,
                           text="...", fill="#444", font=("Arial", 8))

    if error_msg[0]:
        canvas.create_text(tx(EQ_X+EQ_W/2), tcy,
                           text=f"⚠ {error_msg[0]}", fill="#ff4444",
                           font=("Arial", 7), width=ts(EQ_W))
        animate._ef = getattr(animate, "_ef", 0) + 1
        if animate._ef > 90:
            error_msg[0] = None; animate._ef = 0
    else:
        animate._ef = 0

    # ── Рисуем кнопки (отдельное окно) ──
    _draw_buttons()

    root.after(1000 // FPS, animate)

# ══════════════════════════════════════════════════════════
#  Запись
# ══════════════════════════════════════════════════════════
def start_rec():
    global recording, audio_chunks, state
    if not model_ready or recording:
        return
    recording = True; audio_chunks = []; state = "recording"

    def _rec():
        if MIC_DEVICE[0] is None:
            error_msg[0] = "Микрофон не найден"
            globals()["state"] = "idle"; return
        try:
            def cb(indata, frames, t, status):
                if recording:
                    audio_chunks.append(indata.copy())
                    rms_buf[0] = float(np.sqrt(np.mean(indata**2)))
            with sd.InputStream(samplerate=SAMPLE_RATE, channels=1,
                                dtype="float32", callback=cb,
                                device=MIC_DEVICE[0]):
                while recording:
                    time.sleep(0.02)
        except Exception as e:
            error_msg[0] = str(e)[:28]
        finally:
            rms_buf[0] = 0.0

    threading.Thread(target=_rec, daemon=True).start()

def stop_rec():
    global recording, state
    if not recording: return
    recording = False; state = "processing"
    threading.Thread(target=_process, daemon=True).start()

def _normalize(a):
    p = np.max(np.abs(a))
    return a / p * 0.95 if p > 0.01 else a

def _trim(a, thr=0.01):
    m = np.abs(a) > thr
    if not np.any(m): return a
    s = max(0, np.argmax(m) - SAMPLE_RATE//10)
    e = min(len(a), len(m) - np.argmax(m[::-1]) + SAMPLE_RATE//10)
    return a[s:e]

def _process():
    global state
    tmp = None
    try:
        if not audio_chunks: return
        audio = np.concatenate(audio_chunks).flatten()
        if len(audio) < SAMPLE_RATE * 0.3: return
        audio = _trim(_normalize(audio))
        tmp = tempfile.mktemp(suffix=".wav")
        wav.write(tmp, SAMPLE_RATE, (audio * 32767).astype(np.int16))
        audio_duration = len(audio) / SAMPLE_RATE
        with open(tmp, 'rb') as f:
            result = model.audio.transcriptions.create(
                file=("audio.wav", f),
                model="whisper-large-v3-turbo",
                language=language[0],
                response_format="text",
            )
        _add_usage(audio_duration)
        text = result.strip() if isinstance(result, str) else result.text.strip()
        if text:
            flash_t[0] = 1.0
            _paste(text)
    except Exception as e:
        import traceback
        try:
            log_path = os.path.join(os.path.dirname(os.path.abspath(
                getattr(sys, 'executable', __file__))), 'voiceflow_error.log')
            with open(log_path, 'w', encoding='utf-8') as f:
                f.write(traceback.format_exc())
        except Exception:
            pass
        error_msg[0] = str(e)[:40]
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)
        state = "idle"

# ══════════════════════════════════════════════════════════
#  Горячие клавиши
# ══════════════════════════════════════════════════════════
_MOD_MAP = {
    pynput_kb.Key.ctrl_l:  "ctrl",  pynput_kb.Key.ctrl_r:  "ctrl",
    pynput_kb.Key.alt_l:   "alt",   pynput_kb.Key.alt_r:   "alt",
    pynput_kb.Key.shift_l: "shift", pynput_kb.Key.shift_r: "shift",
}

def _key_name(key):
    if key == pynput_kb.Key.space: return "space"
    try:
        if hasattr(key, 'name') and key.name: return key.name
        if hasattr(key, 'char') and key.char: return key.char.lower()
    except Exception:
        pass
    return None

def on_press(key):
    global key_held
    if key in _MOD_MAP:
        held_mods.add(_MOD_MAP[key]); return
    name = _key_name(key)
    if name is None: return
    if recording_hotkey[0]:
        recorded_hotkey[0] = (frozenset(held_mods), name); return
    req_mods = frozenset(config.get("hotkey_mods", ["ctrl"]))
    req_key  = config.get("hotkey_key", "space")
    if name == req_key and req_mods <= frozenset(held_mods) and not key_held:
        key_held = True; root.after(0, start_rec)

def on_release(key):
    global key_held
    if key in _MOD_MAP:
        held_mods.discard(_MOD_MAP[key]); return
    name = _key_name(key)
    if name == config.get("hotkey_key", "space") and key_held:
        key_held = False; root.after(0, stop_rec)

pynput_kb.Listener(on_press=on_press, on_release=on_release, daemon=True).start()

# ══════════════════════════════════════════════════════════
#  Загрузка модели
# ══════════════════════════════════════════════════════════
def _setup_api_key_dialog():
    """Красивый онбординг при первом запуске."""
    import webbrowser

    win = tk.Toplevel(root)
    win.title("VoiceFlow — Первый запуск")
    win.configure(bg="#111111")
    win.resizable(False, False)
    win.wm_attributes("-topmost", True)

    W2, H2 = 360, 334
    win.geometry(f"{W2}x{H2}")
    win.update_idletasks()
    sx = (win.winfo_screenwidth()  - W2) // 2
    sy = (win.winfo_screenheight() - H2) // 2
    win.geometry(f"{W2}x{H2}+{sx}+{sy}")

    # ── Заголовок ─────────────────────────────────────────
    tk.Label(win, text="VoiceFlow", bg="#111111", fg="#ffffff",
             font=("Arial", 20, "bold")).pack(pady=(22, 2))
    tk.Label(win, text="Нужен бесплатный ключ Groq — займёт 2 минуты",
             bg="#111111", fg="#666666", font=("Arial", 9)).pack()

    # ── Шаги ──────────────────────────────────────────────
    box = tk.Frame(win, bg="#1a1a1a")
    box.pack(fill="x", padx=20, pady=14)
    for step in (
        "1.  Нажми кнопку ниже — откроется сайт Groq",
        "2.  Войди или зарегистрируйся (это бесплатно)",
        "3.  Нажми Create API Key → скопируй ключ",
        "4.  Вставь ключ в поле ниже и нажми ▶",
    ):
        tk.Label(box, text=step, bg="#1a1a1a", fg="#bbbbbb",
                 font=("Arial", 9), anchor="w", padx=14, pady=3
                 ).pack(fill="x")

    # ── Кнопка открыть сайт ───────────────────────────────
    tk.Button(
        win, text="  Открыть console.groq.com  →",
        bg="#1a3a5c", fg="#ffffff", activebackground="#1e4a74",
        relief="flat", font=("Arial", 10, "bold"),
        cursor="hand2", pady=9,
        command=lambda: webbrowser.open("https://console.groq.com/keys"),
    ).pack(fill="x", padx=20, pady=(0, 12))

    # ── Поле ввода ────────────────────────────────────────
    entry_frame = tk.Frame(win, bg="#111111")
    entry_frame.pack(fill="x", padx=20)

    entry_var = tk.StringVar()
    entry = tk.Entry(
        entry_frame, textvariable=entry_var,
        bg="#1e1e1e", fg="#ffffff", insertbackground="#ffffff",
        relief="flat", font=("Consolas", 10), show="•",
    )
    entry.pack(side="left", fill="x", expand=True, ipady=7, padx=(0, 6))

    def _save():
        global model, model_ready, state
        key = entry_var.get().strip()
        if not key:
            err.config(text="Вставь ключ из Groq")
            return
        if not key.startswith("gsk_"):
            err.config(text="Ключ должен начинаться с  gsk_...")
            return
        btn_save.config(state="disabled", text="...")
        _save_api_key(key)
        try:
            model = Groq(api_key=key)
            model_ready = True
            state = "idle"
            win.destroy()
            print("[VoiceFlow] Groq готов. Зажми Ctrl+Space чтобы говорить.")
        except Exception as e:
            err.config(text="Ключ не принят — проверь его")
            btn_save.config(state="normal", text="▶")
            print(f"[VoiceFlow] Ошибка: {e}")

    btn_save = tk.Button(
        entry_frame, text="▶",
        bg="#2a5c2a", fg="#ffffff", activebackground="#357035",
        relief="flat", font=("Arial", 12, "bold"),
        cursor="hand2", width=3, pady=4,
        command=_save,
    )
    btn_save.pack(side="left")

    # ── Ошибка ────────────────────────────────────────────
    err = tk.Label(win, text="", bg="#111111", fg="#ff5555", font=("Arial", 8))
    err.pack(pady=(4, 0))

    entry.bind("<Return>", lambda e: _save())
    win.protocol("WM_DELETE_WINDOW", lambda: os._exit(0))
    win.grab_set()
    entry.focus_set()

def load_model():
    global model, model_ready, state
    try:
        if MIC_DEVICE[0] is not None:
            print(f"[VoiceFlow] Микрофон: [{MIC_DEVICE[0]}] {sd.query_devices()[MIC_DEVICE[0]]['name']}")
        else:
            print("[VoiceFlow] ⚠️  Микрофон не найден!")
        key = _load_api_key()
        if not key:
            print("[VoiceFlow] API-ключ не найден, запрашиваю...")
            root.after(0, _setup_api_key_dialog)
            return
        model = Groq(api_key=key)
        model_ready = True
        state = "idle"
        print("[VoiceFlow] Groq готов. Зажми Ctrl+Space чтобы говорить.")
    except Exception as e:
        print(f"[VoiceFlow] ❌ Ошибка: {e}")
        error_msg[0] = "Ошибка API"

_load_config()
threading.Thread(target=load_model,    daemon=True).start()
threading.Thread(target=_check_update, daemon=True).start()
animate()

# ── Окно настроек ────────────────────────────────────────
def _open_settings(icon=None, item=None):
    win = tk.Toplevel(root)
    win.title("VoiceFlow — Настройки")
    win.configure(bg="#111111")
    win.resizable(False, False)
    win.wm_attributes("-topmost", True)

    PAD = 20
    BG  = "#111111"
    BG2 = "#1e1e1e"

    def label(parent, text, fg="#ffffff", font=("Arial", 9), **kw):
        return tk.Label(parent, text=text, bg=parent["bg"], fg=fg, font=font, **kw)

    def section(title):
        label(win, title, fg="#555555", font=("Arial", 7)).pack(
            anchor="w", padx=PAD, pady=(14, 2))
        f = tk.Frame(win, bg=BG2, pady=10)
        f.pack(fill="x", padx=PAD)
        return f

    # ── Заголовок ─────────────────────────────────────────
    label(win, "Настройки", font=("Arial", 13, "bold")).pack(pady=(18, 4))

    # ── Горячая клавиша ───────────────────────────────────
    hk_sec = section("ГОРЯЧАЯ КЛАВИША")

    def _hk_text():
        mods = config.get("hotkey_mods", ["ctrl"])
        key  = config.get("hotkey_key",  "space")
        return " + ".join([m.capitalize() for m in sorted(mods)] + [key.capitalize()])

    hk_lbl = tk.Label(hk_sec, text=_hk_text(), bg=BG2, fg="#ffffff",
                       font=("Consolas", 13, "bold"))
    hk_lbl.pack(pady=(0, 8))

    hk_btn = tk.Button(hk_sec, text="Записать новую комбинацию",
                        bg="#2a2a2a", fg="#aaaaaa", activebackground="#333333",
                        activeforeground="#ffffff", relief="flat",
                        font=("Arial", 9), cursor="hand2", pady=6,
                        borderwidth=0)
    hk_btn.pack(fill="x", padx=12)

    def _record():
        recording_hotkey[0] = True
        recorded_hotkey[0]  = None
        held_mods.clear()
        hk_btn.config(text="Нажми комбинацию...", state="disabled",
                       fg="#ffffff", bg="#1a3a5c")
        win.after(120, _poll)

    def _poll():
        if recorded_hotkey[0] is not None:
            mods, key            = recorded_hotkey[0]
            recording_hotkey[0]  = False
            config["hotkey_mods"] = list(mods)
            config["hotkey_key"]  = key
            _save_config()
            hk_lbl.config(text=_hk_text())
            hk_btn.config(text="Записать новую комбинацию",
                           state="normal", fg="#aaaaaa", bg="#2a2a2a")
            recorded_hotkey[0] = None
        elif recording_hotkey[0]:
            win.after(120, _poll)

    hk_btn.config(command=_record)

    # ── Использование ─────────────────────────────────────
    us_sec = section("ИСПОЛЬЗОВАНИЕ СЕГОДНЯ  (лимит 120 мин / день)")

    def _usage_pct():
        return min(1.0, (GROQ_DAILY_LIMIT - _remaining_seconds()) / GROQ_DAILY_LIMIT)

    def _usage_color(p):
        return "#3a7a3a" if p < 0.7 else "#7a6020" if p < 0.9 else "#7a2020"

    def _usage_text():
        rem   = _remaining_seconds()
        used  = GROQ_DAILY_LIMIT - rem
        u_min = int(used // 60)
        r_h   = int(rem  // 3600)
        r_m   = int((rem % 3600) // 60)
        return f"Потрачено: {u_min} мин     Осталось: {r_h} ч {r_m} мин"

    bar_outer = tk.Frame(us_sec, bg="#2a2a2a", height=8)
    bar_outer.pack(fill="x", padx=12, pady=(0, 8))
    bar_outer.pack_propagate(False)

    bar_inner = tk.Frame(bar_outer, bg=_usage_color(_usage_pct()), height=8)
    bar_inner.place(relwidth=max(_usage_pct(), 0.001), relheight=1.0)

    usage_var = tk.StringVar(value=_usage_text())
    tk.Label(us_sec, textvariable=usage_var,
             bg=BG2, fg="#888888", font=("Arial", 9)).pack(pady=(0, 2))

    def _refresh():
        if not win.winfo_exists():
            return
        p = _usage_pct()
        bar_inner.config(bg=_usage_color(p))
        bar_inner.place(relwidth=max(p, 0.001), relheight=1.0)
        usage_var.set(_usage_text())
        win.after(1000, _refresh)

    win.after(1000, _refresh)

    # ── Кнопка закрыть ────────────────────────────────────
    tk.Button(win, text="Закрыть", bg="#222222", fg="#888888",
               activebackground="#2a2a2a", activeforeground="#ffffff",
               relief="flat", font=("Arial", 9), cursor="hand2",
               pady=6, borderwidth=0,
               command=win.destroy).pack(fill="x", padx=PAD, pady=14)

    # Позиционируем после того как виджеты добавлены
    win.update_idletasks()
    w, h = win.winfo_reqwidth(), win.winfo_reqheight()
    sx = (win.winfo_screenwidth()  - w) // 2
    sy = (win.winfo_screenheight() - h) // 2
    win.geometry(f"+{sx}+{sy}")
    win.lift()
    win.focus_force()

# ── Авто-обновление ──────────────────────────────────────
def _check_update():
    try:
        import urllib.request, json as _json
        url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
        req = urllib.request.Request(url, headers={"User-Agent": "VoiceFlow"})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = _json.loads(r.read())
        tag = data["tag_name"].lstrip("v")
        if tag != APP_VERSION:
            for asset in data.get("assets", []):
                if asset["name"].lower().endswith(".exe"):
                    update_info[0] = {
                        "version": tag,
                        "url": asset["browser_download_url"],
                    }
                    _update_tray_title()
                    break
    except Exception:
        pass

def _start_update(icon=None, item=None):
    if not update_info[0]:
        return

    def _download():
        try:
            import urllib.request
            exe_path = os.path.abspath(
                sys.executable if getattr(sys, "frozen", False) else sys.argv[0])
            new_path  = exe_path + ".new"
            bat_path  = exe_path + "_upd.bat"

            _update_tray_title()   # покажет "Скачиваю..."
            urllib.request.urlretrieve(update_info[0]["url"], new_path)

            bat = (
                "@echo off\r\n"
                "timeout /t 2 /nobreak >nul\r\n"
                f"move /y \"{new_path}\" \"{exe_path}\"\r\n"
                f"start \"\" \"{exe_path}\"\r\n"
                "del \"%~f0\"\r\n"
            )
            with open(bat_path, "w", encoding="ascii") as f:
                f.write(bat)

            import subprocess
            subprocess.Popen(bat_path, shell=True,
                             creationflags=subprocess.CREATE_NO_WINDOW)
            os._exit(0)
        except Exception:
            error_msg[0] = "Ошибка обновления"

    threading.Thread(target=_download, daemon=True).start()

# ── Иконка в системном трее ───────────────────────────────
def _make_tray_image():
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([2, 2, 62, 62], fill=(35, 35, 35, 230))
    d.ellipse([22, 8, 42, 36], fill=(210, 210, 210, 255))
    d.arc([14, 22, 50, 46], start=180, end=0, fill=(210, 210, 210, 255), width=3)
    d.line([32, 46, 32, 54], fill=(210, 210, 210, 255), width=3)
    d.line([22, 54, 42, 54], fill=(210, 210, 210, 255), width=3)
    return img

def _tray_quit(icon, item):
    icon.stop()
    os._exit(0)

_tray_icon = pystray.Icon(
    "VoiceFlow",
    _make_tray_image(),
    "VoiceFlow",
    menu=pystray.Menu(
        pystray.MenuItem("VoiceFlow", None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(
            lambda item: f"⬆  Обновить до v{update_info[0]['version']}" if update_info[0] else "",
            lambda icon, item: root.after(0, _start_update),
            visible=lambda item: update_info[0] is not None,
        ),
        pystray.MenuItem(
            "separator_upd", None,
            visible=lambda item: update_info[0] is not None,
        ),
        pystray.MenuItem("Настройки", lambda icon, item: root.after(0, _open_settings)),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Выход", _tray_quit),
    ),
)
threading.Thread(target=_tray_icon.run, daemon=True).start()
_update_tray_title()

root.mainloop()
