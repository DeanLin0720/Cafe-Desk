"""座位區的裝潢小物（decor.py 的 seat_art、seat_rug、seat_lamp、seat_plants）：座位區畫面（render/seating.py）與商店小圖（icons.decor_icon）共用

每個函式都只拿 painter 與座標，不碰 app；顏色從座位區風格的 pal（seating.STYLES）取，沒有 pal 的地方用固定色。
"""
import math
import random
import time

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QPen, QPainterPath, QFont, QRadialGradient, QBrush

from ..gfx import C, mix, vgrad, hgrad, rrect
from .people import dark, light

ART_W, ART_H = 234.0, 64.0          # 沙發牆上那一塊（掛畫一組）的設計大小


# ───────────── 掛畫（一整組，畫在 ART_W × ART_H 的框裡） ─────────────
def paint_art_set(p, key, pal, x0, y0, scale=1.0, now=None):
    """沙發牆上的一組掛畫：x0、y0 是那一塊的左上角，scale 縮放（商店小圖用）"""
    p.save()
    p.translate(x0, y0)
    p.scale(scale, scale)
    p.setPen(Qt.NoPen)
    {"sart_posters": _posters, "sart_chalk": _chalk, "sart_map": _map, "sart_gallery": _gallery,
     "sart_clock": _clock}.get(key, _frames)(p, pal, now)
    p.restore()


def _frame(p, pal, x, y, w, h, mat=True):
    p.fillRect(QRectF(x + 2, y + 3, w, h), C("#000000", 50))
    p.fillRect(QRectF(x - 3, y - 3, w + 6, h + 6), C(dark(pal["frame"], 0.2)))
    p.fillRect(QRectF(x, y, w, h), C(pal["trim"] if mat else "#1c1c1c"))


def _frames(p, pal, now):
    """原本的三幅抽象畫"""
    for i, x in enumerate((40, 117, 194)):
        w, h, y = 52, 40, 14
        _frame(p, pal, x - w / 2, y, w, h)
        art = pal["art"][i % 3]
        p.fillRect(QRectF(x - w / 2 + 5, y + 5, w - 10, h - 10), vgrad(y, y + h, [(0, C(light(art, 0.2))), (1, C(art))]))
        p.setBrush(C(dark(art, 0.3), 160))
        if i % 2 == 0:
            p.drawEllipse(QPointF(x, y + h * 0.55), w * 0.22, h * 0.18)
        else:
            p.drawRect(QRectF(x - w * 0.2, y + h * 0.3, w * 0.4, h * 0.45))


def _posters(p, pal, now):
    """三張直式復古海報"""
    for i, (x, bg, ink) in enumerate(((44, "#b8402e", "#f2e4c4"), (117, "#efe0bc", "#5a3420"), (190, "#2e6a66", "#f2e4c4"))):
        w, h, y = 44, 58, 3
        _frame(p, pal, x - w / 2, y, w, h, mat=False)
        p.fillRect(QRectF(x - w / 2 + 2, y + 2, w - 4, h - 4), C(bg))
        p.fillRect(QRectF(x - 14, y + 7, 28, 3.5), C(ink))                 # 標題（用色塊代替字）
        p.fillRect(QRectF(x - 9, y + 12.5, 18, 2), C(ink, 170))
        p.setBrush(C(ink))
        if i == 0:                                                         # 咖啡杯
            p.drawPath(rrect(x - 9, y + 26, x + 7, y + 42, 3))
            p.setPen(QPen(C(ink), 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(x + 9, y + 32), 3.5, 4)
            p.setPen(QPen(C(ink, 200), 1.4))
            for dx in (-4, 1):
                p.drawLine(QPointF(x + dx, y + 23), QPointF(x + dx + 2, y + 17))
            p.setPen(Qt.NoPen)
            p.drawRect(QRectF(x - 13, y + 43, 26, 2))
        elif i == 1:                                                       # 咖啡豆
            p.save()
            p.translate(x, y + 33)
            p.rotate(-25)
            p.drawEllipse(QPointF(0, 0), 9, 13)
            p.setPen(QPen(C(bg), 1.6))
            p.drawLine(QPointF(0, -11), QPointF(0, 11))
            p.restore()
            p.setPen(Qt.NoPen)
        else:                                                              # 手沖壺
            p.drawPath(rrect(x - 9, y + 26, x + 7, y + 44, 4))
            p.setPen(QPen(C(ink), 2))
            p.drawLine(QPointF(x - 8, y + 40), QPointF(x - 17, y + 27))
            p.setPen(Qt.NoPen)
            p.drawRect(QRectF(x - 4, y + 23, 6, 3))
        p.fillRect(QRectF(x - 14, y + h - 10, 28, 2.5), C(ink, 200))


def _chalk(p, pal, now):
    """一大面手繪黑板"""
    x, y, w, h = 22, 2, 190, 60
    p.fillRect(QRectF(x - 5, y - 5, w + 10, h + 10), C(pal["frame"] if not pal["light_frame"] else "#a88a62"))
    p.fillRect(QRectF(x, y, w, h), vgrad(y, y + h, [(0, C("#2c3430")), (1, C("#1e2420"))]))
    rnd = random.Random(3)
    for _ in range(40):                                                    # 擦過的粉筆痕
        p.setBrush(C("#ffffff", rnd.randint(4, 10)))
        p.drawEllipse(QPointF(rnd.uniform(x, x + w), rnd.uniform(y, y + h)), rnd.uniform(8, 20), rnd.uniform(3, 6))
    chalk = QPen(C("#ece6d6", 230), 1.6, Qt.SolidLine, Qt.RoundCap)
    p.setPen(chalk)
    p.setBrush(Qt.NoBrush)
    cx, cy = x + 40, y + 36                                                # 冒煙的杯子
    path = QPainterPath()
    path.moveTo(cx - 14, cy - 8)
    path.lineTo(cx - 11, cy + 10)
    path.quadTo(cx, cy + 15, cx + 11, cy + 10)
    path.lineTo(cx + 14, cy - 8)
    path.closeSubpath()
    p.drawPath(path)
    p.drawEllipse(QPointF(cx + 17, cy - 1), 4, 5)
    p.drawLine(QPointF(cx - 20, cy + 15), QPointF(cx + 20, cy + 15))
    for dx in (-5, 3):
        sp = QPainterPath()
        sp.moveTo(cx + dx, cy - 12)
        sp.cubicTo(cx + dx - 5, cy - 17, cx + dx + 5, cy - 21, cx + dx, cy - 27)
        p.drawPath(sp)
    f = QFont("Segoe Print", 9)
    f.setBold(True)
    p.setFont(f)
    p.setPen(C("#f0d88a", 230))
    p.drawText(QRectF(x + 72, y + 6, 112, 16), Qt.AlignCenter, "TODAY")
    p.setPen(chalk)
    for i, (a, b) in enumerate(((84, 150), (84, 138), (84, 160))):        # 今日推薦（用粉筆線代替字）
        yy = y + 30 + i * 9
        p.drawLine(QPointF(x + a, yy), QPointF(x + b, yy))
        p.drawLine(QPointF(x + 166, yy), QPointF(x + 178, yy))
    p.setPen(QPen(C("#e89a8a", 220), 1.4))
    hp = QPainterPath()                                                    # 小愛心
    hx, hy = x + 172, y + 12
    hp.moveTo(hx, hy + 5)
    hp.cubicTo(hx - 8, hy - 1, hx - 3, hy - 6, hx, hy - 2)
    hp.cubicTo(hx + 3, hy - 6, hx + 8, hy - 1, hx, hy + 5)
    p.drawPath(hp)
    p.setPen(Qt.NoPen)
    p.fillRect(QRectF(x + 20, y + h + 1, 36, 3), C("#d8ccb8"))           # 粉筆槽
    p.fillRect(QRectF(x + 28, y + h - 1, 8, 2), C("#f4f0e6"))


def _map(p, pal, now):
    """裱框的世界地圖，咖啡帶上標著產地"""
    x, y, w, h = 20, 4, 194, 56
    _frame(p, pal, x, y, w, h)
    p.fillRect(QRectF(x + 4, y + 4, w - 8, h - 8), vgrad(y, y + h, [(0, C("#c8d8d4")), (1, C("#aac2c0"))]))
    land = C("#d8c69a")
    p.setBrush(land)
    for cx, cy, rx, ry in ((52, 20, 18, 9), (60, 32, 8, 8), (68, 44, 6, 9),           # 美洲
                           (104, 18, 10, 6), (110, 34, 10, 13),                       # 歐洲、非洲
                           (140, 18, 26, 9), (150, 32, 9, 6), (170, 46, 10, 5)):      # 亞洲、印尼、澳洲
        p.drawEllipse(QPointF(x + cx, y + cy), rx, ry)
    p.setPen(QPen(C("#8a5a3a", 150), 0.9, Qt.DashLine))                  # 咖啡帶
    for yy in (y + 24, y + 40):
        p.drawLine(QPointF(x + 6, yy), QPointF(x + w - 6, yy))
    p.setPen(Qt.NoPen)
    for cx, cy in ((60, 30), (66, 37), (112, 30), (114, 36), (148, 30), (156, 33), (120, 28)):
        p.setBrush(C("#b8402e"))
        p.drawEllipse(QPointF(x + cx, y + cy), 2.2, 2.2)
    p.fillRect(QRectF(x + 8, y + h - 10, 34, 3), C("#5a4030", 160))      # 圖例


def _gallery(p, pal, now):
    """黑框老照片拼成的照片牆"""
    rnd = random.Random(12)
    for x, y, w, h in ((14, 6, 30, 38), (50, 2, 44, 30), (50, 38, 20, 22), (76, 38, 18, 22), (100, 8, 34, 46),
                       (140, 2, 26, 22), (140, 30, 26, 30), (172, 6, 46, 32), (172, 44, 22, 16), (200, 44, 18, 16)):
        p.fillRect(QRectF(x + 1.5, y + 2, w, h), C("#000000", 50))
        p.fillRect(QRectF(x, y, w, h), C("#1a1816"))
        p.fillRect(QRectF(x + 2.5, y + 2.5, w - 5, h - 5), C("#f2ece0"))
        ix, iy, iw, ih = x + 4.5, y + 4.5, w - 9, h - 9
        tone = mix("#8a7a66", "#c8b89a", rnd.random())
        p.fillRect(QRectF(ix, iy, iw, ih), vgrad(iy, iy + ih, [(0, C(light(tone, 0.2))), (1, C(dark(tone, 0.15)))]))
        p.setBrush(C(dark(tone, 0.4), 200))
        if rnd.random() < 0.5:                                             # 人像
            p.drawEllipse(QPointF(ix + iw / 2, iy + ih * 0.4), iw * 0.16, ih * 0.16)
            p.drawPath(rrect(ix + iw * 0.25, iy + ih * 0.6, ix + iw * 0.75, iy + ih, 3))
        else:                                                              # 風景
            hill = QPainterPath()
            hill.moveTo(ix, iy + ih)
            hill.lineTo(ix, iy + ih * 0.7)
            hill.quadTo(ix + iw * 0.4, iy + ih * 0.35, ix + iw, iy + ih * 0.65)
            hill.lineTo(ix + iw, iy + ih)
            hill.closeSubpath()
            p.drawPath(hill)


def _clock(p, pal, now):
    """車站大鐘配兩邊的小畫；指針照現在的時間"""
    now = now or time.localtime()
    for i, x in enumerate((44, 190)):
        w, h, y = 40, 32, 18
        _frame(p, pal, x - w / 2, y, w, h)
        art = pal["art"][i * 2 % 3]
        p.fillRect(QRectF(x - w / 2 + 4, y + 4, w - 8, h - 8), vgrad(y, y + h, [(0, C(light(art, 0.2))), (1, C(art))]))
    cx, cy, r = 117, 32, 30
    p.setBrush(C("#000000", 50))
    p.drawEllipse(QPointF(cx + 2, cy + 3), r + 3, r + 3)
    p.setBrush(C("#1e1e20" if not pal["light_frame"] else "#b8955f"))
    p.drawEllipse(QPointF(cx, cy), r + 3, r + 3)
    p.setBrush(vgrad(cy - r, cy + r, [(0, C("#fbf7ee")), (1, C("#ebe3d2"))]))
    p.drawEllipse(QPointF(cx, cy), r, r)
    for i in range(60):                                                    # 刻度
        a = math.pi * 2 * i / 60
        r0 = r - (5 if i % 5 == 0 else 2.5)
        p.setPen(QPen(C("#2a2a2a"), 1.6 if i % 5 == 0 else 0.6))
        p.drawLine(QPointF(cx + math.sin(a) * r0, cy - math.cos(a) * r0), QPointF(cx + math.sin(a) * (r - 1.5), cy - math.cos(a) * (r - 1.5)))
    hh, mm = now.tm_hour % 12 + now.tm_min / 60, now.tm_min
    for a, ln, wd in ((hh / 12, r * 0.5, 2.6), (mm / 60, r * 0.78, 1.6)):
        ang = math.pi * 2 * a
        p.setPen(QPen(C("#1a1a1a"), wd, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(cx, cy), QPointF(cx + math.sin(ang) * ln, cy - math.cos(ang) * ln))
    p.setPen(Qt.NoPen)
    p.setBrush(C("#b8402e"))
    p.drawEllipse(QPointF(cx, cy), 2.2, 2.2)


# ───────────── 地毯 ─────────────
def paint_rug(p, key, pal, pt):
    """主座位區的地毯：pt(u, v) 把地毯上的 (u 左→右, v 遠→近) 0–1 換成畫面座標（透視）"""
    rug = QPainterPath()
    for i, (u, v) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        rug.moveTo(pt(u, v)) if i == 0 else rug.lineTo(pt(u, v))
    rug.closeSubpath()

    def quad(u0, v0, u1, v1):
        q = QPainterPath()
        q.moveTo(pt(u0, v0))
        q.lineTo(pt(u1, v0))
        q.lineTo(pt(u1, v1))
        q.lineTo(pt(u0, v1))
        q.closeSubpath()
        return q
    p.save()
    if key == "srug_stripe":
        base = pal["rug"]
        p.fillPath(rug, C(light(base, 0.1), 210))
        for i in range(0, 12, 2):
            p.fillPath(quad(0, i / 12, 1, (i + 1) / 12), C("#efe6d4", 200))
        edge = light(base, 0.35)
    elif key == "srug_check":
        base = pal["rug"]
        p.fillPath(rug, C(dark(base, 0.05), 215))
        for i in range(10):
            if i % 2 == 0:
                p.fillPath(quad(i / 10, 0, (i + 0.5) / 10, 1), C("#1e3a4a", 70))
        for j in range(5):
            p.fillPath(quad(0, j / 5, 1, (j + 0.4) / 5), C("#1e3a4a", 70))
        p.setPen(QPen(C("#f0d890", 120), 0.8))
        for i in range(10):
            p.drawLine(pt((i + 0.75) / 10, 0), pt((i + 0.75) / 10, 1))
        p.setPen(Qt.NoPen)
        edge = light(base, 0.3)
    elif key == "srug_persian":
        p.fillPath(rug, C("#7a2a24", 225))
        p.fillPath(quad(0.03, 0.08, 0.97, 0.92), C("#c8a060", 220))      # 金色花邊
        p.fillPath(quad(0.05, 0.16, 0.95, 0.84), C("#8a3228", 230))
        p.fillPath(quad(0.06, 0.2, 0.94, 0.8), C("#1e3a5a", 70))
        c = pt(0.5, 0.5)
        a, b = pt(0.32, 0.5), pt(0.5, 0.25)
        rx, ry = abs(c.x() - a.x()), abs(c.y() - b.y())
        p.setBrush(C("#c8a060", 220))                                      # 中央大圓花
        p.drawEllipse(c, rx, ry)
        p.setBrush(C("#1e3a5a", 220))
        p.drawEllipse(c, rx * 0.72, ry * 0.72)
        p.setBrush(C("#a84a3a", 230))
        p.drawEllipse(c, rx * 0.4, ry * 0.4)
        for u in (0.15, 0.85):
            q = pt(u, 0.5)
            p.setBrush(C("#c8a060", 200))
            p.drawEllipse(q, rx * 0.25, ry * 0.3)
        edge = "#e8d0a0"
    else:
        p.fillPath(rug, C(pal["rug"], 90))
        edge = light(pal["rug"], 0.3)
    p.setPen(QPen(C(edge, 90), 2))
    p.setBrush(Qt.NoBrush)
    p.drawPath(rug)
    p.restore()


# ───────────── 吊燈 ─────────────
def paint_pendant(p, kind, pal, x, yb, s):
    """一盞吊燈的燈具（不含電線與光暈）：yb 是燈底，s 每公尺幾像素；kind 是 seat_lamp 的款式（slamp_style 跟著風格）"""
    if kind == "slamp_globe":
        p.setBrush(C("#3a3632"))
        p.drawRect(QRectF(x - 0.02 * s, yb - 0.25 * s, 0.04 * s, 0.04 * s))
        g = QRadialGradient(QPointF(x - 0.04 * s, yb - 0.15 * s), 0.14 * s)
        g.setColorAt(0, C("#ffffff", 150))
        g.setColorAt(0.5, C("#f4f0e4", 70))
        g.setColorAt(1, C("#c8d4d8", 110))
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(x, yb - 0.11 * s), 0.12 * s, 0.12 * s)
        b = QRadialGradient(QPointF(x, yb - 0.11 * s), 0.05 * s)
        b.setColorAt(0, C("#fff6d0"))
        b.setColorAt(1, C("#ffc864", 0))
        p.setBrush(QBrush(b))
        p.drawEllipse(QPointF(x, yb - 0.11 * s), 0.05 * s, 0.05 * s)
        p.setPen(QPen(C("#ffffff", 140), 0.8))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(x - 0.09 * s, yb - 0.2 * s, 0.1 * s, 0.1 * s), 100 * 16, 70 * 16)
        p.setPen(Qt.NoPen)
        return
    if kind == "slamp_rattan":
        shade = QPainterPath()
        shade.moveTo(x - 0.05 * s, yb - 0.24 * s)
        shade.lineTo(x + 0.05 * s, yb - 0.24 * s)
        shade.cubicTo(x + 0.2 * s, yb - 0.2 * s, x + 0.26 * s, yb - 0.06 * s, x + 0.26 * s, yb)
        shade.lineTo(x - 0.26 * s, yb)
        shade.cubicTo(x - 0.26 * s, yb - 0.06 * s, x - 0.2 * s, yb - 0.2 * s, x - 0.05 * s, yb - 0.24 * s)
        p.fillPath(shade, hgrad(x - 0.26 * s, x + 0.26 * s, [(0, C("#8a6a3e")), (0.45, C("#d8b47a")), (1, C("#7a5a32"))]))
        p.save()
        p.setClipPath(shade)
        p.setPen(QPen(C("#5a4022", 150), 0.7))
        for i in range(-12, 13):                                           # 藤編的交叉紋
            xx = x + i * 0.025 * s
            p.drawLine(QPointF(xx - 0.12 * s, yb - 0.26 * s), QPointF(xx + 0.12 * s, yb))
            p.drawLine(QPointF(xx + 0.12 * s, yb - 0.26 * s), QPointF(xx - 0.12 * s, yb))
        p.restore()
        p.setPen(Qt.NoPen)
        p.setBrush(C("#fff0c8"))
        p.drawEllipse(QPointF(x, yb), 0.22 * s, 0.03 * s)
        return
    if kind == "slamp_brass":
        shade = QPainterPath()
        shade.moveTo(x - 0.02 * s, yb - 0.22 * s)
        shade.lineTo(x + 0.02 * s, yb - 0.22 * s)
        shade.quadTo(x + 0.15 * s, yb - 0.18 * s, x + 0.15 * s, yb)
        shade.lineTo(x - 0.15 * s, yb)
        shade.quadTo(x - 0.15 * s, yb - 0.18 * s, x - 0.02 * s, yb - 0.22 * s)
        p.fillPath(shade, hgrad(x - 0.15 * s, x + 0.15 * s, [(0, C("#8a6a24")), (0.35, C("#f0d27a")), (0.55, C("#c89a3a")), (1, C("#6a4a18"))]))
        p.setBrush(C("#fff0c8"))
        p.drawEllipse(QPointF(x, yb), 0.13 * s, 0.022 * s)
        return
    st = pal["lamp_kind"]
    if st == "edison":                                                     # 愛迪生裸燈泡
        p.setBrush(C("#3a3632"))
        p.drawRect(QRectF(x - 0.025 * s, yb - 0.2 * s, 0.05 * s, 0.05 * s))
        bulb = QRadialGradient(QPointF(x, yb - 0.08 * s), 0.08 * s)
        bulb.setColorAt(0, C("#fff6d0"))
        bulb.setColorAt(0.6, C("#ffc864", 230))
        bulb.setColorAt(1, C("#c88a3a", 140))
        p.setBrush(QBrush(bulb))
        p.drawEllipse(QPointF(x, yb - 0.08 * s), 0.06 * s, 0.085 * s)
        p.setPen(QPen(C("#8a6a40", 200), 0.8))
        p.drawLine(QPointF(x - 0.02 * s, yb - 0.12 * s), QPointF(x, yb - 0.04 * s))
        p.drawLine(QPointF(x + 0.02 * s, yb - 0.12 * s), QPointF(x, yb - 0.04 * s))
        p.setPen(Qt.NoPen)
    elif st == "paper":                                                    # 白色球形紙燈
        ball = QRadialGradient(QPointF(x - 0.04 * s, yb - 0.14 * s), 0.2 * s)
        ball.setColorAt(0, C("#fffaf0"))
        ball.setColorAt(1, C("#e8dcc4"))
        p.setBrush(QBrush(ball))
        p.drawEllipse(QPointF(x, yb - 0.1 * s), 0.16 * s, 0.13 * s)
        p.setPen(QPen(C("#d8ccb4", 160), 0.8))
        p.setBrush(Qt.NoBrush)
        for i in range(3):
            p.drawEllipse(QPointF(x, yb - 0.1 * s), 0.16 * s, 0.03 * s + i * 0.035 * s)
        p.setPen(Qt.NoPen)
    else:                                                                  # 綠色金屬燈罩
        shade = QPainterPath()
        shade.moveTo(x - 0.03 * s, yb - 0.2 * s)
        shade.lineTo(x + 0.03 * s, yb - 0.2 * s)
        shade.cubicTo(x + 0.1 * s, yb - 0.17 * s, x + 0.17 * s, yb - 0.08 * s, x + 0.18 * s, yb)
        shade.lineTo(x - 0.18 * s, yb)
        shade.cubicTo(x - 0.17 * s, yb - 0.08 * s, x - 0.1 * s, yb - 0.17 * s, x - 0.03 * s, yb - 0.2 * s)
        p.fillPath(shade, hgrad(x - 0.18 * s, x + 0.18 * s, [(0, C(dark(pal["lamp_c"], 0.2))), (0.4, C(light(pal["lamp_c"], 0.25))), (1, C(dark(pal["lamp_c"], 0.35)))]))
        p.setBrush(C("#fff0c8"))
        p.drawEllipse(QPointF(x, yb), 0.15 * s, 0.025 * s)


def paint_fairy_string(p, pts, sag, seed=0):
    """一條星星燈串：pts 是掛點（左到右），每兩點之間垂下 sag 像素，沿線一顆顆暖黃小燈"""
    rnd = random.Random(seed)
    bulbs = []
    path = QPainterPath()
    path.moveTo(pts[0])
    for a, b in zip(pts, pts[1:]):
        mid = QPointF((a.x() + b.x()) / 2, max(a.y(), b.y()) + sag * 2)
        path.quadTo(mid, b)
        for i in range(1, 9):
            t = i / 9
            bx = (1 - t) ** 2 * a.x() + 2 * (1 - t) * t * mid.x() + t * t * b.x()
            by = (1 - t) ** 2 * a.y() + 2 * (1 - t) * t * mid.y() + t * t * b.y()
            bulbs.append(QPointF(bx, by))
    p.setPen(QPen(C("#2a2420", 200), 0.8))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)
    p.setPen(Qt.NoPen)
    for q in bulbs:
        k = rnd.uniform(0.7, 1.0)
        p.setBrush(C("#ffd27a", int(70 * k)))
        p.drawEllipse(q + QPointF(0, 3), 6, 6)
        p.setBrush(C("#fff0b8", int(240 * k)))
        p.drawEllipse(q + QPointF(0, 3), 1.8, 2.1)


# ───────────── 植物 ─────────────
def _pot(p, x, f, w, h, pal):
    pot = QPainterPath()
    pot.moveTo(x - w, f - h)
    pot.lineTo(x + w, f - h)
    pot.lineTo(x + w * 0.8, f)
    pot.lineTo(x - w * 0.8, f)
    pot.closeSubpath()
    cs = ("#b8a48a", "#e8dcc8", "#a8947a") if not pal["pot_dark"] else ("#3a3a3c", "#5a5a5e", "#2a2a2c")
    p.fillPath(pot, hgrad(x - w, x + w, [(0, C(cs[0])), (0.5, C(cs[1])), (1, C(cs[2]))]))
    p.fillRect(QRectF(x - w - 1, f - h, 2 * w + 2, h * 0.12), C(dark(cs[0], 0.1)))


def _leaf(p, x, y, ang, ln, wd, col):
    """一片葉子：從 (x, y) 往 ang 方向長 ln、寬 wd"""
    ca, sa = math.cos(ang), math.sin(ang)
    tip = QPointF(x + ca * ln, y + sa * ln)
    nx, ny = -sa * wd, ca * wd
    leaf = QPainterPath()
    leaf.moveTo(x, y)
    leaf.cubicTo(x + ca * ln * 0.3 + nx, y + sa * ln * 0.3 + ny, x + ca * ln * 0.8 + nx, y + sa * ln * 0.8 + ny, tip.x(), tip.y())
    leaf.cubicTo(x + ca * ln * 0.8 - nx, y + sa * ln * 0.8 - ny, x + ca * ln * 0.3 - nx, y + sa * ln * 0.3 - ny, x, y)
    p.fillPath(leaf, C(col))
    p.setPen(QPen(C(dark(col, 0.25), 160), max(0.5, wd * 0.08)))
    p.drawLine(QPointF(x, y), tip)
    p.setPen(Qt.NoPen)


def paint_fig(p, x, f, s, pal):
    """琴葉榕：高高的樹幹，寬大的提琴形葉子；f 是盆底"""
    _pot(p, x, f, 0.2 * s, 0.4 * s, pal)
    top = f - 0.4 * s
    p.setPen(QPen(C("#5a4430"), 0.035 * s, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(x, top), QPointF(x + 0.03 * s, top - 1.3 * s))
    p.setPen(Qt.NoPen)
    rnd = random.Random(8)
    for i in range(18):
        yy = top - (0.35 + 1.05 * i / 17) * s
        side = -1 if i % 2 else 1
        ang = -math.pi / 2 + side * rnd.uniform(0.5, 1.2)
        _leaf(p, x + 0.015 * s, yy, ang, rnd.uniform(0.2, 0.28) * s, rnd.uniform(0.07, 0.09) * s,
              mix("#2a5a2e", "#5a8a3e", rnd.random()))


def paint_monstera(p, x, f, s, pal):
    """龜背芋：一盆寬寬的裂葉"""
    _pot(p, x, f, 0.17 * s, 0.32 * s, pal)
    top = f - 0.32 * s
    rnd = random.Random(15)
    for i in range(8):
        ang = -math.pi / 2 + (i - 3.5) * 0.32 + rnd.uniform(-0.1, 0.1)
        ln = rnd.uniform(0.45, 0.75) * s
        ex, ey = x + math.cos(ang) * ln, top + math.sin(ang) * ln
        p.setPen(QPen(C("#3a6a34"), 0.012 * s))
        p.drawLine(QPointF(x, top), QPointF(ex, ey))
        p.setPen(Qt.NoPen)
        col = C(mix("#1e4a26", "#3a7a3a", rnd.random()))
        r = rnd.uniform(0.16, 0.2) * s
        p.setBrush(col)
        p.drawEllipse(QPointF(ex, ey), r, r * 0.8)
        p.setPen(QPen(C("#000000", 0), 0))
        for j in range(4):                                                 # 裂口
            a = ang + math.pi + (j - 1.5) * 0.6
            p.setPen(QPen(C(dark("#2a5a2e", 0.5), 200), 0.02 * s))
            p.drawLine(QPointF(ex + math.cos(a) * r * 0.4, ey + math.sin(a) * r * 0.32),
                       QPointF(ex + math.cos(a) * r, ey + math.sin(a) * r * 0.8))
        p.setPen(Qt.NoPen)


def paint_basket(p, x, ytop, y, s):
    """麻繩吊籃：從 ytop 垂下來，籃子在 y，垂著藤蔓"""
    p.setPen(QPen(C("#b8a07a"), 1))
    for dx in (-0.12, 0.0, 0.12):
        p.drawLine(QPointF(x, ytop), QPointF(x + dx * s, y))
    p.setPen(Qt.NoPen)
    p.setBrush(C("#c8a878"))
    p.drawPath(rrect(x - 0.13 * s, y, x + 0.13 * s, y + 0.12 * s, 0.04 * s))
    p.fillRect(QRectF(x - 0.13 * s, y + 0.04 * s, 0.26 * s, 0.015 * s), C("#8a6a44"))
    rnd = random.Random(int(x))
    for i in range(7):                                                     # 垂下來的藤
        vx = x + (i - 3) * 0.04 * s
        ln = rnd.uniform(0.2, 0.55) * s
        p.setPen(QPen(C("#3a6a30"), 0.8))
        p.drawLine(QPointF(vx, y + 0.04 * s), QPointF(vx + rnd.uniform(-4, 4), y + 0.04 * s + ln))
        p.setPen(Qt.NoPen)
        for j in range(int(ln / (0.06 * s)) + 1):
            p.setBrush(C(mix("#2f6a34", "#7aa04a", rnd.random())))
            p.drawEllipse(QPointF(vx + rnd.uniform(-3, 3), y + 0.06 * s + j * 0.06 * s), 0.03 * s, 0.022 * s)
    for i in range(6):
        p.setBrush(C(mix("#2f6a34", "#6a9a4a", rnd.random())))
        p.drawEllipse(QPointF(x + (i - 2.5) * 0.045 * s, y - 0.01 * s), 0.04 * s, 0.03 * s)


def paint_vine_shelf(p, x0, x1, y, s, pal):
    """窗頂的層板，黃金葛從上面垂下來"""
    p.fillRect(QRectF(x0, y - 4, x1 - x0, 4), C(pal["shelf"]))
    p.fillRect(QRectF(x0, y, x1 - x0, 1.5), C("#000000", 60))
    rnd = random.Random(int(x0))
    for px in (x0 + 18, (x0 + x1) / 2, x1 - 18):
        p.setBrush(C("#e8dcc8"))
        p.drawRect(QRectF(px - 6, y - 14, 12, 10))
        for _ in range(6):
            vx = px + rnd.uniform(-30, 30)
            ln = rnd.uniform(0.25, 0.7) * s
            path = QPainterPath()
            path.moveTo(px, y - 8)
            path.quadTo(vx, y, vx + rnd.uniform(-6, 6), y + ln)
            p.setPen(QPen(C("#3a6a30"), 0.8))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            p.setPen(Qt.NoPen)
            for j in range(9):
                t = j / 8
                q = path.pointAtPercent(t)
                p.setBrush(C(mix("#3a7a34", "#a8c058", rnd.random())))
                p.drawEllipse(q, 0.032 * s, 0.024 * s)


def paint_vase(p, x, top, s):
    """桌上的小花瓶：top 是桌面"""
    p.setBrush(C("#d8e8e8", 170))
    p.drawPath(rrect(x - 0.025 * s, top - 0.12 * s, x + 0.025 * s, top, 0.012 * s))
    p.setPen(QPen(C("#4a7a3a"), max(0.6, 0.006 * s)))
    for dx, h in ((-0.03, 0.22), (0.0, 0.27), (0.035, 0.2)):
        p.drawLine(QPointF(x, top - 0.1 * s), QPointF(x + dx * s, top - h * s))
    p.setPen(Qt.NoPen)
    for dx, h, c in ((-0.03, 0.22, "#e8a0a8"), (0.0, 0.27, "#f4e2a0"), (0.035, 0.2, "#f0f0f0")):
        p.setBrush(C(c))
        p.drawEllipse(QPointF(x + dx * s, top - h * s), 0.022 * s, 0.022 * s)
