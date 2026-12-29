"""店貓（A3）的行為：在櫃檯畫面（甜點櫃上、窗下的後檯）與座位區（地上、貓跳台）之間晃，
睡覺、坐著看客人、理毛，偶爾走去座位區找內用的客人（熟客優先）、或到甜點櫃上找排隊的熟客討摸。純陪伴，不影響營業。

時間用真實秒數（不跟播放速度），所以快轉時貓還是慢慢的。位置不存檔：每次開程式從櫃檯開始。

world（主元件，render/cat.py 的 CatRenderer）要提供：
- cat_spots(zone) → {名稱: Spot}：這一區現在能去的位置（座標隨視窗寬度與裝潢變，每次重算）
- cat_floor(k) → (y, s)：座位區地板深度 k 的地面 y 與每公尺像素
- cat_guests(zone) → {名稱: Spot}：可以去討摸的客人旁邊（名稱 g: 開頭；熟客的 regular 為真）：
  座位區是內用的客人，櫃檯是排隊點單、站在甜點櫃前的熟客
- cat_edge(s) → 座位區畫面左邊外面的 x（走進來、走出去的位置）
"""
import math
import random
from dataclasses import dataclass, field

ZONES = ("counter", "seating")
WALK_MPS = 0.38                     # 走路速度（公尺／秒）
JUMP_T = 0.55                       # 跳一次幾秒
FADE_T = 0.55                       # 跳下櫃檯消失／跳上來出現幾秒
POSE_T = {"sleep": (90.0, 300.0), "sit": (14.0, 45.0), "groom": (6.0, 14.0), "pet": (12.0, 22.0)}
SWITCH_P = 0.14                     # 待完一個位置後換到另一區的機率
PET_P = 0.4                         # 座位區有熟客時去討摸的機率（一般客人減半）
ENTER_K = 1.6                       # 從座位區左邊走進來的深度
STRIDE_M = 0.32                     # 走一個完整步伐（四隻腳各踩一次）前進幾公尺：步伐跟著走的距離，腳才不會在地上滑
RAMP_T = 0.4                        # 起步加速、停下減速各花幾秒
STAND_T = 0.3                       # 起身之後、坐下之前站著幾秒
WAKE_T = 0.8                        # 睡醒先坐起來幾秒才站起來；要睡之前先坐幾秒


def ease_walk(prog, dur):
    """走路的進度 0–1 → 位置的比例：頭尾 RAMP_T 秒加速／減速，中間等速（梯形速度）"""
    r = min(RAMP_T, dur / 3) / dur                       # 加速段占全程的比例
    v = 1.0 / (1.0 - r)                                  # 中段速度（讓總面積＝1）
    if prog < r:
        return 0.5 * v * prog * prog / r
    if prog > 1 - r:
        q = 1 - prog
        return 1.0 - 0.5 * v * q * q / r
    return 0.5 * v * r + v * (prog - r)


@dataclass
class Spot:
    x: float
    y: float = 0.0
    s: float = 100.0
    surface: str = "floor"          # 同一個 surface 之間用走的，不同的用跳的
    kinds: tuple = ("sit", "sleep", "groom")
    d: int = 0                      # 待著時面向（0＝照走過來的方向）
    k: float = 0.0                  # 座位區地板的深度（畫的前後順序；不是地板的位置用平台底下的深度）
    bed: bool = False
    regular: bool = False
    extra: dict = field(default_factory=dict)


class ShopCat:
    def __init__(self, rnd=None):
        self.rnd = rnd or random.Random()
        self.zone = "counter"
        self.spot = None                # 待著的位置名稱
        self.state = "start"            # start／rest／trans（起身、坐下）／walk／jump／leave／enter／exit_walk
        self.pose = "sit"
        self.timer = 0.0
        self.x = self.y = 0.0
        self.s = 100.0
        self.size = 1.0                 # 體型（render/cat.py 的 SIZES）：畫的時候乘上去，步伐也跟著變大變小
        self.k = 0.0
        self.d = 1
        self.alpha = 0.0
        self.phase = 0.0
        self.tilt = 0.0
        self.t = 0.0
        self.pet_since = None           # 正在被摸（開始的時間，畫愛心用）
        self._from = None
        self._to = None
        self._prog = 0.0
        self._dur = 1.0

    # ───────────── 外部用 ─────────────
    def walking(self):
        """位置在變（走、跳、跳上跳下）：要 60 fps 才順"""
        return self.state in ("walk", "jump", "leave", "enter", "exit_walk")

    def _stride(self, dx_px, dk=0.0):
        """往前移動了多少（像素與地板深度）→ 推進步伐"""
        meters = abs(dx_px) / max(1.0, self.s) + abs(dk) * 1.6
        self.phase += meters / (STRIDE_M * self.size) * 2 * math.pi

    def moving(self):
        return (self.state in ("walk", "jump", "leave", "enter", "exit_walk", "trans") or self.pose in ("groom",)
                or self.pet_since is not None)

    def visible_in(self, zone):
        return self.zone == zone and self.alpha > 0.01 and self.state != "start"

    def update(self, dt, world):
        self.t += dt
        if self.state == "start":
            self._settle(world, first=True)
            return
        getattr(self, "_" + self.state)(dt, world)

    # ───────────── 狀態 ─────────────
    def claims(self):
        """座位區裡待著與正要去的位置名稱（狗、兔子不會去搶，pets.py）"""
        if self.zone != "seating":
            return set()
        out = {self.spot} if self.spot else set()
        if self.state in ("walk", "jump") and self._to:
            out.add(self._to[0])
        return out

    def _spots(self, world):
        sp = dict(world.cat_spots(self.zone))
        sp.update(world.cat_guests(self.zone))
        if self.zone == "seating" and hasattr(world, "pet_claimed"):     # 狗、兔子待著或正要去的位置不去搶
            taken = world.pet_claimed(self) - self.claims()
            sp = {n: v for n, v in sp.items() if n not in taken}
        return sp

    def _place(self, sp):
        self.x, self.y, self.s, self.k = sp.x, sp.y, sp.s, sp.k

    def _settle(self, world, first=False):
        """第一次：在櫃檯挑一個位置直接坐好（有貓窩就睡在窩裡）"""
        spots = world.cat_spots(self.zone)
        if not spots:
            return
        bed = [n for n, sp in spots.items() if sp.bed]
        name = bed[0] if bed else self.rnd.choice(sorted(spots))
        self._arrive(name, spots[name])
        self.alpha = 1.0

    def _transition(self, steps, then):
        """起身／坐下的過渡：依序擺 steps 的 (姿勢, 秒數)，擺完呼叫 then()（位置不動）"""
        self._steps, self._then = [s for s in steps if s[1] > 0], then
        if not self._steps:
            then()
            return
        self.state = "trans"
        self.pose, self.timer = self._steps.pop(0)

    def _trans(self, dt, world):
        self.timer -= dt
        if self.timer > 0:
            return
        if self._steps:
            self.pose, self.timer = self._steps.pop(0)
        else:
            self._then()

    def _rise(self):
        """從現在的姿勢站起來的步驟：睡著的先坐起來"""
        if self.pose in ("walk", "stand", "jump"):
            return []
        return ([("sit", WAKE_T)] if self.pose == "sleep" else []) + [("stand", STAND_T)]

    def _arrive(self, name, sp, settle=False):
        """到了：決定姿勢與待多久。settle＝剛走／跳過來，先站一下再坐（要睡的先坐一會兒）"""
        self.spot = name
        self._surface = sp.surface
        self._place(sp)
        if sp.d:
            self.d = sp.d
        kinds = sp.kinds
        if name.startswith("g:"):
            pose = "pet"
        elif sp.bed:
            pose = "sleep"
        else:
            w = {"sleep": 0.35, "sit": 0.42, "groom": 0.23}
            ks = [k for k in kinds if k in w]
            pose = self.rnd.choices(ks, weights=[w[k] for k in ks])[0] if ks else "sit"
        timer = self.rnd.uniform(*POSE_T[pose])

        def done():
            self.pet_since = self.t if pose == "pet" else None
            self.pose = "sit" if pose == "pet" else pose
            self.timer = timer
            self.state = "rest"
        if settle:
            self.pet_since = None
            self._transition([("stand", STAND_T)] + ([("sit", WAKE_T)] if pose == "sleep" else []), done)
        else:
            done()

    def _rest(self, dt, world):
        spots = self._spots(world)
        sp = spots.get(self.spot)
        if sp is None:                                   # 位置不見了（客人走了、貓窩收起來、換了裝潢）
            self.pet_since = None
            self._transition(self._rise(), lambda: self._choose(world, self._spots(world)))
            return
        if self.spot.startswith("g:") and abs(sp.x - self.x) > 2.0:   # 櫃檯排隊的熟客往前移了：跟著走過去
            name = self.spot
            self._transition(self._rise(), lambda: self._go(name, self._spots(world).get(name, sp)))
            return
        self._place(sp)
        self.timer -= dt
        if self.timer <= 0:
            self.pet_since = None
            self._transition(self._rise(), lambda: self._choose(world, self._spots(world)))

    def _choose(self, world, spots):
        if self.rnd.random() < SWITCH_P:
            self._start_leave(world)
            return
        guests = {n: sp for n, sp in spots.items() if n.startswith("g:")}
        if guests:
            reg = [n for n, sp in guests.items() if sp.regular]
            pool, p = (reg, PET_P) if reg else (list(guests), PET_P / 2)
            if self.rnd.random() < p:
                name = self.rnd.choice(sorted(pool))
                self._go(name, guests[name])
                return
        names = [n for n in spots if n != self.spot and not n.startswith("g:")]
        if not names:
            self._arrive(self.spot, spots[self.spot], settle=True) if self.spot in spots else self._start_leave(world)
            return
        name = self.rnd.choice(sorted(names))
        self._go(name, spots[name])

    def _go(self, name, sp):
        here = self._spots_cache_surface()
        self._to = (name, sp)
        self._from = (self.x, self.y, self.s, self.k)
        self._prog = 0.0
        if sp.surface == here == "floor" or (sp.surface == here and self.zone == "counter"):
            dist_m = abs(sp.x - self.x) / max(1.0, self.s) + abs(sp.k - self.k) * 1.6
            self._dur = max(0.8, dist_m / WALK_MPS + RAMP_T)      # 加速、減速多花的時間
            self.d = 1 if sp.x >= self.x else -1
            self.pose, self.state = "walk", "walk"
        elif self.zone == "counter" and here != sp.surface and {here, sp.surface} == {"case", "back"}:
            self._start_leave(None, target=(name, sp))  # 窗下的後檯跟甜點櫃隔很遠：跳下去再從另一邊跳上來
        else:
            self._dur = JUMP_T
            self.d = 1 if sp.x >= self.x else -1
            self.pose, self.state = "jump", "jump"
        self._surface = sp.surface

    def _spots_cache_surface(self):
        return getattr(self, "_surface", "case" if self.zone == "counter" else "floor")

    def _walk(self, dt, world):
        name, _sp = self._to
        sp = self._spots(world).get(name)
        if sp is None:
            self._choose(world, self._spots(world))
            return
        self._prog = min(1.0, self._prog + dt / self._dur)
        e = ease_walk(self._prog, self._dur)
        x0, y0, s0, k0 = self._from
        px, pk = self.x, self.k
        self.x = x0 + (sp.x - x0) * e
        if self.zone == "seating" and sp.surface == "floor":
            self.k = k0 + (sp.k - k0) * e
            self.y, self.s = world.cat_floor(self.k)
        else:
            self.y, self.s = y0 + (sp.y - y0) * e, s0 + (sp.s - s0) * e
        self._stride(self.x - px, self.k - pk)
        if self._prog >= 1.0:
            self._arrive(name, sp, settle=True)

    def _jump(self, dt, world):
        name, _sp = self._to
        sp = self._spots(world).get(name)
        if sp is None:
            self._choose(world, self._spots(world))
            return
        self._prog = min(1.0, self._prog + dt / self._dur)
        e = self._prog
        x0, y0, s0, k0 = self._from
        self.x = x0 + (sp.x - x0) * e
        self.s = s0 + (sp.s - s0) * e
        self.k = k0 + (sp.k - k0) * e
        arc = 0.35 * self.s * 4 * e * (1 - e)
        self.y = y0 + (sp.y - y0) * e - arc
        self.tilt = -25 + 50 * e if sp.y < y0 else 25 - 50 * e
        if self._prog >= 1.0:
            self.tilt = 0.0
            self._arrive(name, sp, settle=True)

    def _start_leave(self, world, target=None):
        """櫃檯：跳下櫃檯（往下淡出）；座位區：往左走出畫面。target＝同一區另一頭的位置（只有櫃檯用）"""
        self._target = target
        self.pet_since = None
        if self.zone == "seating":
            self._from = (self.x, self.y, self.s, self.k)
            self._edge = world.cat_edge(self.s)
            self._dur = max(0.5, abs(self.x - self._edge) / max(1.0, self.s) / WALK_MPS)
            self._prog = 0.0
            self.d = -1
            self.pose, self.state = "walk", "exit_walk"
            return
        self._prog = 0.0
        self.pose, self.state = "jump", "leave"
        self.tilt = 20.0

    def _exit_walk(self, dt, world):
        self._prog = min(1.0, self._prog + dt / self._dur)
        e = ease_walk(self._prog, self._dur) if self._prog < 0.5 else self._prog   # 起步加速；走出畫面不用減速
        x0, _y0, _s0, k0 = self._from
        px, pk = self.x, self.k
        self.k = k0 + (ENTER_K - k0) * e
        self.x = x0 + (self._edge - x0) * e
        self.y, self.s = world.cat_floor(self.k)
        self._stride(self.x - px, self.k - pk)
        if self._prog >= 1.0:
            self._switch(world)

    def _leave(self, dt, world):
        self._prog = min(1.0, self._prog + dt / FADE_T)
        self.alpha = 1.0 - self._prog
        self.y += dt * 0.5 * self.s
        if self._prog >= 1.0:
            if self._target:                              # 同一區的另一頭：直接在那邊跳上來
                name, sp = self._target
                self._enter_at(name, sp)
            else:
                self._switch(world)

    def _switch(self, world):
        self.zone = "seating" if self.zone == "counter" else "counter"
        spots = self._spots(world)
        names = [n for n in spots if not n.startswith("g:")]
        if not names:
            self.zone = "seating" if self.zone == "counter" else "counter"
            spots = self._spots(world)
            names = [n for n in spots if not n.startswith("g:")] or list(spots)
            if not names:
                return
        name = self.rnd.choice(sorted(names))
        sp = spots[name]
        if self.zone == "seating":                        # 從左邊走進座位區
            self.alpha = 1.0
            self.k = ENTER_K
            self.y, self.s = world.cat_floor(ENTER_K)
            self.x = world.cat_edge(self.s)
            self._surface = "floor"
            if sp.surface != "floor":                     # 要上貓跳台：先走到底下再跳
                name = next((n for n in names if spots[n].surface == "floor"), name)
                sp = spots[name]
            self._go(name, sp)
        else:
            self._enter_at(name, sp)

    def _enter_at(self, name, sp):
        self._to = (name, sp)
        self._surface = sp.surface
        self._prog = 0.0
        self._place(sp)
        self.y = sp.y + 0.25 * sp.s
        self.pose, self.state = "jump", "enter"
        self.tilt = -20.0
        self.d = self.rnd.choice((-1, 1))

    def _enter(self, dt, world):
        name, _sp = self._to
        sp = self._spots(world).get(name)
        if sp is None:
            self._settle(world)
            return
        self._prog = min(1.0, self._prog + dt / FADE_T)
        self.alpha = self._prog
        self.x, self.s, self.k = sp.x, sp.s, sp.k
        self.y = sp.y + 0.25 * sp.s * (1 - self._prog) ** 2
        if self._prog >= 1.0:
            self.tilt = 0.0
            self._arrive(name, sp, settle=True)
