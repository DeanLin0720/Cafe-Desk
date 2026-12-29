"""烘豆：生豆、烘焙模型（豆溫曲線、一爆二爆、發展時間比、評分）、一批的時間軸、咖啡師的烘焙設定

一批 GREEN_G 克生豆：倒進豆斗 → 開閘入豆 → 滾筒裡加熱（回溫點、轉黃、一爆、二爆）→ 到目標豆溫下豆 → 冷卻盤攪拌 → 裝袋。
烘的過程是背景批次（像冰滴）：只有「裝生豆」要咖啡師在場，之後切到別的畫面也繼續烘，烘好自動下豆、冷卻、裝袋。
畫面快轉 ROAST_K 倍（11 分鐘的烘焙約 2 分多鐘）；進度用模擬時間推進（desk.step 的 sdt）。

模型：豆子與滾筒（環境溫度）兩個溫度互相加熱（牛頓加熱），火力決定滾筒得到的熱；一爆時豆子吸熱排出水氣（升溫速率掉下來），
一爆後咖啡師把火關小一階。結果是 RoastResult：豆溫曲線（每 CURVE_DT 秒一點）、各事件的時間、總時間、發展時間比、分數。
同樣的參數＋種子算出同樣的曲線，所以設定檔只存參數與進度，載入時重算。
"""
import math
import random

from . import beans
from .i18n import T
from .util import clamp

GREEN_G = 300.0              # 一批生豆（g）
LOSS = {"淺焙": 0.13, "中焙": 0.155, "深焙": 0.18}       # 失重：烘越深水分與重量掉越多
LEVELS = ("淺焙", "中焙", "深焙")
ROAST_K = 5.0                # 畫面快轉倍數（烘焙秒數／畫面秒數）
CURVE_DT = 2.0               # 曲線每幾秒記一點
SIM_DT = 0.5                 # 模型的積分步長（秒）
MAX_T = 22 * 60.0            # 最久烘多久：到了還沒到目標豆溫就直接下豆（烘不熟）

# 豆溫的里程碑（°C）
YELLOW_BT = 150.0            # 轉黃（脫水結束）
FC_BT = 196.0                # 一爆
SC_BT = 222.0                # 二爆
DROP_BT = {"淺焙": 205.0, "中焙": 213.0, "深焙": 226.0}
DTR_BAND = {"淺焙": (12.0, 18.0), "中焙": (18.0, 24.0), "深焙": (21.0, 28.0)}   # 發展時間比（一爆到下豆／總時間，%）
TIME_BAND = (8.5 * 60, 13.0 * 60)                                               # 總時間剛好的範圍

# 熱模型的常數（tools 調過：火力 3、入豆溫 200 的中焙約 10 分半、一爆約 8 分）
ET_BASE, ET_PER_HEAT = 220.0, 24.0      # 滾筒的平衡溫度＝ET_BASE＋火力×ET_PER_HEAT
ET_TAU = 260.0                          # 滾筒回溫的時間常數（秒）
DRUM_PULL = 0.003                      # 冷豆子把滾筒溫度拉下來的速度
BEAN_K = 0.0046                         # 豆子被加熱的速度
PROBE_TAU = 24.0                        # 探針的反應時間（秒）：入豆後從熱空氣的溫度慢慢降下來，約 1 分鐘到回溫點
FC_ENDO = 0.05                          # 一爆時的吸熱（°C／秒）

# 參數範圍
HEAT_RANGE = (1.0, 5.0)      # 火力
CHARGE_RANGE = (170.0, 230.0)   # 入豆溫（滾筒預熱到幾度才入豆）
CHARGES = (180, 190, 200, 210, 220)

# 冷卻與裝袋（畫面秒數）
LOAD_T = 3.2                 # 咖啡師舀生豆、秤重、倒進豆斗（這段要咖啡師在場）
CHARGE_T = 1.4               # 開閘入豆：豆子落進滾筒
DROP_T = 1.6                 # 開前門下豆：豆子倒進冷卻盤
COOL_T = 10.0                # 冷卻盤攪拌、抽風
BAG_T = 1.8                  # 裝袋
REST_DAYS = 3                # 剛烘好的豆子養幾天比較好喝（營業中自動開包時優先開養好的）
AUTO_ROAST_BAGS = 4          # 營業中自家熟豆（含養豆中的）不到這麼多包就去烘：養豆期間也有下一批接得上

# 生豆一批（GREEN_G）的價格：大約是熟豆一包的一半（烘豆機的錢之後慢慢省回來）
GREEN_PRICE = {"yirgacheffe": 140, "kenya": 130, "colombia": 95, "guatemala": 90, "house": 65, "brazil": 80,
               "sumatra": 85, "geisha": 480, "bluemountain": 380, "kona": 420}
ROASTER_PRICE = 25000        # 烘豆機（商店）
ROASTER_LEVEL = 7            # 店鋪 Lv.7 才買得到
ROASTER_KEY = "roaster"      # 商店的品項 key（stats.data["owned"]）

# 各烘焙度的風味（產地不適合這個烘焙度時用這個描述）
LEVEL_FLAVOR = {"淺焙": "明亮果酸、花香", "中焙": "焦糖、堅果", "深焙": "苦甜巧克力、煙燻"}

# 咖啡師的烘焙設定（營業中自動烘、自動模式沒有自己設定時）：目標烘焙度 → (火力, 入豆溫)
BARISTA = {"淺焙": (2.5, 205.0), "中焙": (3.0, 200.0), "深焙": (4.0, 195.0)}


LOTS_PER_WEEK = 3            # 每週精選幾款限量生豆（beans.LOTS）


def is_lot(key):
    return key in beans.LOTS


def valid_green(key):
    """生豆的 key：一般產地（GREEN_PRICE）或限量生豆（beans.LOTS，"lot." 開頭）"""
    return key in GREEN_PRICE or key in beans.LOTS


def base_origin(key):
    """畫面、熟豆包用的產地：限量生豆是它對應的產地"""
    return beans.LOTS[key]["base"] if key in beans.LOTS else key


def green_name(key):
    """生豆的名稱（中文原文，顯示時再 T()）"""
    return beans.LOTS[key]["name"] if key in beans.LOTS else beans.ORIGINS[key][0]


def green_sweet(key):
    return beans.LOTS[key]["sweet"] if key in beans.LOTS else beans.sweet_bonus(key)


def green_price(origin):
    return beans.LOTS[origin]["price"] if origin in beans.LOTS else GREEN_PRICE[origin]


def suggested_level(origin):
    """產地本來建議的烘焙度（買來的熟豆就是這個烘焙度；限量生豆看批次）"""
    if origin in beans.LOTS:
        return beans.LOTS[origin]["level"]
    return beans.ORIGINS[origin][1]


def week_key(day):
    """這一週的代號（ISO 週，例如 2026-W45）：精選批次與每週限購都看這個"""
    y, w, _ = day.isocalendar()
    return f"{y}-W{w:02d}"


def week_lots(day):
    """這一週精選的限量生豆（依週次決定，同一週每次都一樣；照 LOTS 的順序列）。
    每 len(LOTS)／LOTS_PER_WEEK 週是一輪：一輪裡每一款剛好出現一次（輪與輪之間順序重新洗）"""
    import datetime
    keys = list(beans.LOTS)
    week = (day - datetime.date(2024, 1, 1)).days // 7        # 2024-01-01 是星期一
    per = max(1, len(keys) // LOTS_PER_WEEK)
    order = keys[:]
    random.Random(week // per).shuffle(order)
    i = (week % per) * LOTS_PER_WEEK
    pick = order[i:i + LOTS_PER_WEEK]
    return [k for k in keys if k in pick]


def days_to_next_week(day):
    """距離下一次換精選批次（下週一）還有幾天"""
    return 8 - day.isoweekday()


def suit(origin, level):
    """產地適不適合這個烘焙度：建議的烘焙度 1.0，差一級 0.75，差兩級（淺焙曼特寧、深焙耶加雪菲）0.45——產地特色會被蓋掉"""
    d = abs(LEVELS.index(level) - LEVELS.index(suggested_level(origin)))
    return (1.0, 0.75, 0.45)[d]


class RoastResult:
    """一批的結果：curve＝[(秒, 豆溫, 環境溫度)]；events＝{tp, yellow, fc, sc, drop}（秒，沒有發生是 None）"""

    def __init__(self, curve, events, tp_bt, score, faults, level, origin, params):
        self.curve = curve
        self.events = events
        self.tp_bt = tp_bt
        self.score = score
        self.faults = faults          # 缺點：scorch（焦斑）、baked（烘太久、平淡）、under（太快、外熟內生）、crash（一爆後升溫崩掉）、raw（沒到一爆）
        self.level = level
        self.origin = origin
        self.params = params

    @property
    def total(self):
        return self.events["drop"]

    @property
    def dtr(self):
        """發展時間比（%）：一爆到下豆佔總時間的比例；沒到一爆是 0"""
        fc = self.events.get("fc")
        return 0.0 if fc is None else (self.total - fc) / self.total * 100

    def bt_at(self, t):
        """t 秒時的豆溫（曲線內插）"""
        return _interp(self.curve, t, 1)

    def et_at(self, t):
        return _interp(self.curve, t, 2)

    def ror_at(self, t, span=30.0):
        """升溫速率（°C／分）：前後 span 秒的豆溫差"""
        a, b = max(0.0, t - span / 2), min(self.total, t + span / 2)
        if b - a < 1:
            return 0.0
        return (self.bt_at(b) - self.bt_at(a)) / (b - a) * 60

    def roasted_g(self):
        return round(self.params["green"] * (1 - LOSS[self.level]))

    def bonus(self):
        """這包豆子的甜感加成（取代產地本身的 sweet_bonus）：產地的加成 × 適不適合 ＋ 烘得好不好（75 分持平，滿分約 +0.5）"""
        return green_sweet(self.origin) * suit(self.origin, self.level) + (self.score - 75) / 50

    def flavor(self):
        """風味描述：產地適合這個烘焙度就是產地的風味，不然是烘焙度的風味；有缺點時換成缺點的味道"""
        if "raw" in self.faults or "under" in self.faults:
            return "青草味、生澀"
        if "scorch" in self.faults:
            return "焦苦、表面有焦斑"
        if "baked" in self.faults:
            return "平淡、像烤麵包"
        if suit(self.origin, self.level) < 0.99:
            return LEVEL_FLAVOR[self.level]
        return beans.LOTS[self.origin]["flavor"] if is_lot(self.origin) else beans.bag_flavor({"origin": self.origin})


def _interp(curve, t, idx):
    if not curve:
        return 0.0
    if t <= curve[0][0]:
        return curve[0][idx]
    if t >= curve[-1][0]:
        return curve[-1][idx]
    i = min(len(curve) - 1, max(1, int(t / CURVE_DT) + 1))
    while i < len(curve) - 1 and curve[i][0] < t:
        i += 1
    while i > 1 and curve[i - 1][0] > t:
        i -= 1
    (t0, *a), (t1, *b) = curve[i - 1], curve[i]
    k = (t - t0) / max(1e-6, t1 - t0)
    return a[idx - 1] + (b[idx - 1] - a[idx - 1]) * k


def simulate(params, seed=0):
    """一批的烘焙：params＝{origin, level, heat, charge, green}；回傳 RoastResult。
    同樣的 params 與 seed 一定得到同樣的結果（設定檔只存參數，載入時重算）"""
    rnd = random.Random(seed)
    level = params["level"] if params["level"] in LEVELS else "中焙"
    heat = clamp(float(params["heat"]), *HEAT_RANGE)
    charge = clamp(float(params["charge"]), *CHARGE_RANGE)
    green = float(params.get("green", GREEN_G))
    mass = green / GREEN_G                         # 批量越大越慢（目前固定一批）
    moist = 1.0 + rnd.uniform(-0.04, 0.04)          # 生豆含水率的個體差異
    drop_bt = DROP_BT[level]
    bt, et = 25.0, charge                           # 豆溫、環境溫度
    t = 0.0
    curve = [(0.0, charge * 0.98, et)]              # 探針一開始量到的是熱空氣：入豆瞬間顯示接近入豆溫
    events = {"tp": None, "yellow": None, "fc": None, "sc": None, "drop": None}
    probe = charge * 0.98
    tp_bt = None
    fc_heat = heat
    falling = True
    min_ror_after_fc, max_ror_after_dip = 99.0, 0.0
    last_bt = bt
    dip_seen = False
    while True:
        h = fc_heat if events["fc"] is not None else heat
        # 滾筒：往火力決定的平衡溫度靠近，同時被冷的豆子吸走熱（入豆後先掉下來）
        et_eq = ET_BASE + ET_PER_HEAT * h
        et += ((et_eq - et) / ET_TAU - DRUM_PULL / mass * (et - bt)) * SIM_DT
        # 豆子：被滾筒加熱；轉黃前水分多、吸熱慢；一爆時吸熱（水氣排出）升溫變慢，之後放熱稍微回來
        k_heat = BEAN_K / (mass * moist)
        if bt < YELLOW_BT:
            k_heat *= 0.92
        gain = k_heat * (et - bt)
        if events["fc"] is not None:
            since = t - events["fc"]
            gain -= FC_ENDO * math.exp(-since / 40.0)                # 一爆：吸熱
            gain += 0.01 * clamp(since / 120.0, 0, 1)                # 之後放熱反應
        bt += gain * SIM_DT
        # 探針：入豆後從熱空氣的溫度慢慢降到豆溫
        probe += (bt - probe) * min(1.0, SIM_DT / PROBE_TAU)
        t += SIM_DT
        if falling and probe > last_bt and t > 20:
            falling = False
            events["tp"] = t
            tp_bt = probe
        last_bt = probe
        if events["yellow"] is None and probe >= YELLOW_BT and not falling:
            events["yellow"] = t
        if events["fc"] is None and probe >= FC_BT and not falling:
            events["fc"] = t
            fc_heat = max(1.0, heat - 1.0)                           # 一爆後咖啡師把火關小一階
        if events["sc"] is None and probe >= SC_BT:
            events["sc"] = t
        if events["fc"] is not None:
            ror = (probe - curve[-1][1]) / max(1e-6, t - curve[-1][0]) * 60 if t - curve[-1][0] >= CURVE_DT else None
            if ror is not None:
                min_ror_after_fc = min(min_ror_after_fc, ror)
                if ror < 4.0:
                    dip_seen = True
                elif dip_seen:
                    max_ror_after_dip = max(max_ror_after_dip, ror)
        if t - curve[-1][0] >= CURVE_DT - 1e-9:
            curve.append((round(t, 3), probe, et))
        if (probe >= drop_bt and not falling) or t >= MAX_T:
            events["drop"] = t
            if curve[-1][0] < t:
                curve.append((round(t, 3), probe, et))
            break
    # 評分
    faults = []
    score = 100.0
    total = events["drop"]
    if events["fc"] is None:
        faults.append("raw")
        score -= 45
    else:
        lo, hi = DTR_BAND[level]
        dtr = (total - events["fc"]) / total * 100
        if dtr < lo:
            score -= (lo - dtr) * 4.0
        elif dtr > hi:
            score -= (dtr - hi) * 3.0
    if total < TIME_BAND[0]:
        faults.append("under")
        score -= (TIME_BAND[0] - total) / 60 * 9
    elif total > TIME_BAND[1]:
        faults.append("baked")
        score -= (total - TIME_BAND[1]) / 60 * 7
    scorch = clamp((charge - 212) / 18, 0, 1) * clamp((heat - 3.0) / 2.0, 0, 1)
    if scorch > 0.15:
        faults.append("scorch")
        score -= scorch * 22
    if events["fc"] is not None and min_ror_after_fc < 2.0:
        faults.append("crash")                       # 一爆後升溫崩掉（之後又衝上來＝flick）：味道空洞
        score -= 6 + (4 if max_ror_after_dip > 8 else 0)
    score += rnd.uniform(-1.5, 1.5)
    return RoastResult(curve, events, tp_bt, clamp(score, 15, 100), faults, level, params["origin"], dict(params))


def comment(res):
    """評語（狀態列、通知）"""
    f = res.faults
    if "raw" in f:
        return T("火太小，沒到一爆就下豆了：烘不熟")
    if "scorch" in f:
        return T("入豆溫太高、火太大，豆子表面焦了")
    if "under" in f:
        return T("烘得太快，外熟內生")
    if "baked" in f:
        return T("烘太久，味道平淡")
    if "crash" in f:
        return T("一爆後升溫掉太快，味道空洞")
    lo, hi = DTR_BAND[res.level]
    if res.dtr < lo:
        return T("發展時間不夠，偏酸生澀")
    if res.dtr > hi:
        return T("發展太久，香氣變悶")
    return T("曲線漂亮，發展剛好")


def barista_params(origin, level=None, skill=1.0, rnd=random):
    """咖啡師這一批的設定：產地建議的烘焙度、對應的火力與入豆溫，加上一點手感誤差"""
    level = level or suggested_level(origin)
    heat, charge = BARISTA[level]
    return {"origin": origin, "level": level, "heat": round(clamp(heat + rnd.gauss(0, 0.25 * skill), *HEAT_RANGE) * 2) / 2,
            "charge": round(clamp(charge + rnd.gauss(0, 4 * skill), *CHARGE_RANGE)), "green": GREEN_G}


def default_params():
    return {"origin": "colombia", "level": "中焙", "heat": 3.0, "charge": 200.0, "green": GREEN_G}


def valid_params(p):
    try:
        return (isinstance(p, dict) and valid_green(p["origin"]) and p["level"] in LEVELS
                and HEAT_RANGE[0] <= float(p["heat"]) <= HEAT_RANGE[1]
                and CHARGE_RANGE[0] <= float(p["charge"]) <= CHARGE_RANGE[1])
    except (KeyError, TypeError, ValueError):
        return False


# ───────────── 一批的時間軸（背景批次） ─────────────
# phase：load（咖啡師舀豆、倒進豆斗，要在場）→ charge（入豆）→ roast（烘，快轉）→ drop（下豆）→ cool（冷卻）→ bag（裝袋）→ done
PHASES = ("load", "charge", "roast", "drop", "cool", "bag", "done")


class Batch:
    """一批烘豆：params、seed、目前的 phase、這個 phase 過了幾秒（畫面秒數）、烘到第幾秒（烘焙秒數）"""

    def __init__(self, params, seed=None, phase="load", pt=0.0, rt=0.0, auto=False):
        self.params = dict(params)
        self.seed = seed if seed is not None else random.randrange(1 << 30)
        self.res = simulate(self.params, self.seed)
        self.phase = phase
        self.pt = pt                    # 這個 phase 已經過了幾秒（畫面秒數）
        self.rt = rt                    # 烘焙秒數（roast 階段推進；之後停在下豆時間）
        self.auto = auto                # 營業中咖啡師自己烘的（紀錄用）
        self.events = []                # 給 desk 的事件：sound／toast（每格取走）

    def to_cfg(self):
        return {"params": self.params, "seed": self.seed, "phase": self.phase, "pt": round(self.pt, 2),
                "rt": round(self.rt, 2), "auto": self.auto}

    @classmethod
    def from_cfg(cls, d):
        try:
            if not valid_params(d["params"]) or d["phase"] not in PHASES or d["phase"] == "done":
                return None
            phase = d["phase"]
            if phase == "load":                          # 裝豆到一半關掉程式：重新來（生豆已經扣了，直接入豆）
                phase = "charge"
            return cls(d["params"], int(d["seed"]), phase, float(d["pt"]) if phase != "charge" else 0.0,
                       float(d["rt"]), bool(d.get("auto")))
        except (KeyError, TypeError, ValueError):
            return None

    @property
    def done(self):
        return self.phase == "done"

    def attended(self):
        """這個階段要咖啡師在場（busy）：只有裝生豆"""
        return self.phase == "load"

    def roasting(self):
        """滾筒裡有豆子（入豆到下豆）"""
        return self.phase in ("charge", "roast") or (self.phase == "drop" and self.pt < DROP_T * 0.6)

    def update(self, sdt):
        """推進畫面時間 sdt 秒"""
        if self.phase == "done":
            return
        self.pt += sdt
        ev = self.events
        if self.phase == "load":
            if self.pt >= LOAD_T:
                self._next("charge")
                ev.append("charge")
        elif self.phase == "charge":
            self.rt = min(self.res.total, self.rt + sdt * ROAST_K)   # 入豆的同時已經開始算時間
            if self.pt >= CHARGE_T:
                self._next("roast")
        elif self.phase == "roast":
            before = self.rt
            self.rt = min(self.res.total, self.rt + sdt * ROAST_K)
            e = self.res.events
            for key in ("tp", "yellow", "fc", "sc"):
                if e[key] is not None and before < e[key] <= self.rt:
                    ev.append(key)
            if self.rt >= self.res.total:
                self._next("drop")
                ev.append("drop")
        elif self.phase == "drop":
            if self.pt >= DROP_T:
                self._next("cool")
        elif self.phase == "cool":
            if self.pt >= COOL_T:
                self._next("bag")
                ev.append("bag")
        elif self.phase == "bag":
            if self.pt >= BAG_T:
                self._next("done")
                ev.append("done")

    def _next(self, phase):
        self.phase, self.pt = phase, 0.0

    def bean_temp(self):
        """畫面上豆子的溫度（決定顏色）：入豆前是常溫；冷卻時顏色不變"""
        if self.phase == "load":
            return 25.0
        if self.phase in ("charge", "roast"):
            return max(25.0, _bean_true(self.res, self.rt))
        return self.res.bt_at(self.res.total)

    def crack(self):
        """(一爆強度, 二爆強度) 0–1：一爆開始後約 90 秒最密，二爆接著來（烘焙秒數）"""
        if self.phase not in ("roast", "drop"):
            return 0.0, 0.0
        e, t = self.res.events, self.rt
        one = two = 0.0
        if e["fc"] is not None and t >= e["fc"]:
            s = t - e["fc"]
            one = clamp(s / 15, 0, 1) * clamp(1 - (s - 70) / 50, 0, 1)
        if e["sc"] is not None and t >= e["sc"]:
            two = clamp((t - e["sc"]) / 12, 0, 1)
        if self.phase == "drop":
            one, two = one * (1 - self.pt / DROP_T), two * (1 - self.pt / DROP_T)
        return one, two

    def smoke(self):
        """煙囪的煙 0–1：轉黃後開始，一爆後變多，二爆很濃"""
        if self.phase not in ("roast", "drop", "cool"):
            return 0.0
        bt = self.res.bt_at(self.rt)
        k = clamp((bt - 140) / 60, 0, 0.45) + clamp((bt - FC_BT) / 20, 0, 0.3) + clamp((bt - SC_BT) / 6, 0, 0.35)
        if self.phase == "cool":
            k *= clamp(1 - self.pt / 4, 0, 1)
        return clamp(k, 0, 1)

    def clock(self):
        t = self.rt
        return "{:d}:{:02d}".format(int(t) // 60, int(t) % 60)

    def remaining(self):
        """還要幾秒（畫面秒數）才烘好裝袋"""
        left = {"load": LOAD_T + CHARGE_T, "charge": CHARGE_T, "roast": 0.0, "drop": DROP_T, "cool": COOL_T, "bag": BAG_T}
        rest = 0.0
        order = PHASES.index(self.phase)
        for ph in PHASES[order:-1]:
            if ph == self.phase:
                if ph == "roast":
                    rest += (self.res.total - self.rt) / ROAST_K
                else:
                    rest += max(0.0, left[ph] - self.pt)
            elif ph == "roast":
                rest += self.res.total / ROAST_K
            else:
                rest += left[ph]
        return rest


def _bean_true(res, t):
    """豆子本身的溫度（顏色用）：探針一開始量到熱空氣，豆子其實是從常溫開始熱"""
    bt = res.bt_at(t)
    if res.events["tp"] is not None and t < res.events["tp"]:
        k = t / res.events["tp"]
        return 25.0 + (res.tp_bt - 25.0) * k
    return bt


# 豆色：豆溫 → 顏色（生豆的淡綠 → 轉黃 → 肉桂色 → 淺褐 → 中褐 → 深褐 → 近黑）
BEAN_RAMP = ((25, "#9aa36a"), (120, "#a9a466"), (150, "#cdb36a"), (172, "#b98a4e"), (190, "#94603a"),
             (200, "#7d4f2e"), (210, "#654024"), (218, "#4f311c"), (226, "#3a2414"), (235, "#2a1a10"))


def bean_color(temp):
    """豆溫對應的豆色（#rrggbb）"""
    pts = BEAN_RAMP
    if temp <= pts[0][0]:
        return pts[0][1]
    for (t0, c0), (t1, c1) in zip(pts, pts[1:]):
        if temp <= t1:
            k = (temp - t0) / (t1 - t0)
            a = [int(c0[i:i + 2], 16) for i in (1, 3, 5)]
            b = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
            return "#" + "".join(f"{round(x + (y - x) * k):02x}" for x, y in zip(a, b))
    return pts[-1][1]


def new_bag(res, day):
    """烘好的這批裝成一包：烘焙日是今天（要養幾天）；roast 寫在包裡（不看產地）；bonus 取代產地的甜感加成"""
    g = float(res.roasted_g())
    bag = {"origin": base_origin(res.origin), "roasted": day.isoformat(), "left": g, "size": g, "roast": res.level,
           "home": True, "q": round(res.score), "bonus": round(res.bonus(), 3), "flavor": res.flavor()}
    if is_lot(res.origin):
        bag["lot"] = res.origin                  # 限量生豆：名稱、售價倍率看批次（beans.lot_of）
    return bag
