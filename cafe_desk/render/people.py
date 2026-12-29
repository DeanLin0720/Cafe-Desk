"""座位區的客人（render/seating.py 用）：側面（兩人桌）、正面（沙發卡座、書牆長桌）、背面（窗邊吧台）三種坐姿。

全部用公尺當單位畫：呼叫端給「臀部坐在椅面上的那一點」的場景座標與每公尺幾像素 s，這裡 translate＋scale(d·s, −s)，
所以下面的座標都是 y 朝上、側面一律面向 +x（d＝−1 是鏡像面向左）。
外觀 look_of(seed) 由客人的亂數種子決定（膚色、髮型、髮色、上衣、褲子、鞋、眼鏡、鬍子）；同一位客人每格長一樣。
側面的人分兩次畫：body（後面那隻手、腿、身體、頭）→ 呼叫端畫桌子 → arm（靠近我們的手、手上拿的東西），手才會在桌面上。
"""
import math
import random
import zlib

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QPen, QPainterPath, QRadialGradient, QBrush

from ..gfx import C, mix, vgrad, hgrad
from ..util import lerp

SKINS = ("#f3d2b3", "#eac09b", "#dca77f", "#c68c63", "#a46c47", "#7c4e33")
HAIRS = ("#1c1613", "#2e211a", "#4a3121", "#6e4a2c", "#9a6b3e", "#c9a56a", "#8a8682", "#3a2d3e")
TOPS = ("#e8e1d4", "#c9bca6", "#8a9a7a", "#5d7488", "#3d4a5c", "#a65d4a", "#c98f5a", "#6d5a7a",
        "#2e3236", "#d7b56d", "#7f2f35", "#9fb4c2", "#f0ece4", "#4f6b5a")
PANTS = ("#2c3440", "#3d4654", "#1f1f22", "#6b5a48", "#a89a84", "#34465e", "#5a4a3c")
SHOES = ("#f0ede6", "#2a2523", "#6a4a32", "#1d1d20", "#b8a48a")
HAIR_STYLES = ("short", "short", "crop", "bob", "long", "long", "pony", "bun", "curly")
TOP_KINDS = ("tee", "knit", "shirt", "hoodie", "coat", "stripe", "knit")
SEAT_H = {"chair": 0.46, "arm": 0.42, "stool": 0.74, "bench": 0.45}


def seed_of(name, i=0):
    """客人名字（＋同一張單的第幾位）→ look_of 的 seed：同一位熟客在櫃檯、座位區、下次來都長一樣"""
    return (zlib.crc32(f"{name}#{i}".encode("utf-8")) & 0xFFFFFFFF) / 2 ** 32


def look_of(seed):
    """一位客人的外觀（seed 0–1）"""
    r = random.Random(int(seed * 1e9) ^ 0x5EA7)
    hair = r.choice(HAIR_STYLES)
    hc = r.choice(HAIRS) if r.random() < 0.85 else r.choice(HAIRS[:3])
    top = r.choice(TOP_KINDS)
    tc = r.choice(TOPS)
    return dict(skin=r.choice(SKINS), hair=hair, hair_c=hc, top=top, top_c=tc,
                top_c2=r.choice([c for c in TOPS if c != tc]),
                pants=r.choice(PANTS), shoes=r.choice(SHOES), glasses=r.random() < 0.28,
                beard=hair in ("short", "crop") and r.random() < 0.3, beanie=r.random() < 0.08,
                blink=r.uniform(2.6, 5.2), phase=r.uniform(0, 10), legs=r.random() < 0.35)


def dark(c, t=0.25):
    return mix(c, "#000000", t)


def light(c, t=0.2):
    return mix(c, "#ffffff", t)


def _path(pts, close=True):
    path = QPainterPath()
    path.moveTo(*pts[0])
    for pt in pts[1:]:
        path.lineTo(*pt)
    if close:
        path.closeSubpath()
    return path


def _rot(u, v, a):
    ca, sa = math.cos(a), math.sin(a)
    return u * ca - v * sa, u * sa + v * ca


def _ik(sh, hand, l1, l2, bend=1):
    """兩節的手臂：肩膀到手，手肘往下彎（bend 1）"""
    dx, dy = hand[0] - sh[0], hand[1] - sh[1]
    d = max(1e-6, min(math.hypot(dx, dy), l1 + l2 - 1e-4))
    a = math.atan2(dy, dx)
    c = clamp((l1 * l1 + d * d - l2 * l2) / (2 * l1 * d), -1, 1)
    b = math.acos(c)
    e = a - bend * b
    return sh[0] + l1 * math.cos(e), sh[1] + l1 * math.sin(e)


def clamp(v, a, b):
    return a if v < a else b if v > b else v


def _stroke(p, pts, col, w):
    p.setPen(QPen(C(col), w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    path = QPainterPath()
    path.moveTo(*pts[0])
    for pt in pts[1:]:
        path.lineTo(*pt)
    p.drawPath(path)
    p.setPen(Qt.NoPen)


def _ell(p, x, y, rx, ry, col):
    p.setBrush(C(col) if isinstance(col, str) else col)
    p.drawEllipse(QPointF(x, y), rx, ry)


def blinking(lk, t):
    return (t + lk["phase"]) % lk["blink"] < 0.13


# ───────────────────────── 側面 ─────────────────────────
LEAN = {"rest": 0.06, "chat": 0.02, "laptop": 0.16, "read": 0.10, "phone": 0.13, "write": 0.2}
NOD = {"rest": 0.0, "chat": -0.04, "laptop": 0.12, "read": 0.2, "phone": 0.32, "write": 0.3}


def side_hand(pose, tv, t, lk):
    """靠近我們那隻手要放在哪（臀部座標，公尺）"""
    if pose == "read":
        return 0.30, tv + 0.16
    if pose == "phone":
        return 0.27, tv + 0.12
    if pose == "laptop":
        return 0.31, tv + 0.035
    if pose == "write":
        return 0.36, tv + 0.03
    if pose == "chat":
        w = math.sin((t + lk["phase"]) * 1.6)
        return 0.33 + 0.02 * w, tv + 0.06 + 0.03 * max(0, w)
    return 0.37, tv + 0.025


class _Frame:
    """在臀部座標畫：translate 到臀部、scale(d·s, −s)"""

    def __init__(self, p, x, y, s, d):
        self.p = p
        p.save()
        p.translate(x, y)
        p.scale(d * s, -s)
        p.setPen(Qt.NoPen)

    def __enter__(self):
        return self.p

    def __exit__(self, *a):
        self.p.restore()


def paint_side(p, x, y, s, d, lk, pose, tv, seat="chair", t=0.0, part="body", lean=None, crouch=0.0, look_back=False):
    """側面坐姿（兩人桌）。x, y＝臀部在椅面上的場景座標；s 每公尺幾像素；d 面向（1 右、−1 左）；
    tv＝桌面比椅面高多少（公尺）；part＝"body"（桌子前面要先畫的）或 "arm"（桌子畫完再畫）；
    lean：彎腰去摸旁邊的動物（reach_pose 算的角度），這時靠近我們的手由 paint_reach_arm 另外畫（"arm" 不畫）、
    遠的手扶在桌上、臉笑著閉眼；crouch：往鏡頭這邊彎下去（上半身看起來變短）；look_back：頭轉向後面（動物在椅子後面）"""
    hs = SEAT_H[seat]
    reaching = lean is not None
    if not reaching:
        lean = LEAN.get(pose, 0.06) + (0.1 if seat == "arm" else 0)
        crouch, look_back = 0.0, False
    else:
        pose = "pet"
    nod = NOD.get(pose, 0) if not reaching else 0.32
    with _Frame(p, x, y, s, d):
        if part == "body":
            _side_body(p, lk, pose, tv, hs, lean, nod, t, seat, crouch, look_back)
        elif not reaching:
            _side_arm(p, lk, pose, tv, lean, t, near=True)


# ───────────── 伸手摸動物、餵零食（座位區） ─────────────
REACH = 0.29 + 0.27 - 0.005          # 手臂伸直能到多遠（公尺）
SIDE_SH = (0.0, 0.5)                 # 側面坐姿的肩膀（臀部座標）
BACK_SH = (0.155, 0.52)              # 背面坐姿的肩膀（右邊；左邊鏡射）


COMFY = 0.82                         # 手肘彎著（不打直）能到的距離是伸直的幾成


def reach_shoulder(sh, tilt, crouch):
    """上半身轉 tilt、往鏡頭彎 crouch 之後的肩膀（臀部座標）"""
    return _rot(sh[0], sh[1] * (1 - crouch), tilt)


def reach_pose(sh, target, tilt_limit, crouch_max, length=REACH, strict=False):
    """要碰到 target（臀部座標）上半身怎麼彎：(tilt 繞臀部轉的弧度（_rot 的方向）, crouch 往鏡頭彎的程度 0–1)。
    人摸椅子旁邊地上的動物是側身往下彎，側面畫起來是上半身變短、稍微轉一點，不是整個人往後倒：
    先找手肘還彎著（COMFY）就碰得到、彎得最少的姿勢；都不行就允許手打直（strict 不允許）；再不行回傳 None"""
    cands = []
    for i in range(int(round(tilt_limit / 0.05)) + 1):
        for sg in ((1, -1) if i else (1,)):
            for j in range(int(round(crouch_max / 0.05)) + 1):
                cands.append((j * 0.05 + 1.6 * i * 0.05, sg * i * 0.05, j * 0.05))
    cands.sort()
    dist = {}
    for _cost, a, c in cands:
        px, py = reach_shoulder(sh, a, c)
        dist[a, c] = math.hypot(target[0] - px, target[1] - py)
        if dist[a, c] <= COMFY * length:
            return a, c
    if strict:
        return None
    best = min(dist, key=dist.get)                                          # 手肘彎著搆不到：彎到最近、手伸直
    return best if dist[best] <= length else None


def paint_reach_arm(p, x, y, s, d, lk, sh, hand, item=None, k=1.0, bend=1, long=1.0):
    """從肩膀 sh 伸到 hand 的手臂（臀部座標，d 面向）；item：手上拿的零食（"biscuit" 狗餅乾、"carrot" 紅蘿蔔、"fish" 小魚乾），
    k 是零食還剩多少（吃掉時變小）；long：手臂往鏡頭伸、畫面上看起來長一點的倍數"""
    tc, skin = lk["top_c"], lk["skin"]
    with _Frame(p, x, y, s, d):
        far = REACH * long + 0.02
        dx, dy = hand[0] - sh[0], hand[1] - sh[1]
        n = math.hypot(dx, dy)
        if n > far:                                                         # 碰不到：手停在伸直的地方
            hand = (sh[0] + dx / n * far, sh[1] + dy / n * far)
        el = _ik(sh, hand, 0.29 * long, 0.27 * long, bend=bend)
        sleeve = dark(tc, 0.05)
        short = lk["top"] in ("tee", "stripe")
        _stroke(p, [sh, el], sleeve, 0.088)
        if short:
            _stroke(p, [el, hand], skin, 0.062)
            _stroke(p, [sh, (sh[0] + (el[0] - sh[0]) * 0.55, sh[1] + (el[1] - sh[1]) * 0.55)], sleeve, 0.096)
        else:
            mid = (hand[0] - (hand[0] - el[0]) * 0.18, hand[1] - (hand[1] - el[1]) * 0.18)
            _stroke(p, [el, mid], sleeve, 0.075)
            _stroke(p, [mid, hand], skin, 0.058)
        if item and k > 0.02:
            _snack(p, item, hand[0] + 0.05, hand[1] - 0.008, k)
        _ell(p, hand[0], hand[1], 0.042, 0.032, skin)                      # 手
        p.setPen(QPen(C(dark(skin, 0.25), 140), 0.005, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        for i in range(3):                                                  # 指縫
            p.drawLine(QPointF(hand[0] + 0.012 - i * 0.014, hand[1] - 0.026), QPointF(hand[0] + 0.016 - i * 0.014, hand[1] - 0.012))
        p.setPen(Qt.NoPen)


SNACK_K = 1.5                        # 零食畫大一點（實際大小在畫面上只有幾個像素）


def paint_snack(p, kind, x, y, s, k=1.0):
    """零食畫在場景座標 (x, y)（丟過去的時候）；s 每公尺像素"""
    with _Frame(p, x, y, s, 1):
        _snack(p, kind, 0.0, 0.0, k)


def _snack(p, kind, x, y, k):
    """零食（臀部座標，y 朝上）：狗餅乾（骨頭形）、紅蘿蔔、小魚乾；k＝剩多少"""
    p.save()
    p.translate(x, y)
    p.scale(k * SNACK_K, k * SNACK_K)
    if kind == "carrot":
        car = _path([(-0.012, 0.012), (0.012, 0.012), (0.0, -0.075)])
        p.fillPath(car, C("#e8822a"))
        p.setPen(QPen(C("#b85a1a"), 0.004))
        for i in range(3):
            p.drawLine(QPointF(-0.008, -0.01 - i * 0.02), QPointF(0.004, -0.008 - i * 0.02))
        p.setPen(QPen(C("#4a9a3a"), 0.008, Qt.SolidLine, Qt.RoundCap))
        for a in (-0.02, 0.0, 0.02):
            p.drawLine(QPointF(0, 0.012), QPointF(a, 0.04))
        p.setPen(Qt.NoPen)
    elif kind == "fish":
        body = QPainterPath()
        body.moveTo(-0.04, 0.0)
        body.quadTo(QPointF(0.0, 0.022), QPointF(0.035, 0.0))
        body.quadTo(QPointF(0.0, -0.022), QPointF(-0.04, 0.0))
        p.fillPath(body, C("#b8bcc4"))
        p.fillPath(_path([(-0.035, 0.0), (-0.06, 0.016), (-0.06, -0.016)]), C("#9aa0aa"))
        _ell(p, 0.022, 0.004, 0.003, 0.003, "#2a2a2a")
    else:                                                                   # 骨頭形的狗餅乾
        col = "#c8945a"
        p.fillRect(QRectF(-0.035, -0.008, 0.07, 0.016), C(col))
        for bx in (-0.035, 0.035):
            for by in (-0.009, 0.009):
                _ell(p, bx, by, 0.012, 0.012, col)
    p.restore()


def _side_body(p, lk, pose, tv, hs, lean, nod, t, seat, crouch=0.0, look_back=False):
    _side_arm(p, lk, pose, tv, lean, t, near=False, crouch=crouch)
    # 腿：後面那隻腿深一點，翹腳的人把近的那隻腿疊在上面
    for far in (True, False):
        off = -0.035 if far else 0.0
        pc = dark(lk["pants"], 0.28) if far else lk["pants"]
        cross = lk["legs"] and not far and seat != "stool"
        p.save()
        p.translate(off, 0)
        if cross:
            thigh = QPainterPath()
            thigh.moveTo(-0.08, 0.02)
            thigh.lineTo(0.40, 0.10)
            thigh.quadTo(0.49, 0.13, 0.47, 0.2)
            thigh.quadTo(0.44, 0.245, 0.38, 0.235)
            thigh.lineTo(0.0, 0.19)
            thigh.lineTo(-0.1, 0.12)
            thigh.closeSubpath()
            p.fillPath(thigh, C(pc))
            shin = _path([(0.40, 0.12), (0.47, 0.19), (0.62, -0.12), (0.55, -0.17)])
            p.fillPath(shin, C(pc))
            p.save()
            p.translate(0.6, -0.16)
            p.rotate(-62)
            _shoe(p, lk["shoes"], 0.0, 0.0, 0.9)
            p.restore()
        else:
            thigh = QPainterPath()
            thigh.moveTo(-0.09, 0.12)
            thigh.lineTo(-0.07, 0.0)
            thigh.lineTo(0.42, 0.0)
            thigh.quadTo(0.50, 0.02, 0.49, 0.085)
            thigh.quadTo(0.47, 0.145, 0.40, 0.145)
            thigh.lineTo(0.02, 0.17)
            thigh.closeSubpath()
            p.fillPath(thigh, vgrad(0.17, 0.0, [(0, C(light(pc, 0.08))), (1, C(dark(pc, 0.12)))]))
            shin = _path([(0.375, 0.04), (0.488, 0.065), (0.47, -hs + 0.095), (0.385, -hs + 0.095)])
            p.fillPath(shin, hgrad(0.38, 0.49, [(0, C(dark(pc, 0.1))), (1, C(pc))]))
            _shoe(p, lk["shoes"] if not far else dark(lk["shoes"], 0.25), 0.37, -hs, 1.0)
        p.restore()
    p.save()
    p.rotate(-math.degrees(lean))
    if crouch:                                                              # 往鏡頭彎：上半身變短、頭跟著脖子下來
        p.save()
        p.scale(1, 1 - crouch)
        _side_torso(p, lk)
        p.restore()
        p.translate(0, -0.6 * crouch)
    else:
        _side_torso(p, lk)
    p.translate(0.03, 0.6)
    if look_back:                                                           # 轉頭看椅子後面的動物
        p.scale(-1, 1)
    p.rotate(-math.degrees(nod * 0.6))
    p.translate(-0.03, -0.6)
    _side_head(p, lk, t, pose)
    p.restore()


def _shoe(p, col, x, y, k):
    path = QPainterPath()
    path.moveTo(x, y + 0.095 * k)
    path.lineTo(x + 0.11 * k, y + 0.095 * k)
    path.quadTo(x + 0.215 * k, y + 0.07 * k, x + 0.22 * k, y + 0.022 * k)
    path.lineTo(x + 0.22 * k, y)
    path.lineTo(x - 0.008, y)
    path.closeSubpath()
    p.fillPath(path, C(col))
    p.fillRect(QRectF(x - 0.008, y, 0.228 * k, 0.018 * k), C(dark(col, 0.35) if col in ("#f0ede6", "#b8a48a") else light(col, 0.25)))


def _side_torso(p, lk):
    tc, kind = lk["top_c"], lk["top"]
    body = QPainterPath()
    body.moveTo(-0.11, 0.0)
    body.cubicTo(-0.15, 0.12, -0.135, 0.36, -0.118, 0.48)
    body.quadTo(-0.10, 0.578, -0.02, 0.588)
    body.quadTo(0.07, 0.59, 0.10, 0.545)
    body.cubicTo(0.145, 0.465, 0.133, 0.34, 0.126, 0.26)
    body.cubicTo(0.12, 0.16, 0.142, 0.08, 0.10, 0.0)
    body.closeSubpath()
    if kind == "coat":
        hem = _path([(-0.135, 0.12), (-0.15, -0.02), (0.08, 0.06), (0.2, 0.05), (0.2, 0.13), (0.1, 0.18)])
        p.fillPath(hem, C(dark(tc, 0.1)))
    p.fillPath(body, hgrad(-0.14, 0.14, [(0, C(dark(tc, 0.22))), (0.55, C(tc)), (1, C(light(tc, 0.08)))]))
    p.save()
    p.setClipPath(body)
    if kind == "stripe":
        for i in range(9):
            p.fillRect(QRectF(-0.2, 0.03 + i * 0.062, 0.4, 0.026), C(lk["top_c2"]))
    elif kind == "knit":
        p.fillRect(QRectF(-0.2, 0.0, 0.4, 0.045), C(dark(tc, 0.14)))
        p.setPen(QPen(C(dark(tc, 0.1), 140), 0.006))
        for i in range(10):
            p.drawLine(QPointF(-0.2, 0.06 + i * 0.05), QPointF(0.2, 0.06 + i * 0.05))
        p.setPen(Qt.NoPen)
    elif kind == "shirt":
        p.setPen(QPen(C(dark(tc, 0.3)), 0.006))
        p.drawLine(QPointF(0.11, 0.5), QPointF(0.115, 0.05))
        p.setPen(Qt.NoPen)
    elif kind == "coat":
        p.setPen(QPen(C(dark(tc, 0.35)), 0.01))
        p.drawLine(QPointF(0.05, 0.57), QPointF(0.115, 0.36))
        p.drawLine(QPointF(0.115, 0.36), QPointF(0.12, 0.02))
        p.setPen(Qt.NoPen)
        p.fillPath(_path([(0.04, 0.575), (0.10, 0.545), (0.112, 0.40)]), C(lk["top_c2"]))
    p.restore()
    # 脖子
    p.fillPath(_path([(-0.005, 0.55), (0.07, 0.55), (0.075, 0.66), (0.0, 0.66)]), C(dark(lk["skin"], 0.12)))
    if kind == "hoodie":
        _ell(p, -0.065, 0.585, 0.075, 0.045, dark(tc, 0.12))
        p.setPen(QPen(C(light(tc, 0.3)), 0.008))
        p.drawLine(QPointF(0.085, 0.55), QPointF(0.095, 0.44))
        p.setPen(Qt.NoPen)
    elif kind == "shirt":
        p.fillPath(_path([(0.0, 0.6), (0.075, 0.61), (0.1, 0.555), (0.04, 0.57)]), C(light(tc, 0.25)))
    elif kind in ("knit", "tee", "stripe"):
        p.fillPath(_path([(-0.01, 0.58), (0.08, 0.585), (0.085, 0.565), (-0.01, 0.565)]), C(dark(tc, 0.15)))
    elif kind == "coat":
        p.fillPath(_path([(-0.04, 0.6), (0.06, 0.62), (0.09, 0.57), (-0.06, 0.56)]), C(dark(tc, 0.2)))


def _side_head(p, lk, t, pose):
    skin, hc, hair = lk["skin"], lk["hair_c"], lk["hair"]
    if hair == "long":
        back = QPainterPath()
        back.moveTo(0.02, 0.86)
        back.cubicTo(-0.09, 0.86, -0.11, 0.72, -0.12, 0.58)
        back.quadTo(-0.125, 0.48, -0.09, 0.44)
        back.quadTo(-0.03, 0.47, 0.0, 0.56)
        back.lineTo(0.03, 0.7)
        back.closeSubpath()
        p.fillPath(back, C(dark(hc, 0.1)))
    head = QPainterPath()
    head.moveTo(-0.045, 0.655)
    head.cubicTo(-0.085, 0.70, -0.08, 0.83, 0.02, 0.865)
    head.cubicTo(0.09, 0.885, 0.135, 0.83, 0.135, 0.78)
    head.lineTo(0.137, 0.757)
    head.quadTo(0.141, 0.747, 0.146, 0.737)
    head.lineTo(0.165, 0.71)
    head.quadTo(0.166, 0.699, 0.149, 0.699)
    head.quadTo(0.153, 0.689, 0.148, 0.681)
    head.quadTo(0.151, 0.672, 0.144, 0.666)
    head.quadTo(0.143, 0.648, 0.126, 0.64)
    head.quadTo(0.08, 0.627, 0.045, 0.646)
    head.lineTo(0.0, 0.645)
    head.closeSubpath()
    p.fillPath(head, hgrad(-0.08, 0.16, [(0, C(dark(skin, 0.1))), (0.6, C(skin)), (1, C(light(skin, 0.06)))]))
    g = QRadialGradient(QPointF(0.098, 0.703), 0.03)                  # 臉頰
    g.setColorAt(0, C("#e8786a", 70))
    g.setColorAt(1, C("#e8786a", 0))
    p.setBrush(QBrush(g))
    p.drawEllipse(QPointF(0.098, 0.703), 0.03, 0.03)
    p.setPen(QPen(C(dark(skin, 0.35)), 0.006, Qt.SolidLine, Qt.RoundCap))
    if pose == "pet":                                                   # 摸動物：笑開的嘴、彎彎的眼睛
        p.setBrush(Qt.NoBrush)
        mouth = QPainterPath()
        mouth.moveTo(0.124, 0.682)
        mouth.quadTo(0.138, 0.664, 0.15, 0.684)
        p.drawPath(mouth)
        p.setPen(QPen(C("#2a1d18"), 0.0065, Qt.SolidLine, Qt.RoundCap))
        eye = QPainterPath()
        eye.moveTo(0.104, 0.741)
        eye.quadTo(0.114, 0.754, 0.126, 0.742)
        p.drawPath(eye)
        p.setPen(Qt.NoPen)
    else:
        p.drawLine(QPointF(0.136, 0.676), QPointF(0.146, 0.677))        # 嘴
    p.setPen(Qt.NoPen)
    down = pose in ("read", "phone", "write", "laptop")
    if pose == "pet":
        pass
    elif blinking(lk, t) or pose == "phone":
        p.setPen(QPen(C("#2a1d18"), 0.006, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(0.104, 0.744), QPointF(0.124, 0.742))
        p.setPen(Qt.NoPen)
    else:
        _ell(p, 0.116, 0.746 - (0.004 if down else 0), 0.0085, 0.0075, "#241915")
        _ell(p, 0.119, 0.749 - (0.004 if down else 0), 0.0025, 0.0025, "#ffffff")
    p.setPen(QPen(C(dark(hc, 0.1)), 0.008, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(0.098, 0.770), QPointF(0.132, 0.773))            # 眉毛
    p.setPen(Qt.NoPen)
    if lk["beard"]:
        b = QPainterPath()
        b.moveTo(0.03, 0.70)
        b.quadTo(0.05, 0.655, 0.10, 0.665)
        b.lineTo(0.147, 0.68)
        b.quadTo(0.15, 0.645, 0.125, 0.635)
        b.quadTo(0.07, 0.62, 0.02, 0.66)
        b.closeSubpath()
        p.fillPath(b, C(hc, 210))
    ear = hair in ("short", "crop", "pony", "bun", "curly")
    if not ear:
        _ear(p, skin)
    _side_hair(p, hair, hc)
    if ear:
        _ear(p, skin)
    if lk["beanie"]:
        cap = QPainterPath()
        cap.moveTo(-0.085, 0.76)
        cap.cubicTo(-0.09, 0.92, 0.12, 0.94, 0.14, 0.79)
        cap.closeSubpath()
        p.fillPath(cap, C(lk["top_c2"]))
        p.fillRect(QRectF(-0.09, 0.755, 0.235, 0.035), C(dark(lk["top_c2"], 0.15)))
    if lk["glasses"]:
        p.setPen(QPen(C("#1e1a18"), 0.006))
        p.setBrush(C("#cfe6f0", 40))
        p.drawRoundedRect(QRectF(0.105, 0.733, 0.034, 0.027), 0.008, 0.008)
        p.drawLine(QPointF(0.105, 0.752), QPointF(0.03, 0.748))
        p.setPen(Qt.NoPen)


def _ear(p, skin):
    _ell(p, 0.02, 0.735, 0.018, 0.028, dark(skin, 0.08))
    p.setPen(QPen(C(dark(skin, 0.3)), 0.004))
    p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(0.01, 0.715, 0.02, 0.04), 60 * 16, 220 * 16)
    p.setPen(Qt.NoPen)


def _side_hair(p, hair, hc):
    path = QPainterPath()
    if hair in ("short", "crop", "pony", "bun"):
        t = 0.6 if hair == "crop" else 1.0
        path.moveTo(-0.05, 0.68)
        path.cubicTo(-0.09 - 0.005 * t, 0.73, -0.088 - 0.006 * t, 0.845, 0.01, 0.875 + 0.012 * t)
        path.cubicTo(0.09, 0.9 + 0.01 * t, 0.15, 0.85, 0.142, 0.80 - (0.0 if hair != "crop" else -0.01))
        if hair in ("pony", "bun"):
            path.quadTo(0.11, 0.82, 0.085, 0.80)
            path.quadTo(0.06, 0.785, 0.05, 0.76)
        else:
            path.quadTo(0.11, 0.808, 0.08, 0.792)
            path.quadTo(0.052, 0.777, 0.046, 0.745)
        path.lineTo(0.04, 0.712)
        path.lineTo(0.026, 0.712)
        path.quadTo(0.0, 0.775, -0.022, 0.705)
        path.lineTo(-0.036, 0.664)
        path.closeSubpath()
        p.fillPath(path, C(hc))
        if hair == "pony":
            tail = QPainterPath()
            tail.moveTo(-0.07, 0.81)
            tail.cubicTo(-0.15, 0.80, -0.17, 0.70, -0.14, 0.58)
            tail.cubicTo(-0.12, 0.66, -0.1, 0.74, -0.06, 0.76)
            tail.closeSubpath()
            p.fillPath(tail, C(hc))
            _ell(p, -0.07, 0.79, 0.018, 0.022, dark(hc, 0.3))
        elif hair == "bun":
            _ell(p, -0.045, 0.885, 0.05, 0.045, hc)
    elif hair == "curly":
        cap = QPainterPath()
        cap.moveTo(-0.06, 0.66)
        cap.cubicTo(-0.11, 0.74, -0.09, 0.88, 0.02, 0.895)
        cap.cubicTo(0.11, 0.905, 0.155, 0.85, 0.14, 0.795)
        cap.quadTo(0.1, 0.8, 0.075, 0.79)
        cap.quadTo(0.045, 0.77, 0.04, 0.72)
        cap.lineTo(-0.03, 0.66)
        cap.closeSubpath()
        p.fillPath(cap, C(hc))
        for i in range(9):                                                   # 外緣一圈小捲
            a = math.pi * (0.2 + 0.85 * i / 8)
            _ell(p, 0.025 + 0.098 * math.cos(a), 0.775 + 0.112 * math.sin(a), 0.026, 0.024, light(hc, 0.06) if i % 2 else hc)
    else:                                                                    # bob、long
        path.moveTo(-0.075, 0.635)
        path.cubicTo(-0.105, 0.72, -0.095, 0.855, 0.01, 0.882)
        path.cubicTo(0.10, 0.905, 0.157, 0.84, 0.147, 0.79)
        path.quadTo(0.12, 0.792, 0.097, 0.782)
        path.quadTo(0.07, 0.76, 0.074, 0.70)
        path.quadTo(0.078, 0.655, 0.062, 0.625 if hair == "bob" else 0.6)
        path.quadTo(0.0, 0.615, -0.075, 0.635)
        path.closeSubpath()
        p.fillPath(path, C(hc))
    p.setPen(QPen(C(light(hc, 0.25), 150), 0.008, Qt.SolidLine, Qt.RoundCap))     # 頭髮的光澤
    p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(-0.05, 0.75, 0.14, 0.12), 60 * 16, 60 * 16)
    p.setPen(Qt.NoPen)


def _side_arm(p, lk, pose, tv, lean, t, near, crouch=0.0):
    tc, skin = lk["top_c"], lk["skin"]
    sh = _rot(0.0, 0.5 * (1 - crouch), -lean)
    hand = side_hand(pose, tv, t, lk)
    if not near:
        hand = (hand[0] - 0.05, hand[1] + (0.0 if pose != "read" else 0.02))
    el = _ik(sh, hand, 0.29, 0.27, bend=1)
    sleeve = dark(tc, 0.3) if not near else dark(tc, 0.05)
    short = lk["top"] in ("tee", "stripe")
    sk = dark(skin, 0.22) if not near else skin
    _stroke(p, [sh, el], sleeve, 0.088)
    mid = ((el[0] + hand[0]) / 2, (el[1] + hand[1]) / 2)
    if short:
        _stroke(p, [el, hand], sk, 0.062)
        _stroke(p, [sh, (sh[0] + (el[0] - sh[0]) * 0.55, sh[1] + (el[1] - sh[1]) * 0.55)], sleeve, 0.096)
    else:
        _stroke(p, [el, mid, hand], sleeve, 0.075)
        _stroke(p, [(hand[0] - (hand[0] - el[0]) * 0.12, hand[1] - (hand[1] - el[1]) * 0.12), hand],
                dark(sleeve, 0.12) if lk["top"] == "knit" else sleeve, 0.078)
    _ell(p, hand[0] + 0.035, hand[1] + 0.005, 0.045, 0.03, sk)                 # 手
    if near:
        if pose == "read":
            p.save()
            p.translate(hand[0] + 0.03, hand[1] + 0.02)
            p.rotate(62)
            p.fillRect(QRectF(-0.11, -0.015, 0.22, 0.03), C(mix("#7a3a30", "#3a5a6a", lk["phase"] / 10)))
            p.fillRect(QRectF(-0.105, 0.012, 0.21, 0.012), C("#f2ead8"))
            p.restore()
        elif pose == "phone":
            p.save()
            p.translate(hand[0] + 0.05, hand[1] + 0.03)
            p.rotate(50)
            p.fillRect(QRectF(-0.04, -0.008, 0.08, 0.016), C("#1a1a1e"))
            p.restore()
        elif pose == "write":
            _stroke(p, [(hand[0] + 0.03, hand[1] + 0.01), (hand[0] + 0.06, hand[1] + 0.08)], "#2a3a6a", 0.012)


# ───────────────────────── 正面 ─────────────────────────
def paint_front(p, x, y, s, lk, pose, tv, t=0.0, part="body"):
    """正面坐姿（沙發卡座、書牆長桌：面向我們，前面一張桌子）。part "body" 在桌子前面畫，"arm" 在桌子後面畫"""
    with _Frame(p, x, y, s, 1):
        if part == "body":
            _front_body(p, lk, pose, tv, t)
        else:
            _front_arms(p, lk, pose, tv, t)


def paint_front_legs(p, x, y, s, lk, hs):
    """正面坐姿的腿（從椅面往下到地板；桌子會蓋掉一部分）"""
    with _Frame(p, x, y, s, 1):
        pc = lk["pants"]
        for d in (-1, 1):
            p.fillPath(_path([(d * 0.02, 0.0), (d * 0.13, 0.0), (d * 0.12, -hs + 0.09), (d * 0.035, -hs + 0.09)]),
                       hgrad(-0.15, 0.15, [(0, C(dark(pc, 0.15))), (0.5, C(pc)), (1, C(dark(pc, 0.2)))]))
            _ell(p, d * 0.075, 0.0, 0.068, 0.06, light(pc, 0.06))                # 膝蓋（大腿往我們這邊伸，只看到膝蓋）
            _ell(p, d * 0.08, -hs + 0.04, 0.055, 0.045, lk["shoes"])


def _front_torso_path():
    b = QPainterPath()
    b.moveTo(-0.16, -0.02)
    b.lineTo(-0.17, 0.35)
    b.cubicTo(-0.18, 0.50, -0.205, 0.555, -0.13, 0.578)
    b.quadTo(-0.07, 0.592, -0.045, 0.598)
    b.lineTo(0.045, 0.598)
    b.quadTo(0.07, 0.592, 0.13, 0.578)
    b.cubicTo(0.205, 0.555, 0.18, 0.50, 0.17, 0.35)
    b.lineTo(0.16, -0.02)
    b.closeSubpath()
    return b


def _front_body(p, lk, pose, tv, t):
    tc, kind, skin, hc, hair = lk["top_c"], lk["top"], lk["skin"], lk["hair_c"], lk["hair"]
    nod = NOD.get(pose, 0) * 0.08
    if hair == "long":
        back = QPainterPath()
        back.moveTo(-0.1, 0.8)
        back.cubicTo(-0.13, 0.66, -0.15, 0.5, -0.12, 0.44)
        back.lineTo(0.12, 0.44)
        back.cubicTo(0.15, 0.5, 0.13, 0.66, 0.1, 0.8)
        back.closeSubpath()
        p.fillPath(back, C(dark(hc, 0.15)))
    elif hair == "bob":
        _ell(p, 0.0, 0.73, 0.1, 0.12, dark(hc, 0.12))
    body = _front_torso_path()
    p.fillPath(body, hgrad(-0.2, 0.2, [(0, C(dark(tc, 0.2))), (0.45, C(light(tc, 0.05))), (1, C(dark(tc, 0.12)))]))
    p.save()
    p.setClipPath(body)
    if kind == "stripe":
        for i in range(10):
            p.fillRect(QRectF(-0.25, -0.01 + i * 0.062, 0.5, 0.026), C(lk["top_c2"]))
    elif kind == "knit":
        p.setPen(QPen(C(dark(tc, 0.12), 120), 0.005))
        for i in range(-6, 7):
            p.drawLine(QPointF(i * 0.03, -0.02), QPointF(i * 0.03, 0.56))
        p.setPen(Qt.NoPen)
    elif kind == "coat":
        p.fillPath(_path([(-0.06, 0.6), (0.06, 0.6), (0.02, 0.2), (-0.02, 0.2)]), C(lk["top_c2"]))
        p.setPen(QPen(C(dark(tc, 0.35)), 0.008))
        p.drawLine(QPointF(-0.06, 0.6), QPointF(-0.015, 0.2))
        p.drawLine(QPointF(0.06, 0.6), QPointF(0.015, 0.2))
        p.setPen(Qt.NoPen)
    elif kind == "shirt":
        p.setPen(QPen(C(dark(tc, 0.3)), 0.005))
        p.drawLine(QPointF(0, 0.56), QPointF(0, 0.0))
        p.setPen(Qt.NoPen)
        for i in range(4):
            _ell(p, 0.0, 0.5 - i * 0.1, 0.006, 0.006, dark(tc, 0.3))
    p.restore()
    # 脖子與領口
    p.fillPath(_path([(-0.038, 0.56), (0.038, 0.56), (0.04, 0.665), (-0.04, 0.665)]), C(dark(skin, 0.14)))
    if kind in ("tee", "stripe"):
        _ell(p, 0.0, 0.592, 0.05, 0.03, dark(skin, 0.1))
        p.setPen(QPen(C(dark(tc, 0.2)), 0.01))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(-0.05, 0.562, 0.1, 0.06), 180 * 16, 180 * 16)
        p.setPen(Qt.NoPen)
    elif kind == "knit":
        p.fillPath(_path([(-0.055, 0.6), (0.055, 0.6), (0.04, 0.575), (-0.04, 0.575)]), C(dark(tc, 0.15)))
    elif kind == "shirt":
        p.fillPath(_path([(-0.045, 0.61), (0.0, 0.565), (-0.06, 0.545)]), C(light(tc, 0.3)))
        p.fillPath(_path([(0.045, 0.61), (0.0, 0.565), (0.06, 0.545)]), C(light(tc, 0.3)))
    elif kind == "hoodie":
        hood = QPainterPath()
        hood.moveTo(-0.11, 0.59)
        hood.quadTo(0.0, 0.53, 0.11, 0.59)
        hood.quadTo(0.0, 0.62, -0.11, 0.59)
        p.fillPath(hood, C(dark(tc, 0.15)))
        p.setPen(QPen(C(light(tc, 0.35)), 0.007))
        p.drawLine(QPointF(-0.03, 0.57), QPointF(-0.035, 0.45))
        p.drawLine(QPointF(0.03, 0.57), QPointF(0.035, 0.45))
        p.setPen(Qt.NoPen)
    # 上臂（袖子）
    for d in (-1, 1):
        _stroke(p, [(d * 0.15, 0.52), (d * 0.19, tv + 0.06)], dark(tc, 0.12), 0.085)
    p.save()
    p.translate(0, 0.62)
    p.rotate(0)
    p.translate(0, -0.62 - nod)
    _front_head(p, lk, pose, t)
    p.restore()


def _front_head(p, lk, pose, t):
    skin, hc, hair = lk["skin"], lk["hair_c"], lk["hair"]
    for d in (-1, 1):
        _ell(p, d * 0.079, 0.745, 0.016, 0.026, dark(skin, 0.1))
    face = QPainterPath()
    face.moveTo(0.0, 0.862)
    face.cubicTo(0.06, 0.862, 0.082, 0.81, 0.08, 0.75)
    face.cubicTo(0.078, 0.68, 0.04, 0.642, 0.0, 0.642)
    face.cubicTo(-0.04, 0.642, -0.078, 0.68, -0.08, 0.75)
    face.cubicTo(-0.082, 0.81, -0.06, 0.862, 0.0, 0.862)
    p.fillPath(face, vgrad(0.86, 0.64, [(0, C(skin)), (1, C(dark(skin, 0.06)))]))
    for d in (-1, 1):
        g = QRadialGradient(QPointF(d * 0.047, 0.713), 0.026)
        g.setColorAt(0, C("#e8786a", 60))
        g.setColorAt(1, C("#e8786a", 0))
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(d * 0.047, 0.713), 0.026, 0.026)
    down = pose in ("read", "phone", "write", "laptop")
    for d in (-1, 1):
        if blinking(lk, t) or pose == "phone":
            p.setPen(QPen(C("#2a1d18"), 0.006, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(d * 0.032 - 0.012, 0.735, 0.024, 0.016), 200 * 16, 140 * 16)
            p.setPen(Qt.NoPen)
        else:
            _ell(p, d * 0.032, 0.748 - (0.006 if down else 0), 0.009, 0.0105, "#241915")
            _ell(p, d * 0.032 + 0.003, 0.752 - (0.006 if down else 0), 0.0028, 0.0028, "#ffffff")
        p.setPen(QPen(C(dark(hc, 0.05)), 0.008, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(d * 0.018, 0.776), QPointF(d * 0.05, 0.773))
        p.setPen(Qt.NoPen)
    p.setPen(QPen(C(dark(skin, 0.22)), 0.006, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(0.004, 0.74), QPointF(0.006, 0.712))
    p.setPen(QPen(C("#a8504a"), 0.007, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    smile = 0.006 if pose in ("chat", "rest") else 0.002
    m = QPainterPath()
    m.moveTo(-0.016, 0.69)
    m.quadTo(0.0, 0.69 - smile * 2, 0.016, 0.69)
    p.drawPath(m)
    p.setPen(Qt.NoPen)
    if lk["beard"]:
        b = QPainterPath()
        b.moveTo(-0.078, 0.73)
        b.cubicTo(-0.07, 0.66, -0.03, 0.64, 0.0, 0.64)
        b.cubicTo(0.03, 0.64, 0.07, 0.66, 0.078, 0.73)
        b.quadTo(0.05, 0.69, 0.02, 0.705)
        b.lineTo(-0.02, 0.705)
        b.quadTo(-0.05, 0.69, -0.078, 0.73)
        p.fillPath(b, C(hc, 200))
    if lk["glasses"]:
        p.setPen(QPen(C("#1e1a18"), 0.006))
        p.setBrush(C("#cfe6f0", 40))
        for d in (-1, 1):
            p.drawRoundedRect(QRectF(d * 0.032 - 0.022, 0.733, 0.044, 0.032), 0.01, 0.01)
        p.drawLine(QPointF(-0.01, 0.752), QPointF(0.01, 0.752))
        p.setPen(Qt.NoPen)
    _front_hair(p, hair, hc)
    if lk["beanie"]:
        cap = QPainterPath()
        cap.moveTo(-0.088, 0.79)
        cap.cubicTo(-0.09, 0.93, 0.09, 0.93, 0.088, 0.79)
        cap.closeSubpath()
        p.fillPath(cap, C(lk["top_c2"]))
        p.fillRect(QRectF(-0.09, 0.78, 0.18, 0.035), C(dark(lk["top_c2"], 0.15)))


def _front_hair(p, hair, hc):
    path = QPainterPath()
    if hair == "curly":
        for i in range(13):
            a = math.pi * (-0.05 + 1.1 * i / 12)
            _ell(p, 0.085 * math.cos(a), 0.79 + 0.08 * math.sin(a), 0.038, 0.035, mix(hc, "#000000", 0.08 * (i % 3)))
        return
    path.moveTo(-0.084, 0.73 if hair not in ("bob", "long") else 0.66)
    path.cubicTo(-0.095, 0.86, -0.05, 0.895, 0.0, 0.895)
    path.cubicTo(0.05, 0.895, 0.095, 0.86, 0.084, 0.73 if hair not in ("bob", "long") else 0.66)
    if hair in ("bob", "long"):
        path.lineTo(0.064, 0.66)
        path.quadTo(0.07, 0.78, 0.03, 0.8)
        path.quadTo(-0.02, 0.79, -0.06, 0.775)
        path.quadTo(-0.065, 0.72, -0.064, 0.66)
    elif hair in ("pony", "bun"):
        path.quadTo(0.07, 0.83, 0.0, 0.835)
        path.quadTo(-0.07, 0.83, -0.084, 0.73)
    else:
        path.quadTo(0.078, 0.8, 0.05, 0.81)
        path.quadTo(0.0, 0.8, -0.04, 0.818)
        path.quadTo(-0.075, 0.81, -0.084, 0.73)
    path.closeSubpath()
    p.fillPath(path, C(hc))
    if hair == "bun":
        _ell(p, 0.0, 0.915, 0.045, 0.038, hc)
    p.setPen(QPen(C(light(hc, 0.25), 140), 0.008, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(-0.06, 0.8, 0.09, 0.08), 90 * 16, 60 * 16)
    p.setPen(Qt.NoPen)


def _front_arms(p, lk, pose, tv, t):
    tc, skin = lk["top_c"], lk["skin"]
    short = lk["top"] in ("tee", "stripe")
    fore = skin if short else tc
    if pose == "laptop":
        lid = QRectF(-0.17, tv + 0.005, 0.34, 0.23)
        p.setBrush(vgrad(tv, tv + 0.23, [(0, C("#9aa0a8")), (1, C("#c8ccd2"))]))
        p.drawRoundedRect(lid, 0.012, 0.012)
        _ell(p, 0.0, tv + 0.12, 0.022, 0.022, light("#c8ccd2", 0.3))
        return
    if pose == "read":
        for d in (-1, 1):
            _stroke(p, [(d * 0.19, tv + 0.06), (d * 0.14, tv + 0.12)], fore, 0.07)
        p.save()
        p.translate(0, tv + 0.2)
        cov = mix("#7a3a30", "#3a5a6a", lk["phase"] / 10)
        p.fillRect(QRectF(-0.15, -0.1, 0.3, 0.2), C(cov))
        p.fillRect(QRectF(-0.14, -0.09, 0.135, 0.18), C("#f2ead8"))
        p.fillRect(QRectF(0.005, -0.09, 0.135, 0.18), C("#ebe2cc"))
        p.restore()
        for d in (-1, 1):
            _ell(p, d * 0.15, tv + 0.15, 0.03, 0.035, skin)
        return
    for d in (-1, 1):
        hx = d * (0.1 if pose != "phone" else 0.045)
        hy = tv + (0.01 if pose != "phone" else 0.05)
        _stroke(p, [(d * 0.19, tv + 0.05), (hx, hy)], fore, 0.07)
        _ell(p, hx, hy, 0.038, 0.028, skin)
    if pose == "phone":
        p.fillRect(QRectF(-0.03, tv + 0.04, 0.06, 0.05), C("#1a1a1e"))
    elif pose == "write":
        p.fillPath(_path([(-0.12, tv + 0.0), (0.12, tv + 0.0), (0.1, tv + 0.03), (-0.1, tv + 0.03)]), C("#f4efe2"))
        _stroke(p, [(0.1, tv + 0.01), (0.12, tv + 0.08)], "#2a3a6a", 0.012)


# ───────────────────────── 背面 ─────────────────────────
def paint_back(p, x, y, s, lk, t=0.0, tilt=0.0, reach_side=0, crouch=0.0):
    """背對我們坐在高腳椅上（窗邊吧台：面向窗戶）。x, y＝臀部在椅面上；
    tilt：上半身往旁邊彎（去摸高腳椅旁邊的動物，_rot 的方向），reach_side 那隻手由 paint_reach_arm 另外畫；
    crouch：往前彎下去（背影變短、頭低下來）"""
    with _Frame(p, x, y, s, 1):
        pc = lk["pants"]
        for d in (-1, 1):                                                    # 小腿掛在高腳椅的腳踏上
            p.fillPath(_path([(d * 0.03, 0.0), (d * 0.13, 0.0), (d * 0.12, -0.42), (d * 0.04, -0.42)]),
                       hgrad(-0.14, 0.14, [(0, C(dark(pc, 0.2))), (0.5, C(pc)), (1, C(dark(pc, 0.25)))]))
            _ell(p, d * 0.08, -0.44, 0.05, 0.035, lk["shoes"])
        p.rotate(math.degrees(tilt))
        _back_upper(p, lk, ((0.155, 0.52), (0.215, 0.32), (0.17, 0.25)), skip=reach_side, crouch=crouch,
                    head_tilt=-tilt * 0.35)                                 # 頭往回扶正一點，看著動物


STAND_SH = (0.185, 1.39)               # 站姿的肩關節（公尺，腳底中間為原點，x 往右）


def stand_shoulder(side):
    """站姿肩關節的位置（公尺；side −1 我們看過去的左手、1 右手）"""
    return side * STAND_SH[0], STAND_SH[1]


def paint_stand_back(p, x, y, s, lk, t=0.0, reach=0.0, hand=None, side=1, card=False):
    """背對我們站著（櫃檯前點單、排隊、等取餐）。x, y＝兩腳中間的地板，s＝每公尺像素。
    reach 0–1：side 那隻手往前伸到 hand（公尺，相對腳底；None＝檯面高度、身體前方），手臂往前伸所以從背後看是縮短的；
    card：伸出去的手拿著卡片（刷卡）"""
    r = random.Random(int(lk["phase"] * 1e6))
    bag = r.choice(("none", "none", "none", "pack", "tote"))
    bag_c = r.choice(("#3a3f46", "#6a4a32", "#5d6b4a", "#2c3440", "#8a5a48", "#c9b89a"))
    reach = clamp(reach, 0.0, 1.0)
    with _Frame(p, x, y, s, 1):
        sway = 0.01 * math.sin(t * 0.8 + lk["phase"])                         # 站著重心微微換腳
        breathe = 0.004 * math.sin(t * 1.7 + lk["phase"] * 2)
        p.setBrush(C("#000000", 50))
        p.drawEllipse(QPointF(0.0, 0.0), 0.26, 0.035)                        # 腳下的影子
        coat = lk["top"] == "coat"
        _stand_legs(p, lk, sway, coat)
        p.save()
        p.translate(sway, breathe)
        tx = -0.205 if side == 1 else 0.205                                 # 托特包掛在沒伸出去的那一邊
        if bag == "tote":
            p.fillPath(_path([(tx - 0.11, 0.78), (tx + 0.11, 0.78), (tx + 0.1, 1.08), (tx - 0.1, 1.08)]),
                       hgrad(tx - 0.11, tx + 0.11, [(0, C(dark(bag_c, 0.2))), (0.5, C(bag_c)), (1, C(dark(bag_c, 0.25)))]))
            p.fillRect(QRectF(tx - 0.1, 1.04, 0.2, 0.012), C(dark(bag_c, 0.3)))
        _stand_torso(p, lk, coat)
        if bag == "pack":
            _stand_backpack(p, bag_c)
        for d in (-1, 1):
            if d == side and reach > 0.001:
                continue
            _stand_arm(p, lk, d, 0.0, None)
        p.save()                                                             # 頭稍微放大一點（跟寬肩膀比例才對），以脖子為中心
        p.translate(0.0, 1.5)
        p.scale(1.1, 1.1)
        p.translate(0.0, -1.5)
        _stand_head(p, lk)
        p.restore()
        if bag == "tote":                                                    # 背帶從包經過肩膀
            _stroke(p, [(tx + (0.07 if tx < 0 else -0.07), 1.07), (tx * 0.62, 1.45)], dark(bag_c, 0.15), 0.025)
        if reach > 0.001:
            _stand_arm(p, lk, side, reach, hand, card)
        p.restore()


def _rrect(x0, y0, x1, y1, r):
    path = QPainterPath()
    path.addRoundedRect(QRectF(x0, y0, x1 - x0, y1 - y0), r, r)
    return path


def _stand_legs(p, lk, sway, coat):
    pc, sh = lk["pants"], lk["shoes"]
    for d in (-1, 1):
        leg = _path([(d * 0.03 + sway, 0.86), (d * 0.165 + sway, 0.86), (d * 0.13, 0.42), (d * 0.115, 0.07),
                     (d * 0.04, 0.07), (d * 0.035, 0.45)])
        p.fillPath(leg, hgrad(-0.17, 0.17, [(0, C(dark(pc, 0.3))), (0.3, C(pc)), (0.5, C(dark(pc, 0.22))),
                                            (0.7, C(pc)), (1, C(dark(pc, 0.3)))]))
        p.setPen(QPen(C(dark(pc, 0.32), 140), 0.006))                       # 褲子側縫與膝窩的皺褶
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(d * 0.15 + sway, 0.84), QPointF(d * 0.112, 0.1))
        p.drawArc(QRectF(d * 0.08 - 0.04, 0.44, 0.08, 0.04), 200 * 16, 140 * 16)
        p.setPen(Qt.NoPen)
        p.fillPath(_rrect(d * 0.078 - 0.055, 0.0, d * 0.078 + 0.055, 0.085, 0.03),        # 鞋跟（從後面看）
                   vgrad(0.085, 0.0, [(0, C(light(sh, 0.08))), (1, C(dark(sh, 0.22)))]))
        p.fillRect(QRectF(d * 0.078 - 0.055, 0.0, 0.11, 0.016), C(dark(sh, 0.45)))
    if not coat:
        p.fillRect(QRectF(-0.17 + sway, 0.8, 0.34, 0.06), C(dark(pc, 0.12)))   # 腰頭（上衣下襬會蓋住大部分）


def _stand_torso_path(coat):
    low, w = (0.56, 0.2) if coat else (0.8, 0.178)
    b = QPainterPath()
    b.moveTo(-w, low)
    b.lineTo(w, low)
    b.cubicTo(w + 0.005, 0.95, 0.152, 1.04, 0.165, 1.2)
    b.cubicTo(0.175, 1.31, 0.218, 1.35, 0.205, 1.405)
    b.quadTo(0.18, 1.445, 0.062, 1.465)
    b.lineTo(-0.062, 1.465)
    b.quadTo(-0.18, 1.445, -0.205, 1.405)
    b.cubicTo(-0.218, 1.35, -0.175, 1.31, -0.165, 1.2)
    b.cubicTo(-0.152, 1.04, -w - 0.005, 0.95, -w, low)
    b.closeSubpath()
    return b


def _stand_torso(p, lk, coat):
    tc, kind, skin = lk["top_c"], lk["top"], lk["skin"]
    body = _stand_torso_path(coat)
    low = 0.56 if coat else 0.8
    p.fillPath(body, hgrad(-0.22, 0.22, [(0, C(dark(tc, 0.3))), (0.22, C(dark(tc, 0.06))), (0.5, C(light(tc, 0.04))),
                                         (0.78, C(dark(tc, 0.05))), (1, C(dark(tc, 0.32)))]))
    p.save()
    p.setClipPath(body)
    p.fillRect(QRectF(-0.25, low, 0.5, 0.5), vgrad(low, low + 0.5, [(0, C("#000000", 60)), (1, C("#000000", 0))]))   # 下半身暗一點
    if kind == "stripe":
        for i in range(16):
            p.fillRect(QRectF(-0.25, low + 0.02 + i * 0.058, 0.5, 0.024), C(lk["top_c2"], 225))
    elif kind == "knit":
        p.setPen(QPen(C(dark(tc, 0.16), 130), 0.006))
        for i in range(-8, 9):
            p.drawLine(QPointF(i * 0.025, low), QPointF(i * 0.023, 1.47))
        p.setPen(Qt.NoPen)
        p.fillRect(QRectF(-0.25, low, 0.5, 0.05), C(dark(tc, 0.14)))         # 羅紋下襬
    elif kind == "shirt":
        p.setPen(QPen(C(dark(tc, 0.28), 170), 0.006))
        p.setBrush(Qt.NoBrush)
        yoke = QPainterPath()                                                # 背後的肩片接縫與中間的褶
        yoke.moveTo(-0.2, 1.33)
        yoke.quadTo(0.0, 1.30, 0.2, 1.33)
        p.drawPath(yoke)
        p.drawLine(QPointF(0.0, 1.31), QPointF(0.0, 1.22))
        p.setPen(Qt.NoPen)
    elif kind == "coat":
        p.fillRect(QRectF(-0.25, 1.005, 0.5, 0.03), C(dark(tc, 0.18)))       # 腰帶
        p.setPen(QPen(C(dark(tc, 0.35), 180), 0.007))
        p.drawLine(QPointF(0.0, low), QPointF(0.0, 0.78))                     # 開衩
        p.setPen(Qt.NoPen)
    elif kind == "hoodie":
        p.fillRect(QRectF(-0.25, low, 0.5, 0.06), C(dark(tc, 0.14)))         # 羅紋下襬
    p.setPen(QPen(C(dark(tc, 0.32), 90), 0.008, Qt.SolidLine, Qt.RoundCap))  # 布料的皺褶：腰後拉向兩側
    p.setBrush(Qt.NoBrush)
    for d in (-1, 1):
        f = QPainterPath()
        f.moveTo(d * 0.03, low + 0.12)
        f.quadTo(d * 0.1, low + 0.2, d * 0.15, low + 0.3)
        p.drawPath(f)
        f = QPainterPath()
        f.moveTo(d * 0.06, 1.1)
        f.quadTo(d * 0.12, 1.15, d * 0.16, 1.25)
        p.drawPath(f)
    p.setPen(Qt.NoPen)
    for d in (-1, 1):                                                        # 肩胛骨的亮面
        g = QRadialGradient(QPointF(d * 0.085, 1.29), 0.1)
        g.setColorAt(0, C("#ffffff", 34))
        g.setColorAt(1, C("#ffffff", 0))
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(d * 0.085, 1.29), 0.1, 0.1)
    p.setPen(QPen(C(dark(tc, 0.3), 110), 0.005))
    p.drawLine(QPointF(0, 1.44), QPointF(0, low + 0.06))                    # 背中線
    p.setPen(Qt.NoPen)
    p.restore()
    p.fillPath(_path([(-0.042, 1.44), (0.042, 1.44), (0.04, 1.53), (-0.04, 1.53)]),     # 脖子（上面被頭髮的影子壓暗）
               vgrad(1.44, 1.53, [(0, C(dark(skin, 0.1))), (1, C(dark(skin, 0.3)))]))
    if kind == "hoodie":                                                     # 帽子堆在脖子後面
        hood = QPainterPath()
        hood.moveTo(-0.13, 1.46)
        hood.cubicTo(-0.15, 1.3, -0.06, 1.25, 0.0, 1.25)
        hood.cubicTo(0.06, 1.25, 0.15, 1.3, 0.13, 1.46)
        hood.quadTo(0.0, 1.5, -0.13, 1.46)
        p.fillPath(hood, vgrad(1.25, 1.48, [(0, C(dark(tc, 0.2))), (1, C(light(tc, 0.05)))]))
        p.setPen(QPen(C(dark(tc, 0.35), 160), 0.006))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(-0.1, 1.3, 0.2, 0.2), 200 * 16, 140 * 16)
        p.setPen(Qt.NoPen)
    elif kind in ("shirt", "coat"):                                          # 立起來的領子
        p.fillPath(_path([(-0.075, 1.455), (0.075, 1.455), (0.065, 1.5), (-0.065, 1.5)]),
                   C(light(tc, 0.25) if kind == "shirt" else dark(tc, 0.16)))
    else:
        p.fillPath(_path([(-0.07, 1.45), (0.07, 1.45), (0.06, 1.475), (-0.06, 1.475)]), C(dark(tc, 0.18)))


def _stand_backpack(p, col):
    for d in (-1, 1):                                                        # 肩帶
        _stroke(p, [(d * 0.1, 1.44), (d * 0.16, 1.34)], dark(col, 0.25), 0.04)
    p.fillPath(_rrect(-0.15, 0.94, 0.15, 1.38, 0.06),
               hgrad(-0.15, 0.15, [(0, C(dark(col, 0.25))), (0.5, C(light(col, 0.06))), (1, C(dark(col, 0.28)))]))
    p.fillPath(_rrect(-0.11, 0.97, 0.11, 1.12, 0.04), C(dark(col, 0.12)))  # 前袋
    p.setPen(QPen(C(light(col, 0.3), 160), 0.006))
    p.setBrush(Qt.NoBrush)
    p.drawLine(QPointF(-0.09, 1.1), QPointF(0.09, 1.1))                      # 拉鍊
    p.drawArc(QRectF(-0.13, 1.18, 0.26, 0.3), 20 * 16, 140 * 16)
    p.setPen(Qt.NoPen)
    _ell(p, 0.0, 1.405, 0.03, 0.012, dark(col, 0.35))                       # 提把


def _stand_arm(p, lk, d, reach, hand, card=False):
    """站姿的手臂：垂在身側，或往前伸到 hand（從背後看前伸的手臂會縮短：手肘往外收在腰上、前臂往上指向檯面）"""
    tc, skin = lk["top_c"], lk["skin"]
    short = lk["top"] in ("tee", "stripe")
    sh = stand_shoulder(d)
    if hand is None:
        hand = (d * 0.16, 1.22)
    el = (lerp(d * 0.225, d * 0.245, reach), lerp(1.1, 1.17, reach))
    hd = (lerp(d * 0.215, hand[0], reach), lerp(0.83, hand[1], reach))
    sleeve = dark(tc, 0.1)
    _stroke(p, [sh, el], dark(sleeve, 0.08), 0.088)                          # 上臂
    p.setPen(QPen(C(dark(tc, 0.32), 110), 0.006))
    p.drawLine(QPointF(sh[0] - d * 0.02, sh[1] - 0.03), QPointF(el[0] - d * 0.015, el[1] + 0.03))
    p.setPen(Qt.NoPen)
    if short:                                                                # 短袖：前臂是皮膚
        mid = (lerp(sh[0], el[0], 0.55), lerp(sh[1], el[1], 0.55))
        _stroke(p, [mid, el], dark(skin, 0.06), 0.068)
        _stroke(p, [el, hd], skin, 0.062)
        _stroke(p, [sh, mid], sleeve, 0.092)
    else:
        cuff0 = (lerp(el[0], hd[0], 0.74), lerp(el[1], hd[1], 0.74))
        cuff = (lerp(el[0], hd[0], 0.84), lerp(el[1], hd[1], 0.84))
        _stroke(p, [el, cuff], sleeve, 0.078)
        _stroke(p, [cuff0, cuff], dark(tc, 0.24), 0.082)                     # 袖口
    ang = math.atan2(hd[1] - el[1], hd[0] - el[0])                           # 手：順著前臂的方向
    p.save()
    p.translate(hd[0], hd[1])
    p.rotate(math.degrees(ang) - 90)
    p.setBrush(vgrad(-0.06, 0.04, [(0, C(dark(skin, 0.12))), (1, C(skin))]))
    p.drawRoundedRect(QRectF(-0.032, -0.07, 0.064, 0.09), 0.028, 0.028)
    _ell(p, d * 0.03, -0.01, 0.014, 0.03, dark(skin, 0.06))                 # 拇指
    if card:
        p.setBrush(C("#2f6fb0"))
        p.drawRoundedRect(QRectF(-0.045, 0.0, 0.09, 0.058), 0.008, 0.008)
        p.fillRect(QRectF(-0.035, 0.03, 0.025, 0.015), C("#e8c86a"))
    p.restore()


def _stand_head(p, lk):
    skin, hc, hair = lk["skin"], lk["hair_c"], lk["hair"]
    cy = 1.595
    hl = light(hc, 0.22)
    if hair == "long":                                                       # 長髮披在背上（在頭後面先畫）
        back = QPainterPath()
        back.moveTo(-0.105, 1.6)
        back.cubicTo(-0.13, 1.45, -0.135, 1.33, -0.115, 1.22)
        back.quadTo(0.0, 1.19, 0.115, 1.22)
        back.cubicTo(0.135, 1.33, 0.13, 1.45, 0.105, 1.6)
        back.closeSubpath()
        p.fillPath(back, vgrad(1.62, 1.2, [(0, C(hc)), (1, C(dark(hc, 0.18)))]))
        p.setPen(QPen(C(hl, 110), 0.005))
        p.setBrush(Qt.NoBrush)
        for i in range(-3, 4):
            f = QPainterPath()
            f.moveTo(i * 0.026, 1.56)
            f.cubicTo(i * 0.03 + 0.01, 1.45, i * 0.032 - 0.01, 1.33, i * 0.03, 1.225)
            p.drawPath(f)
        p.setPen(Qt.NoPen)
    for d in (-1, 1):                                                        # 耳朵
        _ell(p, d * 0.083, cy - 0.01, 0.018, 0.03, dark(skin, 0.08))
        _ell(p, d * 0.086, cy - 0.01, 0.008, 0.018, dark(skin, 0.22))
    p.setBrush(vgrad(cy + 0.1, cy - 0.1, [(0, C(skin)), (1, C(dark(skin, 0.12)))]))
    p.drawEllipse(QPointF(0.0, cy), 0.082, 0.104)
    if lk["glasses"]:                                                        # 眼鏡的鏡腳掛在耳朵上
        p.setPen(QPen(C("#1e1a18"), 0.007, Qt.SolidLine, Qt.RoundCap))
        for d in (-1, 1):
            p.drawLine(QPointF(d * 0.07, cy + 0.012), QPointF(d * 0.092, cy - 0.005))
        p.setPen(Qt.NoPen)
    if hair == "curly":
        rr = random.Random(int(lk["phase"] * 1000))
        _ell(p, 0.0, cy + 0.02, 0.078, 0.085, dark(hc, 0.05))
        for i in range(24):
            a = math.pi * (-0.2 + 1.4 * i / 23)
            _ell(p, 0.078 * math.cos(a), cy + 0.015 + 0.095 * math.sin(a), 0.034, 0.032, mix(hc, "#000000", 0.07 * (i % 3)))
        for i in range(9):
            _ell(p, rr.uniform(-0.055, 0.055), cy + rr.uniform(-0.04, 0.09), 0.026, 0.024, mix(hc, "#000000", 0.05 * (i % 2)))
        for i in range(8):
            _ell(p, rr.uniform(-0.06, 0.06), cy + rr.uniform(0.0, 0.1), 0.01, 0.008, hl)
    else:
        low = {"short": cy - 0.06, "crop": cy - 0.045, "bob": cy - 0.12, "long": cy - 0.1, "pony": cy - 0.05, "bun": cy - 0.05}[hair]
        wide = 0.098 if hair in ("bob", "long") else 0.087
        path = QPainterPath()
        path.moveTo(-wide, cy)
        path.cubicTo(-0.1, cy + 0.15, 0.1, cy + 0.15, wide, cy)
        if hair == "bob":                                                    # 鮑伯頭：齊肩的弧線，髮尾微微內收
            path.cubicTo(wide + 0.008, cy - 0.07, 0.095, low + 0.01, 0.085, low)
            path.quadTo(0.0, low - 0.015, -0.085, low)
            path.cubicTo(-0.095, low + 0.01, -wide - 0.008, cy - 0.07, -wide, cy)
        elif hair == "long":
            path.lineTo(wide, low)
            path.lineTo(-wide, low)
        else:                                                                # 短髮：髮際線在後頸，中間微微往下
            path.lineTo(wide - 0.006, low + 0.02)
            path.quadTo(0.04, low + 0.008, 0.0, low - 0.006)
            path.quadTo(-0.04, low + 0.008, -wide + 0.006, low + 0.02)
        path.closeSubpath()
        p.fillPath(path, vgrad(cy + 0.13, low, [(0, C(light(hc, 0.08))), (0.6, C(hc)), (1, C(dark(hc, 0.14)))]))
        if hair in ("short", "crop"):                                        # 後頸推短：漸層到膚色
            p.fillRect(QRectF(-0.07, low - 0.005, 0.14, 0.03),
                       vgrad(low - 0.005, low + 0.025, [(0, C(dark(hc, 0.1), 0)), (1, C(dark(hc, 0.1), 140))]))
        p.save()                                                             # 髮絲（從髮旋散開）與光澤
        p.setClipPath(path)
        p.setPen(QPen(C(dark(hc, 0.25), 120), 0.0045, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        for i in range(-5, 6):
            f = QPainterPath()
            f.moveTo(0.012, cy + 0.085)
            f.quadTo(i * 0.02, cy + 0.04, i * 0.019, low + 0.01)
            p.drawPath(f)
        p.setPen(Qt.NoPen)
        g = QRadialGradient(QPointF(-0.03, cy + 0.07), 0.07)                 # 頭頂的光澤（柔和的一塊，不畫線）
        g.setColorAt(0, C(hl, 120))
        g.setColorAt(1, C(hl, 0))
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(-0.03, cy + 0.07), 0.07, 0.06)
        p.restore()
        p.setPen(Qt.NoPen)
        if hair == "pony":
            tail = QPainterPath()
            tail.moveTo(-0.022, cy + 0.03)
            tail.cubicTo(-0.06, cy - 0.08, -0.03, cy - 0.2, 0.01, cy - 0.25)
            tail.cubicTo(0.03, cy - 0.18, 0.05, cy - 0.08, 0.022, cy + 0.03)
            tail.closeSubpath()
            p.fillPath(tail, vgrad(cy + 0.03, cy - 0.25, [(0, C(hc)), (1, C(dark(hc, 0.2)))]))
            p.setPen(QPen(C(hl, 120), 0.005))
            p.drawLine(QPointF(-0.005, cy - 0.01), QPointF(0.005, cy - 0.2))
            p.setPen(Qt.NoPen)
            p.setBrush(C(lk["top_c2"]))
            p.drawRoundedRect(QRectF(-0.026, cy + 0.02, 0.052, 0.022), 0.008, 0.008)   # 髮圈
        elif hair == "bun":
            _ell(p, 0.0, cy + 0.12, 0.05, 0.045, hc)
            p.setPen(QPen(C(dark(hc, 0.25), 140), 0.005))
            p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(-0.035, cy + 0.09, 0.07, 0.06), 30 * 16, 120 * 16)
            p.setPen(Qt.NoPen)
            p.setBrush(C(lk["top_c2"]))
            p.drawRoundedRect(QRectF(-0.03, cy + 0.072, 0.06, 0.018), 0.006, 0.006)
    if lk["beanie"]:
        c2 = lk["top_c2"]
        cap = QPainterPath()
        cap.moveTo(-0.092, cy + 0.03)
        cap.cubicTo(-0.095, cy + 0.19, 0.095, cy + 0.19, 0.092, cy + 0.03)
        cap.closeSubpath()
        p.fillPath(cap, vgrad(cy + 0.17, cy + 0.03, [(0, C(light(c2, 0.06))), (1, C(dark(c2, 0.1)))]))
        p.fillRect(QRectF(-0.094, cy + 0.01, 0.188, 0.045), C(dark(c2, 0.18)))
        p.setPen(QPen(C(dark(c2, 0.3), 140), 0.005))
        for i in range(-8, 9):
            p.drawLine(QPointF(i * 0.011, cy + 0.012), QPointF(i * 0.011, cy + 0.053))
        p.setPen(Qt.NoPen)


def _back_upper(p, lk, arm, skip=0, crouch=0.0, head_tilt=0.0):
    """背面的上半身（臀部座標，坐姿）：衣服、手臂（arm 左右鏡射的三點）、脖子、頭、頭髮"""
    tc, kind, skin, hc, hair = lk["top_c"], lk["top"], lk["skin"], lk["hair_c"], lk["hair"]
    p.save()
    if crouch:
        p.scale(1, 1 - crouch)
    body = _front_torso_path()
    p.fillPath(body, hgrad(-0.2, 0.2, [(0, C(dark(tc, 0.25))), (0.5, C(tc)), (1, C(dark(tc, 0.18)))]))
    p.save()
    p.setClipPath(body)
    if kind == "stripe":
        for i in range(10):
            p.fillRect(QRectF(-0.25, -0.01 + i * 0.062, 0.5, 0.026), C(lk["top_c2"]))
    p.setPen(QPen(C(dark(tc, 0.3), 120), 0.006))
    p.drawLine(QPointF(0, 0.55), QPointF(0, 0.05))                       # 背中線
    p.setPen(Qt.NoPen)
    p.restore()
    for d in (-1, 1):
        if d != skip:
            _stroke(p, [(d * ax, ay) for ax, ay in arm], dark(tc, 0.1), 0.085)
    p.restore()
    if crouch or head_tilt:                                                 # 頭跟著肩膀下來、往伸手那邊歪
        p.save()
        p.translate(0, 0.56 - 0.56 * crouch)
        p.rotate(math.degrees(head_tilt))
        p.translate(0, -0.56)
    p.fillPath(_path([(-0.038, 0.56), (0.038, 0.56), (0.04, 0.665), (-0.04, 0.665)]), C(dark(skin, 0.12)))
    if kind == "hoodie":
        hood = QPainterPath()
        hood.moveTo(-0.12, 0.6)
        hood.cubicTo(-0.13, 0.48, 0.13, 0.48, 0.12, 0.6)
        hood.closeSubpath()
        p.fillPath(hood, C(dark(tc, 0.15)))
    elif kind in ("shirt", "coat"):
        p.fillRect(QRectF(-0.06, 0.575, 0.12, 0.03), C(light(tc, 0.2) if kind == "shirt" else dark(tc, 0.2)))
    for d in (-1, 1):
        _ell(p, d * 0.08, 0.745, 0.017, 0.027, dark(skin, 0.08))
    _ell(p, 0.0, 0.75, 0.082, 0.105, skin)
    path = QPainterPath()
    if hair == "curly":
        for i in range(14):
            a = math.pi * 2 * i / 14
            _ell(p, 0.07 * math.cos(a), 0.77 + 0.08 * math.sin(a), 0.04, 0.038, mix(hc, "#000000", 0.08 * (i % 3)))
        _ell(p, 0, 0.77, 0.07, 0.08, hc)
    else:
        low = {"short": 0.69, "crop": 0.70, "bob": 0.63, "long": 0.44, "pony": 0.7, "bun": 0.7}[hair]
        wide = 0.1 if hair in ("bob", "long") else 0.084
        path.moveTo(-wide, max(low, 0.6))
        path.cubicTo(-0.095, 0.88, 0.095, 0.88, wide, max(low, 0.6))
        if low < 0.6:
            path.lineTo(0.11, low)
            path.quadTo(0.0, low - 0.02, -0.11, low)
        else:
            path.quadTo(0.0, low - 0.02, -wide, max(low, 0.6))
        path.closeSubpath()
        p.fillPath(path, vgrad(0.88, low, [(0, C(light(hc, 0.1))), (1, C(dark(hc, 0.1)))]))
        if hair == "pony":
            tail = QPainterPath()
            tail.moveTo(-0.02, 0.76)
            tail.cubicTo(-0.05, 0.66, -0.03, 0.56, 0.0, 0.52)
            tail.cubicTo(0.03, 0.56, 0.05, 0.66, 0.02, 0.76)
            tail.closeSubpath()
            p.fillPath(tail, C(hc))
            _ell(p, 0.0, 0.77, 0.022, 0.016, dark(hc, 0.3))
        elif hair == "bun":
            _ell(p, 0.0, 0.875, 0.045, 0.04, hc)
    if lk["beanie"]:
        cap = QPainterPath()
        cap.moveTo(-0.088, 0.77)
        cap.cubicTo(-0.09, 0.93, 0.09, 0.93, 0.088, 0.77)
        cap.closeSubpath()
        p.fillPath(cap, C(lk["top_c2"]))
    if crouch or head_tilt:
        p.restore()
