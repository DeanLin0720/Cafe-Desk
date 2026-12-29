"""天氣與營業時段（A1、A2）：每天的天氣用日期當種子隨機（依季節），一天分上午、下午兩段，下午可能變天；
營業時段跟著真實時鐘（早上通勤、午餐、午後、傍晚、深夜）。

兩者都只小幅影響營業：來客間隔、外帶比例、冷熱飲與非咖啡飲品的比例、甜點加購、內用坐多久。
各時段的來客倍率平均起來約等於 1，雨天少一點客人但坐比較久，晴天多一點——一天的總收入大致不變。
測試／截圖可以用環境變數 CAFE_DESK_HOUR（0–23）固定時間、CAFE_DESK_WEATHER 固定天氣。
"""
import functools
import os
import random
import time

from cafe_desk import festivals

# 天氣種類：名稱、短說明（右鍵選單與換天氣的提示）
KINDS = {
    "sunny": ("晴天", "客人多一點，冰飲比較好賣"),
    "cloudy": ("多雲", "跟平常一樣"),
    "rain": ("雨天", "客人少一點，內用的人多、坐比較久，熱飲比較好賣"),
    "storm": ("雷陣雨", "客人少，躲雨的人多半內用、坐很久"),
    "cold": ("寒流", "熱飲大賣，冰飲很少人點"),
    "heat": ("熱浪", "冰飲大賣，外帶多"),
}

# 各季節上午的天氣權重
SEASON_W = {
    "spring": {"sunny": 3, "cloudy": 3, "rain": 3, "storm": 0, "cold": 0.6, "heat": 0},
    "summer": {"sunny": 4, "cloudy": 2, "rain": 1.5, "storm": 0, "cold": 0, "heat": 2},
    "autumn": {"sunny": 4, "cloudy": 3, "rain": 1.5, "storm": 0, "cold": 0.4, "heat": 0.4},
    "winter": {"sunny": 2.5, "cloudy": 3.5, "rain": 2, "storm": 0, "cold": 2.5, "heat": 0},
}
PLUM_RAIN = {5: 1.8, 6: 2.0}       # 梅雨季：雨的權重再乘上去
AFTERNOON = 13                     # 幾點開始算下午（下午可能變天）
CHANGE_P = 0.3                     # 下午變天的機率
STORM_P = 0.45                     # 夏天晴天／熱浪的下午，變天時變成雷陣雨的機率

# 營業時段：(開始小時, key, 名稱)；從早上 7 點起算，21 點後到隔天 7 點是深夜
PARTS = ((7, "morning", "早上通勤"), (11, "lunch", "午餐時段"), (14, "afternoon", "午後"),
         (17, "evening", "傍晚"), (21, "night", "深夜"))
PART_NAMES = {k: n for _h, k, n in PARTS}
PART_DESC = {"morning": "趕上班的客人多，外帶、黑咖啡多", "lunch": "客人多一點", "afternoon": "內用、加購甜點的人多",
             "evening": "客人少一點，不含咖啡的飲品多", "night": "客人少，多半點不含咖啡的飲品"}

# 營業影響（都是小幅的）
PART_GAP = {"morning": 0.8, "lunch": 0.92, "afternoon": 1.05, "evening": 1.1, "night": 1.2}     # 來客間隔倍率（小＝客人多）
WEATHER_GAP = {"sunny": 0.94, "cloudy": 1.0, "rain": 1.12, "storm": 1.22, "cold": 1.05, "heat": 1.0}
PART_TO_GO = {"morning": 0.25, "lunch": 0.05, "afternoon": -0.12, "evening": 0.0, "night": -0.05}   # 外帶機率加減
WEATHER_TO_GO = {"sunny": 0.0, "cloudy": 0.0, "rain": -0.15, "storm": -0.25, "cold": -0.05, "heat": 0.08}
WEATHER_SIT = {"rain": 1.35, "storm": 1.6, "cold": 1.1}                 # 內用坐多久的倍率
PART_DESSERT = {"morning": -0.03, "afternoon": 0.08, "night": -0.03}   # 加購甜點機率加減
BLACK_K = 1.5                       # 早上通勤：黑咖啡（濃縮、美式）多
NOSHOT_K = {"evening": 1.5, "night": 1.8}                              # 傍晚、深夜：不含咖啡的飲品多
HOT_K = {"rain": 1.2, "storm": 1.2, "cold": 1.6, "heat": 0.75}
ICED_K = {"sunny": 1.15, "cold": 0.55, "heat": 1.8, "rain": 0.85, "storm": 0.85}


def hour():
    s = os.environ.get("CAFE_DESK_HOUR")
    if s:
        try:
            return int(s) % 24
        except ValueError:
            pass
    return time.localtime().tm_hour


def daypart(h=None):
    h = hour() if h is None else h
    key = "night"
    for start, k, _n in PARTS:
        if h >= start:
            key = k
    return key


def _season_w(d):
    w = dict(SEASON_W[festivals.season(d)])
    w["rain"] *= PLUM_RAIN.get(d.month, 1.0)
    return w


def day_weather(d=None):
    """(上午, 下午) 的天氣：同一天每次算都一樣"""
    return _day_weather(d or festivals.today())


@functools.lru_cache(maxsize=16)
def _day_weather(d):
    rnd = random.Random("weather-%s" % d.isoformat())
    w = _season_w(d)
    keys = [k for k in w if w[k] > 0]
    am = rnd.choices(keys, weights=[w[k] for k in keys])[0]
    pm = am
    if rnd.random() < CHANGE_P:
        if festivals.season(d) == "summer" and am in ("sunny", "heat") and rnd.random() < STORM_P:
            pm = "storm"                                     # 夏天午後雷陣雨
        else:
            nxt = {"sunny": ("cloudy",), "cloudy": ("sunny", "rain"), "rain": ("cloudy",), "cold": ("cloudy", "sunny"),
                   "heat": ("sunny",), "storm": ("rain",)}[am]
            pm = rnd.choice(nxt)
    return am, pm


def current(d=None, h=None):
    """現在的天氣 key"""
    s = os.environ.get("CAFE_DESK_WEATHER")
    if s in KINDS:
        return s
    am, pm = day_weather(d)
    h = hour() if h is None else h
    return pm if h >= AFTERNOON else am


def name(kind):
    return KINDS[kind][0]


def wet(kind):
    return kind in ("rain", "storm")


# ───────────── 營業影響 ─────────────
def arrival_k(kind=None, part=None):
    kind = kind or current()
    part = part or daypart()
    return PART_GAP[part] * WEATHER_GAP[kind]


def to_go_p(base, kind=None, part=None):
    kind = kind or current()
    part = part or daypart()
    return min(0.95, max(0.03, base + PART_TO_GO[part] + WEATHER_TO_GO[kind]))


def sit_k(kind=None):
    return WEATHER_SIT.get(kind or current(), 1.0)


def dessert_delta(part=None):
    return PART_DESSERT.get(part or daypart(), 0.0)


def drink_k(spec, kind=None, part=None):
    """這種飲品的點單權重倍率"""
    kind = kind or current()
    part = part or daypart()
    k = HOT_K.get(kind, 1.0) if spec["hot"] else ICED_K.get(kind, 1.0)
    if part == "morning" and spec["base"] in ("espresso", "americano") and not spec.get("noshot"):
        k *= BLACK_K
    if spec.get("noshot"):
        k *= NOSHOT_K.get(part, 1.0)
    return k


def adjust(weights, drinks, kind=None, part=None):
    return {k: w * drink_k(drinks[k], kind, part) for k, w in weights.items()}
