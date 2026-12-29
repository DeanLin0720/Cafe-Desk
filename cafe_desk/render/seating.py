"""座位區畫面（營業模式；render/shop.py 的櫃檯畫面旁邊另一個畫面）

右鍵「畫面（營業模式）」→「鎖定座位區」，或點櫃檯上的「座位」小黑板切過來（點座位區不會離開，從右鍵選單換）；
「櫃檯點單＋座位區」平常看櫃檯，內用客人入座時切過來 SEAT_PEEK 秒再回櫃檯（回櫃檯後 SEAT_GAP 秒內不再切）。
一般單層的咖啡廳：後面一整面牆（左邊大窗、中間沙發卡座、書牆、右邊第二扇大窗），前面兩排兩人桌。
坐著的內用客人用 render/people.py 畫（側面、正面、背面），桌上放的是他點的那杯（拍好的杯子圖，照真實比例縮小）。

透視：地板上深度 k 的一點在 y＝Y_H＋KY·k，那裡每公尺 PM·k 像素（k 越大越近）；後牆 WALL_K，兩排桌子 ROW_A／ROW_B。
x 照 DESIGN_W 設計，整個畫面往右平移 (_scene_w − DESIGN_W)/2，不縮放（人的比例不變形）。
靜態的店面（牆、窗、書櫃、卡座、吊燈、地板）是 cached_layer；桌椅、客人、杯子每格依深度由遠到近畫。
裝潢 STYLES 跟著 decor 的整體風格（decor.THEMES 的 seat）：櫃檯與座位區一起換，兩區一定同一個風格。
每款的牆（wall_pat、wains）、天花板（ceil_kind）、地板（floor_pat）、窗（window、curtain）、吊燈（lamp_kind）是分開的特徵，新款照組合加。
"""
import math
import random
import time
from collections import OrderedDict

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QPen, QPainterPath, QFont, QPixmap, QPainter, QRadialGradient, QBrush, QImage, QTransform

from .. import expansion, growth, orders, decor, weather
from ..gfx import C, mix, vgrad, hgrad, rrect
from ..i18n import T
from ..layout import TOP_PAD, WIN_H
from ..util import clamp
from . import people, seat_decor as sd, weather_fx
from .cat import TREE_K
from .people import dark, light

DESIGN_W = 1030.0
PM = 88.0                          # k＝1 時每公尺幾像素
Y_H, KY = -44.0, 250.0             # 地板深度 k 的 y＝Y_H＋KY·k
WALL_K, BACK_K, ROW_A, ROW_B = 0.96, 1.0, 1.2, 1.45
CEIL_K = 27.0 / WALL_K             # 天花板深度 k 的 y＝Y_H − CEIL_K·k
VP_X = 515.0                       # 消失點


def fy(k):
    return Y_H + KY * k


def ceil_y(k):
    return Y_H - CEIL_K * k


WALL_Y = fy(WALL_K)                # 196：牆腳
CEIL_Y = ceil_y(WALL_K)            # −70：牆頂
TABLE_ORDER = (("A", 485), ("B", 580), ("A", 675), ("B", 390), ("A", 295), ("B", 770), ("A", 865), ("B", 200))
BAR_X = (62, 122, 182, 242)        # 窗邊吧台的高腳椅
SOFA_X = (345, 437, 529)           # 沙發卡座的小圓桌（每桌兩位）
LIB_X = (625, 672, 719, 766)       # 書牆長桌的座位
RBAR_X = (846, 893, 940, 987)      # 右窗吧台的高腳椅
WIN_X0, WIN_X1 = 30, 282
SOFA_X0, SOFA_X1 = 296, 578
LIB_X0, LIB_X1 = 590, 800
RWIN_X0, RWIN_X1 = 822, 1010       # 右邊的大窗
CUP_K = 1.3 / 920                  # 杯子圖每公尺 920 單位（拿鐵杯高 92≈10 cm），稍微放大 1.3 倍看得清楚
PROPS = ("book", "laptop", "phone", "notebook", "none", "none", "book", "chat")
SEAT_FADE = 1.2
SEAT_PEEK = 6.0                    # 「櫃檯點單＋座位區」切到座位區看幾秒
SEAT_GAP = 4.0                     # 回到櫃檯後至少留幾秒才再切到座位區
PEEK_LOCKS = ("follow", "guest")   # 內用客人入座時會切去座位區看的畫面設定（跟隨咖啡師、櫃檯點單＋座位區；鎖定的畫面不切）

# 座位區的裝潢（decor.THEMES 的 seat）。特徵：wall_pat（plaster 灰泥／brick 紅磚／plain 素牆／subway 地鐵磚／panel 直條木牆板）、
# wains（下半截的木牆板顏色或 None）、ceil_kind（beam 木梁／duct 外露風管／recess 嵌燈）、floor_pat（plank 木地板／concrete 水泥／
# check 格子磁磚／herring 人字拼／marble 大理石）、window（wood 木窗／iron 黑鐵格窗）、curtain（亞麻窗簾）、lamp_kind（風格吊燈：
# cone 燈罩／edison 裸燈泡／paper 紙燈）、pot_dark（深色花盆）、light_frame（黑板、大鐘用淺木框）
_BASE = dict(wall_pat="plaster", ceil_kind="beam", floor_pat="plank", window="wood", curtain=False, lamp_kind="cone",
             pot_dark=False, light_frame=False)
STYLES = {
    "wood": dict(_BASE, key="wood", wall=("#efe3cf", "#e0cfb2"), wains=("#8a5a36", "#6a4226"), ceil=("#eadfcb", "#d6c5aa"),
                 beam="#7a5232", floor=("#9c6538", "#b47c4a"), plank="#6a4224", frame="#5a3a24", top="#c48d59",
                 edge="#8a5a34", base="#3a2a20", chair="#5a3620", seat="#7a4a2c", chair_kind="bent",
                 lamp_c="#2f4a3e", sofa="#8e4b2a", shelf="#6a4426", rug="#9a4a36", trim="#f6efe2", books="warm",
                 art=("#c8915a", "#4f6b5a", "#d9c6a0")),
    "industrial": dict(_BASE, key="industrial", wall=("#9a5640", "#7a4030"), wains=None, ceil=("#2a2a2c", "#3c3a38"),
                       beam="#1c1c1e", floor=("#76726c", "#9a968e"), plank="#5e5a54", frame="#1c1c1e", top="#5e3e28",
                       edge="#3a2618", base="#18181a", chair="#1e1f22", seat="#2c2d30", chair_kind="metal",
                       lamp_c="#141414", sofa="#2f4a3e", shelf="#232326", rug="#3a4656", trim="#d8d0c4", books="dark",
                       art=("#d8b070", "#c8c0b0", "#8a3a2c"), wall_pat="brick", ceil_kind="duct", floor_pat="concrete",
                       window="iron", lamp_kind="edison", pot_dark=True),
    "minimal": dict(_BASE, key="minimal", wall=("#f7f4ee", "#ebe5da"), wains=None, ceil=("#f8f6f1", "#ece7de"),
                    beam="#e2d8c6", floor=("#d4b88e", "#e6d0aa"), plank="#b8986c", frame="#c9a87a", top="#ead8b6",
                    edge="#c9a87a", base="#b8955f", chair="#c49f6e", seat="#d9c4a0", chair_kind="ash",
                    lamp_c="#f4efe4", sofa="#d6cbb8", shelf="#d8bf96", rug="#d2c6b0", trim="#ffffff", books="soft",
                    art=("#9fb0a0", "#e0c8a8", "#b8c4cc"), wall_pat="plain", ceil_kind="recess", curtain=True,
                    lamp_kind="paper", light_frame=True),
    "retro": dict(_BASE, key="retro", wall=("#4a6a56", "#3a5646"), wains=("#6a3226", "#4a2018"), ceil=("#e8dcc0", "#d4c6a4"),
                  beam="#4a2a1e", floor=("#2a2a2c", "#e8e2d6"), plank="#1a1a1c", frame="#4a2018", top="#a8744a",
                  edge="#6a3a2a", base="#2a1a14", chair="#3a1e16", seat="#8a2a22", chair_kind="bent",
                  lamp_c="#b8923a", sofa="#7a2a20", shelf="#5a2e22", rug="#7a3a2a", trim="#e8dcc0", books="warm",
                  art=("#c9a35a", "#e8dcc0", "#8a2a22"), floor_pat="check", lamp_kind="edison"),
    "harbor": dict(_BASE, key="harbor", wall=("#f4f2ec", "#e4e0d6"), wains=None, ceil=("#f8f7f3", "#eceae4"),
                   beam="#d8d4ca", floor=("#26385a", "#e0e2e6"), plank="#1a2438", frame="#2a3a5a", top="#e8dcc4",
                   edge="#2a3a5a", base="#1a2438", chair="#26385a", seat="#c8a874", chair_kind="bent",
                   lamp_c="#2e5a56", sofa="#2e5a56", shelf="#2a3a5a", rug="#3a5a7a", trim="#ffffff", books="soft",
                   art=("#3a6a8a", "#e8c88a", "#c84a3a"), wall_pat="subway", ceil_kind="recess", floor_pat="check"),
    "study": dict(_BASE, key="study", wall=("#5a3e28", "#3e2a1a"), wains=None, ceil=("#3a2a20", "#2a1e16"),
                  beam="#24180e", floor=("#8a6440", "#a87c50"), plank="#5e4228", frame="#2a1c12", top="#6a4a30",
                  edge="#3a2618", base="#1a120c", chair="#2a1a12", seat="#2e4a3a", chair_kind="bent",
                  lamp_c="#2f4a3e", sofa="#2e4a3a", shelf="#3a2618", rug="#6a2e22", trim="#c9a35a", books="warm",
                  art=("#c9a35a", "#4a6a56", "#8a3a2c"), wall_pat="panel", floor_pat="herring"),
    "marble": dict(_BASE, key="marble", wall=("#e8c8ca", "#d8b2b6"), wains=("#f4eee6", "#e2dace"), ceil=("#faf6f2", "#efe8e2"),
                   beam="#e8e0d8", floor=("#d4d0c8", "#ebe7df"), plank="#a8a49c", frame="#b8923a", top="#f4f1ea",
                   edge="#c9a35a", base="#b8923a", chair="#e8dcc8", seat="#d8a0ac", chair_kind="ash",
                   lamp_c="#f4efe4", sofa="#c88a96", shelf="#e8e0d4", rug="#d8b4b8", trim="#ffffff", books="soft",
                   art=("#d8a8b0", "#c9a35a", "#9fb0a0"), ceil_kind="recess", floor_pat="marble", curtain=True,
                   lamp_kind="paper", light_frame=True),
}
BOOKS = {"warm": ("#7a3a30", "#3a5a6a", "#a8844a", "#4a6a3a", "#6a3a5a", "#c8a870", "#2a3a5a", "#e8dcc0"),
         "dark": ("#3a2a22", "#5a4030", "#2a3a44", "#6a5a40", "#8a3a2c", "#c8b48a", "#222226", "#4a4a3a"),
         "soft": ("#c8b8a0", "#9fb0a0", "#e0d0b8", "#b8c4cc", "#d8a890", "#f0e8dc", "#a8a090", "#c0a080")}

SEAT_STATIC_MAX = 160              # 桌椅的小圖最多留幾張（seat_static；換視窗大小、換風格後舊的自然淘汰）


class SeatingRenderer:
    # ───────────── 狀態 ─────────────
    def init_seating(self):
        self.seat_view = False                    # 營業中畫面在座位區（counter_view 也是 True：櫃檯那邊的流程照常）
        self.seat_leaving = []                    # 喝完離座、正在淡出的客人
        self._seat_slots = None
        self.seat_peek_until = 0.0                # 畫面「櫃檯點單＋座位區」：內用客人入座後在座位區看到這個時間（perf_counter）

    def expansions(self):
        return expansion.owned(self.stats.data["owned"])

    def expansion_open(self, key):
        return self.shop_level() >= expansion.TIERS[key]["level"]

    def buy_expansion(self, key):
        """商店「擴店」：照順序買下一級（要店鋪等級夠、錢包夠）"""
        have = self.stats.data["owned"]
        if key != expansion.next_tier(have) or not self.expansion_open(key):
            return False
        if not self.stats.record_purchase(key, expansion.TIERS[key]["price"]):
            return False
        self._seat_slots = None
        self.sound.once("coin", 0.5)
        self.toast(T("擴店完成：{name}（座位多 {n} 個）", name=T(expansion.TIERS[key]["name"]), n=expansion.TIERS[key]["seats"]))
        self.announce(self.stats.check(None, ()))          # 擴店、夢想店面
        return True

    def perk(self, kind):
        """營業加成：擴店（patience／tip／dessert）；traffic 客流是養著的動物（render/pets.py）"""
        if kind == "traffic":
            return self.pet_traffic()
        return expansion.perk(self.stats.data["owned"], kind)

    # ───────────── 座位 ─────────────
    def seat_slots(self, have=None, base=None):
        """所有座位（設計座標）：[{x 臀部／身體中線, k 深度, zone, view side/front/back, d 面向, unit 同一張桌子}]"""
        have = self.expansions() if have is None else have
        base = growth.seats(self.shop_level()) if base is None else base
        key = (tuple(have), base)
        if self._seat_slots is not None and self._seat_slots[0] == key:
            return self._seat_slots[1]
        slots = []
        for row, x in TABLE_ORDER[:base // 2]:
            k = ROW_A if row == "A" else ROW_B
            unit = ("table", x, k)
            slots += [dict(x=x - 0.45 * PM * k, k=k, zone="main", view="side", d=1, unit=unit),
                      dict(x=x + 0.45 * PM * k, k=k, zone="main", view="side", d=-1, unit=unit)]
        if "exp_window" in have:
            slots += [dict(x=x, k=1.03, zone="bar", view="back", d=0, unit=("stool", x, 1.03)) for x in BAR_X]
        if "exp_terrace" in have:
            slots += [dict(x=x, k=1.03, zone="bar_r", view="back", d=0, unit=("stool", x, 1.03)) for x in RBAR_X]
        if "exp_sofa" in have:
            for x in SOFA_X:
                unit = ("sofa", x, 1.02)
                slots += [dict(x=x - 0.24 * PM, k=BACK_K, zone="sofa", view="front", d=0, unit=unit),
                          dict(x=x + 0.24 * PM, k=BACK_K, zone="sofa", view="front", d=0, unit=unit)]
        if "exp_library" in have:
            slots += [dict(x=x, k=BACK_K, zone="library", view="front", d=0, unit=("library", 695, 1.02)) for x in LIB_X]
        self._seat_slots = (key, slots)
        return slots

    def seat_guest(self, cup=None):
        """一位內用客人拿到飲品去坐：挑一個空位（隨機），記著杯子與在做什麼（看書、筆電、滑手機…）"""
        slots = self.seat_slots()
        used = {g["slot"] for g in self.seated if isinstance(g, dict)}
        free = [i for i in range(len(slots)) if i not in used]
        rnd = random.Random()
        o = cup.get("order") if isinstance(cup, dict) else None
        seed = people.seed_of(o.name, next((i for i, y in enumerate(o.party or ()) if y is o), 0)) if o is not None else rnd.random()
        self.seated.append({"t": rnd.uniform(*orders.SIT_TIME) * weather.sit_k(), "slot": rnd.choice(free) if free else -1, "cup": cup,
                            "prop": rnd.choice(PROPS), "jacket": None, "born": time.perf_counter(), "seed": seed})   # 跟在櫃檯排隊時長一樣
        now = time.perf_counter()
        if self.view_lock in PEEK_LOCKS and self.business() and now >= self.seat_peek_until + SEAT_GAP:
            self.seat_peek_until = now + SEAT_PEEK                        # 櫃檯點單＋座位區：跟著客人到座位區看他坐下，再回櫃檯
            self.set_counter_view(True)                                   # （正在看或剛回櫃檯不久就不再切，免得一直待在座位區）

    def update_seated(self, sdt):
        """內用客人喝完離座（坐的時間是模擬時間）；舊的設定或測試放的純數字也當成一位沒有杯子的客人"""
        keep = []
        for g in self.seated:
            if not isinstance(g, dict):
                g = {"t": float(g), "slot": -1, "cup": None, "prop": "none", "jacket": None, "born": 0.0, "seed": 0.5}
            g["t"] -= sdt
            if g["t"] > 0:
                keep.append(g)
            elif g["slot"] >= 0:
                g["gone"] = time.perf_counter()
                self.seat_leaving.append(g)
        self.seated = keep
        now = time.perf_counter()
        self.seat_leaving = [g for g in self.seat_leaving if now - g["gone"] < SEAT_FADE]

    # ───────────── 畫面切換 ─────────────
    def seat_sign_hit(self, x, y):
        """櫃檯畫面的「座位」小黑板（點了切到座位區）；x、y 是櫃檯畫面的場景座標"""
        sx = self.seat_sign_left(self._scene_w)
        return sx - 4 <= x <= sx + 66 and 300 - 64 <= y <= 302

    # ───────────── 繪圖 ─────────────
    def seat_style(self):
        return decor.THEMES[self.decor_look()[0]["theme"]]["seat"]

    def seat_decor(self):
        """座位區的裝潢小物：(掛畫, 地毯, 吊燈, 擺上的植物 set)"""
        sel = self.decor_look()[0]
        return sel["seat_art"], sel["seat_rug"], sel["seat_lamp"], set(sel["seat_plants"])

    def seat_decor_key(self):
        art, rug, lamp, plants = self.seat_decor()
        return art, rug, lamp, tuple(sorted(plants)), (time.localtime().tm_min if art == "sart_clock" else 0)    # 大鐘每分鐘重畫

    def seat_pal(self, style=None):
        return STYLES[style or self.seat_style()]

    def paint_seating(self, p, have=None, preview=False):
        W = self._scene_w
        have = self.expansions() if have is None else list(have)
        base = growth.seats(self.shop_level())
        key = ("seating", self.seat_style(), self.seat_decor_key(), tuple(have), W, self.sky_key(), weather.current())
        self.cached_layer(p, "seating", key, lambda q: self.paint_seat_room(q, W, have), base="#1b1715")
        self.paint_seat_rain(p, W, have)
        guests = {}
        if not preview:
            now = time.perf_counter()
            for g in self.seated + self.seat_leaving:
                if not isinstance(g, dict) or g["slot"] < 0:
                    continue
                a = clamp((now - g["born"]) / SEAT_FADE, 0, 1)
                if "gone" in g:
                    a *= 1 - clamp((now - g["gone"]) / SEAT_FADE, 0, 1)
                if a > 0.01:
                    guests[g["slot"]] = (g, a)
        self.paint_seat_units(p, W, have, base, guests, cat=not preview and self.cat.visible_in("seating"), preview=preview)

    def seating_preview(self, width, dpr=1.0):
        """座位區整張畫成一張圖（「佈置」視窗座位區分頁的預覽，不畫客人）：寬度 width 邏輯像素，圖本身依 dpr 產生"""
        from PySide6.QtGui import QImage
        W, H = self._scene_w, WIN_H + TOP_PAD
        k = width / W
        img = QImage(int(W * k * dpr), int(H * k * dpr), QImage.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(C("#1b1715"))
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.scale(k, k)
        p.translate(0, TOP_PAD)
        self.paint_seating(p, preview=True)
        p.end()
        return img

    def sky_key(self):
        return weather_fx.sky_key()

    # ───────────── 靜態的店面 ─────────────
    def paint_seat_room(self, p, W, have):
        pal = self.seat_pal()
        p.save()
        p.setPen(Qt.NoPen)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(QRectF(0, -TOP_PAD, W, WIN_H + TOP_PAD), C(pal["wall"][1]))
        p.translate((W - DESIGN_W) / 2, 0)
        X0, X1 = -(W - DESIGN_W) / 2 - 2, DESIGN_W + (W - DESIGN_W) / 2 + 2
        self.paint_seat_wall(p, pal, X0, X1)
        self.paint_seat_ceiling(p, pal, X0, X1)
        self.paint_seat_floor(p, pal, X0, X1)
        self.paint_seat_window(p, pal, "exp_window" in have)
        if "exp_terrace" in have:
            self.paint_seat_window(p, pal, True, RWIN_X0, RWIN_X1, seed=8)
        self.paint_sofa_zone(p, pal, "exp_sofa" in have)
        self.paint_library_zone(p, pal, "exp_library" in have)
        self.paint_right_wall(p, pal, "exp_terrace" in have)
        _art, _rug, lamp, plants = self.seat_decor()
        right = "exp_terrace" in have
        wins = [(WIN_X0, WIN_X1)] + ([(RWIN_X0, RWIN_X1)] if right else [])
        y0w = self.wall_y(2.75)
        if "splant_vine" in plants:
            for a, b in wins:
                sd.paint_vine_shelf(p, a - 6, b + 6, y0w - 18, PM * WALL_K, pal)
        if "splant_hang" in plants:
            for a, b in wins:
                for x in (a + (b - a) * 0.25, a + (b - a) * 0.75):
                    sd.paint_basket(p, x, -TOP_PAD - 2, self.wall_y(2.35), PM * 1.0)
        if "splant_monstera" in plants:
            sd.paint_monstera(p, 289, fy(1.0), PM * 1.0, pal)
        if lamp == "slamp_fairy":                                           # 星星燈串取代吊燈
            for i, k in enumerate((1.12, 1.5, 2.05)):
                y = ceil_y(k) + 3
                pts = [QPointF(x, y) for x in range(int(X0) - 40, int(X1) + 160, 210)]
                sd.paint_fairy_string(p, pts, 5 * k, seed=i)
        else:
            for x in (295, 485, 675, 865):
                self.paint_seat_lamp(p, pal, x, ROW_A)
        p.restore()

    def paint_seat_wall(self, p, pal, X0, X1):
        top, bot = -TOP_PAD - 2, WALL_Y
        p.fillRect(QRectF(X0, top, X1 - X0, bot - top), vgrad(CEIL_Y, bot, [(0, C(pal["wall"][0])), (1, C(pal["wall"][1]))]))
        s = PM * WALL_K
        st = pal["wall_pat"]
        if st == "brick":                                                   # 紅磚
            rnd = random.Random(4)
            bh, bw = 0.075 * s, 0.23 * s
            y, row = bot, 0
            while y > CEIL_Y:
                x = X0 - (bw / 2 if row % 2 else 0)
                while x < X1:
                    c = mix("#8a4632", "#b06a4a", rnd.random()) if rnd.random() > 0.08 else "#6a3426"
                    p.setBrush(C(c))
                    p.drawRect(QRectF(x + 0.8, y - bh + 0.8, bw - 1.6, bh - 1.6))
                    x += bw
                y -= bh
                row += 1
            p.fillRect(QRectF(X0, CEIL_Y, X1 - X0, 60), vgrad(CEIL_Y, CEIL_Y + 60, [(0, C("#000000", 90)), (1, C("#000000", 0))]))
        elif st == "plaster":
            rnd = random.Random(2)
            for _ in range(260):                                            # 灰泥的細紋
                x, y = rnd.uniform(X0, X1), rnd.uniform(CEIL_Y, bot - 90)
                p.setBrush(C("#a08060", rnd.randint(6, 14)))
                p.drawEllipse(QPointF(x, y), rnd.uniform(4, 14), rnd.uniform(2, 6))
        elif st == "subway":                                                # 白色地鐵磚：細長的磚、淺灰色的縫
            bh, bw = 0.07 * s, 0.2 * s
            p.setPen(QPen(C("#a8a296", 150), 1))
            y, row = bot, 0
            while y > CEIL_Y:
                p.drawLine(QPointF(X0, y), QPointF(X1, y))
                x = X0 - (bw / 2 if row % 2 else 0)
                while x < X1:
                    p.drawLine(QPointF(x, y), QPointF(x, max(CEIL_Y, y - bh)))
                    x += bw
                y -= bh
                row += 1
            p.setPen(Qt.NoPen)
        elif st == "panel":                                                 # 直條木牆板：暗縫與亮線
            x = X0
            while x < X1:
                p.fillRect(QRectF(x, CEIL_Y, 1.4, bot - CEIL_Y), C("#000000", 90))
                p.fillRect(QRectF(x + 1.4, CEIL_Y, 1.2, bot - CEIL_Y), C("#ffffff", 16))
                x += 0.18 * s
            p.fillRect(QRectF(X0, self.wall_y(2.2), X1 - X0, 5), C(dark(pal["wall"][1], 0.3)))     # 畫軌
        if pal["wains"]:
            wh = 1.0 * s
            p.fillRect(QRectF(X0, bot - wh, X1 - X0, wh), vgrad(bot - wh, bot, [(0, C(pal["wains"][0])), (1, C(pal["wains"][1]))]))
            x = X0 + 6
            while x < X1:                                                   # 牆板一格一格
                p.setPen(QPen(C(dark(pal["wains"][0], 0.3)), 1))
                p.setBrush(C(light(pal["wains"][0], 0.06)))
                p.drawRect(QRectF(x, bot - wh + 12, 0.8 * s - 10, wh - 26))
                p.setPen(Qt.NoPen)
                x += 0.8 * s
            p.fillRect(QRectF(X0, bot - wh - 4, X1 - X0, 6), C(dark(pal["wains"][0], 0.1)))       # 腰線
            p.fillRect(QRectF(X0, bot - wh - 5, X1 - X0, 1.5), C(light(pal["wains"][0], 0.3)))
        elif st == "plain":
            p.fillRect(QRectF(X0, bot - 0.5 * s, X1 - X0, 3), C(pal["frame"], 120))                # 牆上的木條
        base = pal["wains"][1] if pal["wains"] else pal["frame"]
        p.fillRect(QRectF(X0, bot - 9, X1 - X0, 9), C(dark(base, 0.15)))   # 踢腳板
        p.fillRect(QRectF(X0, bot - 9, X1 - X0, 1.5), C(light(pal["frame"], 0.3), 160))

    def paint_seat_ceiling(self, p, pal, X0, X1):
        top = -TOP_PAD - 2
        p.fillRect(QRectF(X0, top, X1 - X0, CEIL_Y - top), vgrad(top, CEIL_Y, [(0, C(pal["ceil"][1])), (1, C(pal["ceil"][0]))]))
        p.fillRect(QRectF(X0, CEIL_Y - 2, X1 - X0, 5), C(pal["trim"]))                            # 收邊條
        p.fillRect(QRectF(X0, CEIL_Y + 3, X1 - X0, 2), C("#000000", 30))
        st = pal["ceil_kind"]
        if st == "beam":                                                    # 木梁
            for k in (1.25, 1.75, 2.5, 3.4):
                y = ceil_y(k)
                h = 0.16 * PM * k * 0.35
                p.fillRect(QRectF(X0, y - h, X1 - X0, h), vgrad(y - h, y, [(0, C(pal["beam"])), (1, C(dark(pal["beam"], 0.25)))]))
        elif st == "duct":                                                  # 外露的風管
            y = ceil_y(1.6)
            p.fillRect(QRectF(X0, y - 10, X1 - X0, 12), vgrad(y - 10, y + 2, [(0, C("#5a5c60")), (0.5, C("#8a8c90")), (1, C("#3a3c40"))]))
            for x in range(-40, 1100, 140):
                p.fillRect(QRectF(x, y - 11, 4, 14), C("#2a2c30"))
            p.setPen(QPen(C("#111111"), 2))
            p.drawLine(QPointF(X0, ceil_y(2.4)), QPointF(X1, ceil_y(2.4)))
            p.setPen(Qt.NoPen)
        else:                                                               # 嵌燈
            for x in (160, 515, 870):
                for k in (1.3, 2.2):
                    y = ceil_y(k)
                    p.setBrush(C("#ffffff"))
                    p.drawEllipse(QPointF(x, y), 9 * k, 1.6 * k)
                    p.setBrush(C("#fff4d8", 90))
                    p.drawEllipse(QPointF(x, y), 6 * k, 1.0 * k)

    def paint_seat_floor(self, p, pal, X0, X1):
        y0 = WALL_Y
        p.fillRect(QRectF(X0, y0, X1 - X0, WIN_H - y0 + 4), vgrad(y0, WIN_H, [(0, C(pal["floor"][0])), (1, C(pal["floor"][1]))]))
        rnd = random.Random(7)
        if pal["floor_pat"] in ("check", "herring", "marble"):
            self.paint_tile_floor(p, pal, X0, X1, rnd)
        elif pal["floor_pat"] == "concrete":                                # 水泥地
            for _ in range(160):
                x, y = rnd.uniform(X0, X1), rnd.uniform(y0, WIN_H)
                k = (y - Y_H) / KY
                p.setBrush(C(rnd.choice(("#000000", "#ffffff")), rnd.randint(5, 12)))
                p.drawEllipse(QPointF(x, y), rnd.uniform(10, 40) * k, rnd.uniform(3, 9) * k)
            p.setPen(QPen(C("#000000", 40), 1))
            for i in range(-12, 13):
                self._floor_ray(p, VP_X + i * 1.2 * PM * WALL_K)
            k = WALL_K
            while fy(k) < WIN_H:                                            # 水泥地的伸縮縫
                p.drawLine(QPointF(X0, fy(k)), QPointF(X1, fy(k)))
                k *= 1.35
            p.setPen(Qt.NoPen)
        else:                                                               # 木地板
            pw = 0.16 * PM * WALL_K
            p.setPen(QPen(C(pal["plank"], 90), 1))
            for i in range(-70, 71):
                self._floor_ray(p, VP_X + i * pw)
            p.setPen(QPen(C(pal["plank"], 110), 1))
            k = WALL_K
            while fy(k) < WIN_H:                                            # 地板的接縫（每一條一段一段錯開）
                y = fy(k)
                for i in range(-70, 71):
                    if rnd.random() < 0.3:
                        xa = VP_X + (i * pw) * (y - Y_H) / (WALL_Y - Y_H)
                        xb = VP_X + ((i + 1) * pw) * (y - Y_H) / (WALL_Y - Y_H)
                        p.drawLine(QPointF(xa, y), QPointF(xb, y))
                k *= 1.09
            p.setPen(Qt.NoPen)
            for _ in range(120):
                x, y = rnd.uniform(X0, X1), rnd.uniform(y0, WIN_H)
                p.setBrush(C(rnd.choice((pal["plank"], light(pal["floor"][1], 0.2))), rnd.randint(10, 24)))
                p.drawRect(QRectF(x, y, rnd.uniform(20, 60), 1.4))
        # 主座位區的地毯（透視的四邊形，花色是 decor 的 seat_rug）
        k0, k1 = ROW_A - 0.08, ROW_B + 0.14

        def rug_pt(u, v):
            k, x = k0 + (k1 - k0) * v, 150 + 780 * u
            return QPointF(VP_X + (x - VP_X) * k / ROW_A, fy(k))
        sd.paint_rug(p, self.seat_decor()[1], pal, rug_pt)
        p.setPen(Qt.NoPen)
        p.fillRect(QRectF(X0, y0, X1 - X0, 14), vgrad(y0, y0 + 14, [(0, C("#000000", 60)), (1, C("#000000", 0))]))

    def paint_tile_floor(self, p, pal, X0, X1, rnd):
        """格子磁磚、人字拼、大理石地：地板上的格線照透視換算（tile_pt），跟櫃檯畫面的地板同一種花樣"""
        pat = pal["floor_pat"]
        m = {"check": 0.42, "herring": 0.3, "marble": 0.6}[pat]             # 一格幾公尺
        w = m * PM * WALL_K
        dz = 0.15 * m
        rows = 0
        while self.tile_pt(0, rows, w, dz).y() < WIN_H + 4:
            rows += 1
        cols = int((X1 - X0) * (WIN_H - Y_H) / (WALL_Y - Y_H) / w) // 2 + 2

        def quad(i, j):
            path = QPainterPath()
            path.moveTo(self.tile_pt(i, j, w, dz))
            for a, b in ((i + 1, j), (i + 1, j + 1), (i, j + 1)):
                path.lineTo(self.tile_pt(a, b, w, dz))
            path.closeSubpath()
            return path
        if pat == "check":
            for j in range(rows):
                for i in range(-cols, cols):
                    p.fillPath(quad(i, j), C(pal["floor"][(i + j) % 2]))
            return
        if pat == "marble":
            p.setPen(QPen(C("#ffffff", 120), 1))
            for i in range(-cols, cols + 1):
                p.drawLine(self.tile_pt(i, 0, w, dz), self.tile_pt(i, rows, w, dz))
            for j in range(rows + 1):
                p.drawLine(self.tile_pt(-cols, j, w, dz), self.tile_pt(cols, j, w, dz))
            p.setPen(QPen(C("#6a6660", 60), 0.8))
            for j in range(rows):
                for i in range(-cols, cols):
                    if rnd.random() < 0.55:                                 # 淡淡的紋路
                        u, v = i + rnd.uniform(0.1, 0.5), j + rnd.uniform(0.1, 0.4)
                        a = self.tile_pt(u, v, w, dz)
                        b = self.tile_pt(u + 0.3, v + 0.35, w, dz)
                        c = self.tile_pt(u + 0.45, v + 0.55, w, dz)
                        p.drawLine(a, b)
                        p.drawLine(b, c)
            p.setPen(Qt.NoPen)
            return
        p.setPen(QPen(C("#000000", 70), 1))                                 # 人字拼：一左一右斜放的木板
        for i in range(-cols, cols + 1):
            d = 1 if i % 2 else -1
            for j in range(rows * 2):
                p.drawLine(self.tile_pt(i, j / 2, w, dz), self.tile_pt(i + d, j / 2 + 0.5, w, dz))
        p.setPen(Qt.NoPen)

    def tile_pt(self, u, t, w, dz):
        """地板格線上的一點：牆腳往前第 t 格（每格 1/k 少 dz）、消失點往右第 u 格（牆腳的格寬 w）"""
        z = 1 / WALL_K - t * dz
        k = 1 / z if z > 0.05 else 20.0
        return QPointF(VP_X + u * w * k / WALL_K, fy(k))

    def _floor_ray(self, p, xw):
        """從消失點經過牆腳 xw 往下的一條地板線"""
        y1 = WIN_H + 4
        x1 = VP_X + (xw - VP_X) * (y1 - Y_H) / (WALL_Y - Y_H)
        p.drawLine(QPointF(xw, WALL_Y), QPointF(x1, y1))

    def wall_y(self, h):
        return WALL_Y - h * PM * WALL_K

    def paint_seat_window(self, p, pal, bar, WIN_X0=WIN_X0, WIN_X1=WIN_X1, seed=5):
        """後牆的大窗：對街的房子；窗下一排吧台（高腳椅每格畫）。左窗是擴店「窗邊吧台座」，右窗是「轉角窗景座」"""
        y0, y1 = self.wall_y(2.75), self.wall_y(1.0)
        p.fillPath(rrect(WIN_X0 - 7, y0 - 7, WIN_X1 + 7, y1 + 8, 2), C(dark(pal["frame"], 0.1)))
        self.paint_street(p, WIN_X0, y0, WIN_X1, y1, seed)
        self.paint_window_bars(p, pal, WIN_X0, WIN_X1, y0, y1)
        p.setBrush(C("#ffffff", 18))
        g = QPainterPath()
        g.moveTo(WIN_X0 + 30, y0)
        g.lineTo(WIN_X0 + 80, y0)
        g.lineTo(WIN_X0 + 20, y1)
        g.lineTo(WIN_X0, y1)
        g.lineTo(WIN_X0, y0 + 60)
        g.closeSubpath()
        p.drawPath(g)
        p.fillRect(QRectF(WIN_X0 - 10, y1, WIN_X1 - WIN_X0 + 20, 5), C(light(pal["frame"], 0.15)))     # 窗台
        if pal["curtain"]:                                                  # 亞麻窗簾
            for xa, xb in ((WIN_X0 - 18, WIN_X0 + 14), (WIN_X1 - 14, WIN_X1 + 18)):
                p.fillRect(QRectF(xa, y0 - 12, xb - xa, y1 - y0 + 40), hgrad(xa, xb, [(0, C("#e8e0d0")), (0.5, C("#f6f0e4")), (1, C("#ddd4c2"))]))
                p.setPen(QPen(C("#c8bca8", 120), 1))
                for i in range(1, 4):
                    xx = xa + (xb - xa) * i / 4
                    p.drawLine(QPointF(xx, y0 - 12), QPointF(xx, y1 + 28))
                p.setPen(Qt.NoPen)
            p.fillRect(QRectF(WIN_X0 - 24, y0 - 15, WIN_X1 - WIN_X0 + 48, 3), C(pal["frame"]))
        if not bar:
            self.paint_planter(p, (WIN_X0 + WIN_X1) / 2 - 60, BACK_K, pal, big=False)
            self.paint_planter(p, (WIN_X0 + WIN_X1) / 2 + 70, BACK_K, pal, big=True)
            return
        k = 0.99
        s = PM * k
        top = fy(k) - 1.05 * s
        p.fillRect(QRectF(WIN_X0 - 8, top, WIN_X1 - WIN_X0 + 16, 5), vgrad(top, top + 5, [(0, C(light(pal["top"], 0.15))), (1, C(pal["top"]))]))
        p.fillRect(QRectF(WIN_X0 - 4, top + 5, WIN_X1 - WIN_X0 + 8, fy(k) - top - 5), vgrad(top, fy(k), [(0, C(dark(pal["edge"], 0.2))), (1, C(dark(pal["edge"], 0.45)))]))
        p.setBrush(C("#000000", 40))
        p.drawRect(QRectF(WIN_X0 - 4, top + 5, WIN_X1 - WIN_X0 + 8, 4))

    def paint_window_bars(self, p, pal, x0, x1, y0, y1):
        """窗框的直條與橫條（靜態圖層畫一次；下雨時雨絲畫完再補畫一次蓋在上面）"""
        p.setBrush(C(pal["frame"]))
        if pal["window"] == "iron":                                         # 黑鐵格窗
            for i in range(1, 4):
                x = x0 + (x1 - x0) * i / 4
                p.drawRect(QRectF(x - 1.5, y0, 3, y1 - y0))
            for i in range(1, 3):
                y = y0 + (y1 - y0) * i / 3
                p.drawRect(QRectF(x0, y - 1.5, x1 - x0, 3))
        else:
            x = (x0 + x1) / 2
            p.drawRect(QRectF(x - 3, y0, 6, y1 - y0))
            p.drawRect(QRectF(x0, y0 + (y1 - y0) * 0.3, x1 - x0, 4))

    def paint_seat_rain(self, p, W, have):
        """下雨時窗外的雨絲、玻璃上的水珠與閃電（每格畫，蓋在快取的店面上，再補畫窗框）"""
        kind = weather.current()
        if not weather.wet(kind):
            return
        pal = self.seat_pal()
        y0, y1 = self.wall_y(2.75), self.wall_y(1.0)
        wins = [(WIN_X0, WIN_X1, 5)] + ([(RWIN_X0, RWIN_X1, 8)] if "exp_terrace" in have else [])
        p.save()
        p.setPen(Qt.NoPen)
        p.translate((W - DESIGN_W) / 2, 0)
        for a, b, seed in wins:
            cut = 15 if pal["curtain"] else 0                               # 亞麻窗簾蓋住窗的兩邊
            weather_fx.paint_precip(p, a + cut, y0, b - cut, y1, kind, seed=seed)
            p.save()
            p.setClipRect(QRectF(a + cut, y0, b - a - 2 * cut, y1 - y0))
            self.paint_window_bars(p, pal, a, b, y0, y1)
            p.restore()
        p.restore()

    def paint_street(self, p, x0, y0, x1, y1, seed=5):
        sky = self.sky_key()
        kind = weather.current()
        p.save()
        p.setClipRect(QRectF(x0, y0, x1 - x0, y1 - y0))
        weather_fx.paint_sky(p, x0, y0, x1, y1, sky, kind, seed)
        rnd = random.Random(seed)
        night = sky != "day"
        x = x0 - 10
        while x < x1:                                                       # 對街的房子
            bw, bh = rnd.uniform(36, 60), rnd.uniform(80, 150)
            c = mix("#5a5550", "#8a7a6a", rnd.random()) if not night else mix("#1a1c24", "#2a2a34", rnd.random())
            p.setBrush(C(c))
            p.drawRect(QRectF(x, y1 - 24 - bh, bw, bh + 24))
            for wy in range(int(y1 - 24 - bh + 8), int(y1 - 34), 18):
                for wx in range(int(x + 5), int(x + bw - 10), 13):
                    lit = night and rnd.random() < 0.55
                    p.setBrush(C("#ffd88a", 200) if lit else C("#2a3040" if not night else "#141820", 150))
                    p.drawRect(QRectF(wx, wy, 7, 10))
            x += bw + rnd.uniform(0, 4)
        p.fillRect(QRectF(x0, y1 - 22, x1 - x0, 22), C("#6a6660" if not night else "#2a2a2e"))             # 人行道
        p.fillRect(QRectF(x0, y1 - 22, x1 - x0, 2), C("#9a9690" if not night else "#3a3a40"))
        if weather.wet(kind):                                               # 下雨：人行道濕濕的、有倒影
            p.fillRect(QRectF(x0, y1 - 20, x1 - x0, 20), C("#000000", 50))
            for _ in range(int((x1 - x0) / 30)):
                px = rnd.uniform(x0, x1)
                p.setBrush(C("#ffd88a" if night else "#c8d4e0", 60))
                p.drawEllipse(QPointF(px, y1 - rnd.uniform(4, 14)), rnd.uniform(6, 16), 1.6)
        for tx in (x0 + 60, x0 + 190) if x1 - x0 > 220 else (x0 + 120,):     # 行道樹
            p.setBrush(C("#4a3a2a"))
            p.drawRect(QRectF(tx - 2, y1 - 60, 4, 40))
            for i in range(6):
                p.setBrush(C(mix("#3a5a30", "#6a8a4a", i / 5) if not night else mix("#14201a", "#24342a", i / 5)))
                p.drawEllipse(QPointF(tx + rnd.uniform(-16, 16), y1 - 70 + rnd.uniform(-14, 10)), rnd.uniform(14, 22), rnd.uniform(12, 18))
        if night:
            p.setBrush(C("#2a2a2e"))
            lx = x0 + (128 if x1 - x0 > 220 else 50)
            p.drawRect(QRectF(lx - 1, y1 - 110, 3, 90))
            g = QRadialGradient(QPointF(lx, y1 - 110), 30)
            g.setColorAt(0, C("#ffd27a", 120))
            g.setColorAt(1, C("#ffd27a", 0))
            p.setBrush(QBrush(g))
            p.drawEllipse(QPointF(lx, y1 - 110), 30, 30)
        p.restore()

    def paint_planter(self, p, x, k, pal, big=False):
        s = PM * k
        f = fy(k)
        h = (0.42 if big else 0.32) * s
        w = (0.2 if big else 0.16) * s
        pot = QPainterPath()
        pot.moveTo(x - w, f - h)
        pot.lineTo(x + w, f - h)
        pot.lineTo(x + w * 0.8, f)
        pot.lineTo(x - w * 0.8, f)
        pot.closeSubpath()
        pot_c = ("#b8a48a", "#e8dcc8", "#a8947a") if not pal["pot_dark"] else ("#3a3a3c", "#5a5a5e", "#2a2a2c")
        p.fillPath(pot, hgrad(x - w, x + w, [(0, C(pot_c[0])), (0.5, C(pot_c[1])), (1, C(pot_c[2]))]))
        rnd = random.Random(int(x))
        n = 14 if big else 10
        for _ in range(n):
            a = rnd.uniform(-2.7, -0.45)
            ln = rnd.uniform(0.45, 1.1 if big else 0.75) * s
            ex, ey = x + math.cos(a) * ln * 0.55, f - h + math.sin(a) * ln
            p.setPen(QPen(C("#3a5030"), 1.2))
            p.drawLine(QPointF(x, f - h), QPointF(ex, ey))
            p.setPen(Qt.NoPen)
            leaf = QPainterPath()
            lw = rnd.uniform(0.07, 0.12) * s
            ang = math.atan2(ey - (f - h), ex - x)
            leaf.moveTo(ex, ey)
            leaf.quadTo(ex + math.cos(ang + 1.2) * lw, ey + math.sin(ang + 1.2) * lw, ex + math.cos(ang) * lw * 2, ey + math.sin(ang) * lw * 2)
            leaf.quadTo(ex + math.cos(ang - 1.2) * lw, ey + math.sin(ang - 1.2) * lw, ex, ey)
            p.fillPath(leaf, C(mix("#2f5a34", "#6a9a4a", rnd.random())))

    def paint_frames(self, p, pal, xs, y, w, h):
        for i, x in enumerate(xs):
            p.fillRect(QRectF(x - w / 2 - 3, y - 3, w + 6, h + 6), C(dark(pal["frame"], 0.2)))
            p.fillRect(QRectF(x - w / 2, y, w, h), C(pal["trim"]))
            art = pal["art"][i % 3]
            p.fillRect(QRectF(x - w / 2 + 5, y + 5, w - 10, h - 10), vgrad(y, y + h, [(0, C(light(art, 0.2))), (1, C(art))]))
            p.setBrush(C(dark(art, 0.3), 160))
            if i % 2 == 0:
                p.drawEllipse(QPointF(x, y + h * 0.55), w * 0.22, h * 0.18)
            else:
                p.drawRect(QRectF(x - w * 0.2, y + h * 0.3, w * 0.4, h * 0.45))

    def paint_sofa_zone(self, p, pal, on):
        """中間：擴店「沙發卡座」靠牆一整排沙發（小圓桌與客人每格畫）；沒擴店是掛畫與邊桌"""
        sd.paint_art_set(p, self.seat_decor()[0], pal, 320, self.wall_y(2.3) - 14)
        if not on:
            s = PM * BACK_K
            top = fy(BACK_K) - 0.8 * s
            p.fillRect(QRectF(380, top, 115, 4), C(pal["top"]))
            p.setBrush(C(pal["edge"]))
            for x in (386, 488):
                p.drawRect(QRectF(x, top + 4, 3, fy(BACK_K) - top - 4))
            self.paint_planter(p, 410, BACK_K - 0.02, pal)
            p.setBrush(C("#efe6d6"))
            p.drawRect(QRectF(455, top - 14, 18, 14))
            return
        sofa = pal["sofa"]
        bk_top, seat_back = self.wall_y(0.98), self.wall_y(0.45)
        seat = fy(BACK_K) - 0.45 * PM * BACK_K
        p.fillPath(rrect(SOFA_X0, bk_top, SOFA_X1, seat_back + 4, 6), vgrad(bk_top, seat_back, [(0, C(light(sofa, 0.12))), (1, C(dark(sofa, 0.18)))]))
        p.setPen(QPen(C(dark(sofa, 0.3)), 1.2))
        x = SOFA_X0 + 18
        while x < SOFA_X1 - 8:                                              # 直條車縫
            p.drawLine(QPointF(x, bk_top + 5), QPointF(x, seat_back - 2))
            x += 23
        p.setPen(Qt.NoPen)
        p.fillRect(QRectF(SOFA_X0 - 2, seat_back, SOFA_X1 - SOFA_X0 + 4, seat - seat_back), vgrad(seat_back, seat, [(0, C(dark(sofa, 0.1))), (1, C(light(sofa, 0.1)))]))
        p.fillPath(rrect(SOFA_X0 - 3, seat - 2, SOFA_X1 + 3, seat + 10, 4), C(sofa))
        p.fillRect(QRectF(SOFA_X0, seat + 10, SOFA_X1 - SOFA_X0, fy(BACK_K) - seat - 10), C(dark(pal["edge"], 0.35)))
        p.fillRect(QRectF(SOFA_X0, fy(BACK_K) - 4, SOFA_X1 - SOFA_X0, 4), C("#000000", 60))

    def paint_library_zone(self, p, pal, on):
        """擴店「書牆長桌」：整面書櫃（長桌、檯燈、客人每格畫）；沒擴店是一塊小層板與海報"""
        if not on:
            y = self.wall_y(1.55)
            p.fillRect(QRectF(625, y, 130, 4), C(pal["shelf"]))
            rnd = random.Random(9)
            x = 632
            for _ in range(9):
                w, h = rnd.uniform(4, 7), rnd.uniform(14, 22)
                p.setBrush(C(rnd.choice(BOOKS[pal["books"]])))
                p.drawRect(QRectF(x, y - h, w, h))
                x += w + 0.8
            self.paint_planter_small(p, 730, y)
            self.paint_frames(p, pal, (690,), self.wall_y(2.45), 70, 52)
            return
        y0, y1 = self.wall_y(2.95), WALL_Y
        p.fillRect(QRectF(LIB_X0, y0, LIB_X1 - LIB_X0, y1 - y0), C(dark(pal["shelf"], 0.35)))
        rnd = random.Random(21)
        cols = BOOKS[pal["books"]]
        n = 7
        for i in range(n):
            ya = y0 + 6 + i * (y1 - y0 - 12) / n
            yb = ya + (y1 - y0 - 12) / n - 5
            x = LIB_X0 + 8
            while x < LIB_X1 - 10:
                if rnd.random() < 0.06:
                    self.paint_planter_small(p, x + 10, yb)
                    x += 22
                    continue
                w, h = rnd.uniform(3.5, 6.5), rnd.uniform(0.6, 0.92) * (yb - ya)
                if rnd.random() < 0.05:                                     # 平放的一疊
                    for j in range(3):
                        p.setBrush(C(rnd.choice(cols)))
                        p.drawRect(QRectF(x, yb - 4 * (j + 1), 22, 3.6))
                    x += 26
                    continue
                p.setBrush(C(rnd.choice(cols)))
                p.drawRect(QRectF(x, yb - h, w, h))
                p.setBrush(C("#ffffff", 30))
                p.drawRect(QRectF(x + 0.6, yb - h + 2, 0.8, h - 4))
                x += w + 0.5
            p.fillRect(QRectF(LIB_X0, yb, LIB_X1 - LIB_X0, 5), vgrad(yb, yb + 5, [(0, C(light(pal["shelf"], 0.15))), (1, C(dark(pal["shelf"], 0.2)))]))
        for x in (LIB_X0, (LIB_X0 + LIB_X1) / 2 - 3, LIB_X1 - 7):
            p.fillRect(QRectF(x, y0, 7, y1 - y0), hgrad(x, x + 7, [(0, C(light(pal["shelf"], 0.1))), (1, C(dark(pal["shelf"], 0.15)))]))
        p.fillRect(QRectF(LIB_X0 - 4, y0 - 6, LIB_X1 - LIB_X0 + 8, 7), C(pal["shelf"]))

    def paint_planter_small(self, p, x, y):
        p.setBrush(C("#d8ccb8"))
        p.drawRect(QRectF(x - 6, y - 10, 12, 10))
        for i in range(5):
            a = -math.pi * (0.15 + 0.7 * i / 4)
            p.setBrush(C(mix("#3a6a3a", "#7a9a5a", i / 4)))
            p.drawEllipse(QPointF(x + math.cos(a) * 9, y - 12 + math.sin(a) * 8), 5, 3)

    def paint_right_wall(self, p, pal, on):
        """後牆右邊：擴店「轉角窗景座」是第二扇大窗（paint_seat_window）；沒擴店是黑板菜單與衣帽架"""
        if on:
            return
        y = self.wall_y(2.3)
        p.fillRect(QRectF(838, y - 4, 108, 92), C(pal["frame"]))
        p.fillRect(QRectF(843, y + 1, 98, 82), C("#262a28"))
        f = QFont(self.ui, 7)
        f.setBold(True)
        p.setFont(f)
        p.setPen(C("#e8e0d0"))
        p.drawText(QRectF(843, y + 6, 98, 12), Qt.AlignCenter, "MENU")
        p.setPen(QPen(C("#e8e0d0", 150), 1))
        for i in range(5):
            p.drawLine(QPointF(852, y + 26 + i * 11), QPointF(905 - (i % 2) * 14, y + 26 + i * 11))
            p.drawLine(QPointF(918, y + 26 + i * 11), QPointF(932, y + 26 + i * 11))
        p.setPen(Qt.NoPen)
        x = 985
        p.setPen(QPen(C(dark(pal["frame"], 0.2)), 3))
        p.drawLine(QPointF(x, self.wall_y(1.8)), QPointF(x, WALL_Y + 6))
        p.drawLine(QPointF(x - 14, WALL_Y + 6), QPointF(x + 14, WALL_Y + 6))
        for d in (-1, 1):
            p.drawLine(QPointF(x, self.wall_y(1.75)), QPointF(x + d * 12, self.wall_y(1.62)))
        p.setPen(Qt.NoPen)
        p.setBrush(C("#7a5a4a"))
        p.drawPath(rrect(x + 4, self.wall_y(1.66), x + 18, self.wall_y(1.05), 5))
        p.setBrush(C("#3a4a5a"))
        p.drawPath(rrect(x - 17, self.wall_y(1.64), x - 5, self.wall_y(1.2), 4))
        self.paint_planter(p, 870, BACK_K, pal, big=True)

    def paint_seat_lamp(self, p, pal, x, k):
        """吊燈：從天花板垂下來（燈罩底在離地 2.1 m）"""
        s = PM * k
        yb = fy(k) - 2.05 * s
        top = -TOP_PAD - 2
        p.setPen(QPen(C("#1a1714"), 1))
        p.drawLine(QPointF(x, top), QPointF(x, yb - 0.2 * s))
        p.setPen(Qt.NoPen)
        glow = QRadialGradient(QPointF(x, yb + 4), 0.9 * s)
        glow.setColorAt(0, C("#ffd88a", 70))
        glow.setColorAt(1, C("#ffd88a", 0))
        p.setBrush(QBrush(glow))
        p.drawEllipse(QPointF(x, yb + 4), 0.9 * s, 0.9 * s)
        sd.paint_pendant(p, self.seat_decor()[2], pal, x, yb, s)

    # ───────────── 每格畫：桌椅、客人、杯子 ─────────────
    def paint_seat_units(self, p, W, have, base, guests, cat=False, preview=False):
        pal = self.seat_pal()
        slots = self.seat_slots(have, base)
        units = {}
        for i, s in enumerate(slots):
            units.setdefault(s["unit"], []).append(i)
        p.save()
        p.translate((W - DESIGN_W) / 2, 0)
        p.setPen(Qt.NoPen)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        t = self.anim_t
        order = sorted(units, key=lambda u: (u[2], u[1]))
        extras = [(TREE_K, self.paint_seat_tree)]                           # 貓跳台、店貓、狗、兔子照深度插在桌椅之間
        if cat:
            extras.append((self.cat.k, self.paint_seat_cat))
        if preview is not None:                                             # None：擴店縮圖，不畫動物
            extras += self.seat_pet_extras(preview)
        extras.sort(key=lambda e: e[0])
        for u in order:
            while extras and u[2] > extras[0][0]:
                extras.pop(0)[1](p)
            kind = u[0]
            if kind == "stool":
                self.paint_bar_seat(p, u, units[u][0], slots, guests, pal, t)
            elif kind == "sofa":
                self.paint_front_table(p, u, units[u], slots, guests, pal, t, round_table=True)
            elif kind == "library":
                self.paint_front_table(p, u, units[u], slots, guests, pal, t, round_table=False)
            else:
                self.paint_two_top(p, u, units[u], slots, guests, pal, pal["chair_kind"], t)
        for _k, fn in extras:
            fn(p)
        self.paint_foreground(p, pal)
        p.restore()

    def seat_static(self, p, key, rect, draw):
        """不會動的桌椅：照目前的位置與解析度畫成小圖，之後每格直接貼（跟直接畫的像素一樣，4K 省一半時間）。
        rect 是畫的範圍（目前座標）；只快取畫到主畫面（self._frame）的時候，跟 cached_layer 一樣"""
        dev = p.device()
        if dev is not getattr(self, "_frame", None):
            draw(p)
            return
        t, dpr = p.worldTransform(), dev.devicePixelRatio()
        key = (key, t.m11(), t.m22(), t.dx(), t.dy(), dpr)
        cache = self.__dict__.setdefault("_seat_static", OrderedDict())
        hit = cache.get(key)
        if hit is None:
            r = t.mapRect(rect)
            x, y = math.floor(r.left() * dpr) - 1, math.floor(r.top() * dpr) - 1
            img = QImage(math.ceil(r.right() * dpr) + 1 - x, math.ceil(r.bottom() * dpr) + 1 - y, QImage.Format_ARGB32_Premultiplied)
            img.fill(Qt.transparent)
            q = QPainter(img)
            q.setRenderHints(p.renderHints())
            q.setPen(Qt.NoPen)
            q.setTransform(t * QTransform.fromScale(dpr, dpr) * QTransform.fromTranslate(-x, -y))
            draw(q)
            q.end()
            img.setDevicePixelRatio(dpr)
            cache[key] = hit = (img, QPointF(x / dpr, y / dpr))
            while len(cache) > SEAT_STATIC_MAX:
                cache.popitem(last=False)
        else:
            cache.move_to_end(key)
        p.save()
        p.resetTransform()
        p.drawImage(hit[1], hit[0])
        p.restore()

    def _guest(self, guests, i):
        g = guests.get(i)
        return g if g else (None, 0.0)

    def guest_pose(self, g):
        pr = g.get("prop", "none")
        return {"book": "read", "laptop": "laptop", "phone": "phone", "notebook": "write", "chat": "chat"}.get(pr, "rest")

    def paint_two_top(self, p, u, idx, slots, guests, pal, chair, t):
        """兩人桌（側面）：椅子 → 客人身體 → 桌子 → 杯子與桌上的東西 → 靠近我們的手"""
        _, tx, k = u
        s = PM * k
        f = fy(k)
        seat = f - 0.46 * s
        tv = 0.28
        look = (chair, pal["chair"], pal["seat"], pal["top"], pal["base"])
        chairs = tuple((slots[i]["x"], slots[i]["d"]) for i in idx)

        def draw_chairs(q):
            q.setBrush(C("#000000", 45))
            q.drawEllipse(QPointF(tx, f), 0.75 * s, 0.05 * s)
            for x, d in chairs:
                self.paint_chair(q, x, f, s, d, pal, chair)
        x0, x1 = min([tx] + [c[0] for c in chairs]) - 0.4 * s, max([tx] + [c[0] for c in chairs]) + 0.4 * s
        x0, x1 = min(x0, tx - 0.8 * s), max(x1, tx + 0.8 * s)
        self.seat_static(p, ("chairs", u, chairs, look), QRectF(x0, f - 1.05 * s, x1 - x0, 1.15 * s), draw_chairs)
        people_here = []
        for i in idx:
            sl = slots[i]
            g, a = self._guest(guests, i)
            if g is not None:
                people_here.append((sl, g, a))
        reach = {}
        for sl, g, a in people_here:
            lk = people.look_of(g["seed"])
            r = reach[id(g)] = self.guest_reach(g["slot"]) if hasattr(self, "guest_reach") else None   # 彎腰摸旁邊的動物
            p.save()
            p.setOpacity(a)
            people.paint_side(p, sl["x"], seat, s, sl["d"], lk, self.guest_pose(g), tv, "chair", t, "body",
                              lean=-r["tilt"] if r else None, crouch=r["crouch"] if r else 0.0, look_back=bool(r and r["back"]))
            p.restore()
        vase = "splant_vase" in self.seat_decor()[3]

        def draw_table(q):
            self.paint_round_table(q, tx, f, s, pal)
            if vase:
                sd.paint_vase(q, tx, f - 0.75 * s - 0.01 * s, s)
        self.seat_static(p, ("table", u, vase, look), QRectF(tx - 0.4 * s, f - 1.3 * s, 0.8 * s, 1.4 * s), draw_table)
        for sl, g, a in people_here:
            p.save()
            p.setOpacity(a)
            d = sl["d"]
            pose = self.guest_pose(g)
            top = f - 0.75 * s
            self.paint_table_prop(p, tx, top, s, d, pose, g)
            self.paint_seat_cup(p, g, tx - d * (0.2 if pose != "laptop" else 0.25) * s, top + 0.01 * s, s, a)
            r = reach.get(id(g))
            people.paint_side(p, sl["x"], seat, s, d, people.look_of(g["seed"]), pose, tv, "chair", t, "arm",
                              lean=-r["tilt"] if r else None)
            p.restore()

    def paint_chair(self, p, x, f, s, d, pal, kind):
        """側面的椅子（bent 曲木椅、metal 鐵椅、ash 白蠟木椅）：x 是坐的人的臀部；椅背在他背後（−d 那邊）"""
        col, seatc = pal["chair"], pal["seat"]
        with people._Frame(p, x, f, s, d):
            w = 0.022 if kind == "bent" else 0.018
            p.setPen(QPen(C(dark(col, 0.2)), w, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(-0.13, 0.44), QPointF(-0.17, 0.0))           # 後腳
            p.drawLine(QPointF(0.25, 0.44), QPointF(0.29, 0.0))             # 前腳
            p.setPen(QPen(C(col), w, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(-0.10, 0.44), QPointF(-0.12, 0.0))
            p.drawLine(QPointF(0.21, 0.44), QPointF(0.23, 0.0))
            p.setBrush(Qt.NoBrush)
            if kind == "bent":
                p.drawEllipse(QPointF(0.06, 0.2), 0.17, 0.02)               # 腳的圈
                p.setPen(QPen(C(col), 0.028, Qt.SolidLine, Qt.RoundCap))
                path = QPainterPath()
                path.moveTo(-0.13, 0.44)
                path.cubicTo(-0.17, 0.62, -0.2, 0.78, -0.15, 0.9)
                path.cubicTo(-0.1, 0.96, -0.06, 0.86, -0.11, 0.62)
                p.drawPath(path)
            elif kind == "ash":                                             # 兩條橫的椅背
                p.setPen(QPen(C(col), 0.022, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(-0.13, 0.44), QPointF(-0.16, 0.82))
                p.setPen(Qt.NoPen)
                for v in (0.62, 0.76):
                    p.fillRect(QRectF(-0.2, v, 0.07, 0.05), C(col))
            else:
                p.setPen(QPen(C(col), 0.02, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(-0.14, 0.44), QPointF(-0.17, 0.86))
                p.setPen(Qt.NoPen)
                back = _quad((-0.19, 0.6), (-0.15, 0.6), (-0.12, 0.86), (-0.17, 0.87))
                p.fillPath(back, C(seatc))
            p.setPen(Qt.NoPen)
            seatp = QPainterPath()
            seatp.addRoundedRect(QRectF(-0.16, 0.43, 0.45, 0.04), 0.015, 0.015)
            p.fillPath(seatp, C(seatc))
            p.fillRect(QRectF(-0.15, 0.465, 0.43, 0.008), C(light(seatc, 0.2)))

    def paint_round_table(self, p, x, f, s, pal):
        top_c, base = pal["top"], pal["base"]
        top = f - 0.75 * s
        kind = pal["chair_kind"]
        if kind == "ash":                                                   # 三支細木腳
            p.setPen(QPen(C(base), 0.022 * s, Qt.SolidLine, Qt.RoundCap))
            for dx in (-0.2, 0.0, 0.2):
                p.drawLine(QPointF(x + dx * 0.4 * s, top + 0.03 * s), QPointF(x + dx * s, f))
            p.setPen(Qt.NoPen)
        else:
            p.setBrush(C(base))
            p.drawRect(QRectF(x - 0.022 * s, top, 0.044 * s, f - top))
            if kind == "bent":
                p.drawRect(QRectF(x - 0.22 * s, f - 0.025 * s, 0.44 * s, 0.025 * s))     # 十字腳座（側面看是一條）
            else:
                p.drawEllipse(QPointF(x, f - 0.01 * s), 0.2 * s, 0.03 * s)
        p.setBrush(C(dark(top_c, 0.25)))
        p.drawRect(QRectF(x - 0.33 * s, top, 0.66 * s, 0.035 * s))
        p.setBrush(vgrad(top - 0.04 * s, top + 0.02 * s, [(0, C(light(top_c, 0.12))), (1, C(top_c))]))
        p.drawEllipse(QPointF(x, top), 0.33 * s, 0.045 * s)

    def paint_table_prop(self, p, tx, top, s, d, pose, g):
        """桌上的東西（照那位客人在做什麼）"""
        with people._Frame(p, tx, top, s, -d):                              # 往那位客人那邊是 +x
            if pose == "laptop":
                p.fillRect(QRectF(-0.02, 0.0, 0.25, 0.015), C("#a8acb2"))
                scr = _quad((-0.02, 0.012), (0.0, 0.012), (-0.07, 0.22), (-0.09, 0.22))
                p.fillPath(scr, C("#7a7e84"))
            elif pose == "write":
                p.fillRect(QRectF(0.02, 0.0, 0.18, 0.01), C("#f4efe2"))
            elif pose == "rest" and g["seed"] < 0.4:
                p.fillRect(QRectF(0.0, 0.0, 0.17, 0.028), C(mix("#7a3a30", "#3a5a6a", g["seed"] * 2)))
                p.fillRect(QRectF(0.005, 0.006, 0.16, 0.015), C("#efe6d2"))

    def paint_seat_cup(self, p, g, x, base, s, a):
        """桌上那一杯（照真實比例），剛坐下時冒熱氣"""
        c = g.get("cup")
        ck = s * CUP_K
        if c is not None and c.get("img") is not None:
            p.save()
            p.translate(x, base)
            p.scale(ck, ck)
            self.paint_ready_cup(p, c, 0.0, 0.0, 1.0)
            p.restore()
            hot, h = not c.get("iced"), c.get("h", 60) * ck
        else:                                                               # 沒有杯子資料（舊存檔、測試）：畫一個咖啡杯
            p.setBrush(C("#efe9e0"))
            p.drawEllipse(QPointF(x, base), 0.07 * s, 0.012 * s)
            p.drawPath(rrect(x - 0.04 * s, base - 0.085 * s, x + 0.04 * s, base - 0.005 * s, 0.012 * s))
            hot, h = True, 0.085 * s
        if hot and g["t"] > orders.SIT_TIME[0] * 0.5:
            t = self.anim_t + g["seed"] * 7
            p.setPen(QPen(C("#ffffff", int(60 * a)), max(0.6, 0.012 * s), Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            for i in range(2):
                ph = (t * 0.5 + i * 0.5) % 1.0
                path = QPainterPath()
                y0 = base - h - 0.02 * s
                x0 = x + (i - 0.5) * 0.03 * s
                path.moveTo(x0, y0 - ph * 0.05 * s)
                for j in range(1, 5):
                    path.lineTo(x0 + math.sin(t * 2 + j + i) * 0.015 * s, y0 - ph * 0.05 * s - j * 0.03 * s)
                p.drawPath(path)
            p.setPen(Qt.NoPen)

    def paint_bar_seat(self, p, u, i, slots, guests, pal, t):
        """窗邊吧台：高腳椅，客人背對我們看窗外；杯子在吧台上（偏一邊才看得到）"""
        _, x, k = u
        s = PM * k
        f = fy(k)
        seat = f - 0.74 * s
        g, a = self._guest(guests, i)
        if g is not None:
            top = fy(0.99) - 1.05 * PM * 0.99
            side = 1 if g["seed"] > 0.5 else -1
            self.paint_seat_cup(p, g, x + side * 0.24 * PM, top + 1.5, PM * 0.99, a)
        self.seat_static(p, ("stool", u, pal["chair_kind"], pal["chair"], pal["seat"]),
                         QRectF(x - 0.25 * s, seat - 0.06 * s, 0.5 * s, f - seat + 0.12 * s),
                         lambda q: self.paint_stool(q, x, f, s, pal))
        if g is not None:
            p.save()
            p.setOpacity(a)
            r = self.guest_reach(g["slot"]) if hasattr(self, "guest_reach") else None
            people.paint_back(p, x, seat, s, people.look_of(g["seed"]), t, r["tilt"] if r else 0.0, r["side"] if r else 0,
                              r["crouch"] if r else 0.0)
            p.restore()
            p.setBrush(C(pal["seat"]))                                       # 椅面的邊蓋住臀部，看得出是坐著（高腳椅沒有椅背，
            p.drawPath(rrect(x - 0.2 * s, seat - 0.015 * s, x + 0.2 * s, seat + 0.05 * s, 3))   # 跟沒人坐時同一張椅子）
            p.fillRect(QRectF(x - 0.2 * s, seat + 0.02 * s, 0.4 * s, 0.03 * s), C(dark(pal["seat"], 0.2)))

    def paint_stool(self, p, x, f, s, pal):
        """窗邊的高腳椅"""
        seat = f - 0.74 * s
        col = pal["chair"] if pal["chair_kind"] != "ash" else dark(pal["chair"], 0.1)
        p.setPen(QPen(C(col), 0.024 * s, Qt.SolidLine, Qt.RoundCap))
        for dx in (-0.15, 0.15):
            p.drawLine(QPointF(x + dx * 0.6 * s, seat + 0.02 * s), QPointF(x + dx * s, f))
        p.setPen(QPen(C(light(col, 0.15)), 0.018 * s))
        p.drawLine(QPointF(x - 0.12 * s, f - 0.28 * s), QPointF(x + 0.12 * s, f - 0.28 * s))
        p.setPen(Qt.NoPen)
        p.setBrush(C("#000000", 40))
        p.drawEllipse(QPointF(x, f), 0.2 * s, 0.03 * s)
        p.setBrush(C(pal["seat"]))
        p.drawEllipse(QPointF(x, seat + 0.01 * s), 0.18 * s, 0.035 * s)
        p.fillRect(QRectF(x - 0.18 * s, seat + 0.01 * s, 0.36 * s, 0.03 * s), C(dark(pal["seat"], 0.2)))

    def paint_front_table(self, p, u, idx, slots, guests, pal, t, round_table):
        """面向我們坐的客人（沙發卡座、書牆長桌）：腿 → 身體 → 桌子 → 手與桌上的東西、杯子"""
        kind, tx, k = u
        s = PM * k
        f = fy(k)
        sp = PM * BACK_K
        seat = fy(BACK_K) - 0.45 * sp
        top = f - (0.74 if round_table else 0.76) * s
        tv = (seat - top) / sp
        here = []
        for i in idx:
            g, a = self._guest(guests, i)
            if g is not None:
                here.append((slots[i], g, a))
        if not round_table:                                                 # 書牆長桌的椅子（椅背從客人後面露出一點）
            for i in idx:
                x = slots[i]["x"]
                p.fillPath(rrect(x - 0.17 * sp, seat - 0.42 * sp, x + 0.17 * sp, seat - 0.36 * sp, 2), C(pal["chair"]))
                p.setBrush(C(pal["chair"]))
                for dx in (-0.15, 0.15):
                    p.drawRect(QRectF(x + dx * sp - 1, seat - 0.38 * sp, 2.2, 0.38 * sp))
        for sl, g, a in here:
            lk = people.look_of(g["seed"])
            p.save()
            p.setOpacity(a)
            people.paint_front(p, sl["x"], seat, sp, lk, self.guest_pose(g), tv, t, "body")
            p.restore()
        if round_table:                                                     # 沙發坐墊的前緣蓋住臀部，看得出是坐著
            sofa = pal["sofa"]
            p.fillPath(rrect(tx - 0.53 * sp, seat - 0.035 * sp, tx + 0.53 * sp, seat + 0.07 * sp, 3),
                       vgrad(seat - 0.035 * sp, seat + 0.07 * sp, [(0, C(light(sofa, 0.14))), (1, C(dark(sofa, 0.12)))]))
        else:
            for i in idx:
                x = slots[i]["x"]
                p.fillPath(rrect(x - 0.2 * sp, seat - 0.02 * sp, x + 0.2 * sp, seat + 0.035 * sp, 2), C(pal["seat"]))
                p.setBrush(C(dark(pal["chair"], 0.2)))
                for dx in (-0.17, 0.15):
                    p.drawRect(QRectF(x + dx * sp, seat + 0.03 * sp, 2.2, f - seat - 0.03 * sp))
        for sl, g, a in here:
            p.save()
            p.setOpacity(a)
            people.paint_front_legs(p, sl["x"], seat, sp, people.look_of(g["seed"]), 0.45)
            p.restore()
        if round_table:
            p.setBrush(C(pal["base"]))
            p.drawRect(QRectF(tx - 0.025 * s, top, 0.05 * s, f - top))
            p.drawEllipse(QPointF(tx, f - 0.01 * s), 0.18 * s, 0.025 * s)
            p.setBrush(C(dark(pal["top"], 0.25)))
            p.drawRect(QRectF(tx - 0.34 * s, top, 0.68 * s, 0.03 * s))
            p.setBrush(vgrad(top - 0.05 * s, top + 0.02 * s, [(0, C(light(pal["top"], 0.12))), (1, C(pal["top"]))]))
            p.drawEllipse(QPointF(tx, top), 0.34 * s, 0.055 * s)
        else:
            x0, x1 = LIB_X0 + 4, LIB_X1 - 4
            p.setBrush(C(dark(pal["top"], 0.35)))
            for x in (x0 + 6, x1 - 10):
                p.drawRect(QRectF(x, top, 5, f - top))
            p.fillRect(QRectF(x0, top + 0.03 * s, x1 - x0, 0.09 * s), C(dark(pal["top"], 0.25)))
            p.fillRect(QRectF(x0 - 3, top - 0.025 * s, x1 - x0 + 6, 0.06 * s), vgrad(top - 0.025 * s, top + 0.035 * s, [(0, C(light(pal["top"], 0.15))), (1, C(dark(pal["top"], 0.1)))]))
            for lx in (x0 + 52, x1 - 52):                                   # 檯燈
                p.setBrush(C("#c8a04a"))
                p.drawRect(QRectF(lx - 1, top - 0.32 * s, 2, 0.3 * s))
                p.drawEllipse(QPointF(lx, top - 0.02 * s), 0.07 * s, 0.015 * s)
                shade = _quad_px((lx - 0.13 * s, top - 0.3 * s), (lx + 0.13 * s, top - 0.3 * s), (lx + 0.09 * s, top - 0.4 * s), (lx - 0.09 * s, top - 0.4 * s))
                p.fillPath(shade, C("#2f5a44"))
                glow = QRadialGradient(QPointF(lx, top - 0.25 * s), 0.35 * s)
                glow.setColorAt(0, C("#ffe0a0", 70))
                glow.setColorAt(1, C("#ffe0a0", 0))
                p.setBrush(QBrush(glow))
                p.drawEllipse(QPointF(lx, top - 0.2 * s), 0.35 * s, 0.25 * s)
        for sl, g, a in here:
            lk = people.look_of(g["seed"])
            pose = self.guest_pose(g)
            p.save()
            p.setOpacity(a)
            people.paint_front(p, sl["x"], seat, sp, lk, pose, tv, t, "arm")
            side = 1 if (sl["x"] > tx or not round_table) else -1
            self.paint_seat_cup(p, g, sl["x"] + side * (0.14 if pose != "laptop" else 0.2) * sp, top + 0.015 * s, s, a)
            p.restore()

    def paint_foreground(self, p, pal):
        """右下角最靠近我們的一盆大植物（有景深）；擺了琴葉榕的話左前方再一盆"""
        self.paint_planter(p, 1000, 1.85, pal, big=True)
        if "splant_fig" in self.seat_decor()[3]:
            sd.paint_fig(p, 24, fy(1.8), PM * 1.8, pal)


def _quad(a, b, c, d):
    path = QPainterPath()
    path.moveTo(*a)
    for pt in (b, c, d):
        path.lineTo(*pt)
    path.closeSubpath()
    return path


_quad_px = _quad

# 商店卡片的縮圖：每一級要看的那一塊（設計座標的矩形）
ZONE_RECT = {"exp_window": (10, -50, 300, 222), "exp_terrace": (790, -50, 1030, 222),
             "exp_sofa": (284, 40, 590, 222), "exp_library": (582, -70, 810, 222)}


def expansion_image(app, key, w, h, dpr=1.0, ok=True):
    """擴店卡片的縮圖：用座位區的繪圖函式畫出買了這一級的樣子（空的桌椅），裁出那一塊；ok 為假變暗"""
    pm = QPixmap(round(w * dpr), round(h * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.transparent)
    q = QPainter(pm)
    q.setRenderHint(QPainter.Antialiasing)
    x0, y0, x1, y1 = ZONE_RECT[key]
    ox = (app._scene_w - DESIGN_W) / 2
    k = min(w / (x1 - x0), h / (y1 - y0))
    q.translate((w - (x1 - x0) * k) / 2, (h - (y1 - y0) * k) / 2)
    q.scale(k, k)
    q.translate(-x0 - ox, -y0)
    have = list(expansion.ORDER[:expansion.ORDER.index(key) + 1])
    q.setClipRect(QRectF(x0 + ox, y0, x1 - x0, y1 - y0))
    app.paint_seat_room(q, app._scene_w, have)
    app.paint_seat_units(q, app._scene_w, have, growth.seats(app.shop_level()), {}, preview=None)
    if not ok:
        q.resetTransform()
        q.setClipping(False)
        q.setCompositionMode(QPainter.CompositionMode_SourceAtop)      # 只壓暗畫到的地方（透明的邊不變灰）
        q.fillRect(QRectF(0, 0, w, h), C("#000000", 140))
    q.end()
    return pm
