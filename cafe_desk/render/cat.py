"""店貓（A3）的畫法：貓（坐、睡、走、站、理毛、跳）、毛色、項圈、貓窩、貓跳台。

座標用公尺：(x, y) 是貓腳下地面的中心點，s 是每公尺幾像素，d 是面向（1 右、−1 左），往上是負的 y。
真實比例：坐著的頭頂約 0.39 m（含耳朵），走路時身長約 0.45 m。

畫法：每個姿勢把身體、頭、近側的腳組成一個外框（`_add` 統一子路徑方向，WindingFill 重疊處不會挖洞），
先描粗外框線再填色（重疊部位的內線被蓋掉），在外框裡 clip 畫斑紋、胸口白毛、白襪、三花色塊，
再疊一層上亮下暗的光影；遠側的腳先畫、暗一點；尾巴是沿著曲線漸細的實心帶子（`_taper`）。"""
import math
from collections import OrderedDict

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QPainterPath, QPainterPathStroker, QPen, QColor, QLinearGradient, QRadialGradient, QBrush, QTransform, QPolygonF,
                           QImage, QPainter)

from ..gfx import C, mix

# 毛色：base 主色、dark 斑紋（None＝沒有斑紋）、belly 胸口與口鼻（None＝跟主色一樣）、paws 白襪、patches 三花的色塊
# （坐姿的位置；走路、睡覺另有 patches_walk／patches_sleep）、eye 眼睛、sheen 背上的光澤（黑貓偏藍）
COATS = {
    "cat_orange": dict(base="#e0974e", dark="#b8692e", belly="#f6e8d2", paws=False, patches=(), eye="#b4c44c", sheen="#fff2dc"),
    "cat_black": dict(base="#2a2a2e", dark=None, belly=None, paws=False, patches=(), eye="#e8c040", sheen="#8a94b0"),
    "cat_grey": dict(base="#9c9ca2", dark="#5a5a62", belly="#ebe8e2", paws=False, patches=(), eye="#78b4cc", sheen="#ffffff"),
    "cat_calico": dict(base="#f4ede2", dark=None, belly=None, paws=False,
                       patches=(("#d8873a", (-0.10, -0.16, 0.09)), ("#2e2a28", (0.02, -0.10, 0.07)),
                                ("#d8873a", (0.05, -0.33, 0.045)), ("#2e2a28", (0.00, -0.31, 0.035)),
                                ("#2e2a28", (-0.17, -0.12, 0.06)), ("#d8873a", (0.13, -0.17, 0.06))), eye="#c8a040",
                       sheen="#ffffff",
                       patches_walk=(("#d8873a", (-0.07, -0.225, 0.07)), ("#2e2a28", (-0.17, -0.21, 0.045)),
                                     ("#d8873a", (0.2, -0.3, 0.045)), ("#2e2a28", (0.24, -0.31, 0.03)),
                                     ("#2e2a28", (0.04, -0.245, 0.035)), ("#d8873a", (0.13, -0.2, 0.04))),
                       patches_sleep=(("#d8873a", (-0.07, -0.13, 0.065)), ("#2e2a28", (0.03, -0.13, 0.045)),
                                      ("#d8873a", (0.11, -0.12, 0.035)), ("#2e2a28", (0.15, -0.11, 0.022)),
                                      ("#2e2a28", (-0.15, -0.07, 0.04)))),
    "cat_tuxedo": dict(base="#222226", dark=None, belly="#f4f2ee", paws=True, patches=(), eye="#8cc060", sheen="#8a94b0"),
}
SIZES = {"size_normal": 1.0, "size_small": 0.8, "size_big": 1.2}     # 體型：畫的時候放大縮小（位置、步伐跟著）
COLLARS = {"collar_none": None, "collar_bell": ("#c83a3a", "bell"), "collar_blue": ("#3a5a9a", "tag"),
           "collar_bandana": ("#b84a3a", "bandana"), "collar_bow": ("#e86a9a", "bow")}
NOSE = "#d88a8a"
INNER_EAR = "#e8a8a0"
WHITE = "#f4f2ee"


def _coat(key):
    return COATS.get(key, COATS["cat_orange"])


def _is_dark(look):
    return QColor(look["base"]).lightness() < 110


def _line_col(look, a=170):
    """外框線：比主色深；黑貓用偏亮一點的灰，不然在深色背景上看不出輪廓"""
    return C(mix(look["base"], "#000000", 0.45) if not _is_dark(look) else "#0e0e12", a)


# ───────────── 路徑小工具 ─────────────
def _area(path):
    """有號面積（只看正負，判斷方向）：先放大 1000 倍再攤平——公尺尺度的小曲線直接攤平只剩頭尾兩點，面積會變 0"""
    poly = path.toFillPolygon(QTransform.fromScale(1000, 1000))
    a = 0.0
    for i in range(poly.size()):
        p0, p1 = poly.at(i), poly.at((i + 1) % poly.size())
        a += p0.x() * p1.y() - p1.x() * p0.y()
    return a


def _add(path, piece):
    """把 piece 加進外框：方向統一跟 addEllipse 一樣（WindingFill 下方向相反的重疊會變成洞）"""
    path.addPath(piece if _area(piece) >= 0 else piece.toReversed())


def _ellipse(path, cx, cy, rx, ry):
    path.addEllipse(QPointF(cx, cy), rx, ry)


def _poly(points):
    q = QPainterPath()
    q.addPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
    q.closeSubpath()
    return q


def _curve(points):
    """一串點：(起點, 控制點, 終點, 控制點, 終點…) 的二次曲線"""
    path = QPainterPath()
    path.moveTo(*points[0])
    for i in range(1, len(points) - 1, 2):
        path.quadTo(QPointF(*points[i]), QPointF(*points[i + 1]))
    return path


def _taper(path, w0, w1, n=28, bulge=0.0):
    """沿著 path 由 w0 漸細到 w1 的實心帶子，兩端圓頭（尾巴）；bulge：中段蓬鬆一點"""
    left, right = [], []
    for i in range(n + 1):
        t = i / n
        pt = path.pointAtPercent(t)
        ang = math.radians(path.angleAtPercent(t))
        w = (w0 + (w1 - w0) * t) / 2 * (1 + bulge * math.sin(math.pi * t))
        nx, ny = math.sin(ang) * w, math.cos(ang) * w
        left.append((pt.x() + nx, pt.y() + ny))
        right.append((pt.x() - nx, pt.y() - ny))
    out = QPainterPath()
    out.setFillRule(Qt.WindingFill)
    _add(out, _poly(left + right[::-1]))
    a, b = path.pointAtPercent(0), path.pointAtPercent(1)
    _ellipse(out, a.x(), a.y(), w0 / 2, w0 / 2)
    _ellipse(out, b.x(), b.y(), w1 / 2, w1 / 2)
    return out


def _limb(path, pts, w0, w1):
    """一串關節點連成的腳（髖→膝→踝→腳掌），寬度由 w0 漸細到 w1；關節處補圓"""
    n = len(pts) - 1
    for i in range(n):
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        wa = (w0 + (w1 - w0) * i / n) / 2
        wb = (w0 + (w1 - w0) * (i + 1) / n) / 2
        L = math.hypot(x1 - x0, y1 - y0) or 1e-6
        nx, ny = -(y1 - y0) / L, (x1 - x0) / L
        _add(path, _poly([(x0 + nx * wa, y0 + ny * wa), (x1 + nx * wb, y1 + ny * wb),
                          (x1 - nx * wb, y1 - ny * wb), (x0 - nx * wa, y0 - ny * wa)]))
        _ellipse(path, x1, y1, wb, wb)
    _ellipse(path, pts[0][0], pts[0][1], w0 / 2, w0 / 2)


def _crease(p, look, path, w=0.006, a=110):
    """毛的摺線、大腿的輪廓這種內部線條"""
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(C(mix(look["base"], "#000000", 0.35) if not _is_dark(look) else "#0a0a0e", a), w,
                  Qt.SolidLine, Qt.RoundCap))
    p.drawPath(path)
    p.setPen(Qt.NoPen)


def _shade(p, path, look):
    """光影：背上一抹亮、肚子底下暗（在外框裡 clip 好了才呼叫）"""
    r = path.boundingRect()
    g = QLinearGradient(0, r.top(), 0, r.bottom())
    g.setColorAt(0.0, C(look["sheen"], 70 if _is_dark(look) else 60))
    g.setColorAt(0.35, C(look["sheen"], 0))
    g.setColorAt(0.7, C("#000000", 0))
    g.setColorAt(1.0, C("#000000", 70))
    p.fillPath(path, QBrush(g))


def _paint_fill(p, path, look, extra=None, outline=True):
    """填主色、三花色塊、斑紋與白毛（extra）、光影，外框線先描（重疊的部位先合成一個外框）"""
    if outline:
        p.strokePath(path, QPen(_line_col(look), 0.012, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.fillPath(path, C(look["base"]))
    p.save()
    p.setClipPath(path, Qt.IntersectClip)
    p.setPen(Qt.NoPen)
    for col, (cx, cy, r) in look["patches"]:
        p.setBrush(C(col))
        p.drawEllipse(QPointF(cx, cy), r * 1.3, r)
    if extra:
        extra(p)
    _shade(p, path, look)
    p.restore()


def _stripes(p, look, lines, w=0.016):
    """虎斑：一條條兩頭尖的弧線（每條畫兩次：粗淡＋細深，邊緣比較柔）"""
    if not look["dark"]:
        return
    p.setBrush(Qt.NoBrush)
    for pts in lines:
        path = _curve(pts)
        p.setPen(QPen(C(look["dark"], 90), w * 1.5, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(path)
        p.setPen(QPen(C(look["dark"], 200), w, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(path)
    p.setPen(Qt.NoPen)


def _ear(cx0, cx1, tip, base_y, round_k=0.22):
    """耳朵：底邊兩點＋耳尖，耳尖圓一點"""
    tx, ty = tip
    path = QPainterPath()
    path.moveTo(cx0, base_y)
    path.lineTo(tx + (cx0 - tx) * round_k, ty + (base_y - ty) * round_k)
    path.quadTo(QPointF(tx, ty), QPointF(tx + (cx1 - tx) * round_k, ty + (base_y - ty) * round_k))
    path.quadTo(QPointF((tx + cx1) / 2 + 0.002, (ty + base_y) / 2), QPointF(cx1, base_y))
    path.closeSubpath()
    return path


def _head(look, hx, hy, r, tilt=0.0, asleep=False, t=0.0):
    """頭（側面偏 3/4，朝右）：(輪廓 path, 畫五官的函式)。asleep：閉眼（睡覺、理毛）；不然每幾秒眨一次眼"""
    path = QPainterPath()
    path.setFillRule(Qt.WindingFill)
    _ellipse(path, hx, hy, r * 1.0, r * 0.92)                                # 頭頂
    _ellipse(path, hx - r * 0.12, hy + r * 0.32, r * 0.92, r * 0.62)         # 兩頰蓬蓬的毛
    _ellipse(path, hx + r * 0.7, hy + r * 0.3, r * 0.44, r * 0.34)           # 口鼻
    _ellipse(path, hx + r * 0.5, hy + r * 0.58, r * 0.3, r * 0.2)            # 下巴
    far_ear = _ear(hx - r * 0.62, hx + r * 0.02, (hx - r * 0.42, hy - r * 1.55), hy - r * 0.42)
    near_ear = _ear(hx + r * 0.0, hx + r * 0.8, (hx + r * 0.5, hy - r * 1.58), hy - r * 0.5)
    _add(path, far_ear)
    _add(path, near_ear)
    tr = QTransform().translate(hx, hy).rotate(tilt).translate(-hx, -hy) if tilt else None
    if tr:
        path = tr.map(path)
    blink = not asleep and (t + 2.1) % 5.3 < 0.13

    def features(p):
        p.save()
        if tr:
            p.setTransform(tr, True)
        p.setPen(Qt.NoPen)
        dark = _is_dark(look)
        # 耳朵裡：近的粉紅漸層＋幾撮白毛；遠的只露出一點暗色
        p.fillPath(_ear(hx - r * 0.5, hx - r * 0.12, (hx - r * 0.4, hy - r * 1.32), hy - r * 0.5, 0.3),
                   C(mix(look["base"], "#000000", 0.35), 160))
        inner = _ear(hx + r * 0.16, hx + r * 0.66, (hx + r * 0.5, hy - r * 1.36), hy - r * 0.56, 0.3)
        g = QLinearGradient(0, hy - r * 1.36, 0, hy - r * 0.56)
        g.setColorAt(0, C(INNER_EAR, 150))
        g.setColorAt(1, C(mix(INNER_EAR, "#c06868", 0.3), 230))
        p.fillPath(inner, QBrush(g))
        p.setPen(QPen(C("#ffffff", 150 if not dark else 110), r * 0.035, Qt.SolidLine, Qt.RoundCap))
        for k in (0.0, 1.0):
            p.drawLine(QPointF(hx + r * (0.28 + 0.14 * k), hy - r * 0.6), QPointF(hx + r * (0.36 + 0.12 * k), hy - r * 1.0))
        p.setPen(Qt.NoPen)
        # 口鼻與胸口的淺色毛（虎斑、灰貓、賓士貓）；黑貓口鼻微微亮一點
        if look["belly"]:
            p.setBrush(C(look["belly"]))
            mz = QPainterPath()
            mz.setFillRule(Qt.WindingFill)
            _ellipse(mz, hx + r * 0.74, hy + r * 0.36, r * 0.42, r * 0.3)
            _ellipse(mz, hx + r * 0.5, hy + r * 0.6, r * 0.32, r * 0.2)
            p.drawPath(mz)
        elif dark:
            p.setBrush(C("#ffffff", 22))
            p.drawEllipse(QPointF(hx + r * 0.74, hy + r * 0.32), r * 0.38, r * 0.26)
        if look["dark"]:                                                    # 額頭的 M 字虎斑、臉頰兩道
            p.setPen(QPen(C(look["dark"], 210), r * 0.09, Qt.SolidLine, Qt.RoundCap))
            for i, (x0, l) in enumerate(((-0.2, 0.32), (0.05, 0.42), (0.28, 0.3))):
                p.drawLine(QPointF(hx + r * x0, hy - r * 0.84), QPointF(hx + r * (x0 + 0.04), hy - r * (0.84 - l)))
            p.setPen(QPen(C(look["dark"], 180), r * 0.08, Qt.SolidLine, Qt.RoundCap))
            p.drawPath(_curve([(hx - r * 0.55, hy + r * 0.12), (hx - r * 0.2, hy + r * 0.05), (hx + r * 0.12, hy + r * 0.2)]))
            p.drawPath(_curve([(hx - r * 0.6, hy + r * 0.38), (hx - r * 0.3, hy + r * 0.3), (hx - r * 0.02, hy + r * 0.42)]))
            p.setPen(Qt.NoPen)
        # 眼睛：杏仁形、虹膜漸層、直立的瞳孔、上眼瞼深色線、亮點
        ex, ey, ew, eh = hx + r * 0.46, hy - r * 0.06, r * 0.27, r * 0.22
        if asleep or blink:
            p.setPen(QPen(C("#1a1210" if not dark else "#000000", 220), r * 0.08, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawPath(_curve([(ex - ew, ey - eh * 0.1), (ex, ey + eh * 0.9), (ex + ew, ey - eh * 0.3)]))
            p.setPen(Qt.NoPen)
        else:
            eye = QPainterPath()
            eye.moveTo(ex - ew, ey + eh * 0.05)
            eye.quadTo(QPointF(ex - ew * 0.1, ey - eh * 1.25), QPointF(ex + ew, ey - eh * 0.3))
            eye.quadTo(QPointF(ex + ew * 0.2, ey + eh * 1.3), QPointF(ex - ew, ey + eh * 0.05))
            ig = QRadialGradient(QPointF(ex + ew * 0.1, ey + eh * 0.1), ew * 1.1)
            ig.setColorAt(0, C(mix(look["eye"], "#ffffff", 0.35)))
            ig.setColorAt(0.7, C(look["eye"]))
            ig.setColorAt(1, C(mix(look["eye"], "#000000", 0.35)))
            p.fillPath(eye, QBrush(ig))
            p.save()
            p.setClipPath(eye, Qt.IntersectClip)
            p.setBrush(C("#120c0a"))
            p.drawEllipse(QPointF(ex + ew * 0.12, ey - eh * 0.05), ew * 0.26, eh * 0.95)
            p.fillRect(QRectF(ex - ew, ey - eh * 1.3, ew * 2, eh * 0.55), C("#000000", 60))   # 上眼瞼的陰影
            p.restore()
            p.setPen(QPen(C("#120c0a", 230), r * 0.055, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawPath(_curve([(ex - ew * 1.05, ey + eh * 0.08), (ex - ew * 0.1, ey - eh * 1.25), (ex + ew * 1.05, ey - eh * 0.32)]))
            p.setPen(Qt.NoPen)
            p.setBrush(C("#ffffff", 235))
            p.drawEllipse(QPointF(ex + ew * 0.32, ey - eh * 0.35), r * 0.045, r * 0.045)
        # 鼻子、鼻樑、嘴
        nx, ny = hx + r * 1.08, hy + r * 0.14
        nose = _poly([(nx - r * 0.13, ny - r * 0.05), (nx + r * 0.05, ny - r * 0.07), (nx - r * 0.02, ny + r * 0.08)])
        p.strokePath(nose, QPen(C(NOSE), r * 0.05, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.fillPath(nose, C(NOSE))
        p.setBrush(C("#ffffff", 120))
        p.drawEllipse(QPointF(nx - r * 0.05, ny - r * 0.04), r * 0.03, r * 0.015)
        mouth = _curve([(nx - r * 0.03, ny + r * 0.08), (nx - r * 0.02, ny + r * 0.22), (nx - r * 0.16, ny + r * 0.26)])
        p.setPen(QPen(C("#3a2420" if not dark else "#000000", 170), r * 0.04, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawPath(mouth)
        # 鬍鬚墊的小點、鬍鬚（細、往前下彎）、眉毛上的兩根長毛
        p.setPen(Qt.NoPen)
        p.setBrush(C(mix(look["base"], "#000000", 0.4) if not look["belly"] else "#b8a898", 150))
        for i in range(3):
            p.drawEllipse(QPointF(hx + r * (0.72 + i * 0.1), hy + r * (0.3 + (i % 2) * 0.08)), r * 0.025, r * 0.025)
        wc = C("#ffffff" if dark else "#f8f4ee", 200) if dark or look["belly"] else C("#3a2a20", 120)
        p.setPen(QPen(wc, r * 0.022, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        for k, dy in enumerate((-0.06, 0.06, 0.18)):
            x0, y0 = hx + r * 0.85, hy + r * (0.34 + dy * 0.5)
            p.drawPath(_curve([(x0, y0), (x0 + r * 0.45, y0 + r * (dy - 0.06)), (x0 + r * 0.95, y0 + r * (dy * 2.2 + 0.08))]))
        p.drawPath(_curve([(hx + r * 0.42, hy - r * 0.35), (hx + r * 0.6, hy - r * 0.62), (hx + r * 0.88, hy - r * 0.7)]))
        p.restore()
    return path, features


def _neck(body, head):
    """項圈畫得到的範圍：身體往內縮一個外框線寬（兩端收在輪廓線底下）、減掉頭（上緣塞在下巴的毛底下）"""
    st = QPainterPathStroker()
    st.setWidth(0.016)
    return body.subtracted(st.createStroke(body)).subtracted(head)


def _collar(p, collar, back, front, neck, t, sag=0.016):
    """項圈繞在脖子上：從後頸 back 斜斜往下到喉嚨 front（中間往下垂一點），
    只畫在脖子 neck（身體減掉頭）裡面——兩端在輪廓收掉、上緣塞在下巴的毛底下，看起來是圍一圈；吊飾掛在喉嚨前"""
    if not collar:
        return
    col, kind = collar
    (x0, y0), (x1, y1) = back, front
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2 + sag
    ext = 0.06                                                              # 兩端往外延伸，交給 neck 裁掉
    dx, dy = x1 - x0, y1 - y0
    n = math.hypot(dx, dy) or 1.0
    ux, uy = dx / n, dy / n
    band = _curve([(x0 - ux * ext, y0 - uy * ext), (mx, my), (x1 + ux * ext, y1 + uy * ext)])
    p.save()
    p.setClipPath(neck, Qt.IntersectClip)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(C(mix(col, "#000000", 0.45)), 0.024, Qt.SolidLine, Qt.FlatCap))
    p.drawPath(band)
    g = QLinearGradient(QPointF(x0, y0), QPointF(x1, y1))                  # 繞到後面的那一頭暗一點
    g.setColorAt(0, C(mix(col, "#000000", 0.35)))
    g.setColorAt(0.45, C(col))
    g.setColorAt(1, C(col))
    p.setPen(QPen(QBrush(g), 0.017, Qt.SolidLine, Qt.FlatCap))
    p.drawPath(band)
    p.setPen(QPen(C("#ffffff", 70), 0.004, Qt.SolidLine, Qt.FlatCap))
    p.translate(-uy * 0.004, ux * 0.004 - 0.008)
    p.drawPath(band)
    p.restore()
    p.setPen(Qt.NoPen)
    x, y, w = x1 - ux * 0.035, y1 - uy * 0.035 + sag * 0.3, 0.07         # 吊飾、領巾的位置：喉嚨前面一點
    bx, by = x1 - ux * 0.012, y1 - uy * 0.012 + 0.008
    _charm(p, col, kind, bx, by, x, y, w, t)


def _charm(p, col, kind, bx, by, x, y, w, t):
    """項圈的吊飾：鈴鐺、名牌掛在 (bx, by)，領巾以 (x, y) 為上緣中間、寬 w，蝴蝶結結在 (bx, by)（店貓的尺寸）"""
    p.setPen(Qt.NoPen)
    if kind == "bell":
        sw = 0.002 * math.sin(t * 6)
        g = QRadialGradient(QPointF(bx - 0.004 + sw, by + 0.002), 0.014)
        g.setColorAt(0, C("#fff2b0"))
        g.setColorAt(0.5, C("#e8c25a"))
        g.setColorAt(1, C("#a07a20"))
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(bx + sw, by + 0.007), 0.012, 0.012)
        p.setPen(QPen(C("#6a4a10", 200), 0.003, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(bx + sw - 0.009, by + 0.007), QPointF(bx + sw + 0.009, by + 0.007))
        p.setPen(Qt.NoPen)
        p.setBrush(C("#4a3008"))
        p.drawEllipse(QPointF(bx + sw, by + 0.013), 0.0025, 0.0025)
    elif kind == "tag":
        p.setBrush(C("#9a9aa0"))
        p.drawEllipse(QPointF(bx, by + 0.01), 0.011, 0.013)
        p.setBrush(C("#e4e4e8"))
        p.drawEllipse(QPointF(bx - 0.002, by + 0.009), 0.008, 0.01)
    elif kind == "bandana":
        tri = QPainterPath()
        tri.moveTo(x - w * 0.4, y - 0.008)
        tri.quadTo(QPointF(x + w * 0.1, y + 0.012), QPointF(x + w * 0.55, y + 0.002))
        tri.quadTo(QPointF(x + w * 0.42, y + 0.04), QPointF(x + w * 0.22, y + 0.068))
        tri.quadTo(QPointF(x - w * 0.05, y + 0.03), QPointF(x - w * 0.4, y - 0.008))
        p.strokePath(tri, QPen(C(mix(col, "#000000", 0.35)), 0.006, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.fillPath(tri, C(col))
        p.save()
        p.setClipPath(tri, Qt.IntersectClip)
        p.setPen(QPen(C("#ffffff", 110), 0.004))
        for i in range(-3, 5):                                              # 格紋
            p.drawLine(QPointF(x + w * (i * 0.16), y - 0.01), QPointF(x + w * (i * 0.16 + 0.25), y + 0.08))
            p.drawLine(QPointF(x - w * 0.5, y + 0.004 + i * 0.012), QPointF(x + w * 0.6, y + 0.012 + i * 0.012))
        p.restore()
        p.setPen(Qt.NoPen)
    elif kind == "bow":
        for dx in (-1, 1):
            wing = QPainterPath()
            wing.moveTo(bx, by)
            wing.cubicTo(QPointF(bx + dx * 0.02, by - 0.026), QPointF(bx + dx * 0.04, by - 0.012), QPointF(bx + dx * 0.034, by + 0.004))
            wing.cubicTo(QPointF(bx + dx * 0.036, by + 0.02), QPointF(bx + dx * 0.016, by + 0.022), QPointF(bx, by))
            p.strokePath(wing, QPen(C(mix(col, "#000000", 0.35)), 0.005, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.fillPath(wing, C(col))
            p.setPen(QPen(C("#ffffff", 90), 0.003, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(bx + dx * 0.012, by - 0.008), QPointF(bx + dx * 0.026, by - 0.012))
            p.setPen(Qt.NoPen)
        p.setBrush(C(mix(col, "#000000", 0.25)))
        p.drawEllipse(QPointF(bx, by), 0.009, 0.009)


# 走路、站、跳每格都在動（60 fps），直接畫在 4K 要十幾 ms（外框描邊最貴）：依步伐分成 PHASE_STEPS 格畫成圖快取起來重複貼。
# 解析度分級 SPRITE_K（座位區走前走後大小會變：每級往大的畫、貼的時候縮小一點）。
# 坐、睡、理毛也每格在動（尾巴、呼吸、前腳），4K 直接畫要 14 ms：把一個循環分成 IDLE_LOOP 的格數快取。
SPRITE_POSES = ("walk", "stand", "jump", "sit", "sleep", "groom", "pet")
IDLE_LOOP = {"sit": (1.3, 48), "pet": (1.3, 48), "groom": (1.4, 64), "sleep": (1.6, 32)}   # (每秒幾弧度, 一圈幾格)
PHASE_STEPS = 32
SPRITE_K = 1.25
SPRITE_MAX = 112
SPRITE_MIN_K = 60.0                 # 每公尺不到這麼多裝置像素（很小）就直接畫
SPRITE_BOX = {"walk": (-0.33, -0.49, 0.68, 0.53), "jump": (-0.42, -0.56, 0.84, 0.68), "idle": (-0.36, -0.56, 0.74, 0.62)}   # (x0, y0, 寬, 高) 公尺
_sprites = OrderedDict()


def paint_cat(p, x, y, s, d, pose, t, coat="cat_orange", collar="collar_none", alpha=1.0, phase=0.0, tilt=0.0):
    """pose：sit 坐著、sleep 蜷著睡、walk 走路（phase 是步伐）、stand 站著（起身、坐下之間）、groom 理毛、jump 跳（tilt 身體角度）、
    pet 坐著被摸（抬頭往手上頂、閉眼）"""
    if alpha <= 0.01 or s <= 0:
        return
    if pose in SPRITE_POSES:
        dev = p.device()
        k = s * abs(p.worldTransform().m11()) * (dev.devicePixelRatioF() if dev is not None else 1.0)
        if k >= SPRITE_MIN_K:
            _paint_sprite(p, x, y, s, d, pose, t, coat, collar, alpha, phase, tilt, k)
            return
    _paint_cat(p, x, y, s, d, pose, t, coat, collar, alpha, phase, tilt)


def _paint_sprite(p, x, y, s, d, pose, t, coat, collar, alpha, phase, tilt, k):
    kq = SPRITE_K ** math.ceil(math.log(k, SPRITE_K) - 1e-9)
    blink = (t + 2.1) % 5.3 < 0.13
    ph = round(phase % (2 * math.pi) / (2 * math.pi) * PHASE_STEPS) % PHASE_STEPS if pose == "walk" else 0
    tq = round(tilt / 4) * 4 if pose == "jump" else 0
    t0 = 0.0
    if pose in IDLE_LOOP:
        rate, steps = IDLE_LOOP[pose]
        ph = int(t * rate / (2 * math.pi) * steps) % steps
        t0 = ph / steps * 2 * math.pi / rate
        blink = blink and pose == "sit"                                     # 其他幾種閉著眼睛
    key = (pose, ph, tq, coat, collar, blink, round(kq, 3))
    x0, y0, w, h = SPRITE_BOX["jump" if pose == "jump" else "idle" if pose in IDLE_LOOP else "walk"]
    img = _sprites.get(key)
    if img is None:
        img = QImage(int(math.ceil(w * kq)) + 2, int(math.ceil(h * kq)) + 2, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        q = QPainter(img)
        q.setRenderHint(QPainter.Antialiasing)
        q.translate(-x0 * kq, -y0 * kq)
        _paint_cat(q, 0.0, 0.0, kq, 1, pose, t0, coat, collar, 1.0, ph / PHASE_STEPS * 2 * math.pi, tq, 3.2 if blink else 0.0)
        q.end()
        _sprites[key] = img
        while len(_sprites) > SPRITE_MAX:
            _sprites.popitem(last=False)
    else:
        _sprites.move_to_end(key)
    p.save()
    p.setOpacity(p.opacity() * alpha)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.translate(x, y)
    p.scale(d * s / kq, s / kq)
    p.drawImage(QPointF(x0 * kq, y0 * kq), img)
    p.restore()


def _paint_cat(p, x, y, s, d, pose, t, coat="cat_orange", collar="collar_none", alpha=1.0, phase=0.0, tilt=0.0, eye_t=None):
    """eye_t：眨眼用的時間（快取的圖自己決定要不要眨眼；不給就跟 t 一樣）"""
    eye_t = t if eye_t is None else eye_t
    look = _coat(coat)
    col = COLLARS.get(collar)
    p.save()
    p.setPen(Qt.NoPen)
    p.setOpacity(p.opacity() * alpha)
    p.translate(x, y)
    p.scale(s * d, s)
    if pose != "jump":                                                      # 腳下柔和的影子
        rx = 0.22 if pose in ("walk", "stand", "sleep") else 0.17
        p.save()
        p.scale(1, 0.11)
        g = QRadialGradient(QPointF(0.0, 0.0), rx)
        g.setColorAt(0, C("#000000", 80))
        g.setColorAt(0.6, C("#000000", 40))
        g.setColorAt(1, C("#000000", 0))
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(0, 0), rx, rx)
        p.restore()
    if pose in ("sit", "groom", "pet"):
        _sit(p, look, col, t, pose == "groom", pose == "pet", eye_t)
    elif pose == "sleep":
        _sleep(p, look, col, t)
    else:
        if pose == "jump":
            p.rotate(tilt)
        _walk(p, look, col, eye_t, 0.0 if pose == "stand" else phase, pose == "jump", pose == "stand")
    p.restore()


def _far(look):
    """遠側的腳：暗一點、沒有三花色塊"""
    return dict(look, base=mix(look["base"], "#000000", 0.2), patches=(), dark=None)


def _tail(p, look, center, w0, w1, bulge=0.12):
    """尾巴：漸細的實心帶子；虎斑的尾巴有一圈圈的環，尾巴尖顏色深一點"""
    shape = _taper(center, w0, w1, bulge=bulge)

    def extra(q):
        if look["dark"]:
            pen = QPen(C(look["dark"], 210), w0 * 1.6, Qt.CustomDashLine, Qt.FlatCap)
            pen.setDashPattern([0.45, 0.65])
            q.setPen(pen)
            q.setBrush(Qt.NoBrush)
            q.drawPath(center)
            q.setPen(Qt.NoPen)
            e = center.pointAtPercent(1.0)
            q.setBrush(C(look["dark"], 230))
            q.drawEllipse(e, w1 * 0.9, w1 * 0.9)
    _paint_fill(p, shape, look, extra)
    return shape


def _toes(p, look, x, y, d=1):
    """腳掌前緣的兩道趾縫"""
    p.setPen(QPen(C(mix(look["base"], "#000000", 0.4) if not _is_dark(look) else "#000000", 130), 0.0035, Qt.SolidLine, Qt.RoundCap))
    for k in (-0.006, 0.004):
        p.drawLine(QPointF(x + d * (0.012 + k), y - 0.009), QPointF(x + d * (0.014 + k), y - 0.002))
    p.setPen(Qt.NoPen)


def _sit(p, look, col, t, groom, petted=False, eye_t=0.0):
    sway = math.sin(t * (1.4 if groom else 1.3)) * 0.02
    flick = math.sin(t * (2.8 if groom else 2.6)) * 0.01                                         # 尾巴尖：是 sway 的兩倍快，一圈剛好接得上
    # 遠側的前腳（在身體後面、暗一點）
    far = QPainterPath()
    far.setFillRule(Qt.WindingFill)
    _limb(far, [(0.045, -0.15), (0.044, -0.05), (0.048, -0.014)], 0.032, 0.026)
    _ellipse(far, 0.058, -0.012, 0.022, 0.012)
    fl = _far(look)
    _paint_fill(p, far, fl, (lambda q: q.fillRect(QRectF(-0.2, -0.05, 0.4, 0.06), C(WHITE))) if look["paws"] else None)

    body = QPainterPath()
    body.setFillRule(Qt.WindingFill)
    tor = QPainterPath()
    tor.moveTo(-0.13, 0.0)
    tor.cubicTo(-0.2, 0.0, -0.205, -0.13, -0.135, -0.175)                   # 屁股、後腿圓圓的
    tor.cubicTo(-0.085, -0.205, -0.045, -0.245, -0.005, -0.28)              # 背往上到脖子
    tor.cubicTo(0.03, -0.305, 0.085, -0.292, 0.098, -0.24)                  # 後頸到胸口
    tor.cubicTo(0.112, -0.19, 0.104, -0.12, 0.086, -0.055)                  # 胸口
    tor.lineTo(0.09, 0.0)
    tor.closeSubpath()
    _add(body, tor)
    _ellipse(body, -0.088, -0.074, 0.086, 0.074)                            # 大腿
    _ellipse(body, 0.002, -0.013, 0.044, 0.014)                             # 後腳掌
    if groom:                                                               # 舉起來舔的前腳
        paw = 0.012 * math.sin(t * 7)
        _limb(body, [(0.07, -0.15), (0.112, -0.185 + paw * 0.5), (0.126, -0.232 + paw)], 0.034, 0.026)
        _limb(body, [(0.062, -0.15), (0.064, -0.06), (0.068, -0.014)], 0.034, 0.028)
        _ellipse(body, 0.078, -0.012, 0.023, 0.013)
    else:
        _limb(body, [(0.072, -0.15), (0.07, -0.06), (0.074, -0.014)], 0.036, 0.028)   # 近側的前腳
        _ellipse(body, 0.084, -0.012, 0.024, 0.013)
    hx, hy = (0.088, -0.262) if groom else (0.05, -0.3) if not petted else (0.045, -0.31)
    head, features = _head(look, hx, hy, 0.064, tilt=38 if groom else (-20 if petted else 0), asleep=groom or petted, t=eye_t)   # 被摸：抬頭閉眼
    body.addPath(head)

    def extra(q):
        if look["belly"]:                                                   # 胸口的白毛（邊緣蓬一點）
            q.setBrush(C(look["belly"]))
            q.drawEllipse(QPointF(0.076, -0.16), 0.04, 0.092)
            for i in range(4):                                              # 邊緣幾撮毛
                q.drawEllipse(QPointF(0.042 + (i % 2) * 0.005, -0.21 + i * 0.03), 0.009, 0.013)
        if look["paws"]:                                                    # 白襪：前腳下段與兩個腳掌
            q.setBrush(C(WHITE))
            q.drawRect(QRectF(0.045, -0.05, 0.07, 0.04))
            q.drawEllipse(QPointF(0.084 if not groom else 0.078, -0.012), 0.026, 0.015)
            q.drawEllipse(QPointF(0.002, -0.013), 0.046, 0.016)
        _stripes(q, look, [[(-0.16 + i * 0.03, -0.165 - i * 0.02), (-0.13 + i * 0.03, -0.13 - i * 0.022),
                            (-0.135 + i * 0.033, -0.09 - i * 0.02)] for i in range(4)])
        _stripes(q, look, [[(-0.17, -0.05), (-0.12, -0.075), (-0.09, -0.04)],
                           [(-0.16, -0.02), (-0.11, -0.04), (-0.07, -0.012)]], 0.012)
    _paint_fill(p, body, look, extra)
    neck = _neck(tor, head) if col and not groom else None
    _crease(p, look, _curve([(-0.015, -0.03), (-0.0, -0.11), (-0.09, -0.148)]))   # 大腿前緣
    _toes(p, look, 0.084, -0.0)
    _toes(p, look, 0.004, -0.0)
    features(p)
    if not groom:
        _collar(p, col, (-0.012, -0.268), (0.106, -0.226), neck, t)
    _tail(p, look, _curve([(-0.155, -0.026), (-0.11, 0.008), (-0.0, 0.0), (0.085, -0.006),
                           (0.13 + sway, -0.028 + flick)]), 0.044, 0.03)


def _sleep(p, look, col, t):
    look = dict(look, patches=look.get("patches_sleep", look["patches"]))
    br = 1 + 0.035 * math.sin(t * 1.6)                                     # 呼吸
    body = QPainterPath()
    body.setFillRule(Qt.WindingFill)
    _ellipse(body, -0.01, -0.074 * br, 0.17, 0.074 * br)
    body.addRoundedRect(QRectF(-0.16, -0.05, 0.31, 0.05), 0.025, 0.025)   # 底下平平的（像吐司）
    _ellipse(body, -0.088, -0.07 * br, 0.088, 0.068 * br)                  # 屁股與大腿
    _ellipse(body, 0.165, -0.014, 0.042, 0.014)                            # 縮在下巴底下的前腳
    head, features = _head(look, 0.125, -0.07, 0.06, tilt=12, asleep=True, t=t)
    body.addPath(head)

    def extra(q):
        if look["belly"]:
            q.setBrush(C(look["belly"]))
            q.drawEllipse(QPointF(0.12, -0.03), 0.06, 0.03)
        if look["paws"]:
            q.setBrush(C(WHITE))
            q.drawEllipse(QPointF(0.165, -0.014), 0.042, 0.014)
        _stripes(q, look, [[(-0.13 + i * 0.05, -0.15 * br), (-0.115 + i * 0.05, -0.11 * br), (-0.13 + i * 0.052, -0.07)]
                           for i in range(5)])
    _paint_fill(p, body, look, extra)
    _crease(p, look, _curve([(-0.01, -0.025), (-0.02, -0.115 * br), (-0.12, -0.135 * br)]))
    _crease(p, look, _curve([(0.13, -0.022), (0.16, -0.03), (0.19, -0.02)]), 0.004, 90)
    features(p)
    _tail(p, look, _curve([(-0.16, -0.03), (-0.13, 0.004), (-0.03, 0.0), (0.07, -0.002), (0.14, -0.012)]), 0.044, 0.032)


WALK_A = 0.34                       # 走路時腳擺動的角度（弳）：配合 shopcat.STRIDE_M，腳踩在地上時不會滑
# 四隻腳的步伐相位（貓的走法：左後 → 左前 → 右後 → 右前）；(髖關節 x, 相位, 是不是近的那一側)
GAIT = ((-0.12, 0.0, False), (0.11, math.pi / 2, False), (-0.12, math.pi, True), (0.11, math.pi * 1.5, True))


def _leg(hip, hip_y, ph, jump, stand=False):
    """一隻腳：(角度, 長度)。往前擺（cos＞0）時抬腳，腳變短；踩在地上時剛好碰到地面；stand：四腳站著，前後腳只微微錯開"""
    if jump:
        return (0.6 if hip < 0 else -0.6), 0.16
    if stand:
        a = 0.07 * math.sin(ph)
        return a, -hip_y / math.cos(a)
    a = WALK_A * math.sin(ph)
    lift = 0.045 * max(0.0, math.cos(ph)) ** 1.5
    length = -hip_y / max(0.3, math.cos(a)) - lift
    return a, length


def _leg_shape(path, hip, hip_y, a, ln):
    """一隻腳的形狀（加進 path）；回傳腳掌的位置。前腳幾乎直的；後腳有往前的膝蓋、往後的腳踝（貓的後腳是 Z 字形）"""
    fx, fy = hip + math.sin(a) * ln, hip_y + math.cos(a) * ln
    if hip > 0:
        _limb(path, [(hip, hip_y - 0.02), ((hip + fx) / 2 + 0.005, (hip_y + fy) / 2), (fx, fy - 0.012)], 0.04, 0.026)
    else:
        _ellipse(path, hip + 0.004, hip_y + 0.002, 0.058, 0.056)           # 大腿
        knee = ((hip + fx) / 2 + 0.03, hip_y + 0.05)
        hock = (fx - 0.026, fy - 0.048)
        _limb(path, [knee, hock, (fx, fy - 0.012)], 0.04, 0.025)
    _ellipse(path, fx + 0.008, fy - 0.01, 0.021, 0.011)                    # 腳掌
    return fx, fy


def _walk(p, look, col, t, phase, jump, stand=False):
    look = dict(look, patches=look.get("patches_walk", look["patches"]))
    bob = 0.0 if jump or stand else 0.007 * math.cos(phase * 2)              # 每踩一步身體起伏一次
    hip_y = -0.17 + bob
    legs = [(hip, *_leg(hip, hip_y, phase + off, jump, stand), near) for hip, off, near in GAIT]
    socks = (lambda q: q.fillRect(QRectF(-0.4, -0.045, 0.8, 0.06), C(WHITE))) if look["paws"] else None
    far = QPainterPath()                                                    # 遠的那兩隻腳先畫（暗一點）
    far.setFillRule(Qt.WindingFill)
    for hip, a, ln, near in legs:
        if not near:
            _leg_shape(far, hip, hip_y, a, ln)
    _paint_fill(p, far, _far(look), socks)
    sway = math.sin(phase) * 0.03                                           # 尾巴跟著步伐擺（不看時間：走路的圖才能依步伐快取）
    b = bob
    _tail(p, look, _curve([(-0.18, -0.215 + b), (-0.272, -0.23 + sway * 0.4), (-0.256 + sway, -0.33),
                           (-0.24 + sway * 1.3, -0.42), (-0.2 + sway, -0.432)]), 0.042, 0.03, 0.08)
    body = QPainterPath()
    body.setFillRule(Qt.WindingFill)
    tor = QPainterPath()
    tor.moveTo(-0.19, -0.205 + b)
    tor.cubicTo(-0.215, -0.15 + b, -0.19, -0.118 + b, -0.145, -0.112 + b)  # 屁股
    tor.cubicTo(-0.07, -0.104 + b, -0.0, -0.122 + b, 0.07, -0.112 + b)     # 肚子（腰微微收）
    tor.cubicTo(0.15, -0.105 + b, 0.205, -0.14 + b, 0.2, -0.19 + b)       # 胸口
    tor.cubicTo(0.198, -0.228 + b, 0.17, -0.255 + b, 0.13, -0.252 + b)
    tor.cubicTo(0.05, -0.248 + b, -0.05, -0.258 + b, -0.12, -0.25 + b)    # 背
    tor.cubicTo(-0.165, -0.245 + b, -0.188, -0.228 + b, -0.19, -0.205 + b)
    tor.closeSubpath()
    _add(body, tor)
    feet = []
    for hip, a, ln, near in legs:
        if near:
            feet.append(_leg_shape(body, hip, hip_y, a, ln))
    hb = -bob * 0.5                                                         # 頭的起伏小一點、方向相反（看起來比較穩）
    nk = QPainterPath()
    nk.addEllipse(QPointF(0.17, -0.232 + hb), 0.052, 0.048)
    _add(body, nk)                                                          # 脖子
    head, features = _head(look, 0.215, -0.262 + hb, 0.064, t=t)
    body.addPath(head)

    def extra(q):
        if look["belly"]:
            q.setBrush(C(look["belly"]))
            q.drawEllipse(QPointF(0.06, -0.112 + b), 0.13, 0.026)
            q.drawEllipse(QPointF(0.2, -0.18 + b), 0.03, 0.05)
        if socks:
            socks(q)
        _stripes(q, look, [[(-0.105 + i * 0.05, -0.258 + b), (-0.093 + i * 0.05, -0.21 + b), (-0.107 + i * 0.05, -0.165 + b)]
                           for i in range(5)])
        _stripes(q, look, [[(-0.205, -0.2 + b), (-0.17, -0.215 + b), (-0.14, -0.235 + b)]], 0.012)
    _paint_fill(p, body, look, extra)
    neck = _neck(tor.united(nk), head) if col else None
    _crease(p, look, _curve([(-0.08, -0.13 + b), (-0.075, -0.19 + b), (-0.14, -0.22 + b)]))   # 後腿與身體的分界
    for fx, fy in feet:
        _toes(p, look, fx, fy)
    features(p)
    _collar(p, col, (0.122, -0.262 + hb), (0.198, -0.186 + hb), neck, phase, 0.012)


def paint_hearts(p, x, y, s, t0, now):
    """被摸的時候飄起來的小愛心：t0 是開始被摸的時間"""
    p.save()
    p.setPen(Qt.NoPen)
    for i in range(3):
        ph = ((now - t0) * 0.45 + i / 3) % 1.0
        a = int(230 * (1 - ph))
        hx = x + math.sin((now + i) * 2) * 0.05 * s
        hy = y - 0.42 * s - ph * 0.3 * s
        r = 0.022 * s
        path = QPainterPath()
        path.moveTo(hx, hy + r * 1.1)
        path.cubicTo(hx - r * 1.6, hy - r * 0.2, hx - r * 0.6, hy - r * 1.4, hx, hy - r * 0.5)
        path.cubicTo(hx + r * 0.6, hy - r * 1.4, hx + r * 1.6, hy - r * 0.2, hx, hy + r * 1.1)
        p.fillPath(path, C("#ff6a8a", a))
    p.restore()


# ───────────── 配件：貓窩、貓跳台 ─────────────
BEDS = ("bed_none", "bed_box", "bed_cushion", "bed_basket")


def paint_bed(p, kind, x, y, s, part):
    """貓窩（part="back" 畫在貓後面、"front" 畫在貓前面）；寬約 0.5 m"""
    if kind in (None, "bed_none"):
        return
    p.save()
    p.setPen(Qt.NoPen)
    p.translate(x, y)
    p.scale(s, s)
    if kind == "bed_cushion":
        if part == "back":
            p.setBrush(C("#000000", 50))
            p.drawEllipse(QPointF(0, 0), 0.27, 0.03)
            p.setBrush(C("#8a5a6a"))
            p.drawEllipse(QPointF(0, -0.045), 0.26, 0.06)
            p.setBrush(C("#d8b8c0"))
            p.drawEllipse(QPointF(0, -0.05), 0.2, 0.035)
        else:
            path = QPainterPath()
            path.addRoundedRect(QRectF(-0.26, -0.06, 0.52, 0.06), 0.03, 0.03)
            p.fillPath(path, C("#9a6a7a"))
    elif kind == "bed_basket":
        if part == "back":
            p.setBrush(C("#000000", 50))
            p.drawEllipse(QPointF(0, 0), 0.28, 0.03)
            p.setBrush(C("#8a6a3a"))
            p.drawRoundedRect(QRectF(-0.26, -0.16, 0.52, 0.16), 0.05, 0.05)
            p.setBrush(C("#e8dcc8"))
            p.drawEllipse(QPointF(0, -0.06), 0.22, 0.03)
        else:
            path = QPainterPath()
            path.addRoundedRect(QRectF(-0.27, -0.09, 0.54, 0.09), 0.03, 0.03)
            g = QLinearGradient(0, -0.09, 0, 0)
            g.setColorAt(0, QColor("#c8a060"))
            g.setColorAt(1, QColor("#8a6a3a"))
            p.fillPath(path, QBrush(g))
            p.setPen(QPen(C("#6a4a26", 160), 0.006))
            for i in range(11):                                            # 藤編的紋路
                xx = -0.25 + i * 0.05
                p.drawLine(QPointF(xx, -0.085), QPointF(xx + 0.02, -0.005))
            p.drawLine(QPointF(-0.26, -0.045), QPointF(0.26, -0.045))
    elif kind == "bed_box":
        if part == "back":
            p.setBrush(C("#000000", 50))
            p.drawEllipse(QPointF(0, 0), 0.26, 0.03)
            p.setBrush(C("#a8804a"))
            p.drawRect(QRectF(-0.22, -0.2, 0.44, 0.2))
            p.setBrush(C("#c8a06a"))
            flap = QPainterPath()
            flap.moveTo(-0.22, -0.2)
            flap.lineTo(-0.3, -0.27)
            flap.lineTo(-0.14, -0.27)
            flap.lineTo(-0.06, -0.2)
            flap.closeSubpath()
            p.drawPath(flap)
        else:
            p.fillRect(QRectF(-0.23, -0.1, 0.46, 0.1), C("#c09060"))
            p.fillRect(QRectF(-0.23, -0.1, 0.46, 0.012), C("#d8b07a"))
            p.setPen(QPen(C("#8a6a3a", 150), 0.006))
            p.drawLine(QPointF(-0.05, -0.08), QPointF(0.08, -0.08))
    p.restore()


TREES = ("tree_none", "tree_small", "tree_tall")
# 貓跳台上貓可以待的平台：(x 公尺, 高度 公尺)
TREE_PERCH = {"tree_small": ((0.0, 0.62),), "tree_tall": ((-0.12, 0.7), (0.1, 1.35))}


def paint_tree(p, kind, x, y, s):
    """貓跳台：麻繩柱子與絨布平台"""
    if kind not in TREE_PERCH:
        return
    p.save()
    p.setPen(Qt.NoPen)
    p.translate(x, y)
    p.scale(s, s)
    p.setBrush(C("#000000", 60))
    p.drawEllipse(QPointF(0, 0), 0.32, 0.035)
    p.setBrush(C("#d8ccb8"))
    p.drawRoundedRect(QRectF(-0.28, -0.05, 0.56, 0.05), 0.02, 0.02)
    perches = TREE_PERCH[kind]
    top = max(h for _x, h in perches)
    posts = [(-0.04, top)] if kind == "tree_small" else [(-0.12, 0.7), (0.1, 1.35)]
    for px, h in posts:
        g = QLinearGradient(px - 0.035, 0, px + 0.035, 0)
        g.setColorAt(0, QColor("#a88a5a"))
        g.setColorAt(0.5, QColor("#d8c08a"))
        g.setColorAt(1, QColor("#9a7a4a"))
        p.fillRect(QRectF(px - 0.035, -h, 0.07, h - 0.04), QBrush(g))
        p.setPen(QPen(C("#8a6a3a", 120), 0.004))
        yy = -h + 0.02
        while yy < -0.05:                                                   # 麻繩一圈一圈
            p.drawLine(QPointF(px - 0.035, yy), QPointF(px + 0.035, yy + 0.01))
            yy += 0.022
        p.setPen(Qt.NoPen)
    for px, h in perches:
        p.setBrush(C("#7a5a4a"))
        p.drawRoundedRect(QRectF(px - 0.2, -h - 0.035, 0.4, 0.045), 0.02, 0.02)
        p.setBrush(C("#b89a88"))
        p.drawRoundedRect(QRectF(px - 0.2, -h - 0.045, 0.4, 0.02), 0.01, 0.01)
    if kind == "tree_tall":                                                 # 吊著的小球
        p.setPen(QPen(C("#5a4a3a"), 0.004))
        p.drawLine(QPointF(0.27, -1.35), QPointF(0.27, -1.1))
        p.setPen(Qt.NoPen)
        p.setBrush(C("#e85a5a"))
        p.drawEllipse(QPointF(0.27, -1.08), 0.03, 0.03)
    p.restore()


# ───────────── 主元件的 mixin：位置、推進、畫 ─────────────
PET_DX = 0.32                       # 櫃檯的熟客摸貓：貓坐在他右前方多遠（客人的公尺）
CAT_S = 150.0                       # 櫃檯畫面每公尺幾像素（跟客人差不多）
TREE_X, TREE_K = 102.0, 1.58         # 座位區貓跳台的位置（設計座標）
TREE_HALF = 60.0                     # 貓跳台左右各擋住多寬
PLANT_LEFT = 935.0                   # 右前方大植物的葉子從這裡開始（seating.paint_foreground）
SEAT_SPOTS = {"rug": (515.0, 1.62, ("sit", "sleep", "groom")), "front_l": (342.0, 1.7, ("sit", "groom")),
              "front_r": (760.0, 1.66, ("sit", "sleep", "groom")), "back": (165.0, 1.12, ("sit", "groom"))}


class CatRenderer:
    def init_cat(self):
        from .. import shopcat
        self.cat = shopcat.ShopCat()

    def cat_look(self):
        sel = self.decor_look()[0]
        from .. import decor
        return tuple(sel[k] for k in decor.CAT_SLOTS)                      # 毛色、項圈、體型、貓窩、貓跳台

    def cat_size(self):
        """體型的放大倍率（SIZES）"""
        return SIZES.get(self.decor_look()[0]["cat_size"], 1.0)

    # world（shopcat.ShopCat.update 用）
    def cat_spots(self, zone):
        from .. import shopcat, decor
        from .shop import COUNTER_TOP
        from .seating import fy, PM
        Spot = shopcat.Spot
        W = self._scene_w
        _coat, _col, _size, bed, tree = self.cat_look()
        if zone == "counter":
            y = COUNTER_TOP - 77                                            # 甜點櫃的玻璃頂
            cx0, cx1 = self.case_left(W), W - 24
            sp = {"bed": Spot(cx0 + 62, y, CAT_S, "case", ("sleep",) if bed != "bed_none" else ("sleep", "sit"), d=1,
                              bed=bed != "bed_none"),
                  "case_m": Spot(cx0 + 150, y, CAT_S, "case", ("sit", "groom"), d=-1),
                  "case_r": Spot(cx1 - 44, y, CAT_S, "case", ("sit", "sleep", "groom"), d=-1)}
            seat = self.back_gear_layout(W, COUNTER_TOP - 64, self.showcase_right(W))[1]
            if seat is not None:                                            # 後檯擺了設備：貓窩、坐著都在設備之間的空位，不擋住器具
                sp["bed"].x = max(seat[0], cx0 + 36)
                if seat[1] is None:                                         # 只空得出一格：睡、坐都在這裡
                    sp["bed"].kinds = ("sleep", "sit", "groom")
                    del sp["case_m"]
                else:
                    sp["case_m"].x = min(max(seat[1], cx0 + 30), cx1 - 26)
                del sp["case_r"]
            used = {i for _k, hang, i in decor.plant_spots(self.decor_look()[0]["plants"]) if not hang}
            if not used & {0, 1} and self.festival_decor_key() in (None, "spring_festival"):   # 窗下的後檯沒擺植物、節日擺飾：坐在那裡看窗外
                sp["window"] = Spot(74, COUNTER_TOP - 64, CAT_S, "back", ("sit", "groom"), d=-1)
            return sp
        sp = {}
        for name, (x, k, kinds) in SEAT_SPOTS.items():
            sp[name] = Spot(x, fy(k), PM * k, "floor", kinds, k=k)
        if tree in TREE_PERCH:
            s = PM * TREE_K
            for i, (px, h) in enumerate(TREE_PERCH[tree]):
                sp["tree%d" % i] = Spot(TREE_X + px * s, fy(TREE_K) - h * s - 0.035 * s, s, "tree%d" % i, ("sleep", "sit"),
                                        k=TREE_K + 0.01)
        return sp

    def cat_floor(self, k):
        from .seating import fy, PM
        return fy(k), PM * k

    def cat_edge(self, s):
        from .seating import DESIGN_W
        return -(self._scene_w - DESIGN_W) / 2 - 0.6 * s

    def cat_guests(self, zone="seating"):
        """可以去討摸的客人旁邊 {"g:…": Spot}：座位區是內用的客人（熟客的 regular 為真）；
        櫃檯是排隊點單、站在甜點櫃前的熟客（貓走到玻璃頂上他面前，正在刷卡的不算）"""
        from .. import shopcat
        from .seating import fy, PM
        if zone == "counter":
            return self.cat_counter_guests()
        slots = self.seat_slots()
        tree = self.cat_look()[4]
        out = {}
        for g in self.seated:
            if not isinstance(g, dict) or not (0 <= g["slot"] < len(slots)):
                continue
            sl = slots[g["slot"]]
            o = g["cup"].get("order") if isinstance(g.get("cup"), dict) else None
            k = sl["k"]
            if sl["view"] == "side":                                        # 兩人桌：椅子外側
                x, kk, d = sl["x"] - sl["d"] * 0.3 * PM * k, k + 0.06, sl["d"]  # 靠近椅子：客人彎腰摸得到（人與動物的互動）
            elif sl["view"] == "back":                                      # 窗邊吧台：高腳椅旁邊
                x, kk, d = sl["x"] + 0.3 * PM * k, k + 0.1, -1
            else:                                                           # 沙發、書牆長桌：桌子前面
                x, kk, d = sl["x"] + 0.2 * PM, k + 0.3, -1
            if x > PLANT_LEFT or (tree in TREE_PERCH and abs(x - TREE_X) < TREE_HALF):
                continue                                                    # 右前方的大植物、左前方的貓跳台擋在前面
            if self._guest_spot_hidden(slots, x, kk):
                continue                                                    # 前一排的桌椅正好擋在前面：去了也看不到
            out["g:%d" % g["slot"]] = shopcat.Spot(x, fy(kk), PM * kk, "floor", ("sit",), d=d, k=kk,
                                                   regular=bool(o is not None and getattr(o, "regular", 0)))
        return out

    @staticmethod
    def _guest_spot_hidden(slots, x, kk):
        """客人旁邊的位置 (x, 深度 kk) 前面（更靠近畫面、半公尺內）有桌子或椅子擋著：動物待在那裡幾乎被蓋住"""
        from .seating import PM
        for s in slots:
            for ox, ok_ in ((s["x"], s["k"]), (s["unit"][1], s["unit"][2])):   # 椅子、桌子
                if kk < ok_ <= kk + 0.5 and abs(ox - x) < 0.5 * PM * ok_:
                    return True
        return False

    def cat_counter_guests(self):
        from .. import shopcat
        from .shop import COUNTER_TOP, CROWD_S
        if not self.business():
            return {}
        W = self._scene_w
        x0, x1 = self.case_left(W) + 40, W - 40
        out = {}
        for i, g in enumerate(c for c in self.counter_crowd(W) if c["card"]):
            if i == 0 or not getattr(g["o"], "regular", 0):                  # 第一位在刷卡機前（要結帳了）
                continue
            x = g["x"] + PET_DX * CROWD_S
            if x0 <= x <= x1:
                out["g:c%d" % g["key"]] = shopcat.Spot(x, COUNTER_TOP - 77, CAT_S, "case", ("sit",), d=-1, regular=True)
        return out

    def cat_petting(self, key):
        """櫃檯前這位客人（counter_crowd 的 key）正在摸貓：回傳手要伸到的地方（場景座標），不然 None"""
        c = self.cat
        if c.zone != "counter" or c.state != "rest" or c.pet_since is None or c.spot != "g:c%d" % key:
            return None
        k = c.s * c.size
        return (c.x + 0.05 * k, c.y - 0.2 * k)                             # 貓背上

    def step_cat(self, dt):
        self.cat.size = self.cat_size()
        self.cat.update(dt, self)

    def cat_moving(self):
        """在現在看的這一區、而且在動：維持動畫幀率"""
        c = self.cat
        zone = "seating" if self.seat_view else "counter"
        return self.counter_view and c.visible_in(zone) and c.moving()

    def cat_walking(self):
        """在現在看的這一區走路或跳：要 60 fps（30 fps 看得出一格一格）"""
        return self.cat_moving() and self.cat.walking()

    # 畫
    def paint_counter_cat(self, p, W, preview=False):
        """櫃檯畫面：甜點櫃上的貓窩與貓（畫在前櫃檯之後、客人之前）；佈置預覽畫一隻坐著的貓給你看毛色與項圈"""
        coat, collar, _size, bed, _tree = self.cat_look()
        spots = self.cat_spots("counter")
        b = spots["bed"]
        c = self.cat
        here = (not preview) and c.visible_in("counter")
        inside = here and c.spot == "bed" and c.state == "rest" and b.bed
        paint_bed(p, bed, b.x, b.y, CAT_S, "back")
        if preview:
            m = spots.get("case_m", b)
            paint_cat(p, m.x, m.y, CAT_S * self.cat_size(), -1, "sit", 0.0, coat, collar)
        elif here:
            y = c.y - (0.04 * CAT_S if inside else 0)                      # 窩裡有墊子：睡高一點
            paint_cat(p, c.x, y, c.s * c.size, c.d, c.pose, self.anim_t, coat, collar, c.alpha, c.phase, c.tilt)
            if c.pet_since is not None:
                paint_hearts(p, c.x, c.y, c.s * c.size, c.pet_since, c.t)
        paint_bed(p, bed, b.x, b.y, CAT_S, "front")

    def paint_seat_tree(self, p):
        from .seating import fy, PM
        tree = self.cat_look()[4]
        paint_tree(p, tree, TREE_X, fy(TREE_K), PM * TREE_K)

    def paint_seat_cat(self, p):
        c = self.cat
        coat, collar, _size, _bed, _tree = self.cat_look()
        pose = "pet" if c.pose == "sit" and hasattr(self, "petted_calm") and self.petted_calm(c) else c.pose
        paint_cat(p, c.x, c.y, c.s * c.size, c.d, pose, self.anim_t, coat, collar, c.alpha, c.phase, c.tilt)
        if hasattr(self, "paint_guest_reach"):
            self.paint_guest_reach(p, "cat", c)
        if c.pet_since is not None:
            paint_hearts(p, c.x, c.y, c.s * c.size, c.pet_since, c.t)
