"""1.3.0 已知小問題的修正：滴水盤水位、英文長品名、逆洗時拿走杯子、紀錄時間戳"""
import datetime

from PySide6.QtGui import QFont, QFontMetricsF, QImage, QPainter

from cafe_desk import stats
from cafe_desk.drinks import DRINKS
from cafe_desk.i18n import set_lang
from cafe_desk.machines import MACHINES
from cafe_desk.orders import Order
from conftest import run_until_idle


def test_drip_slots_inside_tray():
    """水位畫在格柵縫隙裡：每台的縫隙都在滴水盤範圍內、間距 7"""
    for m in MACHINES.values():
        x1, x2, _ = m.drip_area
        xs = list(m.drip_slots())
        assert xs and x1 < xs[0] and xs[-1] < x2
        assert all(b - a == 7 for a, b in zip(xs, xs[1:]))
    assert MACHINES["desk01"].drip_slots()[0] == 46          # DESK·01 自己畫的縫隙從 46 開始


def test_drip_water_paints(desk):
    desk.maint["drip"] = 360
    desk.host.grab()


def _big(desk):
    big = QFont(desk.ui, 9)
    big.setBold(True)
    return big


def _title_height(desk, text, w):
    img = QImage(400, 100, QImage.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    h = desk.fit_title(p, 0, 0, w, text, _big(desk))
    p.end()
    return h


def test_long_english_title_wraps(desk):
    """英文長品名斷成兩行；短的維持一行（高度 16，跟改版前一樣）。
    寬度依字型實際量（無頭環境沒有字型，每個字都是固定寬度的方框）"""
    w = QFontMetricsF(_big(desk)).horizontalAdvance("Spice Latte") + 1
    assert _title_height(desk, "Latte", w) == 16
    assert _title_height(desk, "拿鐵", w) == 16
    assert _title_height(desk, "Oat Pumpkin Spice Latte", w) > 16
    assert _title_height(desk, "Pumpkinspicelatte", w) == 16         # 單一個字斷不開：縮字加刪節號


def test_order_card_english(desk):
    set_lang("en")
    try:
        desk.order = Order(no=3, name="Mia", drink=next(k for k in DRINKS if "pumpkin" in k),
                           mods=[("milk", "oat"), ("temp", "low"), ("foam", "more")])
        desk.order_alpha = 1.0
        desk.host.grab()
    finally:
        set_lang("zh")


def test_backflush_takes_cup_away(desk):
    desk.contents["water"] = 30.0
    assert desk.start_job("backflush")
    assert desk.cupless() and desk.contents["water"] == 0, "逆洗時杯子（連同上一杯）拿走"
    desk.host.grab()
    assert desk._layer_key[-1] is True
    run_until_idle(desk)
    assert not desk.cupless() and desk._layer_key[-1] is False
    assert desk.maint["backflush"] == 0


def test_wand_job_keeps_cup(desk):
    desk.contents["water"] = 30.0
    assert desk.start_job("wand")
    assert not desk.cupless() and desk.contents["water"] == 30.0


def test_stamp_follows_fake_date():
    """紀錄的 ts 日期跟 day 一致（conftest 固定 2026-08-01）"""
    ts = datetime.datetime.fromisoformat(stats.stamp())
    assert ts.date() == datetime.date(2026, 8, 1)


def test_paper_theme(desk):
    """右鍵、系統匣選單與各視窗都套用紙張風格；成就頁是卡片、說明頁是收據"""
    from PySide6.QtWidgets import QFrame
    from cafe_desk import theme
    from cafe_desk.records import RecordsDialog, Receipt
    assert theme.SHEET in desk.menu.styleSheet()
    if desk.tray:
        assert theme.SHEET in desk.tray_menu.styleSheet()
    desk.open_settings()
    desk.open_about()
    assert theme.PAPER in desk.settings_dlg.styleSheet() and theme.PAPER in desk.about_dlg.styleSheet()
    dlg = RecordsDialog(desk)
    assert theme.PAPER in dlg.styleSheet() and any(f.objectName() == "card" for f in dlg.findChildren(QFrame))
    assert desk.about_dlg.findChild(Receipt) is not None, "說明頁維持收據"
    dlg.grab()
    for d in (dlg, desk.settings_dlg, desk.about_dlg):
        d.close()


def test_tick_during_every_station_flow(desk):
    """每一種沖煮台流程都用 tick() 跑過（音效判斷在 tick 裡）：冰滴倒杯時 session.station 是 None 不能出錯"""
    from cafe_desk import brew
    p = desk.params
    desk.cold = brew.new_cold_batch(desk.dp, p.roast, p.bean_age, desk.bag["origin"], now=0)
    desk.cold.update(done=True, servings=brew.COLD_SERVINGS)
    for drink in ("cold_drip", "pour_over", "moka_pot", "siphon"):
        assert desk.start_session(drink, False)
        n = 0
        while desk.busy():
            desk.step(0.05, 0.5)
            desk.tick()
            n += 1
            assert n < 8000


def test_saved_text_follows_language():
    """紀錄存的是做那杯時的語言；切換語言後最近幾杯、今天最好的一杯要跟著換（兩個方向都要）"""
    from cafe_desk import orders
    from cafe_desk.i18n import retext
    set_lang("zh")
    saved = ["阿明：" + orders.reaction(70, "等有點久"), "Ivy：" + orders.reaction(70, "葉子糊糊的"),
             "阿凱：" + orders.reaction(85, "等有點久"), "Ken：" + orders.reaction(75, ""), "美式", "燕麥拿鐵"]
    try:
        set_lang("en")
        en = [retext(s) for s in saved]
        assert en == ["Ming: Took a while, it's OK.", "Ivy: The Rosetta is smudged, it's OK.",
                      "Kai: Took a while, but tasty!", "Ken: Not bad.", "Americano", "Oat Latte"]
        set_lang("zh")
        assert [retext(s) for s in en] == saved
        assert retext("沒翻譯的字") == "沒翻譯的字"
    finally:
        set_lang("zh")


def test_barista_temps_are_tidy(desk):
    """營業中咖啡師調的手沖溫度是 0.5°C 一格，狀態列不會出現 96.1161°C"""
    import random as _r
    from cafe_desk import brew
    rnd = _r.Random(5)
    for roast in ("淺焙", "中焙", "深焙"):
        for _ in range(20):
            d = brew.barista_dial(desk.dp, roast, rnd)
            assert d.po_temp * 2 == int(d.po_temp * 2)


def test_second_cup_chart_keeps_painter_state(desk):
    """第二杯還沒開始萃取、不畫曲線卡片時不能留下 p.save()（後面的通知、收據會跟著變半透明，Qt 也會一直警告）"""
    from PySide6.QtGui import QImage, QPainter
    desk.card_alpha = 0.5
    desk.machine.g = 1
    desk.shot = None
    img = QImage(32, 32, QImage.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    try:
        desk.paint_chart(p)
        assert p.opacity() == 1.0
    finally:
        p.end()
        desk.machine.g = 0


def test_festival_items_under_window_keep_cat_away(desk, monkeypatch):
    """節日擺飾放在窗下的後檯：店貓不坐在那裡擋住；春節窗下沒東西，照坐"""
    desk.cfg["decor"] = dict(desk.cfg.get("decor") or {}, plants=[])
    desk._decor_cache = None
    monkeypatch.setenv("CAFE_DESK_DATE", "2026-07-01")
    assert "window" in desk.cat_spots("counter")
    monkeypatch.setenv("CAFE_DESK_DATE", "2026-12-20")
    assert "window" not in desk.cat_spots("counter")
    monkeypatch.setenv("CAFE_DESK_DATE", "2026-02-17")
    assert "window" in desk.cat_spots("counter")


def test_layout_names_wrap_to_fit():
    """佈置的圖片選項：英文長名稱斷成兩行，短的、沒有空格的不動"""
    from cafe_desk.records import _two_lines
    assert _two_lines("Cat", 108) == "Cat"
    assert _two_lines("All-in-one (built-in grinder)", 60).count("\n") == 1
    assert "\n" not in _two_lines("營業用雙頭機營業用雙頭機營業用雙頭機", 60)


def test_every_machine_has_group_index():
    """曲線卡片會看 machine.g：單頭機沒切換過模式也要有，不然滑鼠停上去就畫圖出錯"""
    from cafe_desk.machines import MACHINES
    for m in MACHINES.values():
        assert type(m).g == 0 if not isinstance(m, type) else m.g == 0


def test_festival_plants_step_aside(desk, monkeypatch):
    """節日期間窗下的植物讓到節日擺飾兩邊"""
    monkeypatch.setattr(type(desk), "festival_decor_key", lambda self: "christmas")
    assert desk.window_plant_x() == (20, 134)
    monkeypatch.setattr(type(desk), "festival_decor_key", lambda self: None)
    assert desk.window_plant_x() == (48, 100)


def test_qt_warning_names_the_widget(qapp):
    """Qt 內部的警告記下當時的視窗與元件（QFont::setPointSize 這種只看堆疊找不到來源）"""
    from cafe_desk import errlog
    line = errlog._qt_where()
    assert "視窗" in line and "滑鼠" in line


def test_seat_furniture_cache_matches_direct_drawing(desk, unlocked, monkeypatch):
    """座位區的桌椅快取成小圖，畫出來跟直接畫一樣"""
    desk.set_order_mode(True)
    desk.set_view_lock("seating") if hasattr(desk, "set_view_lock") else setattr(desk, "view_lock", "seating")
    for _ in range(20):
        desk.step(0.05, 0.05)
    desk.grab()
    a = desk.grab().toImage()
    monkeypatch.setattr(type(desk), "seat_static", lambda self, p, key, rect, draw: draw(p))
    b = desk.grab().toImage()
    assert a.size() == b.size()
    worst = max(abs(a.pixelColor(x, y).lightness() - b.pixelColor(x, y).lightness())
                for x in range(0, a.width(), 7) for y in range(0, a.height(), 7))
    assert worst <= 6
