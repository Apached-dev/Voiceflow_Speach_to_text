"""
Генерирует icon.ico для VoiceFlow.
Запускается автоматически из build.bat.
"""
from PIL import Image, ImageDraw
import math


def make_frame(size):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # ── Фон: тёмный с закруглёнными углами ───────────────
    pad    = max(1, size // 32)
    radius = size // 5
    d.rounded_rectangle(
        [pad, pad, size - 1 - pad, size - 1 - pad],
        radius=radius,
        fill=(18, 18, 18, 255),
    )
    # Тонкая рамка
    d.rounded_rectangle(
        [pad, pad, size - 1 - pad, size - 1 - pad],
        radius=radius,
        outline=(65, 65, 65, 255),
        width=max(1, size // 48),
    )

    cx  = size / 2
    lw  = max(2, int(size * 0.048))   # толщина линий

    # ── Капсула микрофона ─────────────────────────────────
    mw = size * 0.165   # полуширина
    mh = size * 0.295   # высота
    mt = size * 0.155   # верхний край
    d.rounded_rectangle(
        [cx - mw, mt, cx + mw, mt + mh],
        radius=mw,
        fill=(235, 235, 235, 255),
    )

    # ── Дуга-стойка ──────────────────────────────────────
    ar = size * 0.235
    ay = size * 0.295
    d.arc(
        [cx - ar, ay, cx + ar, ay + ar * 1.25],
        start=0, end=180,
        fill=(200, 200, 200, 255),
        width=lw,
    )

    # ── Вертикальный стержень ─────────────────────────────
    sy = ay + ar * 1.25
    ey = size * 0.815
    d.line([cx, sy, cx, ey], fill=(200, 200, 200, 255), width=lw)

    # ── Горизонтальное основание ─────────────────────────
    bw = size * 0.185
    d.line([cx - bw, ey, cx + bw, ey], fill=(200, 200, 200, 255), width=lw)

    # ── Три маленькие волны справа от капсулы ────────────
    wc_x = cx + mw + size * 0.07
    wc_y = mt + mh / 2
    for i, (span, alpha) in enumerate([(0.10, 200), (0.16, 140), (0.22, 80)]):
        r2 = size * span
        a  = int(alpha * 255 / 255)
        col = (200, 200, 200, a)
        d.arc(
            [wc_x, wc_y - r2, wc_x + r2 * 2, wc_y + r2],
            start=300, end=60,
            fill=col,
            width=max(1, lw - 1),
        )

    return img


sizes  = [16, 24, 32, 48, 64, 128, 256]
frames = [make_frame(s) for s in sizes]

frames[0].save(
    "icon.ico",
    format="ICO",
    append_images=frames[1:],
    sizes=[(s, s) for s in sizes],
)
print("  icon.ico created!")
