"""豆子管理：產地、烘焙度、風味，一包豆子的烘焙日與剩餘克數

養豆天數＝今天（真實日期）－烘焙日，每天自動增加；豆倉存量＝這包剩下的克數。
豆子用完要「開新包」（右鍵「豆子」）：每一包都要先在商店買（庫存記在紀錄資料庫），自動模式與營業中的咖啡師會從庫存自己開。
"""
import datetime
import random

from .festivals import today

# key：(產地名稱, 烘焙度, 風味, 甜感加成)
ORIGINS = {
    "yirgacheffe": ("衣索比亞 耶加雪菲", "淺焙", "茉莉花香、柑橘", 0.4),
    "kenya": ("肯亞 AA", "淺焙", "黑醋栗、明亮果酸", 0.1),
    "colombia": ("哥倫比亞 薇拉", "中焙", "焦糖、紅莓", 0.3),
    "guatemala": ("瓜地馬拉 安提瓜", "中焙", "可可、香料", 0.2),
    "house": ("桌上綜合配方", "中焙", "堅果、牛奶巧克力", 0.25),
    "brazil": ("巴西 喜拉朵", "深焙", "堅果、黑巧克力", 0.15),
    "sumatra": ("印尼 曼特寧", "深焙", "草本、黑糖、厚實", 0.0),
}
REGULAR = tuple(ORIGINS)                     # 一般豆：隨機開、自動模式與營業中自己開的都是這些
# 精品豆：要花營業額買（紀錄視窗「商店」），甜感加成高；營業中用這包做的飲品價格 ×PREMIUM_PRICE_K
# key：(產地名稱, 烘焙度, 風味, 甜感加成, 一包的價格)
PREMIUM = {
    "geisha": ("巴拿馬 藝妓", "淺焙", "茉莉、佛手柑、蜂蜜", 0.7, 900),
    "bluemountain": ("牙買加 藍山", "中焙", "堅果、柔順、低酸", 0.55, 700),
    "kona": ("夏威夷 可娜", "中焙", "奶油、熱帶水果、紅糖", 0.6, 800),
}
# 一般豆一包（BAG_G）的價格：全部都要買（商店），一包約 14 杯，成本約營業額的一成；淺焙、水洗的比較貴
REGULAR_PRICE = {"yirgacheffe": 260, "kenya": 240, "colombia": 180, "guatemala": 170, "house": 120, "brazil": 150,
                 "sumatra": 160}
PREMIUM_PRICE_K = 1.4                        # 一包約 14 杯：藍山大約打平、藝妓小虧，享受為主

# 限量生豆（每週精選批次）：只賣生豆、要用烘豆台烘；每週依日期輪替 roast.LOTS_PER_WEEK 款，每款每週限購 limit 批。
# 給後期花錢用：一批的價錢遠高於營業中多賺的（price_k），享受與收集為主。bag["origin"] 是 base（畫面、隨機開包用），bag["lot"] 是這個 key
# key：dict(name 名稱, short 麻布袋牌子上的短名, base 對應的產地, level 建議烘焙度, flavor 風味, sweet 甜感加成, price 一批, limit 每週限購, price_k 售價倍率)
LOTS = {
    "lot.gesha_comp": dict(name="巴拿馬 藝妓 競賽批次", short="藝妓競賽", base="geisha", level="淺焙",
                           flavor="茉莉、水蜜桃、伯爵茶", sweet=1.1, price=12000, limit=1, price_k=2.0),
    "lot.gesha_natural": dict(name="巴拿馬 藝妓 日曬", short="藝妓日曬", base="geisha", level="淺焙",
                              flavor="荔枝、玫瑰、蜂蜜", sweet=1.0, price=9500, limit=1, price_k=2.0),
    "lot.guji_natural": dict(name="衣索比亞 古吉 日曬", short="古吉日曬", base="yirgacheffe", level="淺焙",
                             flavor="草莓、藍莓、紅酒", sweet=0.85, price=3800, limit=3, price_k=1.7),
    "lot.kenya_peaberry": dict(name="肯亞 圓豆 微批次", short="肯亞圓豆", base="kenya", level="淺焙",
                               flavor="黑醋栗、葡萄柚、番茄葉", sweet=0.8, price=3200, limit=3, price_k=1.6),
    "lot.rwanda_washed": dict(name="盧安達 波旁 水洗", short="盧安達", base="kenya", level="淺焙",
                              flavor="紅蘋果、紅茶、蔗糖", sweet=0.8, price=3000, limit=3, price_k=1.6),
    "lot.colombia_anaerobic": dict(name="哥倫比亞 厭氧發酵", short="厭氧發酵", base="colombia", level="中焙",
                                   flavor="肉桂、熱帶水果、蘭姆酒", sweet=0.95, price=5200, limit=2, price_k=1.8),
    "lot.costarica_honey": dict(name="哥斯大黎加 黑蜜處理", short="黑蜜處理", base="guatemala", level="中焙",
                                flavor="黑糖、蜜李、可可", sweet=0.85, price=4200, limit=2, price_k=1.7),
    "lot.yemen_natural": dict(name="葉門 摩卡 日曬", short="葉門摩卡", base="guatemala", level="中焙",
                              flavor="酒香、乾果、香料", sweet=0.9, price=6800, limit=2, price_k=1.8),
    "lot.bluemountain_no1": dict(name="牙買加 藍山 一號", short="藍山一號", base="bluemountain", level="中焙",
                                 flavor="堅果、奶油、絲滑", sweet=0.9, price=7500, limit=2, price_k=1.9),
    "lot.kona_extra": dict(name="夏威夷 可娜 特級", short="可娜特級", base="kona", level="中焙",
                           flavor="夏威夷果、鳳梨、紅糖", sweet=0.95, price=8000, limit=2, price_k=1.9),
    "lot.brazil_yellow": dict(name="巴西 黃波旁 半日曬", short="黃波旁", base="brazil", level="中焙",
                              flavor="榛果、焦糖、牛奶巧克力", sweet=0.7, price=2400, limit=3, price_k=1.6),
    "lot.sumatra_aged": dict(name="印尼 陳年曼特寧", short="陳年曼特寧", base="sumatra", level="深焙",
                             flavor="雪松、黑糖、菸草", sweet=0.7, price=2600, limit=3, price_k=1.6),
}
ORIGINS.update({k: v[:4] for k, v in PREMIUM.items()})
BAG_G = 250.0
MIN_LEFT = 21.0                              # 開過的豆子剩下不到這麼多（不夠做一杯）就不留


def price_of(origin):
    """一包豆子的價格（一般豆 REGULAR_PRICE、精品豆 PREMIUM）"""
    return PREMIUM[origin][4] if origin in PREMIUM else REGULAR_PRICE[origin]


def new_bag(origin=None, rnd=random):
    """開一包新豆子：烘焙日在 2–9 天前（剛買回來的新鮮豆）"""
    origin = origin if origin in ORIGINS else rnd.choice(REGULAR)
    roasted = today() - datetime.timedelta(days=rnd.randint(2, 9))
    return {"origin": origin, "roasted": roasted.isoformat(), "left": BAG_G, "size": BAG_G}


def valid_bag(bag):
    try:
        datetime.date.fromisoformat(bag["roasted"])
        return bag["origin"] in ORIGINS and float(bag["left"]) >= 0
    except Exception:
        return False


def bag_age(bag):
    """烘焙後第幾天（至少 1）"""
    roasted = datetime.date.fromisoformat(bag["roasted"])
    return max(1, (today() - roasted).days)


def bag_roast(bag):
    """這包的烘焙度：自家烘焙的寫在包裡（同一個產地可以烘成淺中深），買來的看產地"""
    r = bag.get("roast")
    return r if r in ("淺焙", "中焙", "深焙") else ORIGINS[bag["origin"]][1]


def lot_of(bag):
    """這包是哪一款限量生豆烘的（LOTS 的 key）；不是就回傳 None"""
    k = bag.get("lot") if isinstance(bag, dict) else None
    return k if k in LOTS else None


def bag_name(bag):
    lot = lot_of(bag)
    return LOTS[lot]["name"] if lot else ORIGINS[bag["origin"]][0]


def price_k(bag):
    """營業中用這包做的飲品售價倍率：限量生豆烘的看批次、精品豆 PREMIUM_PRICE_K、其他 1"""
    lot = lot_of(bag)
    if lot:
        return LOTS[lot]["price_k"]
    return PREMIUM_PRICE_K if is_premium(bag) else 1.0


def bag_flavor(bag):
    return bag.get("flavor") or ORIGINS[bag["origin"]][2]


def is_home(bag):
    """自家烘焙的豆子（烘豆台烘的；roast.new_bag）"""
    return bool(isinstance(bag, dict) and bag.get("home"))


def bag_bonus(bag):
    """這包在產地本身的甜感加成之外再加減多少（Params.bonus）：自家烘焙的包裡記著整包的加成，買來的是 0"""
    if is_home(bag):
        try:
            return float(bag.get("bonus", 0.0)) - sweet_bonus(bag["origin"])
        except (TypeError, ValueError):
            return 0.0
    return 0.0


def is_premium(bag_or_origin):
    origin = bag_or_origin.get("origin") if isinstance(bag_or_origin, dict) else bag_or_origin
    return origin in PREMIUM


def sweet_bonus(origin):
    o = ORIGINS.get(origin)
    return o[3] if o else 0.0
