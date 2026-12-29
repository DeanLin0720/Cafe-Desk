"""擴店：照順序購買、座位變多、加成、座位區畫面、內用客人入座與離座"""
from cafe_desk import expansion, growth, orders, stats


def _earn(st, amount):
    st.record({"drink": "latte", "title": "拿鐵", "score": 90, "comment": "", "order": True, "price": amount,
               "tip": 0}, [])


def _unlock_levels(monkeypatch):
    for t in expansion.TIERS.values():
        monkeypatch.setitem(t, "level", 1)


def test_buy_in_order_and_seats(desk, monkeypatch):
    _unlock_levels(monkeypatch)
    _earn(desk.stats, 900000)
    base = desk.seats()
    assert not desk.buy_expansion("exp_terrace"), "要照順序"
    for k in expansion.ORDER:
        assert desk.buy_expansion(k)
        assert not desk.buy_expansion(k), "買過不能再買"
    assert desk.seats() == base + sum(t["seats"] for t in expansion.TIERS.values())
    assert len(desk.seat_slots()) == desk.seats()
    assert {"exp_first", "exp_all"} <= set(desk.stats.data["achievements"])
    desk.stats.load()
    assert desk.seats() == base + expansion.extra_seats(desk.stats.data["owned"])


def test_level_gate(desk):
    _earn(desk.stats, 900000)
    lv = desk.shop_level()
    need = expansion.TIERS["exp_window"]["level"]
    assert desk.buy_expansion("exp_window") == (lv >= need)


def test_perks(desk, monkeypatch):
    _unlock_levels(monkeypatch)
    _earn(desk.stats, 900000)
    for k in expansion.ORDER:
        desk.buy_expansion(k)
    assert abs(desk.perk("patience") - 0.08) < 1e-9
    assert abs(desk.perk("tip") - 0.03) < 1e-9 and abs(desk.perk("dessert") - 0.04) < 1e-9
    o = orders.Order(1, "Amy", "latte", [], price=100, patience=999)
    o.score, o.tip_k = 95, 1.5
    assert orders.tip(o) == 30


def test_seated_guests_and_seating_view(desk, monkeypatch):
    _unlock_levels(monkeypatch)
    _earn(desk.stats, 900000)
    desk.buy_expansion("exp_window")
    desk.set_order_mode(True)
    desk.arrive_in = 1e9
    for _ in range(5):
        desk.seat_guest(None)
    assert len(desk.seated) == 5 and len({g["slot"] for g in desk.seated}) == 5, "每位客人一個位子"
    desk.set_view_lock("seating")
    assert desk.counter_view and desk.seat_view
    desk.host.grab()
    desk.update_seated(orders.SIT_TIME[1] + 1)
    assert not desk.seated and len(desk.seat_leaving) == 5
    desk.set_view_lock("follow")
    assert not desk.seat_view
    desk.seated = [999.0, 999.0]                         # 舊的純數字也接受
    desk.update_seated(1.0)
    assert len(desk.seated) == 2 and all(isinstance(g, dict) for g in desk.seated)


def test_store_expand_tab(desk, monkeypatch):
    from cafe_desk.records import RecordsDialog
    _unlock_levels(monkeypatch)
    _earn(desk.stats, 900000)
    dlg = RecordsDialog(desk, "expand")
    assert dlg.store_sub.currentIndex() == 7
    dlg.buy(desk.buy_expansion, "exp_window")
    assert "exp_window" in desk.stats.data["owned"] and dlg.store_sub.currentIndex() == 7
    dlg.grab()
    dlg.close()


def test_base_seats_unchanged():
    assert growth.seats(1) == 4 and growth.seats(growth.MAX_LEVEL) == 16
    assert stats.ACHIEVEMENTS


class _Click:
    def button(self):
        from PySide6.QtCore import Qt
        return Qt.LeftButton


def _click(desk, x=400, y=200):
    from PySide6.QtCore import QPoint
    desk._press = (QPoint(0, 0), desk.host.pos(), (x, y))
    desk._moved = False
    desk.mouseReleaseEvent(_Click())


def test_seating_lock_survives_clicks(desk):
    """鎖定座位區：點畫面（例如點單時）不會跳回跟隨咖啡師"""
    desk.set_order_mode(True)
    desk.set_view_lock("seating")
    _click(desk)
    assert desk.view_lock == "seating" and desk.seat_view


def test_guest_view_follows_dine_in_to_seats(desk, monkeypatch):
    """櫃檯點單＋座位區：平常看櫃檯；內用客人入座切到座位區，時間到或點一下回櫃檯，剛回來不馬上再切"""
    from cafe_desk.render import seating
    desk.set_order_mode(True)
    desk.arrive_in = 1e9
    desk.set_view_lock("guest")
    assert desk.counter_view and not desk.seat_view
    desk.seat_guest(None)
    assert desk.seat_view and desk.view_lock == "guest"
    desk.seat_peek_until -= seating.SEAT_PEEK + 0.1                    # 時間到
    desk.step(0.05, 0.05)
    assert desk.counter_view and not desk.seat_view
    desk.seat_guest(None)
    assert not desk.seat_view, "剛回櫃檯不馬上再切"
    desk.seat_peek_until -= seating.SEAT_GAP + 1
    desk.seat_guest(None)
    assert desk.seat_view
    _click(desk)
    assert desk.counter_view and not desk.seat_view and desk.view_lock == "guest", "點一下回櫃檯"


def test_follow_view_also_peeks_at_seats(desk):
    """跟隨咖啡師（預設）也會跟著內用客人到座位區看幾秒，看完回到該在的畫面（咖啡師在做就回咖啡機）；鎖定櫃檯不切"""
    from cafe_desk.render import seating
    desk.set_order_mode(True)
    desk.arrive_in = 1e9
    desk.set_view_lock("follow")
    desk.seat_guest(None)
    assert desk.counter_view and desk.seat_view, "跟隨咖啡師：切到座位區"
    desk.set_counter_view(False)
    assert desk.seat_view, "咖啡師開始做下一杯也先看完"
    desk.seat_peek_until -= seating.SEAT_PEEK + 0.1
    desk.set_counter_view(False)
    assert not desk.seat_view and not desk.counter_view, "看完回咖啡機"
    desk.seat_peek_until = 0.0
    desk.set_view_lock("counter")
    desk.seat_guest(None)
    assert not desk.seat_view, "鎖定櫃檯不切"
