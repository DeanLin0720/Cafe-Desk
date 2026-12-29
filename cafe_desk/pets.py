"""其他動物（使用者 2026-11-13）：狗、兔子住在座位區的地上，鳥站在櫃檯看板中間的鳥鞦韆上。可以跟店貓同時養。
每養一種（狗、兔子、鳥）客流 +TRAFFIC（使用者 2026-11-13 要一點加成；店貓每家都有，不算）：
營業中下一位客人的間隔除以 1＋加總（desk.update_queue，perk("traffic")）。

時間用真實秒數（跟店貓一樣不跟播放速度），位置不存檔。

FloorPet（狗、兔子）只在座位區：坐、趴、睡、走（兔子是一跳一跳），狗會去找內用的客人討摸（熟客優先）。
world（主元件，render/pets.py 的 PetRenderer）要提供：
- pet_spots(kind) → {名稱: shopcat.Spot}：座位區地上能去的位置（含客人旁邊 g: 開頭）
- pet_claimed(me) → set：其他動物（含店貓）現在待著或正要去的位置名稱，不能去搶
- cat_floor(k) → (y, s)：座位區地板深度 k 的地面 y 與每公尺像素（跟店貓共用）

有狗窩／兔子窩時（decor dog_bed／rabbit_house）pet_spots 多一個 bed=True 的位置：一開始先在窩裡睡，
之後換位置時 BED_P 的機率回窩、到了就睡（跟店貓的貓窩一樣）。

人與動物的互動（使用者 2026-11-13）：在內用客人旁邊討摸時，客人彎腰伸手摸（畫在 render），一部分會餵零食
（feed_plan：用 pet_since 當種子，店貓也一樣）；狗有 FETCH_P 的機率玩丟球（state "fetch"：throw → run → grab → back → drop，
FETCH_ROUNDS 輪，球在 self.ball）。鳥在客人點單結帳時打招呼（PerchBird.greet）。被動物陪過的客人小費 +PET_TIP
（櫃檯：鳥打招呼、店貓討摸那一杯；座位區：記住名字，下次來點單那張 +PET_TIP，desk 的 pet_friends）。

PerchBird 只在櫃檯畫面：鳥鞦韆上左中右三個位置跳來跳去、理毛、拍翅膀、歪頭、睡覺；跳上跳下或拍翅膀時鞦韆會晃。
"""
import math
import random

from .shopcat import ease_walk

# 每種地上動物的設定：走路速度（公尺／秒）、一個步伐幾公尺、各姿勢待多久、選姿勢的權重、去討摸的機率
TRAFFIC = 0.02                      # 每養一種動物，客人多 2%（三種都養 +6%，跟擴店一級的加成差不多）

FLOOR = {
    "dog": dict(speed=0.75, stride=0.62, pose_t={"sit": (12.0, 35.0), "lie": (25.0, 80.0), "sleep": (60.0, 200.0),
                                                  "pet": (15.0, 30.0)},
                weights={"sit": 0.4, "lie": 0.35, "sleep": 0.25}, pet_p=0.5),
    "rabbit": dict(speed=0.32, stride=0.24, pose_t={"sit": (14.0, 40.0), "groom": (5.0, 10.0), "sleep": (50.0, 160.0),
                                                     "pet": (10.0, 20.0)},
                   weights={"sit": 0.45, "groom": 0.2, "sleep": 0.35}, pet_p=0.12),
}
PET_TIP = 0.05                      # 被動物陪過的客人，小費多 5%
FEED_P = 0.45                       # 討摸時客人餵零食的機率
FEED_T = (2.5, 6.5)                 # 餵零食的時間（開始討摸後幾秒到幾秒）
FETCH_P = 0.35                      # 狗討摸時客人跟牠丟球玩的機率
FETCH_ROUNDS = (2, 3)
FETCH_SPEED = 2.4                   # 追球跑的速度是平常走路的幾倍
FETCH_T = {"throw": 0.9, "grab": 0.4, "drop": 0.8}
FETCH_MIN_K = 1.55                  # 球只丟到這個深度以前的地上（前面的走道）
BED_P = 0.3
PATROL_P = 0.3                      # 狗換位置時沿著前面走道巡一圈（經過 2–3 個點）的機率
PATROL_SNIFF = (0.8, 1.8)           # 巡的時候每個點停下來聞幾秒                         # 有窩時，換位置有幾成回窩裡睡
RAMP_T = 0.35
STAND_T = 0.3


def feed_plan(pet_since):
    """這次討摸會不會被餵零食（用開始討摸的時間當種子，畫面與測試都能重算）"""
    return pet_since is not None and random.Random(int(pet_since * 1000)).random() < FEED_P


def feed_k(u):
    """討摸開始後 u 秒：手往嘴巴伸的程度 w（0–1）、零食還剩多少 left（1→0）"""
    a, b = FEED_T
    if u < a or u > b:
        return 0.0, 1.0
    w = min(1.0, (u - a) / 0.6, (b - u) / 0.6)
    left = 1.0 - min(1.0, max(0.0, (u - a - 1.0) / (b - a - 2.2)))
    return max(0.0, w), left


class FloorPet:
    def __init__(self, kind, rnd=None):
        self.kind = kind
        self.cfg = FLOOR[kind]
        self.rnd = rnd or random.Random()
        self.zone = "seating"
        self.spot = None
        self.state = "start"            # start／rest／trans／walk
        self.pose = "sit"
        self.timer = 0.0
        self.x = self.y = 0.0
        self.s = 100.0
        self.k = 1.6
        self.d = 1
        self.alpha = 1.0
        self.phase = 0.0
        self.t = 0.0
        self.pet_since = None
        self._to = None
        self._from = None
        self._prog = 0.0
        self._dur = 1.0
        self._steps = []
        self._then = None
        self.fetch = None               # 丟球：{phase, t, home, to(名稱, Spot), from (x, y), rounds}
        self.ball = None                # 球：{x, y, k, s, where: air／floor／mouth}
        self._fetch_plan = 0
        self._patrol = []               # 巡走道：接下來還要去的位置名稱（每到一個停下來聞一聞）

    # ───────────── 外部用 ─────────────
    def walking(self):
        return self.state == "walk" or (self.state == "fetch" and self.fetch["phase"] in ("run", "back"))

    def moving(self):
        return self.state in ("walk", "trans", "fetch") or self.pose == "groom" or self.pet_since is not None

    def visible_in(self, zone):
        return zone == "seating" and self.state != "start"

    def claims(self):
        """待著與正要去的位置名稱（別的動物不能去）"""
        out = {self.spot} if self.spot else set()
        if self.state == "walk" and self._to:
            out.add(self._to[0])
        if self.fetch:
            out |= {self.fetch["home"], self.fetch["to"][0]}
        return out

    def update(self, dt, world):
        self.t += dt
        if self.state == "start":
            self._settle(world)
            return
        getattr(self, "_" + self.state)(dt, world)

    # ───────────── 狀態 ─────────────
    def _spots(self, world):
        mine = self.claims()
        taken = world.pet_claimed(self) - mine
        return {n: sp for n, sp in world.pet_spots(self.kind).items() if n not in taken}

    def _settle(self, world):
        spots = {n: sp for n, sp in self._spots(world).items() if not n.startswith("g:")}
        if not spots:
            return
        bed = [n for n, sp in spots.items() if sp.bed]
        name = bed[0] if bed else self.rnd.choice(sorted(spots))
        self._arrive(name, spots[name])

    def _place(self, sp):
        self.x, self.y, self.s, self.k = sp.x, sp.y, sp.s, sp.k

    def _transition(self, steps, then):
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
        """起身：狗睡著的先抬頭趴著、趴著的先坐起來再站；兔子睡著的先坐起來"""
        if self.pose in ("walk", "stand"):
            return []
        if self.kind == "rabbit":
            return [("sit", 0.6)] if self.pose == "sleep" else []
        steps = {"sleep": [("lie", 0.7), ("sit", 0.5)], "lie": [("sit", 0.5)]}.get(self.pose, [])
        return steps + [("stand", STAND_T)]

    def _settle_steps(self, pose):
        """走到了要坐下／趴下／睡的過渡"""
        if self.kind == "rabbit":
            return [("sit", 0.8)] if pose == "sleep" else []
        steps = [("stand", STAND_T)]
        if pose in ("lie", "sleep"):
            steps += [("sit", 0.5)]
        if pose == "sleep":
            steps += [("lie", 1.2)]
        return steps

    def _arrive(self, name, sp, settle=False):
        self.spot = name
        self._place(sp)
        if sp.d:
            self.d = sp.d
        if name.startswith("g:"):
            pose = "pet"
        elif sp.bed:
            pose = "sleep"
        else:
            w = self.cfg["weights"]
            ks = list(w)
            pose = self.rnd.choices(ks, weights=[w[k] for k in ks])[0]
        timer = self.rnd.uniform(*self.cfg["pose_t"][pose])

        def done():
            self.pet_since = self.t if pose == "pet" else None
            self.pose = ("beg" if self.kind == "rabbit" else "sit") if pose == "pet" else pose     # 兔子被摸時坐起來、耳朵往後貼
            self.timer = timer
            self.state = "rest"
            self._fetch_plan = (self.rnd.randint(*FETCH_ROUNDS) if pose == "pet" and self.kind == "dog"
                                and self.rnd.random() < FETCH_P else 0)
        if settle:
            self.pet_since = None
            self._transition(self._settle_steps(pose), done)
        else:
            done()

    def _rest(self, dt, world):
        sp = self._spots(world).get(self.spot)
        if sp is None:                                       # 客人走了、位置不見了
            self.pet_since = None
            self._transition(self._rise(), lambda: self._choose(world))
            return
        self._place(sp)
        if self._fetch_plan and self.pet_since is not None and self.t - self.pet_since > 2.0:
            rounds, self._fetch_plan = self._fetch_plan, 0
            if self._start_fetch(world, rounds):
                return
        self.timer -= dt
        if self.timer <= 0:
            self.pet_since = None
            self._transition(self._rise(), lambda: self._choose(world))

    def _choose(self, world):
        spots = self._spots(world)
        guests = {n: sp for n, sp in spots.items() if n.startswith("g:")}
        if guests:
            reg = [n for n, sp in guests.items() if sp.regular]
            pool, p = (reg, self.cfg["pet_p"]) if reg else (list(guests), self.cfg["pet_p"] / 2)
            if self.rnd.random() < p:
                name = self.rnd.choice(sorted(pool))
                self._go(name, guests[name])
                return
        bed = [n for n, sp in spots.items() if sp.bed and n != self.spot]
        if bed and self.rnd.random() < BED_P:
            self._go(bed[0], spots[bed[0]])
            return
        names = [n for n, sp in spots.items() if n != self.spot and not n.startswith("g:") and not sp.bed]
        if not names:                                        # 沒地方去：原地再待一會兒
            if self.spot in spots:
                self._arrive(self.spot, spots[self.spot], settle=True)
            else:
                self._settle(world)
            return
        front = sorted(n for n in names if spots[n].k >= FETCH_MIN_K)
        if self.kind == "dog" and len(front) >= 2 and self.rnd.random() < PATROL_P:
            route = self.rnd.sample(front, min(len(front), self.rnd.randint(2, 3)))
            far = max(route, key=lambda n: abs(spots[n].x - self.x))       # 往一個方向巡過去，不來回折返
            route.sort(key=lambda n: abs(spots[n].x - spots[far].x), reverse=True)
            self._patrol = route[1:]
            self._go(route[0], spots[route[0]])
            return
        name = self.rnd.choice(sorted(names))
        self._go(name, spots[name])

    def _patrol_next(self, world):
        spots = self._spots(world)
        while self._patrol:
            name = self._patrol.pop(0)
            if name in spots:
                self._go(name, spots[name])
                return
        sp = spots.get(self.spot)
        if sp is not None:
            self._arrive(self.spot, sp, settle=True)
        else:
            self._choose(world)

    def _go(self, name, sp):
        self._to = (name, sp)
        self._from = (self.x, self.k)
        self._prog = 0.0
        dist_m = abs(sp.x - self.x) / max(1.0, self.s) + abs(sp.k - self.k) * 1.6
        self._dur = max(0.8, dist_m / self.cfg["speed"] + RAMP_T)
        self.d = 1 if sp.x >= self.x else -1
        self.pose, self.state = "walk", "walk"

    def _walk(self, dt, world):
        name, _sp = self._to
        sp = self._spots(world).get(name)
        if sp is None:
            self._choose(world)
            return
        self._prog = min(1.0, self._prog + dt / self._dur)
        e = ease_walk(self._prog, self._dur)
        x0, k0 = self._from
        px, pk = self.x, self.k
        self.x = x0 + (sp.x - x0) * e
        self.k = k0 + (sp.k - k0) * e
        self.y, self.s = world.cat_floor(self.k)
        meters = abs(self.x - px) / max(1.0, self.s) + abs(self.k - pk) * 1.6
        self.phase += meters / self.cfg["stride"] * 2 * math.pi
        if self._prog >= 1.0:
            if self._patrol:                                 # 巡走道：停下來聞一聞再去下一個點
                self.spot = name
                self._place(sp)
                self._transition([("stand", self.rnd.uniform(*PATROL_SNIFF))], lambda: self._patrol_next(world))
                return
            self._arrive(name, sp, settle=True)


    # ───────────── 丟球（狗） ─────────────
    def _start_fetch(self, world, rounds):
        spots = self._spots(world)
        home = spots.get(self.spot)
        if home is None:
            return False
        far = [(n, sp) for n, sp in spots.items() if not n.startswith("g:") and not sp.bed and sp.k >= FETCH_MIN_K
               and 1.0 < abs(sp.x - home.x) / max(1.0, home.s) + abs(sp.k - home.k) * 1.6 < 5.0]   # 丟到前面的空地（後面會被桌椅擋住）
        if not far:
            return False
        name, sp = self.rnd.choice(sorted(far, key=lambda e: e[0]))
        hx, hy = world.guest_hand(self.spot, sp.x)
        self.fetch = {"phase": "throw", "t": 0.0, "home": self.spot, "to": (name, sp), "from": (hx, hy), "rounds": rounds}
        self.ball = {"x": hx, "y": hy, "k": home.k, "s": home.s, "where": "air"}
        self.pet_since = None
        self.state, self.pose = "fetch", "stand"
        self.d = 1 if sp.x >= self.x else -1
        return True

    def _end_fetch(self):
        self.fetch, self.ball = None, None
        self._patrol = []

    def _fetch(self, dt, world):
        fe = self.fetch
        spots = self._spots(world)
        home = spots.get(fe["home"])
        if home is None:                                     # 客人走了：球留著也沒人丟，收掉
            self._end_fetch()
            self._choose(world)
            return
        fe["t"] += dt
        ph = fe["phase"]
        name, to = fe["to"]
        b = self.ball
        if ph == "throw":                                    # 球從客人手上畫一道弧線落到走道上
            e = min(1.0, fe["t"] / FETCH_T["throw"])
            (x0, y0), k0 = fe["from"], home.k
            b["x"] = x0 + (to.x - x0) * e
            b["k"] = k0 + (to.k - k0) * e
            fy_, s = world.cat_floor(b["k"])
            base = y0 + (fy_ - y0) * e
            b["y"], b["s"] = base - 4 * e * (1 - e) * 0.9 * s, s
            if e >= 1.0:
                b["where"] = "floor"
                self._run_to(to.x, to.k)
                fe["phase"], fe["t"] = "run", 0.0                   # t 重算：畫面用它讓球落地彈兩下
        elif ph in ("run", "back"):
            tx, tk = (to.x, to.k) if ph == "run" else (home.x, home.k)
            if self._run_step(dt, world, tx, tk):
                if ph == "run":
                    fe["phase"], fe["t"] = "grab", 0.0
                    self.pose = "stand"
                    b["where"] = "mouth"
                else:
                    self._place(home)
                    self.d = home.d or self.d
                    fe["phase"], fe["t"] = "drop", 0.0
                    self.pose = "sit"
                    b.update(where="floor", x=self.x + self.d * 0.3 * self.s, y=self.y, k=self.k + 0.01, s=self.s)
        elif ph == "grab":
            if fe["t"] >= FETCH_T["grab"]:
                fe["phase"] = "back"
                self._run_to(home.x, home.k)
        elif ph == "drop":
            if fe["t"] >= FETCH_T["drop"]:
                fe["rounds"] -= 1
                if fe["rounds"] > 0:                         # 客人撿起來再丟一次
                    hx, hy = world.guest_hand(fe["home"], to.x)
                    fe.update(phase="throw", t=0.0, **{"from": (hx, hy)})
                    b.update(where="air", x=hx, y=hy, k=home.k, s=home.s)
                    self.pose = "stand"
                    self.d = 1 if to.x >= self.x else -1
                else:
                    self._end_fetch()
                    self.state, self.pose = "rest", "sit"
                    self.pet_since = self.t
                    self.timer = max(self.timer, 6.0)

    def _run_to(self, x, k):
        self._from = (self.x, self.k)
        self._prog = 0.0
        dist_m = abs(x - self.x) / max(1.0, self.s) + abs(k - self.k) * 1.6
        self._dur = max(0.5, dist_m / (self.cfg["speed"] * FETCH_SPEED) + RAMP_T * 0.6)
        self.d = 1 if x >= self.x else -1
        self.pose = "walk"

    def _run_step(self, dt, world, tx, tk):
        self._prog = min(1.0, self._prog + dt / self._dur)
        e = ease_walk(self._prog, self._dur)
        x0, k0 = self._from
        px, pk = self.x, self.k
        self.x = x0 + (tx - x0) * e
        self.k = k0 + (tk - k0) * e
        self.y, self.s = world.cat_floor(self.k)
        meters = abs(self.x - px) / max(1.0, self.s) + abs(self.k - pk) * 1.6
        self.phase += meters / self.cfg["stride"] * 2 * math.pi
        return self._prog >= 1.0


# ───────────── 鳥 ─────────────
BIRD_SPOTS = (-0.55, 0.0, 0.55)     # 鞦韆橫桿上的三個位置（橫桿半寬的比例）
BIRD_T = {"perch": (8.0, 25.0), "preen": (4.0, 9.0), "sleep": (40.0, 120.0), "flap": (1.0, 1.8)}
BIRD_W = {"perch": 0.5, "preen": 0.2, "sleep": 0.15, "flap": 0.15}
HOP_T = 0.32
SAY_T = 2.8                         # 對話框顯示幾秒
GREETS = ("歡迎光臨！", "你好～", "嗶嗶！", "今天喝什麼？")
GREET_PART = {"morning": ("早安！", "早安早安！"), "lunch": ("吃飽了嗎？",), "evening": ("晚上好～",), "night": ("這麼晚還來呀！",)}
GREET_WEATHER = {"rain": ("下雨了耶！",), "storm": ("打雷好可怕！",), "cold": ("好冷好冷！",), "heat": ("好熱喔～",),
                 "sunny": ("天氣真好！",)}
GREET_REGULAR = {1: ("又見面了！", "今天也來啦！"), 2: ("歡迎回來！", "老樣子嗎？"),
                 3: ("{name}～！", "最喜歡{name}了！")}       # 熟客等級（老朋友會叫名字）


def greet_pool(level, part=None, weather=None):
    """鳥可以說的話（樣板，可帶 {name}）：熟客說認得他的話（兩倍權重），再加上時段、天氣、一般的招呼"""
    pool = list(GREET_PART.get(part, ())) + list(GREET_WEATHER.get(weather, ()))
    if level:
        lines = GREET_REGULAR[min(level, max(GREET_REGULAR))]
        pool += list(lines) * 2
    else:
        pool += list(GREETS)
    return pool


def pick_greet(rnd, level, part=None, weather=None, last=None):
    """挑一句（不跟上一句一樣）"""
    pool = greet_pool(level, part, weather)
    fresh = [t for t in pool if t != last] or pool
    return rnd.choice(fresh)
HOP_P = 0.4                         # 待完一個姿勢後換位置的機率
SWING_K, SWING_C = 9.0, 0.9         # 鞦韆的擺動（彈簧、阻尼）


class PerchBird:
    def __init__(self, rnd=None):
        self.rnd = rnd or random.Random()
        self.zone = "counter"
        self.state = "rest"             # rest／hop
        self.pose = "perch"
        self.timer = self.rnd.uniform(*BIRD_T["perch"])
        self.u = 0.0                    # 在橫桿上的位置（半寬的比例）
        self.d = self.rnd.choice((-1, 1))
        self.lift = 0.0                 # 跳起來的高度（公尺）
        self.t = 0.0
        self.angle = 0.0                # 鞦韆的角度（度）
        self.vel = 0.0
        self._u0 = self._u1 = 0.0
        self._prog = 0.0
        self.say = None                 # 打招呼的對話框：(文字, 開始的 t)

    def greet(self, text):
        """客人點單結帳時打招呼：轉向櫃檯（左邊）、拍拍翅膀、冒對話框；在跳的時候不打斷"""
        self.say = (text, self.t)
        if self.state == "hop":
            return
        self.d = -1
        self.pose, self.timer, self.state = "flap", 0.9, "rest"
        self.push(self.rnd.uniform(-5, 5))

    def saying(self):
        if self.say is None:
            return None
        text, t0 = self.say
        u = self.t - t0
        return (text, u) if 0 <= u < SAY_T else None

    def walking(self):
        return self.state == "hop"

    def swinging(self):
        return abs(self.angle) > 0.15 or abs(self.vel) > 0.5

    def moving(self):
        return self.state == "hop" or self.pose in ("preen", "flap") or self.swinging() or self.saying() is not None

    def visible_in(self, zone):
        return zone == "counter"

    def push(self, v):
        self.vel += v

    def update(self, dt, world=None):
        self.t += dt
        acc = -SWING_K * self.angle - SWING_C * self.vel
        self.vel += acc * dt
        self.angle += self.vel * dt
        if self.state == "hop":
            self._prog = min(1.0, self._prog + dt / HOP_T)
            e = self._prog
            self.u = self._u0 + (self._u1 - self._u0) * e
            self.lift = 0.05 * 4 * e * (1 - e)
            if self._prog >= 1.0:
                self.lift = 0.0
                self.push(-self.d * 14.0)                       # 落地：鞦韆往反方向晃
                self._rest_pose()
            return
        if self.pose == "flap" and self.rnd.random() < dt * 3:
            self.push(self.rnd.uniform(-6, 6))
        self.timer -= dt
        if self.timer <= 0:
            if self.rnd.random() < HOP_P:
                choices = [u for u in BIRD_SPOTS if abs(u - self.u) > 0.1]
                self._u0, self._u1 = self.u, self.rnd.choice(choices)
                self.d = 1 if self._u1 > self.u else -1
                self._prog = 0.0
                self.pose, self.state = "perch", "hop"
                self.push(self.d * 10.0)                        # 起跳：鞦韆被蹬一下
            else:
                self._rest_pose()

    def _rest_pose(self):
        ks = list(BIRD_W)
        self.pose = self.rnd.choices(ks, weights=[BIRD_W[k] for k in ks])[0]
        self.timer = self.rnd.uniform(*BIRD_T[self.pose])
        self.state = "rest"
        if self.rnd.random() < 0.3:
            self.d = -self.d
