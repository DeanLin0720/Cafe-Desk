"""窗外的天氣（A1）：天空的顏色（時段＋天氣）、雲、太陽、雨絲、玻璃上的水珠、閃電。
櫃檯畫面左邊的百葉窗與座位區的大窗共用；天空與雲是靜態的（畫進快取圖層），雨與閃電每格畫。"""
import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPen, QRadialGradient, QBrush

from ..gfx import C, vgrad, mix
from .. import weather

# 晴朗時的天空：(上, 下)
CLEAR = {"day": ("#8fb2d0", "#d6e2ea"), "dusk": ("#3a3a64", "#e8a06a"), "night": ("#0f1626", "#26324a")}
GREY = {"day": ("#8a929a", "#b8bec2"), "dusk": ("#4a4650", "#8a7a74"), "night": ("#14181e", "#262a32")}
STORMY = {"day": ("#4a525c", "#7a8088"), "dusk": ("#2a2a34", "#4a4448"), "night": ("#0a0c10", "#181a20")}


def sky_key(h=None):
    h = weather.hour() if h is None else h
    return "night" if h < 6 or h >= 19 else ("dusk" if h >= 17 else "day")


def sky_colors(sky, kind):
    if kind in ("rain",):
        return GREY[sky]
    if kind == "storm":
        return STORMY[sky]
    top, bot = CLEAR[sky]
    if kind == "cloudy":
        return mix(top, GREY[sky][0], 0.45), mix(bot, GREY[sky][1], 0.45)
    if kind == "heat" and sky == "day":
        return "#8ab4d8", "#f0e2c0"                      # 熱浪：地平線偏黃白
    if kind == "cold" and sky == "day":
        return "#9ab0c4", "#dce4ea"
    return top, bot


def paint_sky(p, x0, y0, x1, y1, sky, kind, seed=5):
    """天空、雲、太陽（靜態）"""
    top, bot = sky_colors(sky, kind)
    p.fillRect(QRectF(x0, y0, x1 - x0, y1 - y0), vgrad(y0, y1, [(0, C(top)), (1, C(bot))]))
    rnd = random.Random(seed)
    w, h = x1 - x0, y1 - y0
    if sky == "day" and kind in ("sunny", "heat"):
        sx, sy = x0 + w * rnd.uniform(0.6, 0.85), y0 + h * 0.18
        for r, a in ((h * 0.5, 30 if kind == "heat" else 18), (h * 0.22, 60), (h * 0.08, 255)):
            g = QRadialGradient(QPointF(sx, sy), r)
            g.setColorAt(0, C("#fff6d8", a))
            g.setColorAt(1, C("#fff6d8", 0))
            p.setBrush(QBrush(g))
            p.drawEllipse(QPointF(sx, sy), r, r)
    n = {"sunny": 2, "cloudy": 5, "rain": 7, "storm": 8, "cold": 4, "heat": 1}[kind]
    col = {"day": "#ffffff", "dusk": "#c8a8a0", "night": "#3a4250"}[sky]
    if kind in ("rain", "storm"):
        col = {"day": "#9aa0a6", "dusk": "#5a5258", "night": "#20242a"}[sky]
    alpha = 150 if kind in ("rain", "storm", "cloudy") else 110
    for _ in range(n):                                   # 雲：幾顆橢圓疊成一朵
        cx, cy = x0 + rnd.uniform(-0.1, 1.1) * w, y0 + rnd.uniform(0.05, 0.45) * h
        cw = rnd.uniform(0.25, 0.5) * max(w, 120)
        for i in range(5):
            p.setBrush(C(col, alpha - i * 12))
            p.drawEllipse(QPointF(cx + (i - 2) * cw * 0.18, cy + abs(i - 2) * 3), cw * 0.22, cw * 0.11)


FLASH_PERIOD = 12.5


def strike(t):
    """t 時間所在週期的閃電：(編號, 開始時間)；每 12.5 秒一次，開始時間在週期的 3–9 秒之間"""
    base = t // FLASH_PERIOD
    off = 3 + (math.sin(base * 12.9898) * 43758.5453) % 1 * 6
    return int(base), base * FLASH_PERIOD + off


def thunder_delay(n):
    """第 n 次閃電之後幾秒聽到雷聲（1–3 秒：雷在幾公里外）"""
    return 1.0 + (math.sin(n * 78.233) * 12345.678) % 1 * 2.0


def flash(t=None):
    """雷陣雨的閃電亮度 0–1：每 9–16 秒閃一下（兩次連閃）"""
    t = time.perf_counter() if t is None else t
    d = t - strike(t)[1]
    if 0 <= d < 0.12:
        return 1.0 - d / 0.12
    if 0.2 <= d < 0.32:
        return 0.7 * (1.0 - (d - 0.2) / 0.12)
    return 0.0


def paint_precip(p, x0, y0, x1, y1, kind, t=None, seed=1, scale=1.0):
    """雨絲、玻璃上的水珠、閃電（每格畫；呼叫前不用另外 clip）"""
    if kind not in ("rain", "storm"):
        return
    t = time.perf_counter() if t is None else t
    p.save()
    p.setClipRect(QRectF(x0, y0, x1 - x0, y1 - y0))
    w, h = x1 - x0, y1 - y0
    heavy = kind == "storm"
    fl = flash(t) if heavy else 0.0
    if fl > 0:
        p.fillRect(QRectF(x0, y0, w, h), C("#e8eeff", int(150 * fl)))
    n = int(w * h / (260 if heavy else 520) * scale) + 6
    slant = 0.28 if heavy else 0.12
    speed = (520 if heavy else 380) * scale
    ln = (16 if heavy else 11) * scale
    rnd = random.Random(seed)
    p.setPen(QPen(C("#dfe8f2", 120 if heavy else 95), 1.0 if heavy else 0.8, Qt.SolidLine, Qt.RoundCap))
    for _ in range(n):                                   # 雨絲：每條有自己的起點與速度，往下掉再回到上面
        sx, ph, v = rnd.uniform(-0.2, 1.0), rnd.random(), rnd.uniform(0.8, 1.2)
        y = y0 + ((ph * (h + ln) + t * speed * v) % (h + ln)) - ln
        x = x0 + sx * w + (y - y0) * slant
        p.drawLine(QPointF(x, y), QPointF(x + ln * slant, y + ln))
    p.setPen(Qt.NoPen)
    for i in range(int(w * h / 900) + 4):                # 玻璃上的水珠：慢慢往下滑
        dx, ph, v = rnd.random(), rnd.random(), rnd.uniform(0.02, 0.08)
        y = y0 + ((ph + t * v) % 1.0) * h
        x = x0 + dx * w
        r = rnd.uniform(1.0, 2.2) * scale
        p.setBrush(C("#ffffff", 70))
        p.drawEllipse(QPointF(x, y), r * 0.8, r)
        p.setBrush(C("#ffffff", 26))
        p.drawRect(QRectF(x - r * 0.3, y - r * 6, r * 0.6, r * 5))
    p.restore()
