"""烘豆台：畫面（生豆麻布袋、滾筒烘豆機、銀皮收集筒、冷卻盤、烘好的豆袋）、烘焙曲線卡片，以及控制（mixin，併入 CafeDesk）

右鍵「沖煮方式」→「烘豆台」切到這個畫面（`roaster_view`；沖煮方式 `self.method` 與飲品不變，離開就回到原本的畫面）。
一批烘豆是背景批次 `self.roast_batch`（roast.Batch）：只有舀生豆倒進豆斗那幾秒要咖啡師在場（`roast_attended()` 算在 busy 裡），
之後切走也照樣烘，`step_roast()` 每格推進；烘好自動下豆、冷卻、裝袋，放進 `self.roasted`（自家烘焙的熟豆，設定檔 `roasted_bags`）。
營業中咖啡師空著、自家烘焙的熟豆快沒了、有生豆時自己去烘一批（`auto_roast`，右鍵「烘豆」可以關）。
畫面用場景座標，寬 ROAST_W 置中；烘的時候拉近看滾筒的觀察窗（`roast_zoom`）。
"""
import math
import random
import time

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QPen, QPainterPath, QFont, QFontMetricsF, QBrush, QRadialGradient

from .. import roast, beans
from ..festivals import today
from ..gfx import C, mix, vgrad, hgrad, rrect
from ..i18n import T
from ..layout import FLOOR, TOP_PAD
from ..util import clamp, lerp
from ..workflow import ease, arc_move

ROAST_W = 500                     # 烘豆台畫面寬（場景座標，跟沖煮台一樣在 16:9 視窗裡置中）
# 版面（場景座標）
SACK_X = 22                       # 生豆麻布袋左緣
BAGS_X = 104                      # 烘好的豆袋（最多畫 3 包）
CAB = (150, 304)                  # 烘豆機下半部（燃燒器箱）的左右
FACE_C = (227, FLOOR - 178)       # 滾筒正面圓板的中心
FACE_R = 52
WIN_R = 25                        # 觀察窗半徑
HOPPER = (227, FLOOR - 236)       # 豆斗下緣中心（接到滾筒上方）
CYCLONE_X = 352                   # 銀皮收集筒中心
TRAY_C = (398, FLOOR - 52)        # 冷卻盤中心（盤面）
TRAY_R = (74, 18)
ROAST_ZOOM = 1.65                 # 烘的時候拉近到幾倍（豆斗上緣剛好留在畫面內）
ZOOM_TO = (ROAST_W / 2, FLOOR - (FLOOR - FACE_C[1]) * ROAST_ZOOM)   # 拉近時觀察窗移到哪裡：機腳一直站在檯面上
CARD_W, CARD_H = 248, 128

ENAMEL = ("#2e3134", "#4a4f54", "#1d1f21")      # 機身的霧黑烤漆
BRASS = ("#8a6a32", "#e0c27a", "#b08a44")
STEEL = [(0, "#7d848a"), (0.25, "#d9dde0"), (0.5, "#f2f4f5"), (0.75, "#b9bfc4"), (1, "#6d747a")]


class RoasterRenderer:
    # ───────────── 狀態 ─────────────
    def init_roaster(self, cfg):
        self.roaster_view = False
        self._roast_back = False                      # 營業中咖啡師過來裝豆：裝好就回櫃檯
        p = cfg.get("roast_params")
        self.roast_params = dict(p) if roast.valid_params(p) else roast.default_params()
        b = cfg.get("roast_batch")
        self.roast_batch = roast.Batch.from_cfg(b) if isinstance(b, dict) else None
        last = cfg.get("roast_last")
        self.roast_last = roast.Batch.from_cfg(dict(last, phase="bag")) if isinstance(last, dict) else None
        bags = cfg.get("roasted_bags")
        self.roasted = [x for x in (bags if isinstance(bags, list) else [])
                        if isinstance(x, dict) and beans.valid_bag(x) and beans.is_home(x) and float(x["left"]) >= beans.MIN_LEFT]
        self.auto_roast = bool(cfg.get("auto_roast", True))
        self.roast_zoom = 0.0
        self.roast_fx = []                            # 煙、銀皮、爆裂的小粒子（只在烘豆畫面推進）
        self.roast_hover = False
        self.roast_card_alpha = 0.0
        self._roast_save_at = 0.0

    def roaster_cfg(self):
        b = self.roast_batch
        last = self.roast_last
        return dict(roast_params=self.roast_params, roast_batch=b.to_cfg() if b else None,
                    roast_last=last.to_cfg() if last else None, roasted_bags=self.roasted, auto_roast=self.auto_roast)

    def reset_roaster(self):
        """重新遊玩：烘到一半的、烘好的熟豆、上一批的紀錄都清掉（參數是偏好，留著）"""
        self.roast_batch = None
        self.roast_last = None
        self.roasted = []
        self.roaster_view = False
        self.roast_fx.clear()

    # ───────────── 擁有、庫存 ─────────────
    def roaster_owned(self):
        return roast.ROASTER_KEY in self.stats.data["owned"]

    def roaster_open(self):
        """商店買得到烘豆機了嗎（店鋪 Lv.7）"""
        return self.shop_level() >= roast.ROASTER_LEVEL

    def can_use_roaster(self):
        """練習模式：買了就能用；營業模式也一樣（不另外看等級）"""
        return self.roaster_owned()

    def buy_roaster(self, _key=None):
        if self.roaster_owned() or not self.roaster_open():
            return False
        if not self.stats.record_purchase(roast.ROASTER_KEY, roast.ROASTER_PRICE):
            return False
        self.sound.once("coin", 0.5)
        self.toast(T("買了烘豆機：右鍵「沖煮方式」→「烘豆台」"), kind="trophy")
        self.build_menu()
        self.save_config()
        return True

    def green_stock(self, origin=None):
        st = self.stats.data["green_stock"]
        return st.get(origin, 0) if origin else sum(st.values())

    def lot_left(self, key):
        """這款限量生豆這週還能買幾批（不是本週精選就是 0）"""
        day = today()
        if key not in roast.week_lots(day):
            return 0
        return max(0, beans.LOTS[key]["limit"] - self.stats.lot_bought(key, roast.week_key(day)))

    def buy_green(self, origin):
        """商店：買一批生豆（GREEN_G 克）放進生豆庫存；限量生豆要是本週精選、還沒買到限購數"""
        if not roast.valid_green(origin) or not self.roaster_owned():
            return False
        if roast.is_lot(origin) and self.lot_left(origin) <= 0:
            return False
        if not self.stats.record_green_buy(origin, roast.green_price(origin)):
            return False
        self.sound.once("coin", 0.5)
        self.toast(T("買了一批{name}生豆（庫存 {n} 批）", name=T(roast.green_name(origin)), n=self.green_stock(origin)))
        return True

    def home_bags(self):
        """自家烘焙、還沒開的熟豆（舊的在前）"""
        return [b for b in self.roasted if b["left"] >= beans.MIN_LEFT]

    def pick_home_bag(self):
        """自動開包時挑哪一包自家烘焙的：養好的（REST_DAYS 天以上）裡最早烘的；都還沒養好就回傳 None"""
        rested = [b for b in self.home_bags() if beans.bag_age(b) >= roast.REST_DAYS]
        return min(rested, key=lambda b: b["roasted"]) if rested else None

    def use_home_bag(self, b):
        """把這包自家烘焙的倒進磨豆機（現在這包有剩的收起來）"""
        if b not in self.roasted:
            return False
        self.stash_bag(None)
        self.roasted.remove(b)
        self.bag = b
        self.sync_bag()
        if self.business():
            self.barista.shake_up(self.params)
        self.sound.once("tap", 0.4)
        self.show_notice(T("開了一包自家烘焙：{name}（{roast} {q} 分，烘焙後第 {d} 天）", name=T(beans.bag_name(b)),
                           roast=T(beans.bag_roast(b)), q=b.get("q", 0), d=beans.bag_age(b)))
        if self.settings_dlg is not None:
            self.settings_dlg.sync_bean()
        self.announce(self.stats.record_bag(b["origin"]))
        self.save_config()
        return True

    def request_home_bag(self, b):
        if self.busy():
            self.toast(T("咖啡師忙完這杯再換"), 4.0)
            return False
        return self.use_home_bag(b)

    # ───────────── 畫面切換 ─────────────
    def set_roaster_view(self, on):
        """右鍵「沖煮方式」的「烘豆台」：切到烘豆台畫面（沖煮方式與飲品不變）"""
        on = bool(on) and self.can_use_roaster()
        if on == self.roaster_view:
            self.sync_method_checks()
            return
        if self.busy():
            self.sync_method_checks()
            return
        self.begin_fade()
        self.roaster_view = on
        self.hover = self.status_hover = self.roast_hover = False
        self.roast_zoom = 1.0 if self.roast_focus() else 0.0
        self.steam.clear()
        self.drops.clear()
        self.build_menu()
        self.save_config()
        self.set_frame_interval(16)

    def leave_roaster_view(self):
        if self.roaster_view:
            self.begin_fade()
            self.roaster_view = False
            self._roast_back = False
            self.hover = self.status_hover = self.roast_hover = False

    def sync_method_checks(self):
        acts = getattr(self, "method_actions", None)
        if not acts:
            return
        if self.roaster_view and "roast" in acts:
            acts["roast"].setChecked(True)
        elif self.method in acts:
            acts[self.method].setChecked(True)

    # ───────────── 開始一批 ─────────────
    def roast_attended(self):
        """咖啡師正在裝生豆（算在 making／busy 裡）"""
        b = self.roast_batch
        return b is not None and b.attended()

    def roast_running(self):
        b = self.roast_batch
        return b is not None and not b.done

    def start_roast(self, params=None, auto=False):
        """開始烘一批：要有烘豆機、生豆庫存，滾筒裡沒有別批；回傳是否開始"""
        if not self.roaster_owned():
            self.show_notice(T("烘豆機要在商店購買（店鋪 Lv.{n} 解鎖）", n=roast.ROASTER_LEVEL))
            return False
        if self.roast_running():
            b = self.roast_batch
            self.show_notice(T("這批還在烘，大約 {s} 秒後好", s=int(math.ceil(b.remaining()))))
            return False
        p = dict(params or self.roast_params)
        if not self.stats.record_green_use(p["origin"]):
            self.show_notice(T("沒有{name}的生豆了，到商店「烘豆」買", name=T(roast.green_name(p["origin"]))))
            self.sound.once("ding_lo", 0.4)
            return False
        self.roast_batch = roast.Batch(p, auto=auto)
        self.roast_fx.clear()
        self.sound.once("beans", 0.5)
        self.save_config()
        self.set_frame_interval(16)
        return True

    def manual_roast(self):
        if self.busy():
            return
        self.start_roast()

    def auto_roast_origin(self):
        """營業中自動烘：生豆庫存最多的那種（一樣多就隨機）"""
        st = {k: n for k, n in self.stats.data["green_stock"].items() if n > 0 and k in roast.GREEN_PRICE}
        if not st:
            return None
        most = max(st.values())
        return random.choice([k for k, n in st.items() if n == most])

    def maybe_auto_roast(self):
        """營業中咖啡師空著、沒有客人在等：自家烘焙還沒開的熟豆（含養豆中的）不到 AUTO_ROAST_BAGS 包就去烘一批"""
        if not (self.business() and self.auto_roast and self.roaster_owned()) or self.roast_running() or self.busy():
            return
        if self.queue or (self.order is not None and self.order.state == "waiting"):
            return
        if len(self.home_bags()) >= roast.AUTO_ROAST_BAGS:
            return
        origin = self.auto_roast_origin()
        if origin is None:
            return
        p = roast.barista_params(origin, skill=self.skill())
        if self.start_roast(p, auto=True) and self.view_lock == "follow":   # 畫面鎖定（櫃檯、座位區…）時在背景烘，不切過去
            self.set_counter_view(False)
            self.begin_fade()
            self.roaster_view = True
            self._roast_back = True

    # ───────────── 每格推進 ─────────────
    def roast_focus(self):
        b = self.roast_batch
        return self.roaster_view and b is not None and b.phase in ("charge", "roast") and b.pt > (0.5 if b.phase == "charge" else -1)

    def step_roast(self, dt, sdt):
        b = self.roast_batch
        if b is not None:
            was = b.phase
            b.update(sdt)
            for ev in b.events:
                self.on_roast_event(ev, b)
            b.events.clear()
            if was == "load" and b.phase != "load" and self._roast_back:     # 營業中裝好豆了：回櫃檯
                self.leave_roaster_view()
            if b.done:
                self.finish_roast(b)
            elif time.perf_counter() >= self._roast_save_at:      # 烘到一半關掉程式：下次接著烘
                self._roast_save_at = time.perf_counter() + 15.0
                self.save_config()
        if self.roaster_view:
            target = 1.0 if self.roast_focus() else 0.0
            step = 1.4 * dt
            z = self.roast_zoom
            self.roast_zoom = min(target, z + step) if target > z else max(target, z - step)
            self.update_roast_fx(dt)
            show = self.chart_on and self.roast_hover and not self._press and (b is not None or self.roast_last is not None)
            self.roast_card_alpha += ((1.0 if show else 0.0) - self.roast_card_alpha) * min(1.0, dt * 8)
            self.status_alpha += ((1.0 if (self.is_windowed() or self.status_hover) else 0.0) - self.status_alpha) * min(1.0, dt * 8)
        else:
            self.roast_card_alpha = 0.0

    def on_roast_event(self, ev, b):
        visible = self.roaster_view and self.isVisible()
        if ev in ("charge", "drop") and visible:
            self.sound.once("beans", 0.55)
        elif ev == "fc" and visible:
            self.show_notice(T("一爆了！豆溫 {t:.0f}°C", t=roast.FC_BT), 3.0)
        elif ev == "sc" and visible:
            self.show_notice(T("二爆了，開始冒煙"), 3.0)
        elif ev == "bag" and visible:
            self.sound.once("tap", 0.4)

    def finish_roast(self, b):
        res = b.res
        bag = roast.new_bag(res, today())
        self.roasted.append(bag)
        self.roast_last = b
        self.roast_batch = None
        n = int(round(res.score / 20))
        self.toast(T("烘好一批：{name}{roast} {g:.0f} g · {score:.0f} 分 {stars}（養豆 {d} 天後最好喝）",
                     name=T(roast.green_name(res.origin)), roast=T(res.level), g=bag["size"], score=res.score,
                     stars="★" * n, d=roast.REST_DAYS), 7.0)
        if self.roaster_view:
            self.sound.once("ding_hi", 0.3)
        self.announce(self.stats.record_roast(res.origin, res.level, res.score))
        self.stats.save()
        self.idle_since = time.perf_counter()
        self.save_config()

    # ───────────── 粒子 ─────────────
    def update_roast_fx(self, dt):
        b = self.roast_batch
        fx = self.roast_fx
        if b is not None:
            smoke = b.smoke()
            if random.random() < smoke * dt * 14:                # 煙囪冒的煙
                fx.append({"k": "smoke", "x": CYCLONE_X + random.uniform(-3, 3), "y": FLOOR - 352, "vx": random.uniform(4, 10),
                           "vy": -random.uniform(16, 26), "age": 0.0, "life": random.uniform(2.2, 3.4),
                           "r": random.uniform(5, 8), "a": 0.25 + 0.4 * smoke})
            if b.phase == "cool" and random.random() < dt * 9 * clamp(1 - b.pt / roast.COOL_T, 0, 1):
                fx.append({"k": "steam", "x": TRAY_C[0] + random.uniform(-50, 50), "y": TRAY_C[1] - 4, "vx": random.uniform(-3, 3),
                           "vy": -random.uniform(12, 20), "age": 0.0, "life": random.uniform(1.2, 2.0),
                           "r": random.uniform(4, 7), "a": 0.22})
            one, two = b.crack()
            if random.random() < (one * 16 + two * 26) * dt:        # 爆裂：觀察窗裡的豆子彈起來、銀皮飛出
                a = random.uniform(0, math.tau)
                rr = random.uniform(0, WIN_R * 0.7)
                fx.append({"k": "pop", "x": FACE_C[0] + math.cos(a) * rr, "y": FACE_C[1] + 6 + abs(math.sin(a)) * rr * 0.5,
                           "vx": random.uniform(-14, 14), "vy": -random.uniform(18, 34), "age": 0.0, "life": 0.45,
                           "r": 1.4 if two > one else 2.0, "a": 0.9})
            bt = b.bean_temp()
            if b.phase == "roast" and bt > 120 and random.random() < dt * (3 + 10 * clamp((bt - 150) / 60, 0, 1)):
                fx.append({"k": "chaff", "x": FACE_C[0] + random.uniform(-WIN_R, WIN_R) * 0.7, "y": FACE_C[1] + random.uniform(-6, 10),
                           "vx": random.uniform(-10, 10), "vy": -random.uniform(4, 14), "age": 0.0, "life": random.uniform(0.8, 1.6),
                           "r": 1.2, "a": 0.8})
        for f in fx:
            f["age"] += dt
            f["x"] += f["vx"] * dt
            f["y"] += f["vy"] * dt
            if f["k"] == "pop":
                f["vy"] += 90 * dt
            elif f["k"] in ("smoke", "steam"):
                f["r"] += dt * 6
        fx[:] = [f for f in fx if f["age"] < f["life"]][-160:]

    # ───────────── 版面 ─────────────
    def roast_view_transform(self, p):
        """拉近：觀察窗放大、移到 ZOOM_TO"""
        e = ease(self.roast_zoom)
        if e <= 0.001:
            return
        k = lerp(1.0, ROAST_ZOOM, e)
        fx, fy = FACE_C
        p.translate(lerp(fx, ZOOM_TO[0], e), lerp(fy, ZOOM_TO[1], e))
        p.scale(k, k)
        p.translate(-fx, -fy)

    def roaster_hit(self, x, y):
        """滑鼠在烘豆機（含冷卻盤）上：顯示烘焙曲線卡片"""
        return 140 <= x <= 480 and FLOOR - 320 <= y <= FLOOR

    # ───────────── 繪圖 ─────────────
    def paint_roaster_frame(self, fp):
        """烘豆台畫面（場景座標，已平移 scene_dx）"""
        b = self.roast_batch
        fp.save()
        self.roast_view_transform(fp)
        fade = 1 - ease(self.roast_zoom)
        if fade > 0.01:
            fp.save()
            fp.setOpacity(fade)
            self.paint_green_sack(fp, b)
            self.paint_home_bags(fp, b)
            fp.restore()
        self.paint_cyclone(fp, b)
        self.paint_roaster_body(fp, b)
        self.paint_cooling_tray(fp, b)
        self.paint_load_scoop(fp, b)
        self.paint_roast_fx(fp)
        fp.restore()
        self.paint_ambient(fp)

    def paint_green_sack(self, p, b, origin=None):
        """生豆麻布袋：袋口捲開、裝著淡綠的生豆；旁邊立一張產地牌"""
        x0, x1, top = SACK_X, SACK_X + 72, FLOOR - 78
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(C("#000000", 45))
        p.drawEllipse(QPointF((x0 + x1) / 2, FLOOR), 40, 3.5)
        body = QPainterPath()
        body.moveTo(x0 + 4, top + 8)
        body.cubicTo(x0 - 6, top + 40, x0 - 2, FLOOR - 6, x0 + 8, FLOOR)
        body.lineTo(x1 - 8, FLOOR)
        body.cubicTo(x1 + 2, FLOOR - 6, x1 + 6, top + 40, x1 - 4, top + 8)
        body.closeSubpath()
        p.fillPath(body, hgrad(x0, x1, [(0, C("#8d6d45")), (0.35, C("#c9a777")), (0.7, C("#b8956a")), (1, C("#7c5e3a"))]))
        p.save()
        p.setClipPath(body)
        p.setPen(QPen(C("#6b4f2e", 70), 0.6))
        for i in range(int(top), FLOOR, 3):                      # 麻布的織紋
            p.drawLine(QPointF(x0 - 6, i), QPointF(x1 + 6, i + 1))
        for i in range(x0 - 6, x1 + 6, 3):
            p.drawLine(QPointF(i, top), QPointF(i + 1, FLOOR))
        p.setPen(Qt.NoPen)
        p.setBrush(C("#5a3d22", 150))                            # 印在袋上的字樣（不放真實品牌）
        p.setFont(QFont(self.ui, 7, QFont.Bold))
        p.setPen(C("#5a3d22", 170))
        p.drawText(QRectF(x0, FLOOR - 46, x1 - x0, 12), Qt.AlignCenter, "GREEN")
        p.drawText(QRectF(x0, FLOOR - 34, x1 - x0, 12), Qt.AlignCenter, "COFFEE")
        p.restore()
        # 捲開的袋口與生豆
        lip = QRectF(x0 + 1, top, x1 - x0 - 2, 16)
        p.setPen(Qt.NoPen)
        p.setBrush(C("#a98656"))
        p.drawEllipse(lip)
        p.setBrush(C("#6e8a4a"))
        p.drawEllipse(lip.adjusted(5, 3, -5, -3))
        rnd = random.Random(31)
        for _ in range(26):
            bx = lip.center().x() + rnd.uniform(-26, 26)
            by = lip.center().y() + rnd.uniform(-3.5, 3.5)
            if ((bx - lip.center().x()) / 27) ** 2 + ((by - lip.center().y()) / 4.5) ** 2 > 1:
                continue
            p.setBrush(C(mix("#93a35e", "#b8b878", rnd.random())))
            p.drawEllipse(QPointF(bx, by), 2.6, 1.8)
        # 產地牌
        o = origin or (b.params["origin"] if b else self.roast_params["origin"])
        tag = QRectF(x1 - 18, FLOOR - 70, 32, 18)
        p.setBrush(C("#efe6d2"))
        p.setPen(QPen(C("#7a5a34"), 0.7))
        p.drawRoundedRect(tag, 2, 2)
        p.setPen(C("#3a2a1a"))
        p.setFont(QFont(self.ui, 4.6))
        lot = beans.LOTS.get(o)
        if lot:                                                  # 限量生豆：金色牌子、寫短名
            p.setBrush(C("#e8c56a"))
            p.setPen(QPen(C("#8a6420"), 0.7))
            p.drawRoundedRect(tag, 2, 2)
            p.setPen(C("#3a2a1a"))
        name = T(lot["short"]) if lot else T(beans.ORIGINS[o][0]).split(" ")[-1]
        p.drawText(tag.adjusted(1, 1, -1, -1), Qt.AlignCenter | Qt.TextWordWrap, name)
        p.restore()

    def paint_home_bags(self, p, b):
        """烘好的豆袋：牛皮紙袋，標籤上的圓點是烘焙度的顏色；最近的三包排在麻布袋右邊（剛裝好的那包從上面滑下來）"""
        bags = self.home_bags()[-3:]
        new_k = 1.0
        if b is not None and b.phase == "bag":
            new_k = ease(clamp(b.pt / roast.BAG_T, 0, 1))
        p.save()
        p.setPen(Qt.NoPen)
        slots = list(bags) + ([None] if (b is not None and b.phase == "bag") else [])
        slots = slots[-3:]
        for i, bag in enumerate(slots):
            x = BAGS_X + i * 15
            y_off = 0.0
            alpha = 1.0
            if bag is None:                                     # 正在裝的這包
                y_off = -30 * (1 - new_k)
                alpha = new_k
                level = b.res.level
            else:
                level = beans.bag_roast(bag)
            p.setOpacity(alpha)
            h, w = 46, 26
            y0 = FLOOR - h + y_off
            p.setBrush(C("#000000", 40))
            p.drawEllipse(QPointF(x + w / 2, FLOOR), w / 2 + 2, 2.5)
            p.fillPath(rrect(x, y0, x + w, FLOOR, 2), hgrad(x, x + w, [(0, C("#a87f4f")), (0.4, C("#d2ab78")), (1, C("#9a7244"))]))
            p.fillPath(rrect(x, y0 - 4, x + w, y0 + 3, 1), C("#8a6338"))       # 折起來的袋口
            p.setBrush(C("#f3ece0"))
            p.drawRoundedRect(QRectF(x + 4, y0 + 14, w - 8, 16), 1.5, 1.5)
            p.setBrush(C(roast.bean_color(roast.DROP_BT[level])))
            p.drawEllipse(QPointF(x + w / 2, y0 + 22), 3.2, 3.2)
        p.restore()

    def paint_cyclone(self, p, b):
        """銀皮收集筒：滾筒的排氣管接到這裡，上面是煙囪；下面接銀皮桶"""
        cx = CYCLONE_X
        p.save()
        p.setPen(Qt.NoPen)
        # 從滾筒後面接過來的排氣管
        p.fillPath(rrect(270, FLOOR - 268, cx - 10, FLOOR - 256, 5), vgrad(FLOOR - 268, FLOOR - 256, [(0, C("#c9ced2")), (0.5, C("#8a9196")), (1, C("#5a6166"))]))
        # 煙囪
        p.fillRect(QRectF(cx - 6, FLOOR - 352, 12, 60), hgrad(cx - 6, cx + 6, STEEL_Q()))
        p.fillPath(rrect(cx - 8, FLOOR - 356, cx + 8, FLOOR - 350, 2), C("#5a6166"))
        # 筒身＋錐形底
        p.fillPath(rrect(cx - 20, FLOOR - 296, cx + 20, FLOOR - 236, 4), hgrad(cx - 20, cx + 20, STEEL_Q()))
        cone = QPainterPath()
        cone.moveTo(cx - 20, FLOOR - 237)
        cone.lineTo(cx + 20, FLOOR - 237)
        cone.lineTo(cx + 6, FLOOR - 196)
        cone.lineTo(cx - 6, FLOOR - 196)
        cone.closeSubpath()
        p.fillPath(cone, hgrad(cx - 20, cx + 20, STEEL_Q()))
        p.fillRect(QRectF(cx - 4, FLOOR - 197, 8, 10), C("#5a6166"))
        # 銀皮桶（站在冷卻盤後面，畫得小一點）
        p.fillPath(rrect(cx - 13, FLOOR - 188, cx + 13, FLOOR - 150, 3), hgrad(cx - 13, cx + 13, [(0, C("#3a3d40")), (0.4, C("#6a6f74")), (1, C("#2a2c2e"))]))
        # 支架
        p.setPen(QPen(C("#3a3d40"), 2.2))
        p.drawLine(QPointF(cx - 18, FLOOR - 240), QPointF(cx - 24, FLOOR - 112))
        p.drawLine(QPointF(cx + 18, FLOOR - 240), QPointF(cx + 24, FLOOR - 112))
        p.restore()

    def paint_roaster_body(self, p, b):
        """烘豆機：燃燒器箱（火焰窗、雙溫度顯示、瓦斯旋鈕）、滾筒外殼與正面圓板（觀察窗、取樣勺、前門）、豆斗"""
        x0, x1 = CAB
        fx, fy = FACE_C
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(C("#000000", 55))
        p.drawEllipse(QPointF((x0 + x1) / 2, FLOOR), (x1 - x0) / 2 + 8, 4)
        # 腳
        for x in (x0 + 8, x1 - 14):
            p.fillRect(QRectF(x, FLOOR - 12, 6, 12), C("#1a1b1d"))
        # 燃燒器箱
        top = FLOOR - 124
        p.fillPath(rrect(x0, top, x1, FLOOR - 10, 6), hgrad(x0, x1, [(0, C(ENAMEL[2])), (0.18, C(ENAMEL[1])), (0.6, C(ENAMEL[0])), (1, C(ENAMEL[2]))]))
        p.fillRect(QRectF(x0 + 2, top + 2, x1 - x0 - 4, 2), C("#ffffff", 26))
        # 火焰窗
        h = (b.res.params["heat"] if b else self.roast_params["heat"])
        lit = b is not None and b.phase in ("load", "charge", "roast")
        if b is not None and b.phase == "roast" and b.res.events["fc"] is not None and b.rt >= b.res.events["fc"]:
            h = max(1.0, h - 1.0)                                  # 一爆後關小一階
        win = QRectF(x0 + 22, top + 12, x1 - x0 - 44, 18)
        p.fillPath(rrect(win.left() - 2, win.top() - 2, win.right() + 2, win.bottom() + 2, 3), C("#121314"))
        p.fillPath(rrect(win.left(), win.top(), win.right(), win.bottom(), 2), C("#0a0605"))
        idle_pilot = self.roaster_owned()
        if lit or idle_pilot:
            k = (0.35 + 0.13 * h) if lit else 0.12               # 沒在烘：小火保溫（入豆溫）
            p.save()
            p.setClipRect(win)
            n = 9
            for i in range(n):
                cx = win.left() + (i + 0.5) * win.width() / n
                flick = 0.85 + 0.15 * math.sin(self.anim_t * 13 + i * 1.7)
                fh = win.height() * k * flick
                g = QRadialGradient(QPointF(cx, win.bottom()), fh + 2)
                g.setColorAt(0, C("#e8f4ff", 230))
                g.setColorAt(0.35, C("#4f8cff", 210))
                g.setColorAt(1, C("#1d3fa8", 0))
                p.setBrush(QBrush(g))
                p.drawEllipse(QPointF(cx, win.bottom()), 4.2, fh)
            if lit and k > 0.6:
                p.fillRect(win, C("#ff9a3a", int(30 * (k - 0.5))))
            p.restore()
        # 控制面板：兩個溫度顯示（豆溫、環境溫度）與瓦斯旋鈕
        panel = QRectF(x0 + 12, top + 40, x1 - x0 - 24, 34)
        p.fillPath(rrect(panel.left(), panel.top(), panel.right(), panel.bottom(), 3), vgrad(panel.top(), panel.bottom(), STEEL_V()))
        bt_txt, et_txt = self.roast_readouts(b)
        for i, (lab, val) in enumerate(((T("豆溫"), bt_txt), (T("爐溫"), et_txt))):
            r = QRectF(panel.left() + 6 + i * 50, panel.top() + 6, 44, 22)
            p.fillPath(rrect(r.left(), r.top(), r.right(), r.bottom(), 2), C("#120b0a"))
            p.setFont(QFont("Consolas", 8, QFont.Bold))
            p.setPen(C("#ff5a3c") if i == 0 else C("#ffb347"))
            p.drawText(r.adjusted(2, 0, -3, 0), Qt.AlignRight | Qt.AlignVCenter, val)
            p.setFont(QFont(self.ui, 3.8))
            p.setPen(C("#c9c2b8"))
            p.drawText(QRectF(r.left() + 2, r.top() + 1, 20, 7), Qt.AlignLeft | Qt.AlignTop, lab)
            p.setPen(Qt.NoPen)
        kc = QPointF(panel.right() - 16, panel.center().y())
        p.setBrush(C("#1d1f21"))
        p.drawEllipse(kc, 10, 10)
        p.setBrush(C("#3a3d40"))
        p.drawEllipse(kc, 8, 8)
        a = math.radians(-130 + 260 * (h - 1) / 4)
        p.setPen(QPen(C("#e0c27a"), 1.6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(kc, QPointF(kc.x() + 6.5 * math.sin(a), kc.y() - 6.5 * math.cos(a)))
        p.setPen(Qt.NoPen)
        # 下面的散熱孔
        for i in range(12):
            p.fillPath(rrect(x0 + 18 + i * 10, FLOOR - 40, x0 + 22 + i * 10, FLOOR - 20, 1.5), C("#121314"))
        # 滾筒外殼（圓頂箱）
        hx0, hx1, htop = fx - 66, fx + 66, FLOOR - 252
        shell = QPainterPath()
        shell.moveTo(hx0, top + 2)
        shell.lineTo(hx0, htop + 30)
        shell.cubicTo(hx0, htop + 4, hx1, htop + 4, hx1, htop + 30)
        shell.lineTo(hx1, top + 2)
        shell.closeSubpath()
        p.fillPath(shell, hgrad(hx0, hx1, [(0, C(ENAMEL[2])), (0.22, C(ENAMEL[1])), (0.55, C(ENAMEL[0])), (1, C(ENAMEL[2]))]))
        p.setPen(QPen(C("#ffffff", 30), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(shell)
        p.setPen(Qt.NoPen)
        # 正面圓板（黃銅外圈＋拉絲鋼板）
        p.setBrush(QBrush(hgrad(fx - FACE_R - 5, fx + FACE_R + 5, [(0, C(BRASS[0])), (0.4, C(BRASS[1])), (1, C(BRASS[2]))])))
        p.drawEllipse(QPointF(fx, fy), FACE_R + 5, FACE_R + 5)
        p.setBrush(QBrush(hgrad(fx - FACE_R, fx + FACE_R, STEEL_Q())))
        p.drawEllipse(QPointF(fx, fy), FACE_R, FACE_R)
        # 螺絲
        for i in range(8):
            a = math.tau * i / 8 + 0.4
            p.setBrush(C("#6a7177"))
            p.drawEllipse(QPointF(fx + math.cos(a) * (FACE_R - 6), fy + math.sin(a) * (FACE_R - 6)), 1.6, 1.6)
        # 觀察窗
        self.paint_drum_window(p, b)
        # 前門（下豆）：下方的半圓門，下豆時往外掀開
        door_open = 0.0
        if b is not None and b.phase == "drop":
            door_open = ease(clamp(b.pt / 0.3, 0, 1)) * (1 - ease(clamp((b.pt - roast.DROP_T + 0.3) / 0.3, 0, 1)))
        p.save()
        p.translate(fx + 30, fy + 26)
        p.rotate(-38 * door_open)
        p.fillPath(rrect(-14, -8, 14, 8, 3), hgrad(-14, 14, STEEL_Q()))
        p.fillRect(QRectF(8, -3, 12, 6), C(BRASS[2]))
        p.restore()
        # 下豆滑槽（接到冷卻盤）
        chute = QPainterPath()
        chute.moveTo(fx + 40, fy + 24)
        chute.lineTo(fx + 58, fy + 20)
        chute.lineTo(TRAY_C[0] - TRAY_R[0] + 18, TRAY_C[1] - 16)
        chute.lineTo(TRAY_C[0] - TRAY_R[0] + 6, TRAY_C[1] - 8)
        chute.closeSubpath()
        p.fillPath(chute, vgrad(fy + 20, TRAY_C[1], [(0, C("#d9dde0")), (1, C("#7d848a"))]))
        if b is not None and b.phase == "drop" and door_open > 0.2:      # 豆子沿著滑槽倒進冷卻盤
            col = roast.bean_color(b.bean_temp())
            rnd = random.Random(int(self.anim_t * 20))
            for _ in range(22):
                k = rnd.random()
                x = lerp(fx + 44, TRAY_C[0] - TRAY_R[0] + 14, k)
                y = lerp(fy + 22, TRAY_C[1] - 12, k) - 2 + rnd.uniform(-2, 1)
                p.setBrush(C(mix(col, "#000000", rnd.uniform(0, 0.25))))
                p.drawEllipse(QPointF(x, y), 2.4, 1.7)
        # 取樣勺（觀察窗左邊伸出來的把手）
        p.fillPath(rrect(fx - 60, fy + 4, fx - 30, fy + 10, 2), hgrad(fx - 60, fx - 30, STEEL_Q()))
        p.setBrush(C("#2a1d14"))
        p.drawEllipse(QPointF(fx - 63, fy + 7), 5, 5)
        # 豆斗
        self.paint_hopper(p, b)
        p.restore()

    def roast_readouts(self, b):
        """溫度顯示的文字：(豆溫, 爐溫)"""
        if b is None or b.phase == "done":
            pre = self.roast_params["charge"] if self.roaster_owned() else 25
            return "---", f"{pre:.0f}"
        if b.phase == "load":
            return "---", f"{b.params['charge']:.0f}"
        t = b.rt if b.phase in ("charge", "roast") else b.res.total
        bt, et = b.res.bt_at(t), b.res.et_at(t)
        if b.phase in ("cool", "bag"):                               # 冷卻盤：豆溫顯示的是盤上的豆子
            k = clamp(b.pt / roast.COOL_T, 0, 1) if b.phase == "cool" else 1.0
            bt = lerp(bt, 38, 1 - (1 - k) ** 2)
        return f"{bt:.0f}", f"{et:.0f}"

    def paint_drum_window(self, p, b):
        """觀察窗：滾筒裡翻滾的豆子（顏色依豆溫）、轉黃後飄的銀皮；裡面透著爐火的光"""
        fx, fy = FACE_C
        p.save()
        p.setBrush(C("#2a2c2e"))
        p.drawEllipse(QPointF(fx, fy), WIN_R + 4, WIN_R + 4)
        clip = QPainterPath()
        clip.addEllipse(QPointF(fx, fy), WIN_R, WIN_R)
        p.setClipPath(clip)
        heat_glow = 0.0
        if b is not None and b.phase in ("charge", "roast"):
            heat_glow = clamp((b.res.et_at(b.rt) - 150) / 120, 0, 1)
        g = QRadialGradient(QPointF(fx, fy + WIN_R * 0.6), WIN_R * 1.4)
        g.setColorAt(0, C(mix("#2a1a10", "#7a3a14", heat_glow)))
        g.setColorAt(1, C("#0c0806"))
        p.fillRect(QRectF(fx - WIN_R, fy - WIN_R, WIN_R * 2, WIN_R * 2), QBrush(g))
        # 滾筒的攪拌葉片（慢慢轉）
        spin = self.anim_t * 2.4 if self.roaster_owned() else 0.0     # 買了的烘豆機滾筒一直保溫轉著
        p.setPen(QPen(C("#5a5f64", 160), 1.4))
        for i in range(3):
            a = spin + i * math.tau / 3
            p.drawLine(QPointF(fx, fy), QPointF(fx + math.cos(a) * WIN_R, fy + math.sin(a) * WIN_R))
        p.setPen(Qt.NoPen)
        fill = 0.0
        if b is not None:
            if b.phase == "charge":
                fill = ease(clamp(b.pt / roast.CHARGE_T, 0, 1))
            elif b.phase == "roast":
                fill = 1.0
            elif b.phase == "drop":
                fill = 1 - ease(clamp(b.pt / (roast.DROP_T * 0.8), 0, 1))
        if fill > 0.01:
            col = roast.bean_color(b.bean_temp())
            rnd = random.Random(5)
            n_bed, n_fall = int(46 * fill), int(16 * fill)
            for i in range(n_bed):                                 # 底下的豆床（隨滾筒轉動往左上翻）
                a = rnd.uniform(0.15, 0.85) * math.pi
                rr = rnd.uniform(0.35, 0.96) * WIN_R
                wob = math.sin(self.anim_t * 3.1 + i) * 1.2
                x = fx + math.cos(a + 0.35) * rr + wob
                y = fy + math.sin(a + 0.35) * rr * (0.55 + 0.4 * fill)
                self._bean(p, x, y, rnd.uniform(0, 180), mix(col, "#000000" if i % 3 else "#ffffff", rnd.uniform(0.0, 0.12)))
            for i in range(n_fall):                                # 被葉片帶上去再落下的豆子
                u = (rnd.random() + self.anim_t * 0.55) % 1.0
                x0 = fx - WIN_R * 0.55 + rnd.uniform(-4, 4)
                x = x0 + u * WIN_R * 0.8
                y = fy - WIN_R * 0.55 + (u ** 1.6) * WIN_R * 1.2
                self._bean(p, x, y, u * 400 + i * 40, mix(col, "#000000", rnd.uniform(0.0, 0.15)))
        # 玻璃反光
        p.setClipping(False)
        p.setBrush(C("#ffffff", 32))
        hl = QPainterPath()
        hl.addEllipse(QPointF(fx - 8, fy - 9), WIN_R * 0.55, WIN_R * 0.32)
        p.drawPath(hl)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(C(BRASS[1]), 2.2))
        p.drawEllipse(QPointF(fx, fy), WIN_R + 2, WIN_R + 2)
        p.restore()

    def _bean(self, p, x, y, ang, col, s=1.0):
        p.save()
        p.translate(x, y)
        p.rotate(ang)
        p.setBrush(C(col))
        p.drawEllipse(QPointF(0, 0), 3.1 * s, 2.15 * s)
        p.setPen(QPen(C("#000000", 70), 0.5 * s))
        p.drawLine(QPointF(-2.2 * s, 0.2), QPointF(2.2 * s, -0.2))
        p.setPen(Qt.NoPen)
        p.restore()

    def paint_hopper(self, p, b):
        """豆斗：漏斗形，下面有閘板；裝豆時豆子堆起來，入豆時閘板拉開、豆子落進滾筒"""
        cx, by = HOPPER
        top = by - 56
        p.save()
        p.setPen(Qt.NoPen)
        p.fillRect(QRectF(cx - 9, by - 4, 18, 22), hgrad(cx - 9, cx + 9, STEEL_Q()))     # 頸
        funnel = QPainterPath()
        funnel.moveTo(cx - 44, top)
        funnel.lineTo(cx + 44, top)
        funnel.lineTo(cx + 10, by)
        funnel.lineTo(cx - 10, by)
        funnel.closeSubpath()
        p.fillPath(funnel, hgrad(cx - 44, cx + 44, STEEL_Q()))
        fill = 0.0
        if b is not None:
            if b.phase == "load":
                fill = ease(clamp((b.pt - roast.LOAD_T * 0.55) / (roast.LOAD_T * 0.4), 0, 1))
            elif b.phase == "charge":
                fill = 1 - ease(clamp(b.pt / roast.CHARGE_T, 0, 1))
        if fill > 0.01:                                            # 漏斗裡的生豆（前面切開一點看得到）
            lvl = lerp(by - 8, top + 6, fill)
            p.save()
            p.setClipPath(funnel)
            heap = QPainterPath()
            heap.moveTo(cx - 44, lvl + 4)
            heap.quadTo(cx, lvl - 6, cx + 44, lvl + 4)
            heap.lineTo(cx + 44, by)
            heap.lineTo(cx - 44, by)
            heap.closeSubpath()
            p.fillPath(heap, C("#7d8f50"))
            rnd = random.Random(9)
            for _ in range(40):
                x = cx + rnd.uniform(-40, 40)
                y = rnd.uniform(lvl - 4, by)
                p.setBrush(C(mix("#93a35e", "#b8b878", rnd.random())))
                p.drawEllipse(QPointF(x, y), 2.5, 1.7)
            p.restore()
        p.fillPath(rrect(cx - 46, top - 4, cx + 46, top + 2, 2), C("#5a6166"))      # 上緣
        # 閘板把手
        gate = 0.0
        if b is not None and b.phase == "charge":
            gate = ease(clamp(b.pt / 0.25, 0, 1))
        p.fillPath(rrect(cx + 8 + 10 * gate, by + 4, cx + 26 + 10 * gate, by + 9, 2), C(BRASS[2]))
        p.restore()

    def paint_cooling_tray(self, p, b):
        """冷卻盤：圓形打孔盤（透視成橢圓）、中間的攪拌臂；下豆後盤上鋪滿豆子，攪拌臂轉、抽風冷卻"""
        cx, cy = TRAY_C
        rx, ry = TRAY_R
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(C("#000000", 50))
        p.drawEllipse(QPointF(cx, FLOOR), rx * 0.7, 4)
        # 底座（風扇箱）
        p.fillPath(rrect(cx - rx * 0.62, cy + 4, cx + rx * 0.62, FLOOR - 2, 4),
                   hgrad(cx - rx * 0.62, cx + rx * 0.62, [(0, C(ENAMEL[2])), (0.25, C(ENAMEL[1])), (0.6, C(ENAMEL[0])), (1, C(ENAMEL[2]))]))
        for i in range(5):
            p.fillPath(rrect(cx - 30 + i * 13, cy + 18, cx - 24 + i * 13, cy + 34, 1.5), C("#121314"))
        # 盤緣（外側）
        p.setBrush(QBrush(hgrad(cx - rx, cx + rx, STEEL_Q())))
        p.drawEllipse(QPointF(cx, cy + 3), rx, ry + 3)
        p.setBrush(C("#3b4044"))
        p.drawEllipse(QPointF(cx, cy), rx - 3, ry - 1)
        # 打孔
        p.setBrush(C("#1e2124"))
        for i in range(-6, 7):
            for j in range(-2, 3):
                x, y = cx + i * 10 + (j % 2) * 5, cy + j * 5.5
                if ((x - cx) / (rx - 6)) ** 2 + ((y - cy) / (ry - 3)) ** 2 < 1:
                    p.drawEllipse(QPointF(x, y), 1.2, 0.6)
        # 豆子
        amount = 0.0
        if b is not None:
            if b.phase == "drop":
                amount = ease(clamp((b.pt - 0.25) / (roast.DROP_T - 0.25), 0, 1))
            elif b.phase == "cool":
                amount = 1.0
            elif b.phase == "bag":
                amount = 1 - ease(clamp(b.pt / (roast.BAG_T * 0.8), 0, 1))
        arm = self.anim_t * (1.8 if (b is not None and b.phase in ("drop", "cool", "bag")) else 0.0)
        if amount > 0.01:
            col = roast.bean_color(b.bean_temp())
            rnd = random.Random(17)
            n = int(150 * amount)
            for i in range(n):
                a = rnd.uniform(0, math.tau)
                rr = math.sqrt(rnd.random()) * 0.92
                a2 = a + (arm * 0.35 if rr < 0.8 else 0.0)            # 攪拌臂帶著豆子慢慢轉
                x = cx + math.cos(a2) * rr * (rx - 6)
                y = cy + math.sin(a2) * rr * (ry - 3)
                self._bean(p, x, y, rnd.uniform(0, 180) + arm * 30, mix(col, "#000000" if i % 2 else "#ffffff", rnd.uniform(0, 0.12)), 0.85)
        # 攪拌臂
        p.setPen(QPen(C("#b9bfc4"), 2.0, Qt.SolidLine, Qt.RoundCap))
        for i in range(2):
            a = arm + i * math.pi
            p.drawLine(QPointF(cx, cy - 2), QPointF(cx + math.cos(a) * (rx - 10), cy - 2 + math.sin(a) * (ry - 4)))
        p.setPen(Qt.NoPen)
        p.setBrush(C("#d9dde0"))
        p.drawEllipse(QPointF(cx, cy - 3), 4, 2.4)
        p.restore()

    def paint_load_scoop(self, p, b):
        """裝豆：咖啡師用鋁製豆盤從麻布袋舀生豆，拿到豆斗上倒進去"""
        if b is None or b.phase != "load":
            return
        t = b.pt / roast.LOAD_T
        sack = (SACK_X + 36, FLOOR - 86)
        over = (HOPPER[0] - 40, HOPPER[1] - 74)
        if t < 0.25:
            pos, tilt, full = sack, 0.0, ease(t / 0.25)
        elif t < 0.55:
            pos, tilt, full = arc_move(sack, over, ease((t - 0.25) / 0.3), 60), 0.0, 1.0
        else:
            k = clamp((t - 0.55) / 0.35, 0, 1)
            pos, tilt, full = over, 55 * ease(min(1.0, k * 2)), 1 - ease(k)
        p.save()
        p.translate(*pos)
        p.rotate(tilt)
        p.setPen(Qt.NoPen)
        p.fillPath(rrect(-26, -6, 26, 6, 3), hgrad(-26, 26, STEEL_Q()))
        p.fillPath(rrect(-40, -3, -24, 2, 1.5), C("#2a1d14"))          # 把手
        if full > 0.02:
            rnd = random.Random(3)
            for _ in range(int(20 * full)):
                p.setBrush(C(mix("#93a35e", "#b8b878", rnd.random())))
                p.drawEllipse(QPointF(rnd.uniform(-22, 22), -6 - rnd.uniform(0, 4) * full), 2.5, 1.7)
        p.restore()
        if t >= 0.55 and full > 0.05:                                   # 倒進豆斗的豆流
            p.save()
            p.setPen(Qt.NoPen)
            rnd = random.Random(int(self.anim_t * 24))
            sx, sy = over[0] + 24, over[1] + 14
            for _ in range(10):
                k = rnd.random()
                p.setBrush(C(mix("#93a35e", "#b8b878", rnd.random())))
                p.drawEllipse(QPointF(sx + rnd.uniform(-3, 5) + k * 12, sy + k * 40), 2.4, 1.6)
            p.restore()

    def paint_roast_fx(self, p):
        p.save()
        p.setPen(Qt.NoPen)
        for f in self.roast_fx:
            k = f["age"] / f["life"]
            if f["k"] in ("smoke", "steam"):
                a = f["a"] * (1 - k) * min(1.0, k * 4)
                col = "#d8d2ca" if f["k"] == "smoke" else "#f2efe9"
                p.setBrush(C(col, int(255 * a)))
                p.drawEllipse(QPointF(f["x"], f["y"]), f["r"], f["r"] * 0.85)
            elif f["k"] == "pop":
                p.setBrush(C("#f6e6c8", int(220 * (1 - k))))
                p.drawEllipse(QPointF(f["x"], f["y"]), f["r"], f["r"] * 0.7)
            else:                                                        # 銀皮
                p.setBrush(C("#e8d9b8", int(200 * (1 - k))))
                p.drawEllipse(QPointF(f["x"], f["y"]), f["r"] * 1.6, f["r"] * 0.6)
        p.restore()

    # ───────────── 狀態列 ─────────────
    def roast_status_parts(self):
        b = self.roast_batch
        if b is None:
            if not self.roaster_owned():
                return [(T("烘豆機要在商店購買（店鋪 Lv.{n} 解鎖）", n=roast.ROASTER_LEVEL), "#efe6da")]
            last = self.roast_last
            if last is not None and not (self.notice and time.perf_counter() < self.notice[1]):
                r = last.res
                n = int(round(r.score / 20))
                return [("★" * n, "#ffc24a"), ("☆" * (5 - n), "#6a5e50"),
                        (T("  上一批：{name}{roast} {score:.0f} 分 · {comment}", name=T(roast.green_name(r.origin)),
                           roast=T(r.level), score=r.score, comment=roast.comment(r)), "#efe6da")]
            return [(T("點擊烘豆機開始烘豆"), "#efe6da")]
        res = b.res
        if b.phase == "load":
            return [(T("舀 {g:.0f} g 生豆倒進豆斗…", g=b.params["green"]), "#efe6da")]
        if b.phase == "charge":
            return [(T("入豆…  入豆溫 {t:.0f}°C", t=b.params["charge"]), "#efe6da")]
        if b.phase == "roast":
            e, t = res.events, b.rt
            bt, ror = res.bt_at(t), res.ror_at(t)
            clock = b.clock()
            if e["tp"] is None or t < e["tp"]:
                stage = T("回溫中")
            elif e["yellow"] is None or t < e["yellow"]:
                stage = T("脫水期")
            elif e["fc"] is None or t < e["fc"]:
                stage = T("梅納反應")
            elif e["sc"] is None or t < e["sc"]:
                stage = T("一爆・發展期 {s:.0f}s", s=t - e["fc"])
            else:
                stage = T("二爆")
            return [(T("{stage}…  {clock} · 豆溫 {bt:.0f}°C · 升溫 {ror:.1f}°C/分", stage=stage, clock=clock, bt=bt, ror=ror),
                     "#efe6da")]
        if b.phase == "drop":
            return [(T("下豆！ {clock} · 豆溫 {bt:.0f}°C", clock=b.clock(), bt=res.bt_at(res.total)), "#ffd27a")]
        if b.phase == "cool":
            return [(T("冷卻盤攪拌、抽風冷卻…"), "#9fd3e6")]
        return [(T("裝袋…"), "#efe6da")]

    def roast_status_info(self):
        b = self.roast_batch
        p = b.params if b else self.roast_params
        name = T(roast.green_name(p["origin"]))
        info = T("{name} 生豆 {g:.0f} g → {level} · 火力 {h:g} · 入豆 {c:.0f}°C · 生豆庫存 {n} 批 · 自家烘焙 {m} 包",
                 name=name, g=p.get("green", roast.GREEN_G), level=T(p["level"]), h=p["heat"], c=p["charge"],
                 n=self.green_stock(p["origin"]), m=len(self.home_bags()))
        if self.auto and not self.busy() and not self.roast_running():
            remain = max(0, int(self.interval - (time.perf_counter() - self.idle_since)))
            info = T("自動模式 · 下一批 {sec}s · ", sec=remain) + info
        return info

    # ───────────── 烘焙曲線卡片（視窗座標） ─────────────
    def roast_card_rect(self):
        """烘焙曲線卡片：放在烘豆機左上方的空白處（右上有旋風筒的煙囪）"""
        x = self.scene_dx() + SACK_X - 10
        zoomed = self.scene_dx() + ZOOM_TO[0] - 46 * ROAST_ZOOM - CARD_W - 12       # 拉近時豆斗變大：卡片往左讓開
        x = lerp(x, min(x, zoomed), ease(self.roast_zoom))
        return QRectF(clamp(x, 4, self._scene_w - 4 - CARD_W), TOP_PAD - CARD_H - 6, CARD_W, CARD_H)

    def paint_roast_chart(self, p):
        a = self.roast_card_alpha
        b = self.roast_batch or self.roast_last
        if a <= 0.01 or b is None:
            return
        res = b.res
        live = self.roast_batch is not None and b.phase in ("load", "charge", "roast")
        now = b.rt if live else res.total
        p.save()
        p.setOpacity(a)
        r = self.roast_card_rect()
        p.setBrush(QBrush(C("#14110f", 228)))
        p.setPen(QPen(C("#ffffff", 40), 1))
        p.drawRoundedRect(r, 10, 10)
        title = QFont(self.ui, 8)
        title.setBold(True)
        small = QFont(self.ui, 6.3)
        p.setFont(title)
        p.setPen(C("#efe6da"))
        head = QRectF(r.x() + 10, r.y() + 6, r.width() - 20, 14)
        p.drawText(head, Qt.AlignLeft | Qt.AlignVCenter, T("烘焙曲線"))
        right = T("烘焙中…") if live else T("{score:.0f} 分", score=res.score)
        p.drawText(head, Qt.AlignRight | Qt.AlignVCenter, right)
        plot = QRectF(r.x() + 12, r.y() + 26, r.width() - 24, 66)
        p.setPen(QPen(C("#ffffff", 22), 0.6))
        for i in range(5):
            y = plot.top() + plot.height() * i / 4
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
        t_max = max(12 * 60.0, res.total + 20)
        t_lo, t_hi = 0.0, 280.0

        def px(t):
            return plot.left() + plot.width() * t / t_max

        def py(v, lo=t_lo, hi=t_hi):
            return plot.bottom() - plot.height() * clamp((v - lo) / (hi - lo), 0, 1.02)

        # 一爆、二爆、轉黃的標記
        e = res.events
        p.setFont(small)
        for key, label, col in (("yellow", T("轉黃"), "#d9c36a"), ("fc", T("一爆"), "#ff8a5c"), ("sc", T("二爆"), "#c86bff")):
            tt = e.get(key)
            if tt is None or tt > now:
                continue
            p.setPen(QPen(C(col, 120), 0.8, Qt.DashLine))
            p.drawLine(QPointF(px(tt), plot.top()), QPointF(px(tt), plot.bottom()))
            p.setPen(C(col))
            p.drawText(QPointF(px(tt) + 2, plot.top() + 8), label)
        pts = [c for c in res.curve if c[0] <= now]
        if len(pts) >= 2:
            for idx, col, w in ((2, "#e8664f", 1.0), (1, "#d6a96c", 1.6)):
                path = QPainterPath()
                for j, c in enumerate(pts):
                    (path.lineTo if j else path.moveTo)(QPointF(px(c[0]), py(c[idx])))
                p.setPen(QPen(C(col), w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)
            # 升溫速率（右邊的刻度 0–30°C/分）
            path = QPainterPath()
            first = True
            for c in pts[::3]:
                if e["tp"] is None or c[0] < e["tp"] + 10:
                    continue
                y = py(res.ror_at(c[0]), 0, 30)
                (path.moveTo if first else path.lineTo)(QPointF(px(c[0]), y))
                first = False
            p.setPen(QPen(C("#5fc4d6"), 1.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)
        lx = plot.left()
        for label, col in ((T("豆溫"), "#d6a96c"), (T("爐溫"), "#e8664f"), (T("升溫 °C/分"), "#5fc4d6")):
            p.setPen(Qt.NoPen)
            p.setBrush(C(col))
            p.drawRoundedRect(QRectF(lx, plot.bottom() + 7, 8, 3), 1.5, 1.5)
            p.setPen(C("#bfb3a5"))
            p.drawText(QPointF(lx + 11, plot.bottom() + 11), label)
            lx += QFontMetricsF(small).horizontalAdvance(label) + 22

        def mmss(t):
            return "{:d}:{:02d}".format(int(t) // 60, int(t) % 60)
        if live:
            line = T("{name} · {level} · {clock} · 豆溫 {bt:.0f}°C", name=T(roast.green_name(res.origin)),
                     level=T(res.level), clock=mmss(now), bt=res.bt_at(now))
        else:
            fc = e.get("fc")
            line = T("總時間 {t} · 一爆 {fc} · 發展 {dtr:.1f}% · {comment}", t=mmss(res.total),
                     fc=mmss(fc) if fc is not None else "—", dtr=res.dtr, comment=roast.comment(res))
        p.setPen(C("#efe6da"))
        self.fit_text(p, QRectF(r.x() + 6, r.bottom() - 18, r.width() - 12, 14), line, small, Qt.AlignCenter)
        p.restore()

    # ───────────── 右鍵「烘豆」選單 ─────────────
    def fill_roast_menu(self):
        """右鍵「烘豆」：庫存、這批的進度、生豆、烘焙度、火力、入豆溫（改了從下一批開始）、營業中自動烘豆"""
        from PySide6.QtGui import QActionGroup
        menu = self.roast_menu
        menu.clear()
        menu.addAction(T("生豆庫存 {n} 批 · 自家烘焙熟豆 {m} 包", n=self.green_stock(), m=len(self.home_bags()))).setEnabled(False)
        b = self.roast_batch
        if b is not None:
            menu.addAction(T("烘豆中：{name}{level} · {clock}（約 {s} 秒後好）", name=T(roast.green_name(b.params["origin"])),
                             level=T(b.params["level"]), clock=b.clock(), s=int(math.ceil(b.remaining())))).setEnabled(False)
        menu.addSeparator()
        rp = self.roast_params

        def radio(title, options, current, key):
            sub = menu.addMenu(title)
            grp = QActionGroup(sub)
            for value, label in options:
                act = sub.addAction(label)
                act.setCheckable(True)
                act.setChecked(value == current)
                act.triggered.connect(lambda _=False, v=value: self.set_roast_param(key, v))
                grp.addAction(act)
            return sub

        radio(T("生豆：{name}", name=T(roast.green_name(rp["origin"]))),
              [(k, T("{name}（建議{roast}）· 庫存 {n} 批", name=T(roast.green_name(k)), roast=T(roast.suggested_level(k)),
                     n=self.green_stock(k))) for k in list(roast.GREEN_PRICE) + list(beans.LOTS)
               if not roast.is_lot(k) or self.green_stock(k) > 0 or k == rp["origin"]], rp["origin"], "origin")
        radio(T("烘焙度：{level}", level=T(rp["level"])), [(lv, T(lv)) for lv in roast.LEVELS], rp["level"], "level")
        radio(T("火力：{h:g}", h=rp["heat"]), [(h / 2, f"{h / 2:g}") for h in range(2, 11)], rp["heat"], "heat")
        radio(T("入豆溫：{t:.0f}°C", t=rp["charge"]), [(float(c), f"{c}°C") for c in roast.CHARGES], rp["charge"], "charge")
        menu.addAction(T("照咖啡師建議設定火力與入豆溫"), self.roast_suggest)
        menu.addSeparator()
        auto = menu.addAction(T("營業中自動烘豆（熟豆快用完時咖啡師自己烘）"))
        auto.setCheckable(True)
        auto.setChecked(self.auto_roast)
        auto.toggled.connect(self.set_auto_roast)
        menu.addSeparator()
        menu.addAction(T("到烘豆台開始烘…"), self.roast_now).setEnabled(self.can_use_roaster() and not self.business())   # 生豆只在商店「烘豆」分頁買

    def set_roast_param(self, key, value):
        self.roast_params[key] = value
        if key == "origin" and self.green_stock(value) <= 0:
            self.show_notice(T("{name}的生豆沒有庫存，到商店「烘豆」買", name=T(roast.green_name(value))))
        if self.roast_running():
            self.show_notice(T("這批烘完之後照新的設定烘"))
        self.save_config()

    def roast_suggest(self):
        """火力、入豆溫照咖啡師的建議（看目前選的烘焙度）"""
        heat, charge = roast.BARISTA[self.roast_params["level"]]
        self.roast_params["heat"], self.roast_params["charge"] = heat, charge
        self.save_config()

    def set_auto_roast(self, on):
        self.auto_roast = bool(on)
        self.save_config()

    def roast_now(self):
        """選單「到烘豆台開始烘」：切到烘豆台並開始一批"""
        if self.busy() or self.business():
            return
        if not self.roaster_view:
            self.set_roaster_view(True)
        if self.roaster_view:
            self.start_roast()


def roaster_image(app, w, h, dpr=1.0, ok=True):
    """烘豆機的縮圖（商店卡片、圖鑑）：直接用畫面的繪圖函式畫機身、收集筒、冷卻盤，縮到 w×h；ok 為假是剪影"""
    from PySide6.QtGui import QPixmap, QPainter
    pm = QPixmap(round(w * dpr), round(h * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.transparent)
    q = QPainter(pm)
    q.setRenderHint(QPainter.Antialiasing)
    x0, x1, y0, y1 = 136.0, 478.0, FLOOR - 360.0, FLOOR + 6.0
    k = min(w / (x1 - x0), h / (y1 - y0))
    q.translate((w - (x1 - x0) * k) / 2, (h - (y1 - y0) * k) / 2)
    q.scale(k, k)
    q.translate(-x0, -y0)
    old_t = app.anim_t
    app.anim_t = 0.0
    try:
        app.paint_cyclone(q, None)
        app.paint_roaster_body(q, None)
        app.paint_cooling_tray(q, None)
    finally:
        app.anim_t = old_t
    if not ok:
        q.setCompositionMode(QPainter.CompositionMode_SourceIn)
        q.resetTransform()
        q.fillRect(QRectF(0, 0, w, h), C("#6a5e50", 150))
    q.end()
    return pm


def green_image(app, origin, w, h, dpr=1.0):
    """生豆麻布袋的縮圖（商店卡片）"""
    from PySide6.QtGui import QPixmap, QPainter
    pm = QPixmap(round(w * dpr), round(h * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.transparent)
    q = QPainter(pm)
    q.setRenderHint(QPainter.Antialiasing)
    x0, x1, y0, y1 = SACK_X - 10.0, SACK_X + 96.0, FLOOR - 92.0, FLOOR + 6.0
    k = min(w / (x1 - x0), h / (y1 - y0))
    q.translate((w - (x1 - x0) * k) / 2, (h - (y1 - y0) * k) / 2)
    q.scale(k, k)
    q.translate(-x0, -y0)
    app.paint_green_sack(q, None, origin)
    q.end()
    return pm


def STEEL_Q():
    return [(k, C(c)) for k, c in STEEL]


def STEEL_V():
    return [(0, C("#cfd4d8")), (0.5, C("#a9b0b5")), (1, C("#7d848a"))]
