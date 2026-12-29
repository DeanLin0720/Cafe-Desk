"""烘豆台：烘焙模型、一批烘到裝袋、生豆庫存、成就、營業中咖啡師自動烘"""
import random

from cafe_desk import roast, beans, stats


def _earn(st, amount):
    st.record({"drink": "latte", "title": "拿鐵", "score": 90, "comment": "", "order": True, "price": amount,
               "tip": 0}, [])


def _own(desk, monkeypatch, greens=("colombia",)):
    monkeypatch.setattr(roast, "ROASTER_LEVEL", 1)
    _earn(desk.stats, 60000)
    assert desk.buy_roaster()
    for k in greens:
        assert desk.buy_green(k)


def _run_batch(desk, limit=20000):
    n = 0
    while desk.roast_batch is not None:
        desk.step(0.05, 0.5)
        n += 1
        if n % 200 == 0:
            desk.host.grab()
        assert n < limit, "這批一直沒烘完"
    desk.host.grab()


def test_model_deterministic_and_levels():
    for level in roast.LEVELS:
        p = dict(roast.default_params(), level=level)
        p["heat"], p["charge"] = roast.BARISTA[level]
        a, b = roast.simulate(p, 3), roast.simulate(p, 3)
        assert a.score == b.score and a.total == b.total
        assert a.events["fc"] is not None, "一爆一定要到"
        assert roast.TIME_BAND[0] - 60 <= a.total <= roast.TIME_BAND[1] + 90
        assert a.score >= 70, (level, a.score, a.faults)
    deep = roast.simulate(dict(roast.default_params(), level="深焙", heat=4.0, charge=195.0), 1)
    assert deep.events["sc"] is not None, "深焙會到二爆"


def test_bad_roast_scores_low():
    weak = roast.simulate(dict(roast.default_params(), heat=1.0, charge=170.0), 1)
    hot = roast.simulate(dict(roast.default_params(), heat=5.0, charge=230.0), 1)
    good = roast.simulate(roast.default_params(), 1)
    assert weak.score < good.score and hot.score < good.score
    assert weak.faults or hot.faults


def test_batch_cfg_roundtrip():
    b = roast.Batch(roast.default_params(), 5)
    for _ in range(40):
        b.update(0.5)
    c = roast.Batch.from_cfg(b.to_cfg())
    assert c.phase == b.phase and abs(c.rt - b.rt) < 1e-6


def test_roast_needs_roaster_and_green(desk, monkeypatch):
    assert not desk.roaster_owned()
    assert not desk.buy_roaster(), "店鋪等級不夠"
    _own(desk, monkeypatch, ())
    assert desk.roaster_owned() and not desk.buy_roaster()
    desk.set_roaster_view(True)
    assert desk.roaster_view
    desk.start_roast()
    assert desk.roast_batch is None, "沒有生豆不能烘"


def test_full_batch_makes_home_bag(desk, monkeypatch):
    _own(desk, monkeypatch)
    assert desk.green_stock("colombia") == 1
    desk.set_roaster_view(True)
    desk.fill_roast_menu()
    desk.start_roast()
    assert desk.roast_batch is not None and desk.green_stock("colombia") == 0
    _run_batch(desk)
    bags = desk.home_bags()
    assert len(bags) == 1 and beans.is_home(bags[0])
    bag = bags[0]
    assert bag["roast"] == "中焙" and bag["left"] < roast.GREEN_G
    assert len(desk.stats.data["roasts"]) == 1
    assert "roast_first" in desk.stats.data["achievements"]
    desk.save_config()
    desk.stats.load()
    assert desk.stats.data["green_stock"].get("colombia", 0) == 0 and len(desk.stats.data["roasts"]) == 1


def test_home_bag_bonus_affects_sweet(desk, monkeypatch):
    _own(desk, monkeypatch)
    desk.set_roaster_view(True)
    desk.start_roast()
    _run_batch(desk)
    desk.leave_roaster_view()
    bag = desk.home_bags()[0]
    assert desk.use_home_bag(bag)
    assert desk.bag is bag
    assert abs(desk.params.bonus - beans.bag_bonus(bag)) < 1e-9


def test_roast_achievements_signed(cfg_path):
    s = stats.Stats()
    _earn(s, 5000)
    assert s.record_green_buy("kenya", roast.green_price("kenya"))
    assert s.data["green_stock"]["kenya"] == 1
    assert s.record_green_use("kenya") and not s.record_green_use("kenya"), "沒有庫存不能再用"

    for lv in roast.LEVELS:
        s.record_roast("kenya", lv, 92)
    keys = set(s.data["achievements"])
    assert {"roast_first", "roast_90", "roast_trio"} <= keys
    s.load()
    assert len(s.data["roasts"]) == 3 and s.data["green_stock"].get("kenya", 0) == 0
    assert {"roast_first", "roast_90", "roast_trio"} <= set(s.data["achievements"])
    s.db.close()


def test_store_roast_tab(desk, monkeypatch):
    from cafe_desk.records import RecordsDialog
    monkeypatch.setattr(roast, "ROASTER_LEVEL", 1)
    _earn(desk.stats, 60000)
    dlg = RecordsDialog(desk, "roast")
    assert dlg.store_sub.currentIndex() == 6
    dlg.buy(desk.buy_roaster, None)
    assert desk.roaster_owned()
    dlg.buy(desk.buy_green, "kenya")
    assert desk.green_stock("kenya") == 1 and dlg.store_sub.currentIndex() == 6
    dlg.grab()
    dlg.close()


def test_business_auto_roast(desk, monkeypatch):
    _own(desk, monkeypatch, ("colombia", "colombia"))
    desk.auto_roast = True
    desk.roasted = []
    random.seed(3)
    desk.set_order_mode(True)
    desk.order_mode = True
    n = 0
    while desk.roast_batch is None and n < 4000:
        desk.step(0.05, 0.5)
        n += 1
    assert desk.roast_batch is not None, "營業中空檔咖啡師要自己去烘"
    desk.host.grab()


def test_auto_roast_keeps_buffer_through_rest(desk, monkeypatch):
    """剛烘好、還在養豆的兩包不會擋住下一批；到 AUTO_ROAST_BAGS 包才停"""
    from cafe_desk.festivals import today
    _own(desk, monkeypatch, ("kenya", "kenya"))
    desk.auto_roast = True
    fresh = dict(origin="colombia", roasted=today().isoformat(), left=250.0, size=250.0,
                 roast="中焙", home=True, q=90, bonus=0.5, flavor="")
    desk.roasted = [dict(fresh), dict(fresh)]
    desk.set_order_mode(True)
    desk.order_mode = True
    monkeypatch.setattr(desk, "busy", lambda: False)
    desk.queue = []
    desk.order = None
    desk.maybe_auto_roast()
    assert desk.roast_batch is not None, "兩包都在養豆：還要再烘"
    desk.roast_batch = None
    desk.roasted = [dict(fresh) for _ in range(roast.AUTO_ROAST_BAGS)]
    desk.maybe_auto_roast()
    assert desk.roast_batch is None, "夠多了就不烘"


def test_week_lots_cycle():
    import datetime
    seen = []
    start = datetime.date(2026, 11, 2)                     # 星期一
    per = len(beans.LOTS) // roast.LOTS_PER_WEEK
    cycle0 = (start - datetime.date(2024, 1, 1)).days // 7 // per * per
    first = datetime.date(2024, 1, 1) + datetime.timedelta(weeks=cycle0)
    for w in range(per):
        day = first + datetime.timedelta(weeks=w, days=3)
        lots = roast.week_lots(day)
        assert len(lots) == roast.LOTS_PER_WEEK and roast.week_lots(day) == lots
        seen += lots
    assert sorted(seen) == sorted(beans.LOTS), "一輪裡每一款剛好一次"


def test_lot_buy_limit_and_bag(desk, monkeypatch):
    from cafe_desk.festivals import today
    _own(desk, monkeypatch, ())
    _earn(desk.stats, 200000)
    lots = roast.week_lots(today())
    other = next(k for k in beans.LOTS if k not in lots)
    assert not desk.buy_green(other), "不是本週精選買不到"
    key = lots[0]
    limit = beans.LOTS[key]["limit"]
    for _ in range(limit):
        assert desk.buy_green(key)
    assert not desk.buy_green(key) and desk.lot_left(key) == 0, "每週限購"
    desk.stats.load()
    assert desk.lot_left(key) == 0 and desk.green_stock(key) == limit, "重新載入後限購照算"
    desk.roast_params["origin"] = key
    desk.roast_params["level"] = beans.LOTS[key]["level"]
    desk.set_roaster_view(True)
    desk.fill_roast_menu()
    desk.start_roast()
    _run_batch(desk)
    bag = desk.home_bags()[0]
    assert beans.lot_of(bag) == key and bag["origin"] == beans.LOTS[key]["base"]
    assert beans.bag_name(bag) == beans.LOTS[key]["name"]
    assert beans.price_k(bag) == beans.LOTS[key]["price_k"]
    assert "lot_first" in desk.stats.data["achievements"]


def test_roast_zoom_keeps_machine_on_counter():
    """拉近時以檯面為基準：機腳還在檯面上，不會穿到抽屜前"""
    from cafe_desk.render import roaster as r
    assert abs(r.ZOOM_TO[1] + (r.FLOOR - r.FACE_C[1]) * r.ROAST_ZOOM - r.FLOOR) < 1e-6
