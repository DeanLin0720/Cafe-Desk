"""其他動物的畫法（狗、兔子、鳥與鳥鞦韆）＋PetRenderer：位置、推進、畫。行為在 pets.py。

畫法跟店貓一樣（render/cat.py 的小工具）：單位公尺、(x, y) 是腳下地面的中心、s 每公尺幾像素、d 面向（1 右）、往上是負的 y；
身體、頭、近側的腳組成一個外框，先描外框線再填色，在外框裡 clip 畫花色與光影；遠側的腳先畫、暗一點。
走路（狗）、跳（兔子）每格都在動，跟店貓一樣依步伐畫成圖快取。
真實比例：狗肩高約 0.36 m，兔子趴著約 0.18 m 高，鳥站著約 0.17 m（虎皮鸚鵡；玄鳳大一點、文鳥小一點）。
"""
import math
from collections import OrderedDict

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QPen, QBrush, QRadialGradient, QLinearGradient, QTransform, QImage, QPainter

from ..gfx import C, mix
from ..i18n import T
from .cat import (COLLARS, _charm, _add, _ellipse, _curve, _taper, _limb, _crease, _paint_fill, _line_col, _is_dark, _ear,
                  paint_hearts, WHITE, INNER_EAR)

# 狗：base 主色、belly 臉頰胸口肚子（米白）、points 眉毛與腳的黃褐色（黑柴）、ear 立耳 prick／垂耳 flop、tail 捲 curl／長 long
DOGS = {
    "dog_tan": dict(base="#c8783a", belly="#f4e6cc", points=None, ear="prick", tail="curl", sheen="#ffe8c8", eye="#3a2414"),
    "dog_blacktan": dict(base="#2e2826", belly="#f2e6d0", points="#c88440", ear="prick", tail="curl", sheen="#9a9080", eye="#2a1a10"),
    "dog_cream": dict(base="#e6cc9a", belly="#f8eedc", points=None, ear="flop", tail="long", sheen="#fff6e4", eye="#3a2414",
                      ear_col="#c89c62"),
}
# 兔子：ear 立耳 up／垂耳 lop；black 黑白兔的黑色部位
RABBITS = {
    "rabbit_white": dict(base="#f4f2ee", belly=None, ear="up", eye="#c8404e", black=None, sheen="#ffffff", inner="#f2b4ba"),
    "rabbit_lop": dict(base="#9c9a96", belly="#d0ceca", ear="lop", eye="#221c18", black=None, sheen="#ffffff", inner="#c8a8a4"),
    "rabbit_dutch": dict(base="#f4f2ee", belly=None, ear="up", eye="#221c18", black="#2a2628", sheen="#ffffff", inner="#5a4a4c"),
}
# 鳥：size 放大倍率（以虎皮鸚鵡為 1）
BIRDS = {
    "bird_budgie": dict(base="#7cc44c", face="#f4e04a", wing="#9ad06a", bars="#26261e", tail="#3a62c0", beak="#e8c88a",
                        cere="#5a7ad8", cheek="#2a46b0", crest=False, cap=None, ring=None, patch=None, size=1.0, sheen="#ffffff"),
    "bird_cockatiel": dict(base="#a4a4a8", face="#f2d660", wing="#8e8e94", bars=None, tail="#76767c", beak="#9a9aa0",
                           cere=None, cheek="#f0883a", crest=True, cap=None, ring=None, patch="#f4f2ee", size=1.45, sheen="#ffffff"),
    "bird_java": dict(base="#8c929c", face="#f4f2ee", wing="#848a94", bars=None, tail="#222226", beak="#e8506a",
                      cere=None, cheek=None, crest=False, cap="#1e1e22", ring="#e8708a", patch=None, size=0.85, sheen="#ffffff",
                      belly="#c4b4b8", vent="#f0ecea"),
}
NOSE_DARK = "#221c1a"


def _look(table, key):
    lk = dict(table.get(key) or next(iter(table.values())))
    lk.setdefault("patches", ())
    lk.setdefault("dark", None)
    return lk


def _shadow(p, rx):
    p.save()
    p.scale(1, 0.11)
    g = QRadialGradient(QPointF(0.0, 0.0), rx)
    g.setColorAt(0, C("#000000", 80))
    g.setColorAt(0.6, C("#000000", 40))
    g.setColorAt(1, C("#000000", 0))
    p.setBrush(QBrush(g))
    p.drawEllipse(QPointF(0, 0), rx, rx)
    p.restore()


def _far_look(lk):
    out = dict(lk, base=mix(lk["base"], "#000000", 0.18))
    if lk.get("belly"):
        out["belly"] = mix(lk["belly"], "#000000", 0.18)
    return out


def _rot(path, cx, cy, deg):
    return QTransform().translate(cx, cy).rotate(deg).translate(-cx, -cy).map(path)


def _eye(p, x, y, r, col, closed=False, lid_col="#000000", ring=None):
    """圓眼睛（兔子、鳥）：眼珠漸層＋兩個亮點；ring 眼睛外一圈（淺色的毛或眼圈）；closed 畫一條往下彎的眼線"""
    if closed:
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(C(lid_col, 200), r * 0.45, Qt.SolidLine, Qt.RoundCap))
        path = QPainterPath()
        path.moveTo(x - r, y - r * 0.1)
        path.quadTo(QPointF(x, y + r * 0.7), QPointF(x + r, y - r * 0.1))
        p.drawPath(path)
        p.setPen(Qt.NoPen)
        return
    p.setPen(Qt.NoPen)
    if ring:
        p.setBrush(C(ring))
        p.drawEllipse(QPointF(x, y), r * 1.32, r * 1.28)
    p.setBrush(C(mix(col, "#000000", 0.6)))
    p.drawEllipse(QPointF(x, y), r * 1.08, r * 1.08)
    g = QRadialGradient(QPointF(x - r * 0.2, y + r * 0.25), r * 1.1)
    g.setColorAt(0, C(mix(col, "#ffffff", 0.3)))
    g.setColorAt(0.6, C(col))
    g.setColorAt(1, C(mix(col, "#000000", 0.55)))
    p.setBrush(QBrush(g))
    p.drawEllipse(QPointF(x, y), r, r)
    p.setBrush(C("#ffffff", 235))
    p.drawEllipse(QPointF(x + r * 0.32, y - r * 0.36), r * 0.34, r * 0.34)
    p.setBrush(C("#ffffff", 140))
    p.drawEllipse(QPointF(x - r * 0.35, y + r * 0.4), r * 0.16, r * 0.16)


def _almond_eye(p, x, y, w, h, col, closed=False, line="#000000", tilt=-8):
    """狗的杏仁眼：深色眼線框著咖啡色眼珠、大大的瞳孔與亮點；closed 畫一條閉著的眼線＋睫毛"""
    p.save()
    p.translate(x, y)
    p.rotate(tilt)
    p.setBrush(Qt.NoBrush)
    if closed:
        p.setPen(QPen(C(line, 220), h * 0.32, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(_curve([(-w, -h * 0.1), (0.0, h * 0.7), (w, -h * 0.25)]))
        p.setPen(QPen(C(line, 160), h * 0.18, Qt.SolidLine, Qt.RoundCap))
        for i in (-0.4, 0.1, 0.55):
            p.drawLine(QPointF(w * i, h * 0.32), QPointF(w * i - w * 0.12, h * 0.75))
        p.restore()
        return
    eye = QPainterPath()
    eye.moveTo(-w, h * 0.1)
    eye.quadTo(QPointF(-w * 0.1, -h * 1.2), QPointF(w, -h * 0.15))
    eye.quadTo(QPointF(w * 0.1, h * 1.1), QPointF(-w, h * 0.1))
    p.setPen(Qt.NoPen)
    g = QRadialGradient(QPointF(0.0, h * 0.2), w)
    g.setColorAt(0, C(mix(col, "#ffffff", 0.35)))
    g.setColorAt(0.7, C(col))
    g.setColorAt(1, C(mix(col, "#000000", 0.5)))
    p.fillPath(eye, QBrush(g))
    p.save()
    p.setClipPath(eye, Qt.IntersectClip)
    p.setBrush(C("#0c0806"))
    p.drawEllipse(QPointF(w * 0.08, 0.0), h * 0.62, h * 0.66)              # 大大的瞳孔
    p.fillRect(QRectF(-w, -h * 1.2, 2 * w, h * 0.5), C("#000000", 70))      # 上眼瞼的影子
    p.restore()
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(C(line, 235), h * 0.26, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(eye)
    p.setPen(Qt.NoPen)
    p.setBrush(C("#ffffff", 235))
    p.drawEllipse(QPointF(w * 0.3, -h * 0.3), h * 0.26, h * 0.26)
    p.setBrush(C("#ffffff", 120))
    p.drawEllipse(QPointF(-w * 0.25, h * 0.32), h * 0.12, h * 0.12)
    p.restore()


def _fur(p, lk, strokes, w=0.004, a=70, col=None):
    """毛流：幾道短短的弧線（點列：起點、控制點、終點）"""
    c = col or (mix(lk["base"], "#000000", 0.32) if not _is_dark(lk) else mix(lk["base"], "#ffffff", 0.18))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(C(c, a), w, Qt.SolidLine, Qt.RoundCap))
    for pts in strokes:
        p.drawPath(_curve(pts))
    p.setPen(Qt.NoPen)


def _tufts(path, pts, r):
    """外框邊上加幾撮毛（小圓）：胸口、臉頰、尾巴的毛看起來蓬蓬的"""
    for x, y in pts:
        _ellipse(path, x, y, r, r * 0.8)


# ───────────── 狗 ─────────────
DOG_A = 0.41                        # 走路腳擺動的角度：配合 pets.FLOOR["dog"]["stride"]，腳踩地時不滑
DOG_GAIT = ((-0.15, 0.0, False), (0.14, math.pi / 2, False), (-0.15, math.pi, True), (0.14, math.pi * 1.5, True))
DOG_HIP = -0.26
TONGUE = "#e8707a"


def _dog_head(lk, hx, hy, closed=False, tilt=0.0, sc=1.25, happy=False):
    """狗頭（朝右，(hx, hy) 是頭頂的圓心）：(外框 path, 畫五官的函式, 畫在最上面的垂耳函式)；在頭的座標畫好再放大 sc 倍。
    happy：嘴巴張開吐舌頭（被摸的時候）"""
    tr = QTransform().translate(hx, hy).rotate(tilt).scale(sc, sc)
    loc = QPainterPath()
    loc.setFillRule(Qt.WindingFill)
    _ellipse(loc, 0.0, 0.0, 0.068, 0.062)                                   # 頭頂
    _ellipse(loc, 0.012, 0.022, 0.064, 0.045)                               # 兩頰
    _ellipse(loc, 0.072, 0.026, 0.05, 0.032)                                # 口鼻
    _ellipse(loc, 0.058, 0.046, 0.036, 0.019)                               # 下巴
    _tufts(loc, [(-0.046, 0.042), (-0.032, 0.054), (-0.016, 0.06)], 0.012)  # 臉頰後面蓬蓬的毛
    prick = lk["ear"] == "prick"
    if prick:
        _add(loc, _ear(-0.062, -0.014, (-0.05, -0.108), -0.03, 0.3))
        _add(loc, _ear(-0.024, 0.032, (-0.006, -0.118), -0.042, 0.3))
    path = tr.map(loc)
    line = _line_col(lk, 235).name()

    def features(p):
        p.save()
        p.setTransform(tr, True)
        p.setPen(Qt.NoPen)
        p.save()
        p.setClipPath(loc, Qt.IntersectClip)
        if not _is_dark(lk):                                                # 額頭到鼻樑亮一點、眼窩暗一點
            p.setBrush(C(mix(lk["base"], "#ffffff", 0.18), 140))
            p.drawEllipse(QPointF(0.02, -0.04), 0.04, 0.022)
        if lk.get("belly"):                                                 # 臉頰、嘴邊、下巴的米白（裏白）
            p.setBrush(C(lk["belly"]))
            p.drawEllipse(QPointF(0.066, 0.046), 0.072, 0.031)
            p.drawEllipse(QPointF(0.0, 0.054), 0.06, 0.028)
            p.drawEllipse(QPointF(0.04, -0.03), 0.009, 0.0065)              # 眉毛上的兩點
            p.setBrush(C(lk["belly"], 150))
            p.drawEllipse(QPointF(0.09, 0.012), 0.03, 0.012)                # 鼻樑兩側淡淡的
        if lk.get("points"):                                                # 黑柴：眉毛、臉頰外圈的黃褐
            p.setBrush(C(lk["points"]))
            p.drawEllipse(QPointF(0.032, -0.027), 0.012, 0.0085)
            p.drawEllipse(QPointF(0.064, 0.02), 0.034, 0.01)
            p.drawEllipse(QPointF(-0.01, 0.034), 0.026, 0.01)
        _fur(p, lk, [[(-0.06, 0.03), (-0.045, 0.05), (-0.03, 0.058)], [(-0.05, 0.012), (-0.034, 0.032), (-0.02, 0.04)]],
             0.0035, 70, mix(lk.get("belly") or lk["base"], "#000000", 0.22))
        p.restore()
        if prick:                                                           # 立耳裡面：粉紅到米白的漸層＋幾撮毛
            inner = _ear(-0.014, 0.022, (-0.006, -0.098), -0.045, 0.3)
            g = QLinearGradient(0.0, -0.045, 0.0, -0.1)
            g.setColorAt(0, C(mix(INNER_EAR, "#000000", 0.12)))
            g.setColorAt(1, C(lk.get("belly") or INNER_EAR))
            p.fillPath(inner, QBrush(g))
            _fur(p, lk, [[(-0.008, -0.048), (-0.012, -0.065), (-0.008, -0.082)], [(0.004, -0.048), (0.002, -0.066), (0.004, -0.078)],
                         [(0.014, -0.05), (0.014, -0.06), (0.012, -0.07)]], 0.0028, 200, lk.get("belly") or "#ffffff")
            p.setBrush(C(mix(lk["base"], "#000000", 0.4), 120))             # 遠的那隻耳朵裡面
            p.drawPath(_ear(-0.05, -0.024, (-0.046, -0.09), -0.036, 0.3))
        _almond_eye(p, 0.031, -0.006, 0.0145, 0.0105, lk["eye"], closed, line)
        p.setPen(QPen(C(mix(lk["base"], "#000000", 0.5), 120), 0.003, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawPath(_curve([(0.044, -0.004), (0.06, 0.0), (0.072, 0.008)]))   # 眼角到鼻樑的摺線（stop）
        # 鼻子：圓鼻頭、亮面、鼻孔（以鼻頭為中心縮小一點）
        p.save()
        p.translate(0.122, 0.012)
        p.scale(0.78, 0.78)
        p.translate(-0.122, -0.012)
        nose = QPainterPath()
        nose.moveTo(0.103, 0.008)
        nose.cubicTo(QPointF(0.108, -0.002), QPointF(0.128, -0.002), QPointF(0.135, 0.008))
        nose.cubicTo(QPointF(0.138, 0.018), QPointF(0.128, 0.026), QPointF(0.118, 0.026))
        nose.cubicTo(QPointF(0.108, 0.025), QPointF(0.1, 0.018), QPointF(0.103, 0.008))
        g = QRadialGradient(QPointF(0.118, 0.006), 0.022)
        g.setColorAt(0, C("#5a4a46"))
        g.setColorAt(1, C(NOSE_DARK))
        p.setPen(Qt.NoPen)
        p.fillPath(nose, QBrush(g))
        p.setBrush(C("#ffffff", 110))
        p.drawEllipse(QPointF(0.116, 0.004), 0.007, 0.0028)
        p.setBrush(C("#000000"))
        p.drawEllipse(QPointF(0.13, 0.017), 0.0042, 0.003)                  # 鼻孔
        p.restore()
        p.setPen(QPen(C(NOSE_DARK, 200), 0.0035, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(0.121, 0.022), QPointF(0.118, 0.034))            # 人中
        if happy:                                                           # 張嘴吐舌頭
            mouth = QPainterPath()
            mouth.moveTo(0.118, 0.034)
            mouth.quadTo(QPointF(0.094, 0.042), QPointF(0.068, 0.042))
            mouth.quadTo(QPointF(0.08, 0.06), QPointF(0.102, 0.054))
            mouth.quadTo(QPointF(0.115, 0.046), QPointF(0.118, 0.034))
            p.setPen(Qt.NoPen)
            p.fillPath(mouth, C("#3a1a1c"))
            tongue = QPainterPath()
            tongue.moveTo(0.08, 0.05)
            tongue.cubicTo(QPointF(0.079, 0.07), QPointF(0.1, 0.074), QPointF(0.102, 0.058))
            tongue.quadTo(QPointF(0.096, 0.05), QPointF(0.08, 0.05))
            p.fillPath(tongue, C(TONGUE))
            p.setPen(QPen(C(mix(TONGUE, "#000000", 0.3), 160), 0.0025, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(0.091, 0.055), QPointF(0.092, 0.066))
            p.setPen(QPen(C(NOSE_DARK, 220), 0.0035, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawPath(mouth)
        else:
            p.drawPath(_curve([(0.118, 0.034), (0.1, 0.047), (0.064, 0.044)]))   # 嘴
            p.drawPath(_curve([(0.064, 0.044), (0.058, 0.044), (0.055, 0.04)]))  # 嘴角
        p.setPen(Qt.NoPen)
        p.setBrush(C(NOSE_DARK, 150))                                       # 鬍鬚的毛孔與幾根鬍鬚
        for wx, wy in ((0.086, 0.02), (0.096, 0.025), (0.084, 0.03), (0.074, 0.024)):
            p.drawEllipse(QPointF(wx, wy), 0.0018, 0.0018)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(C("#ffffff" if _is_dark(lk) else "#3a2a20", 90), 0.0016, Qt.SolidLine, Qt.RoundCap))
        for dy in (0.0, 0.007):
            p.drawPath(_curve([(0.092, 0.024 + dy), (0.12, 0.03 + dy * 2), (0.138, 0.04 + dy * 3)]))
        p.setPen(Qt.NoPen)
        p.restore()

    def flop(p):
        if lk["ear"] != "flop":
            return
        p.save()
        p.setTransform(tr, True)
        ear = QPainterPath()
        ear.moveTo(-0.028, -0.05)
        ear.cubicTo(QPointF(0.022, -0.06), QPointF(0.026, 0.0), QPointF(0.01, 0.07))
        ear.cubicTo(QPointF(0.004, 0.088), QPointF(-0.006, 0.084), QPointF(-0.014, 0.092))   # 耳尖的毛一撮一撮
        ear.cubicTo(QPointF(-0.026, 0.096), QPointF(-0.034, 0.084), QPointF(-0.04, 0.088))
        ear.cubicTo(QPointF(-0.052, 0.08), QPointF(-0.056, 0.04), QPointF(-0.054, 0.02))
        ear.cubicTo(QPointF(-0.056, -0.02), QPointF(-0.05, -0.045), QPointF(-0.028, -0.05))
        elk = dict(lk, base=lk.get("ear_col", lk["base"]))

        def waves(q):
            _fur(q, elk, [[(-0.03, -0.03), (-0.01, 0.02), (-0.016, 0.07)], [(-0.042, -0.02), (-0.03, 0.03), (-0.034, 0.08)],
                          [(-0.016, -0.04), (0.006, 0.0), (0.0, 0.06)]], 0.004, 80)
            q.setBrush(C("#000000", 40))                                    # 耳朵根部的影子
            q.drawEllipse(QPointF(-0.03, -0.045), 0.03, 0.014)
        _paint_fill(p, ear, elk, waves)
        p.restore()
    return path, features, flop


def _dog_leg(path, hip, hip_y, a, ln, front):
    fx, fy = hip + math.sin(a) * ln, hip_y + math.cos(a) * ln
    if front:
        _limb(path, [(hip, hip_y - 0.04), ((hip + fx) / 2 + 0.006, (hip_y + fy) / 2), (fx, fy - 0.016)], 0.058, 0.036)
    else:
        _ellipse(path, hip + 0.005, hip_y + 0.0, 0.07, 0.078)               # 大腿
        knee = ((hip + fx) / 2 + 0.035, hip_y + 0.09)
        hock = ((hip + fx) / 2 - 0.03, fy - 0.075)
        _limb(path, [(hip, hip_y + 0.02), knee, hock, (fx, fy - 0.016)], 0.06, 0.034)
    _ellipse(path, fx + 0.014, fy - 0.013, 0.026, 0.014)                    # 腳掌
    return fx, fy


def _dog_leg_a(hip, ph, stand):
    if stand:
        a = 0.06 * math.sin(ph)
        return a, -DOG_HIP / math.cos(a)
    a = DOG_A * math.sin(ph)
    lift = 0.055 * max(0.0, math.cos(ph)) ** 1.5
    return a, -DOG_HIP / max(0.3, math.cos(a)) - lift


def _paw(p, lk, x, y, col=None):
    """腳掌前緣的趾縫"""
    c = col or (mix(lk["base"], "#000000", 0.45) if not _is_dark(lk) else "#000000")
    p.setPen(QPen(C(c, 150), 0.0035, Qt.SolidLine, Qt.RoundCap))
    for k in (-0.008, 0.002, 0.012):
        p.drawLine(QPointF(x + 0.016 + k, y - 0.012), QPointF(x + 0.018 + k, y - 0.003))
    p.setPen(Qt.NoPen)


def _dog_tail(p, lk, kind, base, wag):
    """尾巴：捲尾在背上捲一圈（內側米白）；長尾往後下垂、下緣有飾毛。wag：左右搖（畫面上是上下襬）"""
    bx, by = base
    if lk["tail"] == "curl":
        if kind == "lie":
            path = _curve([(bx, by), (bx - 0.06, by - 0.06 + wag * 0.3), (bx + 0.0, by - 0.08 + wag * 0.3)])
        else:
            path = _curve([(bx, by), (bx - 0.07, by - 0.08 + wag * 0.3), (bx - 0.02, by - 0.13 + wag * 0.4),
                           (bx + 0.03, by - 0.11 + wag * 0.4), (bx + 0.04, by - 0.07 + wag * 0.4)])
        shape = _taper(path, 0.05, 0.03, bulge=0.35)
    else:
        if kind == "sit":
            path = _curve([(bx, by), (bx - 0.07, by + 0.03), (bx - 0.02 + wag, by + 0.06), (bx + 0.06 + wag, by + 0.07),
                           (bx + 0.12 + wag, by + 0.065)])
        elif kind == "lie":
            path = _curve([(bx, by), (bx - 0.08, by + 0.03), (bx - 0.14 + wag * 0.4, by + 0.05)])
        else:
            path = _curve([(bx, by), (bx - 0.08, by + 0.0 + wag * 0.4), (bx - 0.12, by + 0.07 + wag),
                           (bx - 0.14, by + 0.13 + wag), (bx - 0.13, by + 0.17 + wag)])
        shape = _taper(path, 0.045, 0.02, bulge=0.3)
        for i in range(3, 9):                                               # 下緣的飾毛
            f = i / 10
            pt = path.pointAtPercent(f)
            ang = math.radians(path.angleAtPercent(f))
            w = 0.024 * (1 - f * 0.5)
            _ellipse(shape, pt.x() - math.sin(ang) * w, pt.y() - math.cos(ang) * w, 0.012, 0.009)

    def extra(q):
        if lk.get("belly") and lk["tail"] == "curl":                        # 捲尾的內側米白
            q.setBrush(Qt.NoBrush)
            q.setPen(QPen(C(lk["belly"], 230), 0.022, Qt.SolidLine, Qt.RoundCap))
            q.save()
            q.translate(0.008, 0.01)
            q.drawPath(path)
            q.restore()
            q.setPen(Qt.NoPen)
        strokes = []
        for i in range(2, 9):                                               # 沿著尾巴的毛流
            f = i / 10
            pt = path.pointAtPercent(f)
            ang = math.radians(path.angleAtPercent(f))
            dx, dy = math.cos(ang) * 0.02, -math.sin(ang) * 0.02
            nx, ny = math.sin(ang) * 0.008, math.cos(ang) * 0.008
            strokes.append([(pt.x() - dx + nx, pt.y() - dy + ny), (pt.x(), pt.y() + ny * 1.5), (pt.x() + dx + nx, pt.y() + dy + ny)])
        _fur(q, lk, strokes, 0.0035, 60)
    _paint_fill(p, shape, lk, extra)


COLLAR_BAND = 0.017                 # 項圈帶寬（店貓的，公尺，乘上 k）


def _pet_band(p, collar, body, head, a, b, w, k, t, frac=0.6, sag=0.0):
    """狗、兔子、鸚鵡的項圈：跟店貓同一個樣子（帶寬、深色邊、反光、吊飾都照 cat._collar 的比例放大 k 倍），
    只是帶子裁在整個輪廓（body，含頭）裡，不會被裁成一條細縫。a→b 是脖子中線（身體那頭→頭），在 frac 處橫跨脖子寬 w；
    帶子從後頸彎到喉嚨（中間往身體那邊彎一點，看起來是繞一圈）；喉嚨那一側＝前下方（睡著時脖子是橫的也一樣）"""
    spec = COLLARS.get(collar) if collar else None
    if not spec:
        return
    col, kind = spec
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy) or 1.0
    ux, uy = dx / n, dy / n
    px, py = -uy, ux
    if px + py < 0:                                                         # 喉嚨：前下方那側
        px, py = -px, -py
    cx, cy = a[0] + dx * frac, a[1] + dy * frac
    th = COLLAR_BAND * k
    half = w * 0.62
    nape = (cx - px * half, cy - py * half)
    throat = (cx + px * half, cy + py * half)
    mid = (cx - ux * w * 0.16, cy - uy * w * 0.16 + sag)
    band = _curve([nape, mid, throat])
    p.save()
    p.setClipPath(body, Qt.IntersectClip)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(C(mix(col, "#000000", 0.45)), th * 24 / 17, Qt.SolidLine, Qt.FlatCap))
    p.drawPath(band)
    g = QLinearGradient(QPointF(*nape), QPointF(*throat))                   # 繞到後面的那一頭暗一點
    g.setColorAt(0, C(mix(col, "#000000", 0.35)))
    g.setColorAt(0.45, C(col))
    g.setColorAt(1, C(col))
    p.setPen(QPen(QBrush(g), th, Qt.SolidLine, Qt.FlatCap))
    p.drawPath(band)
    p.setPen(QPen(C("#ffffff", 70), th * 4 / 17, Qt.SolidLine, Qt.FlatCap))  # 上緣的光
    p.translate(ux * th * 0.35, uy * th * 0.35)
    p.drawPath(band)
    p.restore()
    ex, ey = throat[0] - nape[0], throat[1] - nape[1]
    en = math.hypot(ex, ey) or 1.0
    ex, ey = ex / en, ey / en
    ax, ay = cx + px * w * 0.36 - ux * w * 0.05, cy + py * w * 0.36 - uy * w * 0.05   # 吊飾掛的地方：喉嚨前面一點
    p.save()
    p.translate(ax, ay)
    p.scale(k, k)
    _charm(p, col, kind, 0.0, 0.0, -ex * 0.023, -ey * 0.023 - 0.008, 0.07, t)   # 跟店貓一樣的吊飾（店貓的尺寸）
    p.restore()
    p.setPen(Qt.NoPen)


def paint_dog(p, x, y, s, d, pose, t, coat="dog_tan", alpha=1.0, phase=0.0, wagging=False, collar=None):
    """pose：walk 走（phase 步伐）、stand 站、sit 坐、lie 趴著（抬頭）、sleep 趴著睡；wagging：搖尾巴、吐舌頭（被摸）；
    wagging＝"pet"：還抬頭往手上頂、眼睛瞇起來"""
    if alpha <= 0.01 or s <= 0:
        return
    if pose in ("walk", "stand"):
        _sprite(p, ("dog", coat, pose, collar), DOG_BOX, x, y, s, d, alpha, phase if pose == "walk" else 0.0,
                lambda q, ph: _paint_dog(q, 0.0, 0.0, 1.0, 1, pose, 0.0, coat, ph, False, collar))
        return
    # 坐、趴、睡也每格在動（搖尾巴、呼吸），直接畫在 4K 要十幾 ms：用搖尾巴／呼吸的進度當步伐一樣分格快取
    rate = 14.0 if pose == "sit" else (1.6 if pose == "sleep" else 2.4)
    moving = wagging or pose != "sit"
    _sprite(p, ("dog", coat, pose, wagging, collar), DOG_BOX, x, y, s, d, alpha, t * rate if moving else 0.0,
            lambda q, ph: _paint_dog(q, 0.0, 0.0, 1.0, 1, pose, ph / rate, coat, 0.0, wagging, collar))


DOG_BOX = (-0.42, -0.72, 0.9, 0.76)
DOG_NECK, DOG_K = 0.1, 1.35         # 項圈：脖子的寬（後頸到喉嚨）、比店貓的項圈大幾倍
RABBIT_NECK, RABBIT_K = 0.062, 0.68   # 兔子脖子短：項圈短短一圈貼在頭底下
BIRD_NECK, BIRD_K = 0.04, 0.4


def _paint_dog(p, x, y, s, d, pose, t, coat, phase, wagging, collar=None):
    lk = _look(DOGS, coat)
    fl = _far_look(lk)
    p.save()
    p.setPen(Qt.NoPen)
    p.translate(x, y)
    p.scale(s * d, s)
    _shadow(p, 0.3 if pose != "sit" else 0.22)
    wag = (math.sin(t * (18 if wagging == "pet" else 14)) * (0.04 if wagging == "pet" else 0.03) if wagging else 0.0)
    if pose in ("walk", "stand"):
        wag = math.sin(phase * 2) * 0.012
        _dog_stand(p, lk, fl, phase, pose == "stand", wag, collar)
    elif pose == "sit":
        _dog_sit(p, lk, fl, t, wag, bool(wagging), collar, nuzzle=wagging == "pet")
    else:
        _dog_lie(p, lk, fl, t, pose == "sleep", wag, collar)
    p.restore()


def _saddle(q, lk, cx, cy, rx, ry):
    """背上的毛色深一點（柴犬的背）"""
    if lk.get("points") or _is_dark(lk):
        return
    q.setBrush(C(mix(lk["base"], "#3a1a08", 0.3), 90))
    q.drawEllipse(QPointF(cx, cy), rx, ry)


def _dog_stand(p, lk, fl, phase, stand, wag, collar=None):
    bob = 0.0 if stand else 0.008 * math.cos(phase * 2)
    b = bob
    legs = [(hip, *_dog_leg_a(hip, phase + off, stand), near) for hip, off, near in DOG_GAIT]
    far = QPainterPath()
    far.setFillRule(Qt.WindingFill)
    for hip, a, ln, near in legs:
        if not near:
            _dog_leg(far, hip, DOG_HIP + b, a, ln, hip > 0)
    _paint_fill(p, far, fl, (lambda q: q.fillRect(QRectF(-0.4, -0.12, 0.8, 0.14), C(lk["points"]))) if lk.get("points") else None)
    if lk["tail"] == "long":
        _dog_tail(p, lk, "walk", (-0.21, -0.37 + b), wag)
    body = QPainterPath()
    body.setFillRule(Qt.WindingFill)
    tor = QPainterPath()
    tor.moveTo(-0.22, -0.30 + b)
    tor.cubicTo(-0.24, -0.23 + b, -0.2, -0.2 + b, -0.15, -0.22 + b)        # 屁股
    tor.cubicTo(-0.06, -0.25 + b, 0.06, -0.21 + b, 0.15, -0.19 + b)        # 肚子（往後收）
    tor.cubicTo(0.22, -0.18 + b, 0.26, -0.25 + b, 0.25, -0.32 + b)         # 胸口
    tor.cubicTo(0.245, -0.4 + b, 0.2, -0.43 + b, 0.13, -0.415 + b)        # 肩
    tor.cubicTo(0.02, -0.4 + b, -0.12, -0.41 + b, -0.19, -0.39 + b)       # 背
    tor.cubicTo(-0.23, -0.38 + b, -0.235, -0.34 + b, -0.22, -0.30 + b)
    tor.closeSubpath()
    _add(body, tor)
    _tufts(body, [(0.248, -0.26 + b), (0.24, -0.225 + b), (0.222, -0.198 + b)], 0.017)
    hb = -bob * 0.5
    _limb(body, [(0.17, -0.34 + b), (0.25, -0.46 + hb)], 0.13, 0.1)        # 脖子
    feet = []
    for hip, a, ln, near in legs:
        if near:
            feet.append(_dog_leg(body, hip, DOG_HIP + b, a, ln, hip > 0))
    head, features, flop = _dog_head(lk, 0.28, -0.5 + hb)
    body.addPath(head)

    def extra(q):
        _saddle(q, lk, -0.02, -0.41 + b, 0.2, 0.05)
        if lk.get("points"):                                                # 黑柴：白色胸口外圈的黃褐（像和服的領子）
            q.setBrush(C(lk["points"]))
            q.drawEllipse(QPointF(0.24, -0.29 + b), 0.066, 0.105)
        if lk.get("belly"):
            q.setBrush(C(lk["belly"]))
            q.drawEllipse(QPointF(0.25, -0.29 + b), 0.048, 0.09)             # 胸口
            q.drawEllipse(QPointF(0.04, -0.198 + b), 0.17, 0.026)            # 肚子
            q.drawEllipse(QPointF(-0.21, -0.27 + b), 0.03, 0.05)             # 屁股下面
        if lk.get("points"):
            q.fillRect(QRectF(-0.4, -0.12, 0.8, 0.14), C(lk["points"]))     # 腳的黃褐
        _fur(q, lk, [[(0.15, -0.38 + b), (0.17, -0.34 + b), (0.165, -0.3 + b)],               # 肩膀
                     [(0.1, -0.37 + b), (0.12, -0.33 + b), (0.115, -0.29 + b)],
                     [(-0.13, -0.36 + b), (-0.11, -0.32 + b), (-0.12, -0.28 + b)],            # 大腿
                     [(-0.04, -0.38 + b), (-0.02, -0.35 + b), (-0.03, -0.31 + b)]])
    _paint_fill(p, body, lk, extra)
    _crease(p, lk, _curve([(-0.08, -0.24 + b), (-0.08, -0.3 + b), (-0.16, -0.33 + b)]))   # 後腿與身體的分界
    _crease(p, lk, _curve([(0.17, -0.26 + b), (0.19, -0.22 + b), (0.18, -0.19 + b)]), 0.004, 90)   # 手肘
    for fx, fy in feet:
        _paw(p, lk, fx, fy)
    _pet_band(p, collar, body, head, (0.17, -0.34 + b), (0.25, -0.46 + hb), DOG_NECK, DOG_K, phase)
    features(p)
    flop(p)
    if lk["tail"] == "curl":
        _dog_tail(p, lk, "walk", (-0.2, -0.38 + b), wag)


def _dog_sit(p, lk, fl, t, wag, happy=False, collar=None, nuzzle=False):
    far = QPainterPath()
    far.setFillRule(Qt.WindingFill)
    _limb(far, [(0.075, -0.3), (0.075, -0.12), (0.08, -0.016)], 0.05, 0.036)
    _ellipse(far, 0.094, -0.013, 0.024, 0.013)
    _paint_fill(p, far, fl, (lambda q: q.fillRect(QRectF(-0.3, -0.12, 0.6, 0.14), C(lk["points"]))) if lk.get("points") else None)
    if lk["tail"] == "long":
        _dog_tail(p, lk, "sit", (-0.17, -0.04), wag)
    body = QPainterPath()
    body.setFillRule(Qt.WindingFill)
    tor = QPainterPath()
    tor.moveTo(-0.15, -0.02)
    tor.cubicTo(-0.2, -0.1, -0.15, -0.22, -0.06, -0.29)                     # 背往上
    tor.cubicTo(0.0, -0.34, 0.04, -0.4, 0.07, -0.44)                        # 後頸
    tor.cubicTo(0.15, -0.44, 0.18, -0.36, 0.17, -0.27)                      # 胸口
    tor.cubicTo(0.16, -0.17, 0.13, -0.07, 0.1, -0.02)
    tor.closeSubpath()
    _add(body, tor)
    _tufts(body, [(0.172, -0.31), (0.17, -0.27), (0.163, -0.23), (0.152, -0.19)], 0.016)   # 胸口的毛
    _ellipse(body, -0.07, -0.095, 0.1, 0.095)                               # 大腿
    _limb(body, [(0.06, -0.36), (0.12, -0.47)], 0.12, 0.1)                  # 脖子
    _ellipse(body, 0.02, -0.014, 0.05, 0.015)                               # 後腳掌
    _limb(body, [(0.13, -0.3), (0.135, -0.12), (0.14, -0.016)], 0.058, 0.04)   # 近側的前腳
    _ellipse(body, 0.155, -0.013, 0.026, 0.014)
    head, features, flop = _dog_head(lk, 0.13, -0.52, closed=nuzzle, tilt=-16 if nuzzle else -4, happy=happy)
    body.addPath(head)

    def extra(q):
        _saddle(q, lk, -0.08, -0.22, 0.06, 0.12)
        if lk.get("points"):
            q.setBrush(C(lk["points"]))
            q.drawEllipse(QPointF(0.155, -0.31), 0.06, 0.12)
        if lk.get("belly"):
            q.setBrush(C(lk["belly"]))
            q.drawEllipse(QPointF(0.162, -0.31), 0.044, 0.11)
        if lk.get("points"):
            q.setBrush(C(lk["points"]))
            q.drawRect(QRectF(0.1, -0.13, 0.08, 0.14))                      # 前腳
            q.drawEllipse(QPointF(0.02, -0.014), 0.05, 0.015)               # 後腳掌
        _fur(q, lk, [[(-0.1, -0.16), (-0.08, -0.12), (-0.09, -0.08)], [(-0.05, -0.17), (-0.03, -0.13), (-0.04, -0.09)],
                     [(0.04, -0.33), (0.06, -0.29), (0.055, -0.25)]])
    _paint_fill(p, body, lk, extra)
    _crease(p, lk, _curve([(0.0, -0.03), (0.02, -0.13), (-0.08, -0.19)]))
    _paw(p, lk, 0.141, 0.0)
    _paw(p, lk, 0.02, 0.0)
    _pet_band(p, collar, body, head, (0.06, -0.36), (0.12, -0.47), DOG_NECK, DOG_K, t)
    features(p)
    flop(p)
    if lk["tail"] == "curl":
        _dog_tail(p, lk, "sit", (-0.16, -0.06), wag * 0.5)


def _dog_lie(p, lk, fl, t, asleep, wag, collar=None):
    """趴著：前胸撐起來（肩膀比背高、背在中間微微凹下去）、後腿的大腿圓圓的蜷在身體旁邊、後腳掌收到肚子下；
    前腳往前伸。asleep：背拱圓一點、頭往前擱在前腳上（下巴貼地）"""
    breath = 0.006 * math.sin(t * (1.6 if asleep else 2.4))
    far = QPainterPath()
    far.setFillRule(Qt.WindingFill)
    _limb(far, [(0.11, -0.075), (0.2, -0.035), (0.28, -0.022)], 0.048, 0.034)
    _ellipse(far, 0.295, -0.02, 0.024, 0.013)
    _paint_fill(p, far, fl, (lambda q: q.fillRect(QRectF(0.15, -0.1, 0.3, 0.12), C(lk["points"]))) if lk.get("points") else None)
    if lk["tail"] == "long":
        _dog_tail(p, lk, "lie", (-0.23, -0.06), wag)
    body = QPainterPath()
    body.setFillRule(Qt.WindingFill)
    tor = QPainterPath()
    b = breath
    if asleep:
        tor.moveTo(-0.23, -0.01)
        tor.cubicTo(-0.29, -0.09, -0.24, -0.215 - b, -0.13, -0.228 - b)                 # 屁股圓圓拱起來
        tor.cubicTo(-0.03, -0.24 - b, 0.07, -0.22 - b, 0.13, -0.175)                    # 背一路圓下來到肩膀
        tor.cubicTo(0.18, -0.13, 0.19, -0.05, 0.17, -0.01)
    else:
        tor.moveTo(-0.24, -0.01)
        tor.cubicTo(-0.29, -0.09, -0.26, -0.205, -0.17, -0.218 - b * 0.5)               # 屁股到後腰
        tor.cubicTo(-0.1, -0.228 - b, -0.03, -0.206 - b, 0.03, -0.212 - b)               # 背在中間微微凹
        tor.cubicTo(0.09, -0.222, 0.13, -0.25, 0.17, -0.228)                            # 肩膀撐起來
        tor.cubicTo(0.225, -0.19, 0.225, -0.07, 0.195, -0.01)                           # 胸口到地上
    tor.closeSubpath()
    _add(body, tor)
    _tufts(body, [(0.2, -0.15), (0.205, -0.115), (0.2, -0.08)] if not asleep else [(0.18, -0.12), (0.185, -0.085)], 0.016)
    _ellipse(body, -0.135, -0.1, 0.112, 0.09)                               # 大腿（蜷在身體旁邊）
    _ellipse(body, -0.01, -0.013, 0.07, 0.015)                              # 後腳掌收在肚子下
    _ellipse(body, 0.125, -0.058, 0.055, 0.048)                             # 手肘
    _limb(body, [(0.13, -0.05), (0.22, -0.026), (0.31, -0.016)], 0.05, 0.036)   # 近側的前腳往前伸
    _ellipse(body, 0.325, -0.014, 0.026, 0.014)
    if asleep:
        _limb(body, [(0.1, -0.13), (0.2, -0.1)], 0.11, 0.09)                # 脖子往前、頭擱在前腳上
        head, features, flop = _dog_head(lk, 0.245, -0.088, closed=True, tilt=10)
    else:
        _limb(body, [(0.1, -0.17), (0.17, -0.28)], 0.12, 0.1)               # 脖子
        head, features, flop = _dog_head(lk, 0.19, -0.31)
    body.addPath(head)

    def extra(q):
        _saddle(q, lk, -0.05, -0.21 - breath, 0.17, 0.04)
        if lk.get("belly"):
            q.setBrush(C(lk["belly"]))
            q.drawEllipse(QPointF(0.19 if not asleep else 0.17, -0.11), 0.035, 0.07)
        if lk.get("points"):
            q.fillRect(QRectF(0.17, -0.06, 0.3, 0.08), C(lk["points"]))
            q.drawEllipse(QPointF(-0.01, -0.013), 0.07, 0.015)
        _fur(q, lk, [[(-0.17, -0.15), (-0.14, -0.12), (-0.15, -0.08)], [(-0.11, -0.16), (-0.09, -0.13), (-0.1, -0.09)],
                     [(0.05, -0.2), (0.07, -0.17), (0.065, -0.13)]])
    _paint_fill(p, body, lk, extra)
    _crease(p, lk, _curve([(-0.03, -0.025), (-0.02, -0.13), (-0.12, -0.19), (-0.2, -0.17), (-0.245, -0.09)]), 0.006, 120)   # 大腿的輪廓
    _crease(p, lk, _curve([(0.09, -0.04), (0.08, -0.12), (0.13, -0.19)]), 0.005, 70)  # 肩膀
    _paw(p, lk, 0.312, 0.0)
    _paw(p, lk, 0.03, 0.0)
    if asleep:                                                              # 下巴擱在前腳上：項圈從胸口上緣繞到下巴底下
        _pet_band(p, collar, body, head, (0.1, -0.14), (0.2, -0.13), DOG_NECK, DOG_K, t)
    else:
        _pet_band(p, collar, body, head, (0.1, -0.17), (0.17, -0.28), DOG_NECK, DOG_K, t)
    features(p)
    flop(p)
    if lk["tail"] == "curl":
        _dog_tail(p, lk, "lie", (-0.21, -0.13 if not asleep else -0.14), wag)


# ───────────── 兔子 ─────────────
def _rabbit_ear(cx, cy, rx, ry, deg):
    """兔耳：上寬下窄的長橢圓（耳尖圓一點）"""
    e = QPainterPath()
    e.moveTo(cx, cy + ry)
    e.cubicTo(QPointF(cx + rx * 1.2, cy + ry * 0.6), QPointF(cx + rx * 1.25, cy - ry * 0.7), QPointF(cx, cy - ry))
    e.cubicTo(QPointF(cx - rx * 1.25, cy - ry * 0.7), QPointF(cx - rx * 1.1, cy + ry * 0.6), QPointF(cx, cy + ry))
    e.closeSubpath()
    return _rot(e, cx, cy, deg)


def _rabbit_head(lk, hx, hy, closed=False, ears="up", t=0.0):
    path = QPainterPath()
    path.setFillRule(Qt.WindingFill)
    _ellipse(path, hx, hy, 0.058, 0.052)
    _ellipse(path, hx + 0.016, hy + 0.018, 0.05, 0.04)                      # 臉頰
    _ellipse(path, hx + 0.052, hy + 0.016, 0.024, 0.021)                    # 口鼻
    _tufts(path, [(hx - 0.03, hy + 0.046), (hx - 0.012, hy + 0.054), (hx + 0.008, hy + 0.056)], 0.013)   # 臉頰的毛
    far_ear = near_ear = None
    if lk["ear"] == "up" and ears == "up":
        far_ear = _rabbit_ear(hx - 0.03, hy - 0.1, 0.019, 0.068, -22)
        near_ear = _rabbit_ear(hx - 0.004, hy - 0.11, 0.021, 0.072, -10)
        _add(path, far_ear)
        _add(path, near_ear)
    elif lk["ear"] == "up" and ears == "back":                              # 坐起來被摸：耳朵往後貼、沿著後頸垂下去
        far_ear = _rabbit_ear(hx - 0.058, hy + 0.012, 0.017, 0.066, -150)
        near_ear = _rabbit_ear(hx - 0.046, hy + 0.02, 0.019, 0.068, -144)
        _add(path, far_ear)
        _add(path, near_ear)
    elif lk["ear"] == "up":                                                 # 趴著睡：耳朵往後平貼在背上
        far_ear = _rabbit_ear(hx - 0.084, hy - 0.03, 0.017, 0.066, -101)
        near_ear = _rabbit_ear(hx - 0.074, hy - 0.016, 0.019, 0.068, -97)
        _add(path, far_ear)
        _add(path, near_ear)
    soft = mix(lk["base"], "#000000", 0.22) if not _is_dark(lk) else mix(lk["base"], "#ffffff", 0.2)

    def features(p):
        p.setPen(Qt.NoPen)
        p.save()
        p.setClipPath(path, Qt.IntersectClip)
        if lk.get("black"):                                                 # 黑白兔：耳朵、眼睛周圍
            p.setBrush(C(lk["black"]))
            if far_ear is not None:
                p.drawPath(far_ear)
                p.drawPath(near_ear)
            p.drawEllipse(QPointF(hx + 0.012, hy - 0.016), 0.03, 0.026)
            p.drawEllipse(QPointF(hx - 0.04, hy - 0.04), 0.03, 0.03)       # 後腦
        if lk.get("belly"):                                                 # 口鼻與下巴淡一點
            p.setBrush(C(lk["belly"], 200))
            p.drawEllipse(QPointF(hx + 0.05, hy + 0.024), 0.026, 0.02)
        p.setBrush(C("#ffffff", 60 if not lk.get("black") else 0))         # 額頭亮一點
        p.drawEllipse(QPointF(hx + 0.006, hy - 0.03), 0.03, 0.016)
        if ears == "up" or lk["ear"] != "up":                               # 耳朵貼下來時這裡被耳朵蓋住，不畫毛流
            _fur(p, lk, [[(hx - 0.04, hy + 0.01), (hx - 0.03, hy + 0.03), (hx - 0.02, hy + 0.044)],
                         [(hx - 0.024, hy - 0.02), (hx - 0.016, hy + 0.0), (hx - 0.004, hy + 0.012)]], 0.003, 60, soft)
        p.restore()
        if near_ear is not None and ears != "up":                           # 貼下來的耳朵：邊緣一道淡淡的線，跟頭、背分得開
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(C(soft, 110), 0.0025))
            p.drawPath(near_ear)
            p.setPen(Qt.NoPen)
        if near_ear is not None and ears == "up":                           # 耳朵裡：粉紅漸層、血管、耳緣
            inner = _rabbit_ear(hx - 0.001, hy - 0.112, 0.01, 0.058, -10)
            g = QLinearGradient(hx, hy - 0.06, hx, hy - 0.17)
            g.setColorAt(0, C(mix(lk["inner"], "#000000", 0.15)))
            g.setColorAt(1, C(lk["inner"], 200))
            p.fillPath(inner, QBrush(g))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(C(mix(lk["inner"], "#a03040", 0.4), 110), 0.0018, Qt.SolidLine, Qt.RoundCap))
            p.drawPath(_rot(_curve([(hx - 0.002, hy - 0.065), (hx + 0.003, hy - 0.11), (hx - 0.002, hy - 0.155)]), hx - 0.001, hy - 0.112, -10))
            p.setPen(Qt.NoPen)
            p.setBrush(C(mix(lk.get("black") or lk["base"], "#000000", 0.25), 120))   # 遠的那隻耳朵裡面
            p.drawPath(_rabbit_ear(hx - 0.028, hy - 0.1, 0.008, 0.05, -22))
        _eye(p, hx + 0.018, hy - 0.01, 0.0125, lk["eye"], closed, "#3a3030",
             ring=None if lk.get("black") else mix(lk["base"], "#ffffff", 0.5))
        if not closed:                                                      # 上眼皮的線
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(C(soft, 160), 0.0025, Qt.SolidLine, Qt.RoundCap))
            p.drawPath(_curve([(hx + 0.004, hy - 0.019), (hx + 0.018, hy - 0.03), (hx + 0.032, hy - 0.018)]))
            p.setPen(Qt.NoPen)
        tw = 0.0015 * math.sin(t * 9)                                       # 鼻子抽動
        nose = QPainterPath()                                               # 倒三角的粉紅鼻子＋Y 字的嘴
        nose.moveTo(hx + 0.066, hy + 0.0 + tw)
        nose.lineTo(hx + 0.078, hy + 0.001 + tw)
        nose.quadTo(QPointF(hx + 0.077, hy + 0.009 + tw), QPointF(hx + 0.072, hy + 0.01 + tw))
        nose.closeSubpath()
        p.fillPath(nose, C("#d88a90"))
        p.setPen(QPen(C("#8a6a6a", 170), 0.0022, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(hx + 0.073, hy + 0.01 + tw), QPointF(hx + 0.072, hy + 0.017))
        p.drawPath(_curve([(hx + 0.072, hy + 0.017), (hx + 0.076, hy + 0.023), (hx + 0.072, hy + 0.026)]))
        p.drawPath(_curve([(hx + 0.072, hy + 0.017), (hx + 0.066, hy + 0.022), (hx + 0.06, hy + 0.022)]))
        p.setBrush(C(soft, 140))
        p.setPen(Qt.NoPen)
        for wx, wy in ((hx + 0.058, hy + 0.012), (hx + 0.062, hy + 0.018), (hx + 0.054, hy + 0.017)):
            p.drawEllipse(QPointF(wx, wy), 0.0013, 0.0013)
        p.setPen(QPen(C("#ffffff" if _is_dark(lk) else "#6a6060", 120), 0.0016, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        for dy in (-0.004, 0.003, 0.009):                                   # 鬍鬚
            p.drawPath(_curve([(hx + 0.062, hy + 0.012 + dy), (hx + 0.1, hy + 0.0 + dy * 2), (hx + 0.13, hy + 0.012 + dy * 3)]))
        p.setPen(Qt.NoPen)

    def lop(p):
        if lk["ear"] != "lop":
            return
        ear = _rabbit_ear(hx - 0.014, hy + 0.035, 0.024, 0.066, 14)
        elk = dict(lk, base=mix(lk["base"], "#000000", 0.08))

        def detail(q):
            q.setBrush(C(mix(lk["base"], "#000000", 0.25), 120))           # 耳緣深一點
            q.drawPath(_rabbit_ear(hx - 0.004, hy + 0.04, 0.012, 0.06, 14))
            _fur(q, elk, [[(hx - 0.022, hy + 0.0), (hx - 0.016, hy + 0.04), (hx - 0.02, hy + 0.08)],
                          [(hx - 0.01, hy + 0.0), (hx - 0.004, hy + 0.04), (hx - 0.008, hy + 0.08)]], 0.003, 70)
        _paint_fill(p, ear, elk, detail)
        p.setBrush(C(mix(lk["base"], "#000000", 0.2)))                     # 耳根的毛
        p.drawEllipse(QPointF(hx - 0.02, hy - 0.026), 0.016, 0.011)
    return path, features, lop


def _rabbit_body_extra(lk, rear_x, rear_y, rx, ry, chest=None):
    def extra(q):
        if lk.get("belly"):
            q.setBrush(C(lk["belly"]))
            q.drawEllipse(QPointF(rear_x + rx * 1.4, rear_y + ry * 0.9), rx * 0.9, ry * 0.4)
        if lk.get("black"):                                                 # 後半身黑色
            q.setBrush(C(lk["black"]))
            q.drawEllipse(QPointF(rear_x, rear_y), rx, ry)
        if chest:                                                           # 下巴底下蓬蓬的胸毛
            q.setBrush(C(mix(lk.get("belly") or lk["base"], "#ffffff", 0.3)))
            q.drawEllipse(QPointF(*chest), 0.03, 0.024)
        soft = mix(lk["base"], "#000000", 0.2)
        _fur(q, lk, [[(rear_x + 0.02, rear_y - ry * 0.7), (rear_x + 0.04, rear_y - ry * 0.5), (rear_x + 0.035, rear_y - ry * 0.2)],
                     [(rear_x + 0.07, rear_y - ry * 0.75), (rear_x + 0.09, rear_y - ry * 0.55), (rear_x + 0.085, rear_y - ry * 0.25)],
                     [(rear_x - 0.03, rear_y - ry * 0.4), (rear_x - 0.01, rear_y - ry * 0.2), (rear_x - 0.02, rear_y + ry * 0.1)]],
             0.0035, 50, soft)
        q.setBrush(C("#ffffff", 70))                                        # 背上的光澤
        q.drawEllipse(QPointF(rear_x + 0.06, rear_y - ry * 0.85), 0.06, 0.012)
    return extra


def _bun_tail(p, x, y):
    """蓬蓬的白色小尾巴"""
    p.setPen(Qt.NoPen)
    p.setBrush(C(mix(WHITE, "#000000", 0.12)))
    p.drawEllipse(QPointF(x, y + 0.004), 0.027, 0.025)
    p.setBrush(C(WHITE))
    for dx, dy, r in ((0.0, 0.0, 0.022), (-0.012, -0.008, 0.013), (0.008, -0.012, 0.012), (-0.014, 0.008, 0.012)):
        p.drawEllipse(QPointF(x + dx, y + dy), r, r)


def _rabbit_toes(p, lk, x, y, n=2):
    c = mix(lk["base"], "#000000", 0.3) if not _is_dark(lk) else "#000000"
    p.setPen(QPen(C(c, 130), 0.0025, Qt.SolidLine, Qt.RoundCap))
    for i in range(n):
        p.drawLine(QPointF(x - i * 0.008, y - 0.01), QPointF(x - i * 0.008 + 0.002, y - 0.002))
    p.setPen(Qt.NoPen)


def paint_rabbit(p, x, y, s, d, pose, t, coat="rabbit_white", alpha=1.0, phase=0.0, collar=None):
    """pose：sit 趴坐（麵包形）、sleep 睡、groom 坐起來洗臉、walk 跳（phase 一跳一次）、
    beg 被摸（坐起來抬頭、耳朵往後貼、閉眼）、beg_eat 被餵（眼睛張開、嘴巴動）"""
    if alpha <= 0.01 or s <= 0:
        return
    if pose == "walk":
        _sprite(p, ("rabbit", coat, pose, collar), RABBIT_BOX, x, y, s, d, alpha, phase,
                lambda q, ph: _paint_rabbit(q, pose, 0.0, coat, ph, collar))
        return
    # 趴、睡、洗臉也在動（呼吸、鼻子抽動、前腳洗臉），直接畫在 4K 要快 9 ms：跟狗一樣用動作的進度分格快取
    rate = 8.0 if pose in ("groom", "beg_eat") else 3.0
    _sprite(p, ("rabbit", coat, pose, collar), RABBIT_BOX, x, y, s, d, alpha, t * rate,
            lambda q, ph: _paint_rabbit(q, pose, ph / rate, coat, 0.0, collar))


RABBIT_BOX = (-0.3, -0.42, 0.6, 0.46)


def _paint_rabbit(p, pose, t, coat, phase, collar=None):
    lk = _look(RABBITS, coat)
    p.save()
    p.setPen(Qt.NoPen)
    if pose == "walk":
        hop = math.sin(phase)
        lift = max(0.0, hop) * 0.07
        _shadow(p, 0.16 - lift * 0.6)
        p.translate(0, -lift)
        p.rotate(-hop * 8)
        stretch = 1.0 + max(0.0, hop) * 0.25
        _rabbit_loaf(p, lk, t, stretch=stretch, hop=hop, collar=collar)
    elif pose == "groom":
        _shadow(p, 0.13)
        _rabbit_groom(p, lk, t, collar)
    elif pose in ("beg", "beg_eat"):
        _shadow(p, 0.13)
        _rabbit_beg(p, lk, t, collar, eat=pose == "beg_eat")
    else:
        _shadow(p, 0.16)
        _rabbit_loaf(p, lk, t, asleep=pose == "sleep", collar=collar)
    p.restore()


def _rabbit_loaf(p, lk, t, asleep=False, stretch=1.0, hop=None, collar=None):
    h = 0.82 if asleep else 1.0
    breath = 0.004 * math.sin(t * 3.0)
    _bun_tail(p, -0.16 * stretch, -0.07 * h)
    body = QPainterPath()
    body.setFillRule(Qt.WindingFill)
    tor = QPainterPath()
    tor.moveTo(-0.15 * stretch, -0.01)
    tor.cubicTo(-0.19 * stretch, -0.08 * h, -0.15 * stretch, -0.17 * h - breath, -0.06 * stretch, -0.18 * h - breath)
    tor.cubicTo(0.02, -0.19 * h - breath, 0.08, -0.17 * h, 0.1, -0.12 * h)
    tor.cubicTo(0.12, -0.07 * h, 0.11, -0.02, 0.08, -0.01)
    tor.closeSubpath()
    _add(body, tor)
    feet = []
    if hop is not None and hop > 0:                                         # 跳起來：後腳往後蹬、前腳往前伸
        _limb(body, [(-0.1 * stretch, -0.06), (-0.17 * stretch, -0.03 - hop * 0.02), (-0.22 * stretch, -0.025 - hop * 0.02)], 0.06, 0.03)
        _limb(body, [(0.06, -0.06), (0.14, -0.02 - hop * 0.02)], 0.03, 0.022)
    else:
        _ellipse(body, -0.05, -0.013, 0.075, 0.015)                         # 後腳
        _ellipse(body, 0.09, -0.012, 0.032, 0.012)                          # 前腳
        feet = [(0.118, 0.0, 2), (0.018, 0.0, 3)]
    head, features, lop = _rabbit_head(lk, 0.1, -0.165 * h, closed=asleep, ears="flat" if asleep else "up", t=t)
    body.addPath(head)
    _paint_fill(p, body, lk, _rabbit_body_extra(lk, -0.1 * stretch, -0.1 * h, 0.08, 0.1, (0.1, -0.09 * h)))
    _crease(p, lk, _curve([(-0.02, -0.02), (-0.03, -0.08 * h), (-0.1, -0.11 * h)]), 0.004, 80)
    for fx, fy, n in feet:
        _rabbit_toes(p, lk, fx, fy, n)
    _pet_band(p, collar, body, head, (0.025, -0.115 * h), (0.1, -0.165 * h), RABBIT_NECK, RABBIT_K,
                t + (0.0 if hop is None else hop * 0.6))                    # 跳的時候鈴鐺跟著晃
    features(p)
    lop(p)


def _rabbit_up_body(body, breath):
    """坐起來的身體（洗臉、被摸共用）：下寬上窄的梨形＋後頸、胸口往前鼓、大腿、平貼地上的後腳掌"""
    tor = QPainterPath()
    tor.moveTo(-0.13, -0.01)
    tor.cubicTo(-0.175, -0.08, -0.14, -0.175, -0.075, -0.212 - breath)      # 後腰往上到肩膀
    tor.cubicTo(-0.045, -0.232 - breath, -0.012, -0.252, 0.016, -0.255)    # 後頸
    tor.cubicTo(0.06, -0.252, 0.088, -0.215, 0.088, -0.17)                  # 喉嚨到胸口（胸口往前鼓）
    tor.cubicTo(0.088, -0.12, 0.06, -0.09, 0.058, -0.06)                    # 胸口收進去到肚子
    tor.cubicTo(0.056, -0.035, 0.07, -0.02, 0.07, -0.01)
    tor.closeSubpath()
    _add(body, tor)
    _ellipse(body, -0.065, -0.068, 0.092, 0.068)                            # 後腿（大腿）
    _ellipse(body, 0.005, -0.012, 0.088, 0.014)                             # 後腳掌平貼地上


def _rabbit_groom(p, lk, t, collar=None):
    """洗臉：坐起來、頭低下來，兩隻前腳舉到臉上上下搓（遠的那隻在頭後面、暗一點）"""
    breath = 0.003 * math.sin(t * 3.0)
    rub = 0.011 * math.sin(t * 8)
    rub2 = 0.011 * math.sin(t * 8 + 1.6)
    _bun_tail(p, -0.135, -0.04)
    far = QPainterPath()
    far.setFillRule(Qt.WindingFill)
    _limb(far, [(0.05, -0.17), (0.09, -0.196), (0.1, -0.226 + rub2)], 0.022, 0.017)
    _ellipse(far, 0.101, -0.232 + rub2, 0.013, 0.012)
    _paint_fill(p, far, _far_look(lk))
    body = QPainterPath()
    body.setFillRule(Qt.WindingFill)
    _rabbit_up_body(body, breath)
    hx, hy = 0.058, -0.272
    ang = 20 + rub * 120                                                    # 頭低下來，跟著前腳一點一點
    head, features, lop = _rabbit_head(lk, hx, hy, closed=True, t=t)
    head = _rot(head, hx, hy, ang)
    body.addPath(head)
    _paint_fill(p, body, lk, _rabbit_body_extra(lk, -0.075, -0.07, 0.085, 0.075, (0.062, -0.2)))
    _crease(p, lk, _curve([(0.03, -0.02), (0.0, -0.08), (-0.07, -0.125)]), 0.004, 80)
    _rabbit_toes(p, lk, 0.07, 0.0, 3)
    _pet_band(p, collar, body, head, (0.0, -0.225), (0.04, -0.29), RABBIT_NECK, RABBIT_K, t, frac=0.5)    # 跟抬頭時同一圈（頭低著，項圈在下巴底下）
    p.save()
    p.translate(hx, hy)
    p.rotate(ang)
    p.translate(-hx, -hy)
    features(p)
    lop(p)
    p.restore()
    paw = QPainterPath()                                                    # 近側的前腳：從胸口彎上來搓臉頰
    paw.setFillRule(Qt.WindingFill)
    _limb(paw, [(0.058, -0.165), (0.098, -0.188), (0.106, -0.218 + rub)], 0.026, 0.019)
    _ellipse(paw, 0.107, -0.225 + rub, 0.015, 0.013)
    _paint_fill(p, paw, lk)


def _rabbit_beg(p, lk, t, collar=None, eat=False):
    """坐起來抬頭：下寬上窄的梨形身體、脖子往上伸、頭往上仰（被摸時往手上頂、耳朵往後貼、閉眼；
    吃零食時頭比較平、眼睛張開、嘴一點一點）；前腳垂在胸前、後腳掌平貼地上"""
    breath = 0.003 * math.sin(t * 3.0)
    _bun_tail(p, -0.135, -0.04)
    far = QPainterPath()                                                    # 遠側的前腳（在身體後面、暗一點）
    far.setFillRule(Qt.WindingFill)
    _limb(far, [(0.055, -0.155), (0.072, -0.132)], 0.022, 0.017)
    _paint_fill(p, far, _far_look(lk))
    body = QPainterPath()
    body.setFillRule(Qt.WindingFill)
    _rabbit_up_body(body, breath)
    nib = 0.006 * math.sin(t * 8) if eat else 0.0
    ang = -8 + nib * 300 if eat else -24                                    # 被摸：頭往上仰
    hx, hy = 0.046, -0.292
    head, features, lop = _rabbit_head(lk, hx, hy, closed=not eat, ears="up" if eat else "back", t=t)
    head = _rot(head, hx, hy, ang)
    body.addPath(head)
    _paint_fill(p, body, lk, _rabbit_body_extra(lk, -0.075, -0.07, 0.085, 0.075, (0.062, -0.2)))
    _crease(p, lk, _curve([(0.03, -0.02), (0.0, -0.08), (-0.07, -0.125)]), 0.004, 80)   # 大腿前緣
    _rabbit_toes(p, lk, 0.07, 0.0, 3)
    _pet_band(p, collar, body, head, (0.0, -0.235), (hx, hy), RABBIT_NECK, RABBIT_K, t)
    p.save()
    p.translate(hx, hy)
    p.rotate(ang)
    p.translate(-hx, -hy)
    features(p)
    lop(p)
    p.restore()
    paw = QPainterPath()                                                    # 近側的前腳：垂在胸前
    paw.setFillRule(Qt.WindingFill)
    _limb(paw, [(0.06, -0.165), (0.082, -0.14)], 0.026, 0.02)              # 縮在胸前、短短的
    _ellipse(paw, 0.084, -0.134, 0.014, 0.012)
    _paint_fill(p, paw, lk)


# ───────────── 鳥與鳥鞦韆 ─────────────
def paint_bird(p, x, y, s, d, pose, t, kind="bird_budgie", lift=0.0, angle=0.0, collar=None):
    """站在 (x, y)（腳抓著的點）上的鳥；pose：perch 站著（偶爾歪頭）、preen 理毛、sleep 睡（縮成一團）、flap 拍翅膀；
    angle：跟著鞦韆傾斜（度）"""
    if s <= 0:
        return
    lk = _look(BIRDS, kind)
    p.save()
    p.setPen(Qt.NoPen)
    p.translate(x, y)
    p.rotate(angle)
    k = s * lk["size"]
    p.scale(k * d, k)
    p.translate(0, -lift / lk["size"])
    _paint_bird(p, lk, pose, t, collar)
    p.restore()


def _bird_wing(lk, fluff=1.0):
    w = QPainterPath()
    w.moveTo(0.016, -0.1)
    w.cubicTo(QPointF(-0.026 * fluff, -0.106), QPointF(-0.042 * fluff, -0.05), QPointF(-0.046, 0.012))
    w.cubicTo(QPointF(-0.022, -0.012), QPointF(0.012, -0.05), QPointF(0.016, -0.1))
    return w


def _feather(x0, y0, x1, y1, w):
    """一根飛羽／尾羽：兩頭尖、中間寬"""
    ang = math.atan2(y1 - y0, x1 - x0)
    nx, ny = -math.sin(ang) * w / 2, math.cos(ang) * w / 2
    mx, my = x0 + (x1 - x0) * 0.45, y0 + (y1 - y0) * 0.45
    f = QPainterPath()
    f.moveTo(x0, y0)
    f.quadTo(QPointF(mx + nx * 2, my + ny * 2), QPointF(x1, y1))
    f.quadTo(QPointF(mx - nx * 2, my - ny * 2), QPointF(x0, y0))
    f.closeSubpath()
    return f


def _feathers(p, lk, col, feathers, w, shaft=True):
    """一排羽毛（先畫後面的）：每根描邊、中間一條羽軸"""
    dark = mix(col, "#000000", 0.4)
    for x0, y0, x1, y1 in feathers:
        f = _feather(x0, y0, x1, y1, w)
        p.strokePath(f, QPen(C(dark, 170), 0.0022, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.fillPath(f, C(col))
        if shaft:
            p.setPen(QPen(C(dark, 120), 0.0012, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x0, y0), QPointF(x0 + (x1 - x0) * 0.85, y0 + (y1 - y0) * 0.85))
            p.setPen(Qt.NoPen)


def _bird_feet(p, lk):
    """對趾足：兩趾往前、兩趾往後抓著橫桿（橫桿之後畫在前面會蓋掉一半，像抓著）"""
    col = "#b8a8a4"
    p.setPen(QPen(C(mix(col, "#000000", 0.35)), 0.0016, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(C(col))
    for fx in (-0.008, 0.008):
        p.drawRoundedRect(QRectF(fx - 0.0035, -0.016, 0.007, 0.014), 0.003, 0.003)   # 腿
        for dx, dy in ((0.009, 0.004), (0.004, 0.006), (-0.006, 0.005)):
            p.drawEllipse(QPointF(fx + dx, -0.002 + dy * 0.5), 0.0045, 0.003)
    p.setPen(Qt.NoPen)


def _paint_bird(p, lk, pose, t, collar=None):
    fluff = 1.15 if pose == "sleep" else 1.0
    # 尾羽：中間兩根長的、兩側短一點
    tcol = lk["tail"]
    _feathers(p, lk, mix(tcol, "#000000", 0.15), [(-0.012, -0.03, -0.062, 0.07), (-0.008, -0.03, -0.034, 0.064)], 0.014)
    _feathers(p, lk, tcol, [(-0.01, -0.032, -0.054, 0.082)], 0.016)
    flap = pose == "flap"
    fa = 60 + 45 * math.sin(t * 20) if flap else 0.0
    if flap:                                                                # 遠的那片翅膀（在身體後面）
        p.save()
        p.translate(0.008, -0.095)
        p.rotate(fa + 12)
        p.translate(-0.008, 0.095)
        _wing(p, lk, 1.0, far=True)
        p.restore()
    body = QPainterPath()
    body.setFillRule(Qt.WindingFill)
    b = QPainterPath()
    b.addEllipse(QPointF(0.0, -0.064), 0.033 * fluff, 0.056 * fluff)
    _add(body, _rot(b, 0.0, -0.064, 18))
    if pose == "sleep":
        hx, hy, ht = 0.012, -0.11, 12                                       # 縮著脖子、頭低低的
    elif pose == "preen":
        hx, hy, ht = 0.006, -0.112, 105 + 10 * math.sin(t * 6)              # 嘴伸進翅膀裡
    else:
        tilt = 14 * max(0.0, math.sin(t * 0.55)) ** 6                       # 偶爾歪頭看一下
        hx, hy, ht = 0.018, -0.122, -tilt
    head = QPainterPath()
    head.addEllipse(QPointF(hx, hy), 0.028, 0.028)
    _add(body, head)

    def extra(q):
        if lk.get("belly"):
            q.setBrush(C(lk["belly"]))
            q.drawEllipse(QPointF(0.01, -0.035), 0.03, 0.04)
        q.setBrush(C(mix(lk["base"], "#ffffff", 0.18)))                     # 胸口亮一點
        q.drawEllipse(QPointF(0.016, -0.065), 0.02, 0.04)
        q.setBrush(Qt.NoBrush)                                              # 胸口一片片的小羽毛
        q.setPen(QPen(C(mix(lk["base"], "#000000", 0.25), 80), 0.0018, Qt.SolidLine, Qt.RoundCap))
        for row in range(5):
            for j in range(2):
                cx, cy = 0.012 + j * 0.012 - row * 0.002, -0.088 + row * 0.014 + j * 0.006
                q.drawPath(_curve([(cx - 0.006, cy - 0.002), (cx, cy + 0.004), (cx + 0.006, cy - 0.002)]))
        q.setPen(Qt.NoPen)
        if lk.get("vent"):                                                  # 尾巴下面的白羽
            q.setBrush(C(lk["vent"]))
            q.drawEllipse(QPointF(-0.006, -0.012), 0.016, 0.012)
    _paint_fill(p, body, lk, extra)
    p.save()                                                                # 頭的花色與五官（跟著頭轉）
    p.translate(hx, hy)
    p.rotate(ht)
    hp = QPainterPath()
    hp.addEllipse(QPointF(0, 0), 0.028, 0.028)
    p.save()
    p.setClipPath(hp, Qt.IntersectClip)
    if lk["cap"]:
        p.fillPath(hp, C(lk["cap"]))
        p.setBrush(C("#000000", 0))
    if lk["cap"]:                                                           # 文鳥的白臉頰（下緣有一點黑邊）
        p.setBrush(C(lk["face"]))
        p.drawEllipse(QPointF(0.007, 0.011), 0.02, 0.0135)
        p.setBrush(C("#ffffff", 120))
        p.drawEllipse(QPointF(0.004, 0.007), 0.012, 0.006)
    elif lk["crest"]:
        g = QRadialGradient(QPointF(0.006, -0.008), 0.04)                    # 玄鳳整個頭是黃的，後腦帶一點灰
        g.setColorAt(0, C(mix(lk["face"], "#ffffff", 0.2)))
        g.setColorAt(0.6, C(lk["face"]))
        g.setColorAt(1, C(mix(lk["face"], lk["base"], 0.6)))
        p.fillPath(hp, QBrush(g))
    else:
        p.setBrush(C(lk["face"]))
        p.drawEllipse(QPointF(0.014, 0.004), 0.022, 0.026)                  # 虎皮的黃臉
        p.setBrush(C(mix(lk["face"], "#ffffff", 0.35)))
        p.drawEllipse(QPointF(0.016, -0.014), 0.014, 0.008)                 # 額頭亮黃
        if lk["bars"]:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(C(lk["bars"], 170), 0.003, Qt.SolidLine, Qt.RoundCap))
            for i in range(5):                                              # 後腦的細橫紋
                p.drawPath(_curve([(-0.032, -0.022 + i * 0.008), (-0.017, -0.028 + i * 0.008), (-0.002, -0.022 + i * 0.008)]))
            p.setPen(Qt.NoPen)
            p.setBrush(C(lk["bars"]))
            for sx, sy in ((0.004, 0.022), (0.013, 0.024), (0.022, 0.021)):  # 喉嚨的黑點
                p.drawEllipse(QPointF(sx, sy), 0.0028, 0.0028)
    if lk["cheek"]:
        g = QRadialGradient(QPointF(0.012, 0.01), 0.011 if lk["crest"] else 0.007)
        g.setColorAt(0, C(mix(lk["cheek"], "#ffffff", 0.15)))
        g.setColorAt(0.7, C(lk["cheek"]))
        g.setColorAt(1, C(lk["cheek"], 0))
        p.setBrush(QBrush(g))
        r = 0.011 if lk["crest"] else 0.0065
        p.drawEllipse(QPointF(0.012 if lk["crest"] else 0.002, 0.01 if lk["crest"] else 0.016), r, r * 0.9)
    _fur(p, lk, [[(-0.02, -0.004), (-0.012, 0.004), (-0.004, 0.006)], [(-0.022, 0.008), (-0.014, 0.014), (-0.006, 0.016)]],
         0.0016, 60)
    p.restore()
    if lk["crest"]:                                                         # 玄鳳的羽冠：幾根往後彎的長羽
        for i, (ex, ey, w) in enumerate(((-0.026, -0.064, 0.009), (-0.016, -0.072, 0.01), (-0.004, -0.068, 0.009),
                                         (0.004, -0.056, 0.007))):
            path = _curve([(0.002 + i * 0.004, -0.022), (0.004 + i * 0.003, -0.05), (ex, ey)])
            shape = _taper(path, w, 0.002)
            p.strokePath(shape, QPen(C(mix(lk["face"], "#806020", 0.4), 160), 0.0016))
            p.fillPath(shape, C(mix(lk["face"], "#a08060" if i == 0 else "#ffffff", 0.12 if i else 0.25)))
    asleep = pose == "sleep"
    _eye(p, 0.011, -0.006, 0.0055, "#2a1a14", asleep, "#202020")
    if lk["ring"] and not asleep:                                           # 文鳥粉紅色的眼圈
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(C(lk["ring"]), 0.0032))
        p.drawEllipse(QPointF(0.011, -0.006), 0.0076, 0.0076)
        p.setPen(Qt.NoPen)
    if lk["cere"]:                                                          # 蠟膜＋鼻孔
        p.setBrush(C(lk["cere"]))
        p.drawEllipse(QPointF(0.024, -0.008), 0.0058, 0.0046)
        p.setBrush(C(mix(lk["cere"], "#000000", 0.5)))
        p.drawEllipse(QPointF(0.026, -0.008), 0.0012, 0.0012)
    beak = QPainterPath()
    if lk["cap"]:                                                           # 文鳥：粗粗的圓錐形大嘴
        beak.moveTo(0.019, -0.013)
        beak.quadTo(QPointF(0.042, -0.006), QPointF(0.047, 0.004))
        beak.quadTo(QPointF(0.036, 0.013), QPointF(0.02, 0.012))
        beak.closeSubpath()
        mid = [(0.022, 0.0), (0.034, 0.003), (0.046, 0.004)]
    else:                                                                   # 鸚鵡：往下勾的嘴（上喙蓋著下喙）
        beak.moveTo(0.021, -0.007)
        beak.cubicTo(QPointF(0.036, -0.009), QPointF(0.041, 0.004), QPointF(0.032, 0.017))
        beak.quadTo(QPointF(0.029, 0.009), QPointF(0.02, 0.009))
        beak.closeSubpath()
        mid = [(0.021, 0.006), (0.028, 0.006), (0.032, 0.012)]
    g = QLinearGradient(0.02, -0.01, 0.04, 0.014)
    g.setColorAt(0, C(mix(lk["beak"], "#ffffff", 0.35)))
    g.setColorAt(1, C(mix(lk["beak"], "#000000", 0.2)))
    p.strokePath(beak, QPen(C(mix(lk["beak"], "#000000", 0.45), 170), 0.0016))
    p.fillPath(beak, QBrush(g))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(C(mix(lk["beak"], "#000000", 0.45), 150), 0.0014, Qt.SolidLine, Qt.RoundCap))
    p.drawPath(_curve(mid))                                                 # 上下喙的分界
    p.setPen(Qt.NoPen)
    p.restore()
    _pet_band(p, collar, body, head, (0.004, -0.07), (hx, hy), BIRD_NECK, BIRD_K, t, 0.62)
    _bird_feet(p, lk)
    if flap:
        p.save()
        p.translate(0.008, -0.095)
        p.rotate(fa)
        p.translate(-0.008, 0.095)
        _wing(p, lk, fluff)
        p.restore()
    else:
        _wing(p, lk, fluff)


def _wing(p, lk, fluff=1.0, far=False):
    """翅膀：伸出翅膀尖的幾根飛羽（初級飛羽）＋覆羽（虎皮的波浪紋、玄鳳的白斑）"""
    wcol = lk["wing"] if not far else mix(lk["wing"], "#000000", 0.2)
    prim = mix(wcol, "#000000", 0.25) if not lk["bars"] else mix(lk["bars"], wcol, 0.35)
    _feathers(p, lk, prim, [(-0.026, -0.03, -0.056, 0.026), (-0.022, -0.036, -0.05, 0.022), (-0.016, -0.04, -0.044, 0.018)], 0.012)
    wing = _bird_wing(lk, fluff)
    wlk = dict(lk, base=wcol)

    def cover(q):
        if lk["bars"]:                                                      # 虎皮：黑色波浪紋＋淡色羽緣
            q.setBrush(Qt.NoBrush)
            for i in range(6):
                for j in range(3):
                    cx, cy = 0.008 - j * 0.014 - i * 0.004, -0.094 + i * 0.016 + j * 0.004
                    arc = _curve([(cx - 0.007, cy - 0.003), (cx, cy + 0.006), (cx + 0.007, cy - 0.003)])
                    q.setPen(QPen(C(lk["bars"], 200), 0.0034, Qt.SolidLine, Qt.RoundCap))
                    q.drawPath(arc)
                    q.setPen(QPen(C(lk["face"], 150), 0.0014, Qt.SolidLine, Qt.RoundCap))
                    q.save()
                    q.translate(0, 0.0026)
                    q.drawPath(arc)
                    q.restore()
            q.setPen(Qt.NoPen)
        else:                                                               # 一排排覆羽的羽緣
            q.setBrush(Qt.NoBrush)
            q.setPen(QPen(C(mix(wcol, "#ffffff", 0.3), 120), 0.0016, Qt.SolidLine, Qt.RoundCap))
            for i in range(4):
                for j in range(3):
                    cx, cy = 0.006 - j * 0.013 - i * 0.004, -0.088 + i * 0.02 + j * 0.004
                    q.drawPath(_curve([(cx - 0.007, cy - 0.002), (cx, cy + 0.005), (cx + 0.007, cy - 0.002)]))
            q.setPen(Qt.NoPen)
        if lk["patch"]:                                                     # 玄鳳翅膀上的白斑
            q.setBrush(C(lk["patch"]))
            q.drawEllipse(QPointF(-0.006, -0.062), 0.011, 0.026)
            q.setBrush(C(mix(lk["patch"], "#000000", 0.12)))
            q.drawEllipse(QPointF(-0.009, -0.054), 0.006, 0.014)
    _paint_fill(p, wing, wlk, cover)


SWING_HALF = 0.17                   # 鳥鞦韆橫桿的半寬（公尺）


def paint_swing(p, x, top, pivot_y, bar_y, s, angle, part="back", style="bswing_wood"):
    """鳥鞦韆：天花板 top 垂一條繩子到 pivot_y，三角吊架掛著 bar_y 的木橫桿；angle 擺動角度（度）。
    part＝back：繩子與吊架；front：橫桿（畫在鳥的腳上面）。style：decor 的 bird_swing（圓環、麻繩、掛玩具）"""
    hw = SWING_HALF * s
    p.save()
    if part == "back":
        p.setPen(QPen(C("#8a7a64"), 1.2))
        p.drawLine(QPointF(x, top), QPointF(x, pivot_y))
    p.translate(x, pivot_y)
    p.rotate(angle)
    by = bar_y - pivot_y
    if style == "bswing_ring":
        _ring_swing(p, hw, by, part)
    elif style == "bswing_rope":
        _rope_swing(p, hw, by, part)
    elif part == "back":
        p.setPen(QPen(C("#b8a888"), 1.3))
        p.drawLine(QPointF(0, 0), QPointF(-hw, by))
        p.drawLine(QPointF(0, 0), QPointF(hw, by))
        p.setPen(Qt.NoPen)
        p.setBrush(C("#c9a35a"))
        p.drawEllipse(QPointF(0, 0), 2.2, 2.2)                              # 掛勾的金屬環
        for i, col in enumerate(("#e8705a", "#f0c040", "#5aa0d8")):         # 繩子上的小木珠
            f = 0.35 + i * 0.12
            p.setBrush(C(col))
            p.drawEllipse(QPointF(-hw * f, by * f), 2.0, 2.0)
    else:
        p.setPen(Qt.NoPen)
        p.setBrush(C("#9a6a3a"))
        p.drawRoundedRect(QRectF(-hw - 2, by - 2.2, 2 * hw + 4, 4.4), 2.2, 2.2)
        p.setBrush(C("#c89a62"))
        p.drawRoundedRect(QRectF(-hw - 1, by - 2.0, 2 * hw + 2, 1.6), 0.8, 0.8)
        if style == "bswing_toy":
            _swing_toys(p, hw, by, angle)
    p.restore()


def _ring_swing(p, hw, by, part):
    """圓環鞦韆：掛勾到橫桿兩端剛好是一個圓（橫桿是圓的弦）"""
    c = (hw * hw + by * by) / (2 * by)
    if part == "back":
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(C("#8a6a2a"), 3.0))
        p.drawEllipse(QPointF(0, c), c, c)
        p.setPen(QPen(C("#e0c070"), 1.4))
        p.drawEllipse(QPointF(0, c), c, c)
        p.setPen(Qt.NoPen)
        for i, col in enumerate(("#e8705a", "#f0c040", "#5aa0d8", "#7ac070", "#e8705a")):   # 圓環上的木珠
            a = math.radians(200 + i * 35)
            p.setBrush(C(col))
            p.drawEllipse(QPointF(c * math.cos(a), c + c * math.sin(a)), 2.4, 2.4)
    else:
        p.setPen(Qt.NoPen)
        p.setBrush(C("#9a6a3a"))
        p.drawRoundedRect(QRectF(-hw - 1, by - 2.2, 2 * hw + 2, 4.4), 2.2, 2.2)
        p.setBrush(C("#c89a62"))
        p.drawRoundedRect(QRectF(-hw, by - 2.0, 2 * hw, 1.6), 0.8, 0.8)
        p.setPen(QPen(C("#8a6a2a"), 3.0))                                   # 圓環的下緣在橫桿前面
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(-c, 0, 2 * c, 2 * c), int(-60 * 16), int(-60 * 16))
        p.setPen(QPen(C("#e0c070"), 1.4))
        p.drawArc(QRectF(-c, 0, 2 * c, 2 * c), int(-60 * 16), int(-60 * 16))
        p.setPen(Qt.NoPen)


def _rope_swing(p, hw, by, part):
    """彩色麻繩棲木：吊架是麻繩，橫桿是一段段彩色麻繩捲起來"""
    cols = ("#e8705a", "#f0c040", "#5aa0d8", "#7ac070")
    if part == "back":
        p.setPen(QPen(C("#c8a870"), 1.6))
        p.drawLine(QPointF(0, 0), QPointF(-hw, by))
        p.drawLine(QPointF(0, 0), QPointF(hw, by))
        p.setPen(Qt.NoPen)
        p.setBrush(C("#c9a35a"))
        p.drawEllipse(QPointF(0, 0), 2.2, 2.2)
        return
    p.setPen(Qt.NoPen)
    n = 12
    w = 2 * hw / n
    for i in range(n):
        p.setBrush(C(cols[i % 4]))
        p.drawRoundedRect(QRectF(-hw + i * w - 0.4, by - 3.0, w + 0.8, 6.0), 2.4, 2.4)
    p.setPen(QPen(C("#000000", 50), 0.8))
    for i in range(n * 2):                                                  # 麻繩捲起來的斜紋
        xx = -hw + i * w / 2
        p.drawLine(QPointF(xx, by - 2.6), QPointF(xx + 2.0, by + 2.6))
    p.setPen(Qt.NoPen)
    p.setBrush(C("#ffffff", 60))
    p.drawRoundedRect(QRectF(-hw, by - 2.6, 2 * hw, 1.4), 0.7, 0.7)


def _swing_toys(p, hw, by, angle):
    """掛在橫桿兩端的玩具：左邊鈴鐺、右邊木珠串（跟著鞦韆的晃動往反方向擺一點）"""
    p.save()
    p.translate(-hw + 3, by + 2)
    p.rotate(-angle * 0.6)
    p.setPen(QPen(C("#8a7a64"), 0.8))
    p.drawLine(QPointF(0, 0), QPointF(0, 9))
    p.setPen(Qt.NoPen)
    g = QRadialGradient(QPointF(-1.2, 10.5), 4.5)
    g.setColorAt(0, C("#fff2b0"))
    g.setColorAt(0.5, C("#e8c25a"))
    g.setColorAt(1, C("#a07a20"))
    p.setBrush(QBrush(g))
    p.drawEllipse(QPointF(0, 12), 3.6, 3.6)
    p.setBrush(C("#4a3008"))
    p.drawEllipse(QPointF(0, 14), 0.9, 0.9)
    p.restore()
    p.save()
    p.translate(hw - 3, by + 2)
    p.rotate(-angle * 0.8)
    p.setPen(QPen(C("#8a7a64"), 0.8))
    p.drawLine(QPointF(0, 0), QPointF(0, 20))
    p.setPen(Qt.NoPen)
    for i, col in enumerate(("#e8705a", "#f0c040", "#5aa0d8", "#7ac070", "#e8705a")):
        p.setBrush(C(col))
        p.drawEllipse(QPointF(0, 4 + i * 4.0), 2.2, 2.0)
    p.restore()


def paint_ball(p, x, y, s, floor=None):
    """狗玩的小球（直徑約 8 公分，紅色、一圈白線）：(x, y) 是球底；floor：地面的 y（球在空中時影子畫在地上，越高越小越淡）"""
    r = 0.04 * s
    p.save()
    p.setPen(Qt.NoPen)
    fy_ = y if floor is None else max(y, floor)
    hk = max(0.0, min(1.0, (fy_ - y) / max(1.0, 1.2 * s)))
    p.setBrush(C("#000000", int(70 * (1 - 0.7 * hk))))
    p.drawEllipse(QPointF(x, fy_), r * (1.1 - 0.5 * hk), r * (0.3 - 0.12 * hk))
    g = QRadialGradient(QPointF(x - r * 0.35, y - r * 1.35), r * 1.3)
    g.setColorAt(0, C("#ff8a7a"))
    g.setColorAt(0.6, C("#e04a3a"))
    g.setColorAt(1, C("#a02a20"))
    p.setBrush(QBrush(g))
    p.drawEllipse(QPointF(x, y - r), r, r)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(C("#ffffff", 200), max(0.8, r * 0.18)))
    p.drawArc(QRectF(x - r, y - r * 1.6, r * 2, r * 1.2), 200 * 16, 140 * 16)
    p.restore()


def paint_say(p, x, y, text, u, scale=1.0):
    """鳥的對話框：(x, y) 是尾巴尖（鳥嘴旁邊），框往左上長；u 是出現了幾秒（一開始彈出來、最後淡掉）"""
    from PySide6.QtGui import QFont, QFontMetricsF
    from .. import pets as pets_mod
    pop = min(1.0, u / 0.15)
    fade = min(1.0, (pets_mod.SAY_T - u) / 0.4)
    if fade <= 0:
        return
    font = QFont()
    font.setPixelSize(max(10, int(14 * scale)))
    font.setBold(True)
    txt = text                                                              # bird_greet 已經翻譯、代入名字
    fm = QFontMetricsF(font)
    w, h = fm.horizontalAdvance(txt) + 14 * scale, fm.height() + 8 * scale
    p.save()
    p.setOpacity(p.opacity() * fade)
    p.translate(x, y)
    p.scale(0.6 + 0.4 * pop, 0.6 + 0.4 * pop)
    box = QRectF(-w - 4 * scale, -h - 10 * scale, w, h)
    path = QPainterPath()
    path.addRoundedRect(box, 7 * scale, 7 * scale)
    tail = QPainterPath()
    tail.moveTo(box.right() - 16 * scale, box.bottom() - 1)
    tail.lineTo(0, 0)
    tail.lineTo(box.right() - 6 * scale, box.bottom() - 1)
    tail.closeSubpath()
    path = path.united(tail)
    p.setPen(QPen(C("#8a7a64"), 1.2))
    p.setBrush(C("#fffaf0"))
    p.drawPath(path)
    p.setFont(font)
    p.setPen(C("#3a2a1a"))
    p.drawText(box, Qt.AlignCenter, txt)
    p.restore()


# ───────────── 狗窩、兔子窩（座位區地上；part＝back 畫在動物後面、front 畫在前面） ─────────────
PET_BEDS = {"dog": (212.0, 1.86), "rabbit": (903.0, 1.86)}   # 窩的位置（設計座標 x、深度 k）
BED_NAME = {"dog": "dog_bed", "rabbit": "rabbit_bed"}
BED_LIFT = {"dogbed_cushion": 0.07, "dogbed_basket": 0.045, "dogbed_house": 0.02,
            "rhouse_hay": 0.022, "rhouse_hut": 0.015, "rhouse_wood": 0.02}   # 睡在窩裡墊高多少（公尺）
DOG_BED_DX = 0.03                   # 狗睡覺的身體中心在腳底點右邊一點：窩往右挪


def _weave(p, rect, col, step=0.04, alpha=140):
    p.save()
    p.setClipRect(rect)
    p.setPen(QPen(C(col, alpha), 0.006))
    x = rect.left() - rect.height()
    i = 0
    while x < rect.right():
        dx = 0.02 if i % 2 else -0.02
        p.drawLine(QPointF(x, rect.top()), QPointF(x + rect.height() * 0.4 + dx, rect.bottom()))
        x += step
        i += 1
    y = rect.top() + step * 0.8
    while y < rect.bottom():
        p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
        y += step * 1.1
    p.restore()


def paint_pet_bed(p, kind, x, y, s, part):
    """狗窩（dogbed_*）、兔子窩（rhouse_*）：寬度用公尺，原點在窩的地面中心"""
    if not kind or kind.endswith("_none"):
        return
    p.save()
    p.setPen(Qt.NoPen)
    p.translate(x, y)
    p.scale(s, s)
    BED_DRAW[kind](p, part)
    p.restore()


def _bed_shadow(p, rx):
    p.setBrush(C("#000000", 55))
    p.drawEllipse(QPointF(0, 0), rx, rx * 0.09)


def _bed_cushion(p, part):
    base = "#5a7a9a"
    if part == "back":
        _bed_shadow(p, 0.47)
        top = QPainterPath()
        top.addRoundedRect(QRectF(-0.44, -0.17, 0.88, 0.13), 0.06, 0.06)
        p.fillPath(top, C(mix(base, "#ffffff", 0.12)))
        p.save()
        p.setClipPath(top)
        p.setPen(QPen(C("#ffffff", 70), 0.012))
        for i in range(-8, 9):                                              # 格紋
            p.drawLine(QPointF(i * 0.06, -0.17), QPointF(i * 0.06 + 0.03, -0.04))
        p.setPen(QPen(C("#1a3050", 50), 0.02))
        p.drawLine(QPointF(-0.44, -0.11), QPointF(0.44, -0.11))
        p.restore()
        p.setBrush(C(mix(base, "#000000", 0.18), 120))                      # 被壓下去的凹陷
        p.drawEllipse(QPointF(0, -0.1), 0.3, 0.03)
    else:
        face = QPainterPath()
        face.addRoundedRect(QRectF(-0.45, -0.095, 0.9, 0.095), 0.04, 0.04)
        g = QLinearGradient(0, -0.095, 0, 0)
        g.setColorAt(0, C(base))
        g.setColorAt(1, C(mix(base, "#000000", 0.3)))
        p.fillPath(face, QBrush(g))
        p.save()
        p.setClipPath(face)
        p.setPen(QPen(C("#ffffff", 60), 0.012))
        for i in range(-8, 9):
            p.drawLine(QPointF(i * 0.06, -0.1), QPointF(i * 0.06, 0.0))
        p.setPen(QPen(C("#1a3050", 60), 0.016))
        p.drawLine(QPointF(-0.45, -0.05), QPointF(0.45, -0.05))
        p.restore()
        p.setPen(QPen(C("#e8e0d0", 160), 0.008))                            # 滾邊
        p.drawLine(QPointF(-0.42, -0.092), QPointF(0.42, -0.092))
        p.setPen(Qt.NoPen)


def _bed_basket(p, part):
    rat = "#b8884a"
    if part == "back":
        _bed_shadow(p, 0.49)
        rim = QRectF(-0.46, -0.3, 0.92, 0.3)
        path = QPainterPath()
        path.addRoundedRect(rim, 0.09, 0.09)
        p.fillPath(path, C(mix(rat, "#000000", 0.12)))
        _weave(p, rim, "#6a4a26")
        p.setBrush(C(mix(rat, "#ffffff", 0.2)))
        p.drawRoundedRect(QRectF(-0.46, -0.31, 0.92, 0.03), 0.015, 0.015)   # 上緣
        p.setBrush(C("#e8d4c0"))                                            # 毯子
        p.drawEllipse(QPointF(0, -0.11), 0.4, 0.07)
        p.setBrush(C("#d0b8a0"))
        p.drawEllipse(QPointF(-0.24, -0.15), 0.12, 0.04)
    else:
        front = QRectF(-0.47, -0.11, 0.94, 0.11)
        path = QPainterPath()
        path.addRoundedRect(front, 0.04, 0.04)
        g = QLinearGradient(0, -0.11, 0, 0)
        g.setColorAt(0, C(mix(rat, "#ffffff", 0.15)))
        g.setColorAt(1, C(mix(rat, "#000000", 0.3)))
        p.fillPath(path, QBrush(g))
        _weave(p, front, "#6a4a26")
        p.setBrush(C(mix(rat, "#ffffff", 0.3)))
        p.drawRoundedRect(QRectF(-0.47, -0.12, 0.94, 0.028), 0.014, 0.014)


def _house(p, part, w, wall, peak, door, roof_col, wall_col, round_door=False):
    """有屋頂的小屋，門對著鏡頭（動物睡在裡面，從門看得到）"""
    if part == "back":
        _bed_shadow(p, w * 0.56)
        p.setBrush(C("#2e221a"))
        p.drawRect(QRectF(-w / 2 + 0.02, -wall, w - 0.04, wall))
        p.setBrush(C("#4a3a2a"))
        p.drawRect(QRectF(-w / 2 + 0.02, -0.03, w - 0.04, 0.03))
        return
    dw, dh = door
    r = dw / 2 if round_door else 0.1                                       # 拱門：上緣是半圓（圓門）或扁的弧
    hole = QPainterPath()                                                   # 一筆畫的門洞（公尺尺度不能用 subtracted／simplified，曲線會變多邊形）
    hole.moveTo(-dw / 2, 0)
    hole.lineTo(-dw / 2, -dh + r)
    hole.cubicTo(QPointF(-dw / 2, -dh + r * 0.45), QPointF(-dw * 0.28, -dh), QPointF(0, -dh))
    hole.cubicTo(QPointF(dw * 0.28, -dh), QPointF(dw / 2, -dh + r * 0.45), QPointF(dw / 2, -dh + r))
    hole.lineTo(dw / 2, 0)
    hole.closeSubpath()
    face = QPainterPath()
    face.setFillRule(Qt.OddEvenFill)                                        # 牆＋門洞：奇偶填色把門挖空
    face.addRect(QRectF(-w / 2, -wall, w, wall))
    face.addPath(hole)
    p.fillPath(face, C(wall_col))
    p.save()
    p.setClipPath(face)
    p.setPen(QPen(C(mix(wall_col, "#000000", 0.35), 150), 0.006))
    y = -wall + 0.07
    while y < 0:                                                            # 木板
        p.drawLine(QPointF(-w / 2, y), QPointF(w / 2, y))
        y += 0.07
    p.restore()
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(C(mix(wall_col, "#000000", 0.45)), 0.018))                # 門框
    p.drawPath(hole)
    p.setPen(Qt.NoPen)
    roof = QPainterPath()
    ov = 0.06
    roof.moveTo(-w / 2 - ov, -wall + 0.02)
    roof.lineTo(0, -peak)
    roof.lineTo(w / 2 + ov, -wall + 0.02)
    roof.lineTo(w / 2 + ov - 0.05, -wall + 0.06)
    roof.lineTo(0, -peak + 0.06)
    roof.lineTo(-w / 2 - ov + 0.05, -wall + 0.06)
    roof.closeSubpath()
    gable = QPainterPath()
    gable.moveTo(-w / 2, -wall)
    gable.lineTo(0, -peak + 0.04)
    gable.lineTo(w / 2, -wall)
    gable.closeSubpath()
    p.fillPath(gable, C(mix(wall_col, "#000000", 0.12)))
    p.strokePath(roof, QPen(C(mix(roof_col, "#000000", 0.4)), 0.012))
    p.fillPath(roof, C(roof_col))
    p.setBrush(C("#f0e4c8"))                                                # 門上的小名牌
    p.drawRoundedRect(QRectF(-0.06, -wall + 0.08 - (peak - wall) * 0.4, 0.12, 0.05), 0.012, 0.012)


def _bed_house(p, part):
    _house(p, part, 0.96, 0.52, 0.84, (0.64, 0.44), "#b8483a", "#c89a62")


def _bed_hay(p, part):
    hay = "#d8b860"
    if part == "back":
        _bed_shadow(p, 0.3)
        p.setBrush(C(hay))
        p.drawEllipse(QPointF(0, -0.03), 0.28, 0.045)
        p.setPen(QPen(C("#a88a3a", 170), 0.005))
        for i in range(14):                                                 # 一根根乾草
            a = i * 0.45
            x0 = -0.24 + i * 0.035
            p.drawLine(QPointF(x0, -0.05 + 0.01 * math.sin(a)), QPointF(x0 + 0.06, -0.02 + 0.01 * math.cos(a)))
        p.setPen(Qt.NoPen)
    else:
        p.setBrush(C("#b8983e"))
        p.drawRoundedRect(QRectF(-0.29, -0.032, 0.58, 0.032), 0.016, 0.016)
        p.setPen(QPen(C("#8a6a2a", 150), 0.005))
        for i in range(12):
            x0 = -0.27 + i * 0.047
            p.drawLine(QPointF(x0, -0.03), QPointF(x0 + 0.02, -0.002))
        p.setPen(Qt.NoPen)


def _bed_hut(p, part):
    straw = "#d0a858"
    rx, ry = 0.29, 0.4
    if part == "back":
        _bed_shadow(p, 0.32)
        dome = QPainterPath()
        dome.moveTo(-rx, 0)
        dome.cubicTo(QPointF(-rx, -ry * 1.3), QPointF(rx, -ry * 1.3), QPointF(rx, 0))
        dome.closeSubpath()
        p.fillPath(dome, C("#3a2a18"))
        return
    dome = QPainterPath()
    dome.moveTo(-rx, 0)
    dome.cubicTo(QPointF(-rx, -ry * 1.3), QPointF(rx, -ry * 1.3), QPointF(rx, 0))
    dome.closeSubpath()
    hole = QPainterPath()
    hole.moveTo(-0.2, 0)
    hole.cubicTo(QPointF(-0.21, -0.29), QPointF(0.21, -0.29), QPointF(0.2, 0))
    hole.closeSubpath()
    face = QPainterPath()
    face.setFillRule(Qt.OddEvenFill)
    face.addPath(dome)
    face.addPath(hole)
    g = QLinearGradient(-rx, 0, rx, 0)
    g.setColorAt(0, C(mix(straw, "#000000", 0.2)))
    g.setColorAt(0.45, C(mix(straw, "#ffffff", 0.15)))
    g.setColorAt(1, C(mix(straw, "#000000", 0.25)))
    p.fillPath(face, QBrush(g))
    p.save()
    p.setClipPath(face)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(C("#8a6a2a", 150), 0.006))
    for i in range(1, 7):                                                   # 一圈圈的草編
        k = i / 7
        ring = QPainterPath()
        ring.moveTo(-rx * 1.1, -0.0 - k * 0.02)
        ring.cubicTo(QPointF(-rx * 1.1, -ry * 1.3 * (1 - k * 0.0) * k * 1.1),
                     QPointF(rx * 1.1, -ry * 1.3 * k * 1.1), QPointF(rx * 1.1, -k * 0.02))
        p.drawPath(ring)
    p.restore()
    p.strokePath(hole, QPen(C(mix(straw, "#000000", 0.35)), 0.03, Qt.SolidLine, Qt.RoundCap))   # 門口一圈粗草繩
    p.strokePath(hole, QPen(C(mix(straw, "#ffffff", 0.1)), 0.016, Qt.SolidLine, Qt.RoundCap))


def _bed_wood(p, part):
    _house(p, part, 0.56, 0.3, 0.5, (0.34, 0.27), "#5a7a9a", "#d8b07a", round_door=True)


BED_DRAW = {"dogbed_cushion": _bed_cushion, "dogbed_basket": _bed_basket, "dogbed_house": _bed_house,
            "rhouse_hay": _bed_hay, "rhouse_hut": _bed_hut, "rhouse_wood": _bed_wood}


# ───────────── 走路的圖快取（跟店貓一樣依步伐分格） ─────────────
PHASE_STEPS = 32
SPRITE_K = 1.25
SPRITE_MAX = 96                     # 狗、兔子各一個動作同時在動也放得下（各 32 格），換動作時不用全部重畫
SPRITE_MIN_K = 60.0
_sprites = OrderedDict()


def _sprite(p, key, box, x, y, s, d, alpha, phase, draw):
    dev = p.device()
    k = s * abs(p.worldTransform().m11()) * (dev.devicePixelRatioF() if dev is not None else 1.0)
    ph = round(phase % (2 * math.pi) / (2 * math.pi) * PHASE_STEPS) % PHASE_STEPS
    if k < SPRITE_MIN_K:
        p.save()
        p.setOpacity(p.opacity() * alpha)
        p.translate(x, y)
        p.scale(s * d, s)
        draw(p, ph / PHASE_STEPS * 2 * math.pi)
        p.restore()
        return
    kq = SPRITE_K ** math.ceil(math.log(k, SPRITE_K) - 1e-9)
    full = key + (ph, round(kq, 3))
    x0, y0, w, h = box
    img = _sprites.get(full)
    if img is None:
        img = QImage(int(math.ceil(w * kq)) + 2, int(math.ceil(h * kq)) + 2, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        q = QPainter(img)
        q.setRenderHint(QPainter.Antialiasing)
        q.translate(-x0 * kq, -y0 * kq)
        q.scale(kq, kq)
        draw(q, ph / PHASE_STEPS * 2 * math.pi)
        q.end()
        _sprites[full] = img
        while len(_sprites) > SPRITE_MAX:
            _sprites.popitem(last=False)
    else:
        _sprites.move_to_end(full)
    p.save()
    p.setOpacity(p.opacity() * alpha)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.translate(x, y)
    p.scale(d * s / kq, s / kq)
    p.drawImage(QPointF(x0 * kq, y0 * kq), img)
    p.restore()


# ───────────── 主元件的 mixin ─────────────
REACH_HEAD = {"cat": (0.03, 0.42), "dog": (0.1, 0.68), "rabbit": (0.03, 0.35)}   # 摸頭的位置（腳底往前、往上幾公尺；被摸時頭抬起來）
REACH_MOUTH = {"cat": (0.2, 0.37), "dog": (0.34, 0.54), "rabbit": (0.135, 0.29)}   # 餵零食：手拿到鼻子前面（零食垂在手下）
REACH_TILT = {"side": 0.2, "back": 0.35}      # 上半身最多往旁邊轉幾弧度（側面只能轉一點點，不然像往後倒）
REACH_CROUCH = {"side": 0.45, "back": 0.5}    # 最多往鏡頭（背面是往前）彎下去多少
THROW_ARM_T = 0.45                            # 丟球出手後手舉著、往前送的秒數
BOUNCE_H, BOUNCE_T = 0.22, 0.3                # 球落地後彈起來的高度（公尺）、一下多久
GRAB_DIP = 9.0                                # 狗低頭咬球時身體往前傾幾度
SNACK = {"cat": "fish", "dog": "biscuit", "rabbit": "carrot"}
PET_FRIENDS_MAX = 40
FLOOR_SPOTS = {"aisle_c": (430.0, 1.86), "aisle_m": (640.0, 1.8), "aisle_r": (822.0, 1.8)}   # 狗、兔子另外能待的地方（加上店貓的地上位置）
BIRD_S = 180.0                      # 鳥鞦韆每公尺幾像素
SWING_X = -180.0                    # 鳥鞦韆的 x（右邊算過來；在最右邊的菜單看板右邊，晃起來也碰不到右邊的霓虹招牌）
SWING_PIVOT, SWING_BAR = -6.0, 92.0
NONE = {"dog": "dog_none", "rabbit": "rabbit_none", "bird": "bird_none"}
SLOT = {"dog": "dog_coat", "rabbit": "rabbit_coat", "bird": "bird_kind"}
COLLAR_SLOT = {"dog": "dog_collar", "rabbit": "rabbit_collar", "bird": "bird_collar"}
GEAR_SLOT = {"dog": "dog_bed", "rabbit": "rabbit_house", "bird": "bird_swing"}


class PetRenderer:
    def init_pets(self):
        from .. import pets
        self.pets = {"dog": pets.FloorPet("dog"), "rabbit": pets.FloorPet("rabbit"), "bird": pets.PerchBird()}

    def pet_look(self, kind):
        return self.decor_look()[0][SLOT[kind]]

    def pet_collar(self, kind):
        """這隻動物戴的項圈：店貓同款的 COLLARS key（不戴是 None）"""
        from .. import decor
        key = self.decor_look()[0].get(COLLAR_SLOT[kind])
        return None if not key or decor.is_default(key) else decor.pet_collar(key)

    def pet_gear(self, kind):
        """這隻動物的設備：狗窩、兔子窩（沒放是 None）、鳥鞦韆的款式"""
        from .. import decor
        key = self.decor_look()[0].get(GEAR_SLOT[kind]) or decor.DEFAULTS[GEAR_SLOT[kind]]
        return None if key.endswith("_none") else key

    def pet_in_bed(self, kind, pet):
        return self.pet_gear(kind) is not None and pet.spot == BED_NAME[kind] and pet.state in ("rest", "trans")

    # ───────────── 人與動物的互動 ─────────────
    def pet_friends(self):
        """被動物陪過的內用客人名字（下次來點單小費 +PET_TIP；存設定檔，最多 PET_FRIENDS_MAX 位）"""
        return self.cfg.setdefault("pet_friends", [])

    def pet_bonus(self, o):
        """這杯的客人被動物陪過：小費 +PET_TIP（一杯只加一次）"""
        from .. import pets
        if o is None or getattr(o, "pet_tip", False):
            return
        o.tip_k = getattr(o, "tip_k", 1.0) * (1 + pets.PET_TIP)
        o.pet_tip = True

    def friend_bonus(self, party):
        """新來的客人以前在座位區被動物陪過：這張單小費 +PET_TIP，名字用掉"""
        from .. import pets
        fr = self.pet_friends()
        if not party or party[0].name not in fr or party[0].inspector:
            return False
        fr.remove(party[0].name)
        for o in party:
            self.pet_bonus(o)
        self.toast(T("{name}又來看店裡的動物了（小費 +{p:.0f}%）", name=T(party[0].name), p=pets.PET_TIP * 100), 4.0)
        return True

    def bird_greet(self, orders_):
        """客人在 POS 點單結帳：鳥打招呼（熟客說認得他的話、老朋友叫名字；也看時段、天氣；不連說同一句），
        這組客人小費 +PET_TIP"""
        from .. import pets, weather
        if not self.pet_owned("bird") or not orders_:
            return
        o = max(orders_, key=lambda o: getattr(o, "regular", 0))
        level = getattr(o, "regular", 0)
        b = self.pets["bird"]
        try:
            part, wx = weather.daypart(), weather.current()
        except Exception:
            part = wx = None
        tpl = pets.pick_greet(b.rnd, level, part, wx, getattr(b, "last_greet", None))
        b.last_greet = tpl
        b.greet(T(tpl, name=T(getattr(o, "name", "") or "")))
        for o in orders_:
            self.pet_bonus(o)

    def _petters(self):
        """正在跟座位區客人互動的動物：{座位 index: (種類, 動物)}（討摸中，或正在跟客人玩丟球）"""
        out = {}
        cands = []
        if getattr(self, "cat", None) is not None and self.cat.zone == "seating":
            cands.append(("cat", self.cat))
        cands += self.floor_pets()
        for kind, a in cands:
            fe = getattr(a, "fetch", None)
            name = fe["home"] if fe else a.spot
            if not name or not name.startswith("g:") or name.startswith("g:c"):
                continue
            if fe is None and (a.state != "rest" or a.pet_since is None):
                continue
            try:
                out[int(name[2:])] = (kind, a)
            except ValueError:
                pass
        return out

    def pet_interactions(self):
        """每格：櫃檯排隊時被店貓討摸的那杯 +小費；座位區被陪的客人記名字"""
        c = getattr(self, "cat", None)
        if c is not None and c.zone == "counter" and c.state == "rest" and c.pet_since is not None and (c.spot or "").startswith("g:c"):
            for o in [self.order] + list(self.queue):
                if o is not None and "g:c%d" % id(o) == c.spot:
                    self.pet_bonus(o)
        petters = self._petters()
        if not petters:
            return
        fr = self.pet_friends()
        for g in self.seated:
            if isinstance(g, dict) and g.get("slot") in petters:
                o = g["cup"].get("order") if isinstance(g.get("cup"), dict) else None
                name = getattr(o, "name", None)
                if name and name != "評鑑員" and name not in fr:
                    fr.append(name)
                    del fr[:-PET_FRIENDS_MAX]

    def seat_hip(self, i):
        """座位 i 的客人臀部（場景座標 x, y、每公尺像素 s、面向 d、view）"""
        from .seating import fy, PM, BACK_K
        slots = self.seat_slots()
        if not (0 <= i < len(slots)):
            return None
        sl = slots[i]
        if sl["view"] == "side":
            s = PM * sl["k"]
            return sl["x"], fy(sl["k"]) - 0.46 * s, s, sl["d"], "side"
        if sl["view"] == "back":
            s = PM * sl["k"]
            return sl["x"], fy(sl["k"]) - 0.74 * s, s, 1, "back"
        s = PM * BACK_K
        return sl["x"], fy(BACK_K) - 0.45 * s, s, 1, "front"

    def guest_hand(self, spot, toward=None):
        """客人丟球的手（場景座標）：往球要飛的方向（toward 場景 x）伸到肩膀前上方"""
        hip = self.seat_hip(int(spot[2:])) if spot and spot.startswith("g:") and not spot.startswith("g:c") else None
        if hip is None:
            sp = self.pet_spots("dog").get(spot)
            return (sp.x, sp.y - 1.1 * sp.s) if sp else (0.0, 0.0)
        x, y, s, d, view = hip
        if view == "back":
            return x + (0.25 if toward is None or toward >= x else -0.25) * s, y - 0.85 * s
        f = d if toward is None else (1 if toward >= x else -1)
        return x + f * 0.32 * s, y - 0.78 * s

    def guest_reach(self, i):
        """座位 i 的客人要不要彎腰伸手（摸動物、餵零食、丟球出手那一下）：
        {view, tilt, sh, hand（臀部座標）, item, left, hip}；碰不到或正面的座位（隔著桌子）回傳 None"""
        from .. import pets
        petters = self._petters()
        if i not in petters:
            return None
        kind, a = petters[i]
        hip = self.seat_hip(i)
        if hip is None or hip[4] == "front":
            return None
        x, y, s, d, view = hip
        fe = getattr(a, "fetch", None)
        item, left = None, 1.0
        if fe is not None:                                                  # 丟球：出手那一下舉手、往球飛的方向送出去
            if fe["phase"] != "throw" or fe["t"] > THROW_ARM_T:
                return None
            tx, ty = fe["from"]
            e = fe["t"] / THROW_ARM_T
            to = fe["to"][1]
            tx += (1 if to.x >= tx else -1) * 0.22 * s * e
            ty += 0.12 * s * e * e
        else:
            sz = a.s * (getattr(a, "size", 1.0) if kind == "cat" else 1.0)
            u = a.t - a.pet_since
            hx, hy = REACH_HEAD[kind]
            stroke = -0.05 + 0.05 * math.sin(u * 4.0)
            tx, ty = a.x + a.d * (hx + stroke) * sz, a.y - hy * sz
            if pets.feed_plan(a.pet_since):
                w, left = pets.feed_k(u)
                if w > 0:
                    mx, my = REACH_MOUTH[kind]
                    w = w * w * (3 - 2 * w)
                    tx += (a.x + a.d * mx * sz - tx) * w
                    ty += (a.y - my * sz - ty) * w
                    item = SNACK[kind]
        from .seating import fy
        from . import people
        floor = fy(self.seat_slots()[i]["k"])
        drop = max(0.0, (a.y - floor) / s) if fe is None else 0.0            # 動物在客人前面一點（深度）：手往鏡頭伸，畫面上看起來長一點
        long = 1.0 + drop / 0.55
        target = ((tx - x) / (d * s), (y - ty) / s)
        if view == "side":
            sh0, limit, deep = people.SIDE_SH, REACH_TILT["side"], REACH_CROUCH["side"]
        else:
            side = 1 if a.x >= x else -1                                    # 動物在哪一邊就用那邊的手
            sh0, limit, deep = (side * people.BACK_SH[0], people.BACK_SH[1]), REACH_TILT["back"], REACH_CROUCH["back"]
        pose = people.reach_pose(sh0, target, limit, deep if fe is None else 0.0, people.REACH * long,
                                 strict=view == "back")                     # 背面：手打直伸到地上很怪，搆不到就只飄愛心
        if pose is None:
            return None
        tilt, crouch = pose
        sh = people.reach_shoulder(sh0, tilt, crouch)
        return {"view": view, "tilt": tilt, "crouch": crouch, "sh": sh, "hand": target, "item": item, "left": left,
                "hip": hip, "side": (1 if sh0[0] >= 0 else -1), "long": long, "back": target[0] < 0}

    def paint_guest_reach(self, p, kind, a):
        """畫在動物後面：客人伸過來摸牠、餵牠的那隻手；正面的座位（隔著桌子）把零食丟過去"""
        from . import people
        from .. import pets
        petters = self._petters()
        slot = next((i for i, (k, x) in petters.items() if x is a), None)
        if slot is None:
            return
        g = next((g for g in self.seated if isinstance(g, dict) and g.get("slot") == slot), None)
        if g is None:
            return
        r = self.guest_reach(slot)
        lk = people.look_of(g["seed"])
        if r is not None:
            x, y, s, d, _view = r["hip"]
            people.paint_reach_arm(p, x, y, s, d, lk, r["sh"], r["hand"], r["item"], r["left"],
                                   bend=(1 if not r["back"] else -1) if r["view"] == "side" else -r["side"], long=r["long"])
            if r["item"] and r["left"] < 1.0:
                self.paint_crumbs(p, kind, a)
            return
        hip = self.seat_hip(slot)
        if hip is None or hip[4] == "side" or getattr(a, "fetch", None) is not None or not pets.feed_plan(a.pet_since):
            return
        u = a.t - a.pet_since                                               # 隔著桌子：零食丟過去，落在牠嘴邊、吃掉
        t0 = pets.FEED_T[0]
        if u < t0 or u > pets.FEED_T[1]:
            return
        x, y, s, _d, _v = hip
        sz = a.s * (getattr(a, "size", 1.0) if kind == "cat" else 1.0)
        mx, my = REACH_MOUTH[kind]
        ex, ey = a.x + a.d * mx * sz, a.y - my * sz
        e = min(1.0, (u - t0) / 0.7)
        sx, sy = x, y - 0.35 * s
        px = sx + (ex - sx) * e
        py = sy + (ey - sy) * e - 4 * e * (1 - e) * 0.5 * s
        _w, left = pets.feed_k(u)
        people.paint_snack(p, SNACK[kind], px, py, sz, left if e >= 1 else 1.0)
        if e >= 1 and left < 1.0:
            self.paint_crumbs(p, kind, a)

    def paint_crumbs(self, p, kind, a):
        """吃零食掉下來的碎屑：嘴巴下面幾顆小點往下掉，掉到地上淡掉"""
        from .. import pets
        sz = a.s * (getattr(a, "size", 1.0) if kind == "cat" else 1.0)
        mx, my = REACH_MOUTH[kind]
        x0, y0 = a.x + a.d * mx * sz, a.y - (my - 0.03) * sz
        u = a.t - a.pet_since - pets.FEED_T[0] - 1.0
        if u < 0:
            return
        col = {"fish": "#b8bcc4", "carrot": "#e8822a"}.get(SNACK[kind], "#c8945a")
        p.save()
        p.setPen(Qt.NoPen)
        for i in range(5):
            v = u - i * 0.18                                                # 一顆接一顆掉，每顆 0.9 秒一輪
            if v < 0:
                continue
            v %= 0.9
            fall = min(1.0, v / 0.55)
            yy = y0 + (a.y - y0) * fall * fall
            xx = x0 + a.d * (0.02 + 0.025 * ((i * 7) % 3 - 1)) * sz
            p.setBrush(C(col, int(230 * (1.0 - max(0.0, v - 0.55) / 0.35))))
            r = max(0.7, 0.011 * sz)
            p.drawEllipse(QPointF(xx, yy), r, r * 0.8)
        p.restore()

    def petted_calm(self, a):
        """正在被座位區的客人摸頭（不是在吃零食）：動物抬頭、閉眼享受"""
        from .. import pets
        if a.pet_since is None or getattr(a, "fetch", None) is not None or a.state != "rest":
            return False
        if pets.feed_plan(a.pet_since) and pets.feed_k(a.t - a.pet_since)[0] > 0:
            return False
        return True

    def pet_owned(self, kind):
        return self.pet_look(kind) != NONE[kind]

    def pet_traffic(self):
        """養著的動物（狗、兔子、鳥，不含店貓）帶來的客流加成：每種 pets.TRAFFIC"""
        from .. import pets
        return pets.TRAFFIC * sum(1 for k in NONE if self.pet_owned(k))

    def floor_pets(self):
        return [(k, self.pets[k]) for k in ("dog", "rabbit") if self.pet_owned(k)]

    # world（pets.FloorPet 用）
    def pet_spots(self, kind):
        from .. import shopcat
        from .seating import fy, PM
        from .cat import SEAT_SPOTS
        out = {}
        for name, (x, k, _kinds) in SEAT_SPOTS.items():
            out[name] = shopcat.Spot(x, fy(k), PM * k, "floor", k=k)
        for name, (x, k) in FLOOR_SPOTS.items():
            out[name] = shopcat.Spot(x, fy(k), PM * k, "floor", k=k)
        for name, sp in self.cat_guests("seating").items():
            out[name] = sp
        if kind in PET_BEDS and self.pet_gear(kind):                        # 自己的窩（別的動物看不到）
            x, k = PET_BEDS[kind]
            out[BED_NAME[kind]] = shopcat.Spot(x, fy(k), PM * k, "floor", d=1, k=k, bed=True)
        return out

    def pet_claimed(self, me):
        """座位區裡其他動物（含店貓）待著或正要去的位置"""
        out = set()
        if me is not self.cat:
            out |= self.cat.claims()
        for _k, pet in self.floor_pets():
            if pet is not me:
                out |= pet.claims()
        return out

    def step_pets(self, dt):
        for kind, pet in self.pets.items():
            if self.pet_owned(kind):
                pet.update(dt, self)
            elif kind != "bird" and pet.fetch:
                pet._end_fetch()
            elif kind != "bird" and pet.state != "start":      # 收起來了：下次養從頭找位置
                pet.state, pet.spot, pet.pet_since = "start", None, None

    def _pets_here(self):
        if not self.counter_view:
            return []
        if self.seat_view:
            return [pet for _k, pet in self.floor_pets()]
        return [self.pets["bird"]] if self.pet_owned("bird") else []

    def pets_moving(self):
        return any(p.moving() for p in self._pets_here())

    def pets_walking(self):
        return any(p.walking() for p in self._pets_here())

    # 畫
    def swing_x(self, W):
        return W + SWING_X

    def paint_counter_bird(self, p, W, preview=False):
        """櫃檯畫面：看板右邊的鳥鞦韆與鳥（佈置預覽畫一隻站著的）"""
        if not self.pet_owned("bird"):
            return
        b = self.pets["bird"]
        kind = self.pet_look("bird")
        x = self.swing_x(W)
        angle = 0.0 if preview else b.angle
        style = self.pet_gear("bird")
        paint_swing(p, x, -140, SWING_PIVOT, SWING_BAR, BIRD_S, angle, "back", style)
        hw = SWING_HALF * BIRD_S
        u = 0.0 if preview else b.u
        r = math.radians(angle)
        dx, dy = u * hw * 0.8, SWING_BAR - SWING_PIVOT
        fx = x + dx * math.cos(r) - dy * math.sin(r)
        fy_ = SWING_PIVOT + dx * math.sin(r) + dy * math.cos(r) - 2.0
        if preview:
            paint_bird(p, fx, fy_, BIRD_S, 1, "perch", 0.0, kind, collar=self.pet_collar("bird"))
        else:
            paint_bird(p, fx, fy_, BIRD_S, b.d, b.pose, b.t, kind, b.lift, angle, self.pet_collar("bird"))
        paint_swing(p, x, -140, SWING_PIVOT, SWING_BAR, BIRD_S, angle, "front", style)
        say = None if preview else b.saying()
        if say:                                                             # 跟櫃檯的客人打招呼
            paint_say(p, fx - 8, fy_ - 0.13 * BIRD_S, say[0], say[1])

    def seat_pet_extras(self, preview=False):
        """座位區要照深度插在桌椅之間畫的動物：[(深度 k, 畫的函式)]；預覽畫坐著的樣子"""
        from .seating import fy, PM
        from .cat import SEAT_SPOTS
        out = []
        if preview:                                                         # 有窩：睡在窩裡；沒有：坐在前面
            for kind, spot, d in (("dog", "front_r", -1), ("rabbit", "front_l", 1)):
                if self.pet_owned(kind):
                    if self.pet_gear(kind):
                        out.append((PET_BEDS[kind][1], lambda q, kind=kind: self.paint_bed_with_pet(q, kind, None, True)))
                        continue
                    x, k, _ = SEAT_SPOTS[spot]
                    coat, col = self.pet_look(kind), self.pet_collar(kind)
                    fn = paint_dog if kind == "dog" else paint_rabbit
                    out.append((k, lambda q, fn=fn, x=x, k=k, d=d, coat=coat, col=col:
                                fn(q, x, fy(k), PM * k, d, "sit", 0.0, coat, collar=col)))
            return out
        for kind, pet in self.floor_pets():
            inside = self.pet_in_bed(kind, pet)
            if self.pet_gear(kind):                                         # 窩（在裡面的話連動物一起畫：後面→動物→前面）
                out.append((PET_BEDS[kind][1], lambda q, kind=kind, pet=pet, inside=inside:
                            self.paint_bed_with_pet(q, kind, pet if inside else None)))
            if pet.visible_in("seating") and not inside:
                out.append((pet.k, lambda q, kind=kind, pet=pet: self.paint_floor_pet(q, kind, pet)))
            b = getattr(pet, "ball", None)
            if b and b["where"] != "mouth":
                out.append((b["k"], lambda q, b=b, pet=pet: self.paint_loose_ball(q, pet, b)))
        return out

    def paint_loose_ball(self, p, pet, b):
        """不在嘴裡的球：空中（畫影子在地上）或地上（剛落地彈兩下）"""
        floor, _s = self.cat_floor(b["k"])
        y = b["y"]
        fe = pet.fetch
        if b["where"] == "floor" and fe and fe["phase"] == "run":
            u = fe["t"]
            y -= BOUNCE_H * b["s"] * abs(math.sin(u * math.pi / BOUNCE_T)) * max(0.0, 1.0 - u / (2.4 * BOUNCE_T))
        paint_ball(p, b["x"], y, b["s"], floor)

    def paint_bed_with_pet(self, p, kind, pet, preview=False):
        from .seating import fy, PM
        gear = self.pet_gear(kind)
        x, k = PET_BEDS[kind]
        s = PM * k
        bx = x + (DOG_BED_DX * s if kind == "dog" else 0.0)
        paint_pet_bed(p, gear, bx, fy(k), s, "back")
        lift = BED_LIFT.get(gear, 0.0)
        coat, col = self.pet_look(kind), self.pet_collar(kind)
        fn = paint_dog if kind == "dog" else paint_rabbit
        if preview:
            fn(p, x, fy(k) - lift * s, s, 1, "sleep", 0.0, coat, collar=col)
        elif pet is not None:
            if kind == "dog":
                paint_dog(p, pet.x, pet.y - lift * pet.s, pet.s, pet.d, pet.pose, pet.t, coat, pet.alpha, pet.phase, False, col)
            else:
                paint_rabbit(p, pet.x, pet.y - lift * pet.s, pet.s, pet.d, pet.pose, pet.t, coat, pet.alpha, pet.phase, col)
        paint_pet_bed(p, gear, bx, fy(k), s, "front")

    def paint_floor_pet(self, p, kind, pet):
        coat = self.pet_look(kind)
        if kind == "dog":
            fe = pet.fetch
            dip = 0.0
            if fe and fe["phase"] == "grab":                                # 低頭咬球：身體往前傾一下
                dip = math.sin(min(1.0, fe["t"] / 0.4) * math.pi) * GRAB_DIP
            p.save()
            if dip:
                p.translate(pet.x + pet.d * 0.2 * pet.s, pet.y)
                p.rotate(pet.d * dip)
                p.translate(-(pet.x + pet.d * 0.2 * pet.s), -pet.y)
            wag = "pet" if self.petted_calm(pet) else (pet.pet_since is not None or fe is not None)
            paint_dog(p, pet.x, pet.y, pet.s, pet.d, pet.pose, pet.t, coat, pet.alpha, pet.phase, wag, self.pet_collar("dog"))
            b = pet.ball
            if b and b["where"] == "mouth":                                 # 叼著球
                mx, my = (0.4, 0.42) if pet.pose in ("walk", "stand") else (0.27, 0.45)
                paint_ball(p, pet.x + pet.d * mx * pet.s, pet.y - (my - 0.04) * pet.s, pet.s)
            p.restore()
            self.paint_guest_reach(p, kind, pet)
            if pet.pet_since is not None:
                paint_hearts(p, pet.x, pet.y - 0.25 * pet.s, pet.s, pet.pet_since, pet.t)
        else:
            pose = pet.pose
            if pose == "beg" and not self.petted_calm(pet):                 # 吃零食：眼睛張開
                pose = "beg_eat"
            paint_rabbit(p, pet.x, pet.y, pet.s, pet.d, pose, pet.t, coat, pet.alpha, pet.phase, self.pet_collar("rabbit"))
            self.paint_guest_reach(p, kind, pet)
            if pet.pet_since is not None:
                paint_hearts(p, pet.x, pet.y + 0.15 * pet.s, pet.s * 0.8, pet.pet_since, pet.t)
