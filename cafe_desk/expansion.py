"""擴店：在商店「擴店」分頁一級一級買（要照順序），每一級座位區畫面多一區、多幾個座位，再加一項小加成。

給後期花錢用：加成刻意做小（每級營業額大約多 1–3%），主要是看得到店變大。座位區畫面在 render/seating.py。
購買記在 stats 的 purchase 事件（品項 key 跟其他商店品項一樣放在 stats.data["owned"]）。
"""

# key：dict(name 名稱, desc 說明, price 價格, level 店鋪等級, seats 多幾個座位, perk 加成種類, amount 加成)
# perk：patience 客人耐心倍率＋amount、tip 小費倍率＋amount、dessert 加購甜點機率＋amount
TIERS = {
    "exp_window": dict(name="窗邊吧台座", desc="沿著大窗加一排高腳吧台椅，一個人來的客人最喜歡坐這裡看街景。",
                       price=45000, level=5, seats=4, perk="patience", amount=0.04),
    "exp_terrace": dict(name="轉角窗景座", desc="右邊牆也開一扇大窗，窗下再加一排高腳吧台椅，看得到另一頭的街景。",
                        price=90000, level=7, seats=4, perk="tip", amount=0.03),
    "exp_sofa": dict(name="沙發卡座", desc="靠牆加一整排沙發卡座與小圓桌，坐起來比椅子舒服，最適合聊天。",
                     price=160000, level=9, seats=6, perk="dessert", amount=0.04),
    "exp_library": dict(name="書牆長桌", desc="整面牆換成書櫃，前面一張大長桌配閱讀燈，客人一坐就是一下午。",
                        price=240000, level=10, seats=4, perk="patience", amount=0.04),
}
ORDER = tuple(TIERS)
PERK_NAMES = {"patience": "客人耐心 +{p:.0f}%", "tip": "小費 +{p:.0f}%", "dessert": "加購甜點機率 +{p:.0f}%"}


def owned(have):
    """已經買了的擴店（照順序；have 是 stats.data["owned"]）"""
    return [k for k in ORDER if k in have]


def next_tier(have):
    """下一級可以買哪一個（全部買完是 None）"""
    for k in ORDER:
        if k not in have:
            return k
    return None


def extra_seats(have):
    return sum(TIERS[k]["seats"] for k in owned(have))


def perk(have, kind):
    """這種加成加總多少（0.04＝4%）"""
    return sum(TIERS[k]["amount"] for k in owned(have) if TIERS[k]["perk"] == kind)


def perk_text(key):
    t = TIERS[key]
    return PERK_NAMES[t["perk"]], t["amount"] * 100
