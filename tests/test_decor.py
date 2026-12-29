"""店面裝潢：款式資料、買（營業額／挑戰章數）、換上、畫面與商店頁、圖鑑收集"""
import pytest

from cafe_desk import decor, stats
from cafe_desk.i18n import EN


def _cash(desk, n=100000):
    desk.stats.data["revenue_total"] += n


def _stamps(desk, n):
    desk.stats.data["challenges"] += [f"d:x:{i}" for i in range(n)]


def test_items_are_consistent():
    for slot in decor.SINGLE:
        assert slot in decor.DEFAULTS and decor.is_default(decor.DEFAULTS[slot])
        assert sum(1 for v in decor.ITEMS.values() if v[0] == slot and v[2] == v[3] == 0) == 1, "每個欄位剛好一個預設款"
    for k, (slot, name, price, stamps, desc) in decor.ITEMS.items():
        assert slot in decor.SLOTS and not (price and stamps), "一款只能用錢或章數其中一種買"
        assert name in EN and desc in EN, k
        if slot in decor.MULTI:
            assert price or stamps, "掛畫與植物沒有預設款"
    assert all(s in EN for s in decor.SLOT_NAME.values())
    assert all(k in decor.LOOK or decor.ITEMS[k][0] in ("theme", "machine", "lighting", "cup", "pos", "seat_art", "seat_rug", "seat_lamp", "seat_plants", "paintings", "plants") + decor.CAT_SLOTS + decor.PET_SLOTS
               or decor.is_default(k) for k in decor.ITEMS)
    assert all(k in decor.POS_LOOK for k, v in decor.ITEMS.items() if v[0] == "pos" and not decor.is_default(k))
    assert all(k in decor.MACHINE_TINT for k, v in decor.ITEMS.items() if v[0] == "machine" and not decor.is_default(k))


def test_selection_ignores_unowned_and_wrong_slot():
    base = decor.selection(None, [])
    assert {k: base[k] for k in decor.DEFAULTS} == decor.DEFAULTS and base["paintings"] == base["plants"] == base["seat_plants"] == []
    raw = {"theme": "theme_marble", "board": "nonsense", "paintings": ["art_beans", "art_beans", "plant_pot"]}
    sel = decor.selection(raw, [])
    assert sel["theme"] == "theme_wood" and sel["counter"] == "wood" and sel["paintings"] == [], "沒買的、放錯欄位的退回預設"
    sel = decor.selection(raw, ["decor_theme_marble", "decor_art_beans", "decor_plant_pot"])
    assert sel["theme"] == "theme_marble" and sel["counter"] == "marble" and sel["floor"] == "marble_floor" and sel["paintings"] == ["art_beans"]
    assert decor.selection("garbage", []) == decor.selection({}, [])


def test_palette_and_helpers():
    from cafe_desk.render.shop import STORE
    sel = decor.selection({}, [])
    assert decor.palette(STORE, sel)["front"] == STORE["front"] and decor.machine_tint(sel) is None
    sel = dict(decor.selection({"theme": "theme_industrial"}, ["decor_theme_industrial"]), board="neon", machine="red_m", cup="dots")
    pal = decor.palette(STORE, sel)
    assert pal["front"] != STORE["front"] and pal["wall_pat"] == "brick" and pal["neon"] and pal["board_light"] is False
    assert decor.machine_tint(sel) and decor.cup_style(sel)[0] == "dots"
    assert decor.collection([]) == (0, sum(1 for k in decor.ITEMS if not decor.is_default(k)))
    assert decor.collection(["decor_theme_marble", "decor_pendant"])[0] == 2
    assert decor.collection(["decor_seat_industrial"])[0] == 1, "舊版的座位區風格算整體風格"


def test_buy_with_money(desk):
    assert not desk.buy_decor("theme_marble"), "錢包不夠"
    _cash(desk, 200000)
    bal = desk.wallet()
    assert desk.buy_decor("theme_marble") and "decor_theme_marble" in desk.stats.data["owned"]
    assert desk.wallet() == bal - decor.price_of("theme_marble")
    assert desk.decor_sel()["theme"] == "theme_wood", "買了不會自動套用"
    assert desk.use_decor("theme_marble") and desk.decor_sel()["counter"] == "marble" and desk.seat_style() == "marble"
    assert not desk.buy_decor("theme_marble") and not desk.buy_decor("theme_wood"), "不能重複買、預設款不用買"
    assert desk.use_decor("theme_wood") and desk.decor_sel()["counter"] == "wood" and desk.seat_style() == "wood"
    assert not desk.use_decor("theme_retro"), "沒買的不能用"
    desk.stats.load()                                          # 重讀資料庫（有簽章的購買紀錄）
    assert "decor_theme_marble" in desk.stats.data["owned"] and desk.stats.tampered == 0


def test_themes_change_counter_and_seating_together(desk):
    """整體風格：櫃檯的前櫃檯、櫃子、地板、牆面與座位區一起換；風格燈光跟著風格，另外買的燈光照樣能換"""
    from cafe_desk.render import seating
    assert set(decor.THEMES) == {k for k, v in decor.ITEMS.items() if v[0] == "theme"}
    assert all(set(t) == set(decor.PARTS) | {"light", "seat"} and t["seat"] in seating.STYLES for t in decor.THEMES.values())
    assert len({t["seat"] for t in decor.THEMES.values()}) == len(decor.THEMES), "每個風格的座位區都不一樣"
    _cash(desk, 10 ** 7)
    for key, th in decor.THEMES.items():
        if not decor.is_default(key):
            assert desk.buy_decor(key)
        assert desk.use_decor(key)
        sel = desk.decor_sel()
        assert all(sel[part] == th[part] for part in decor.PARTS) and desk.seat_style() == th["seat"]
        assert sel["lighting"] == "lt_style" and sel["light"] == th["light"]
    assert desk.buy_decor("fairy") and desk.use_decor("fairy") and desk.decor_sel()["light"] == "fairy"


def test_old_saves_keep_seat_styles_and_refund_retired_parts(desk):
    """舊存檔：買過的座位區風格算對應的整體風格；單獨買的前櫃檯、櫃子、地板、牆面退錢（只通知一次）"""
    _cash(desk, 200000)
    assert desk.stats.record_purchase("decor_seat_industrial", 100000)
    assert desk.stats.record_purchase("decor_brick", 6000) and desk.stats.record_purchase("decor_tile", 5000)
    desk.stats.load()
    assert desk.stats.data["spent"] == 100000 and desk.stats.data["refunded"] == 11000, "舊的單品退回錢包"
    assert "decor_brick" not in desk.stats.data["owned"] and desk.stats.tampered == 0
    assert "theme_industrial" in decor.owned_keys(desk.stats.data["owned"]) and not desk.buy_decor("theme_industrial")
    desk.cfg["decor"] = {"seating": "seat_industrial", "wall": "brick"}
    assert desk.decor_sel()["theme"] == "theme_industrial" and desk.seat_style() == "industrial"
    desk.toasts.clear()
    desk.decor_refund_notice()
    desk.decor_refund_notice()
    assert len(desk.toasts) == 1 and "退回錢包" in desk.toasts[0][0]


def test_buy_with_stamps(desk):
    assert decor.stamps_of("neon") and not decor.price_of("neon")
    _cash(desk)
    assert not desk.buy_decor("neon"), "限定款只收章數、不收錢"
    _stamps(desk, decor.stamps_of("neon") - 1)
    assert desk.stamps_free() == decor.stamps_of("neon") - 1 and not desk.buy_decor("neon")
    _stamps(desk, 1)
    assert desk.buy_decor("neon") and desk.stamps_free() == 0 and desk.decor_sel()["board"] == "chalk", "買了不會自動套用"
    assert desk.use_decor("neon") and desk.decor_sel()["board"] == "neon"
    assert desk.wallet() == stats.START_FUNDS + desk.stats.data["revenue_total"], "沒花到錢"
    desk.stats.load()
    assert desk.stats.data["stamps_spent"] == decor.stamps_of("neon") and desk.stats.tampered == 0


def test_multi_slots_toggle_and_limit(desk):
    _cash(desk)
    _stamps(desk, 20)
    for k in ("art_beans", "art_latte", "art_hills", "art_photo"):
        assert desk.buy_decor(k) and desk.use_decor(k)
    assert desk.decor_sel()["paintings"] == ["art_beans", "art_latte", "art_hills", "art_photo"]
    assert desk.use_decor("art_latte") and "art_latte" not in desk.decor_sel()["paintings"], "再按一次拿下來"
    assert desk.use_decor("art_latte") and desk.decor_sel()["paintings"][-1] == "art_latte"
    for k in ("plant_pot", "plant_vase", "plant_hang", "plant_cactus", "plant_fern", "plant_ivy"):
        desk.buy_decor(k)
        desk.use_decor(k)
    assert len(desk.decor_sel()["plants"]) == decor.MAX_PLANTS
    assert desk.buy_decor("plant_tulip") and desk.use_decor("plant_tulip"), "檯面滿了：換下最早擺的檯面植物，吊盆不動"
    assert desk.decor_sel()["plants"] == ["plant_vase", "plant_hang", "plant_cactus", "plant_fern", "plant_ivy", "plant_tulip"]
    assert desk.buy_decor("art_poster") and desk.use_decor("art_poster") and len(desk.decor_sel()["paintings"]) == decor.MAX_PAINTINGS, "掛畫位置滿了：最早擺的換下來"
    assert "art_beans" not in desk.decor_sel()["paintings"] and desk.decor_sel()["paintings"][-1] == "art_poster"


def test_counter_paints_with_every_item(desk, qapp):
    """每一款都換上去畫一次櫃檯（含霓虹、吊燈、紅磚牆、咖啡機上色），不會出錯"""
    desk.set_order_mode(True)
    for _ in range(40):
        desk.step(0.05, 0.05)
    desk.counter_view = True
    _cash(desk, 10 ** 7)
    _stamps(desk, 100)
    for k in decor.ITEMS:
        if not decor.is_default(k):
            assert desk.buy_decor(k), k
        desk.use_decor(k)
        desk.host.grab()
    assert desk.decor_sel()["paintings"] and desk.decor_sel()["plants"]


def test_store_and_book_show_decor(desk, qapp):
    from PySide6.QtWidgets import QLabel, QPushButton
    _cash(desk)
    desk.open_records("shop")                              # 商店是獨立視窗
    store = desk.store_dlg
    buttons = [b.text() for b in store.findChildren(QPushButton)]
    assert any("12" in b and "章" in b for b in buttons), "限定款顯示要幾個章"
    n = decor.collection([])[1]
    animal = decor.CAT_SLOTS + decor.PET_SLOTS
    n_dec = sum(1 for k, v in decor.ITEMS.items() if v[0] not in animal and not decor.is_default(k))
    assert store.store_sub.tabText(1) == "裝潢", "整體風格與兩區的小物在同一個分頁"
    assert store.store_sub.tabText(2) == "動物", "動物跟裝潢分開（使用者 2026-11-13）"
    heads = [lab.text() for lab in store.store_sub.widget(1).widget().findChildren(QLabel)]
    assert any(f"裝潢（0/{n_dec}）" in t for t in heads), "裝潢分頁的收集進度不含動物"
    assert heads.index(next(t for t in heads if "整體風格" in t)) < heads.index(next(t for t in heads if "櫃檯的小物" in t)), "整體風格在最上面"
    assert not any("店貓" in t or "其他動物" in t or "店狗" in t for t in heads), "裝潢分頁沒有動物"
    pets = [lab.text() for lab in store.store_sub.widget(2).widget().findChildren(QLabel)]
    assert any("店貓" in t for t in pets) and any("其他動物" in t for t in pets) and any("店狗" in t for t in pets)
    assert any(f"動物（0/{n - n_dec}）" in t for t in pets)
    store.close()
    desk.open_records()
    dlg = desk.records_dlg
    texts = [lab.text() for lab in dlg.findChildren(QLabel)]
    assert any("店面裝潢" in t for t in texts) and any(f"（0/{n}）" in t for t in texts), "圖鑑也有收集進度"
    dlg.close()
    desk.buy_decor("pendant")
    desk.open_records()
    texts = [lab.text() for lab in desk.records_dlg.findChildren(QLabel)]
    assert any(f"（1/{n}）" in t for t in texts)
    desk.records_dlg.close()
    desk.open_records("shop")
    assert any(f"（1/{n_dec}）" in lab.text() for lab in desk.store_dlg.findChildren(QLabel))
    desk.store_dlg.close()


def test_reset_clears_decor(desk):
    _cash(desk, 200000)
    desk.buy_decor("theme_retro")
    desk.use_decor("theme_retro")
    assert desk.cfg.get("decor")
    assert desk.reset_progress()
    assert "decor" not in desk.cfg and desk.decor_sel()["floor"] == "wood_floor"


def test_store_keeps_scroll_position_after_buying(desk, qapp):
    """買完東西重畫商店分頁，捲動位置不跳回最上面"""
    _cash(desk)
    desk.open_records("shop")
    dlg = desk.store_dlg
    dlg.resize(760, 400)
    dlg.store_sub.setCurrentIndex(1)                       # 裝潢分頁
    qapp.processEvents()
    bar = dlg.store_sub.currentWidget().verticalScrollBar()
    assert bar.maximum() > 300, "裝潢頁夠長才捲得動"
    bar.setValue(300)
    dlg.buy(desk.buy_decor, "pendant")
    qapp.processEvents()
    assert dlg.store_sub.currentIndex() == 1 and dlg.store_sub.currentWidget().verticalScrollBar().value() == 300
    dlg.close()


def test_remap_changes_only_paint_colors():
    from cafe_desk.machines import MACHINES
    spec = decor.MACHINE_TINT["green_m"]
    steel = decor.make_remap(MACHINES["desk01"], spec)
    assert steel("#b7bdc3") != "#b7bdc3" and steel("#ffffff") == "#ffffff" and steel("#000000") == "#000000"
    assert steel("#ffb050") == "#ffb050" and steel("#1a1b1d") == "#1a1b1d", "彩色的燈號與很暗的縫隙不換"
    copper = decor.make_remap(MACHINES["lever"], spec)
    assert copper("#c4703e") != "#c4703e" and copper("#c9ced3") == "#c9ced3", "拉桿機換的是銅色、鍍鉻不動"
    speck = decor.make_remap(MACHINES["duo"], spec)
    from cafe_desk.machines import duo
    assert speck(duo.BODY[1]) != duo.BODY[1] and speck(duo.BODY[1]) != steel(duo.BODY[1]), "雙頭機的烤漆顏色也換"
    black = decor.make_remap(MACHINES["desk01"], decor.MACHINE_TINT["black"])
    r, g, b = (int(black("#b7bdc3")[i:i + 2], 16) for i in (1, 3, 5))
    assert max(r, g, b) < 0xb7 and max(r, g, b) - min(r, g, b) < 12, "霧黑：變暗、不帶顏色"


@pytest.mark.parametrize("key", ["desk01", "lever", "compact", "allinone", "duo"])
def test_machine_paint_color_changes_the_operating_screen(desk, unlocked, key):
    """咖啡機配色換的是操作畫面上那台機器（不只是櫃檯後檯）：每台機器換了色畫面都不一樣，換回銀色就一樣"""
    from cafe_desk import gfx
    desk.set_machine(key)
    for _ in range(3):
        desk.step(0.05, 0.05)
    def shot():                                                # 不含最下面的狀態列；買東西的通知也先收掉（它會讓狀態列淡出）
        desk.toasts.clear()
        for _ in range(3):
            desk.step(0.05, 0.05)
        im = desk.host.grab().toImage()
        return im.copy(0, 0, im.width(), int(im.height() * 0.8))
    def diff(x, y):
        return sum(1 for yy in range(0, x.height(), 2) for xx in range(0, x.width(), 2) if x.pixel(xx, yy) != y.pixel(xx, yy))
    plain = shot()
    _cash(desk)
    assert desk.buy_decor("green_m") and desk.use_decor("green_m") and desk.decor_sel()["machine"] == "green_m"
    for _ in range(3):
        desk.step(0.05, 0.05)
    tinted = shot()
    assert diff(tinted, plain) > 1000, "圖層快取要跟著烤漆顏色重畫"
    assert gfx._remap is None, "換色只在畫咖啡機的時候有效，之後要還原"
    desk.use_decor("silver")
    for _ in range(3):
        desk.step(0.05, 0.05)
    assert diff(shot(), plain) < diff(tinted, plain) / 5, "換回銀色：只剩指針、溫度這些會動的小差異"


@pytest.mark.parametrize("day, key", [("2026-02-10", "valentine"), ("2026-10-25", "halloween"), ("2026-12-20", "christmas"),
                                      ("2026-12-31", "newyear"), ("2026-03-10", "white_day"), ("2026-04-02", "children"),
                                      ("2026-08-07", "father"), ("2026-09-28", "coffee_day"), ("2026-02-18", "spring_festival"),
                                      ("2026-04-06", "easter"), ("2026-05-08", "mother"), ("2026-11-26", "thanksgiving"),
                                      ("2026-08-01", None)])
def test_festival_decorations_follow_the_date(desk, qapp, monkeypatch, day, key):
    """節日期間櫃檯畫面掛節日裝飾（佈置視窗可以關掉），平常日子什麼都沒有"""
    from cafe_desk.render import shop
    monkeypatch.setenv("CAFE_DESK_DATE", day)
    calls = []
    monkeypatch.setattr(shop, "paint_festival_wall", lambda p, k, *a: calls.append(("wall", k)))
    monkeypatch.setattr(shop, "paint_festival_front", lambda p, k, *a: calls.append(("front", k)))
    desk.set_order_mode(True)
    for _ in range(40):
        desk.step(0.05, 0.05)
    desk.counter_view = True
    assert desk.festival_decor_key() == key
    desk.host.grab()
    assert calls == ([("wall", key), ("front", key)] if key else [])
    if key:
        calls.clear()
        desk.cfg["festival_decor"] = False
        desk.host.grab()
        assert not calls and desk.festival_decor_key() is None


@pytest.mark.parametrize("day", ["2026-02-10", "2026-10-25", "2026-12-20", "2026-12-31", "2026-03-10", "2026-04-02",
                                 "2026-08-07", "2026-09-28", "2026-02-18", "2026-04-06", "2026-05-08", "2026-11-26"])
def test_festival_decorations_really_paint(desk, qapp, monkeypatch, day):
    monkeypatch.setenv("CAFE_DESK_DATE", day)
    desk.set_order_mode(True)
    for _ in range(40):
        desk.step(0.05, 0.05)
    desk.counter_view = True
    with_decor = desk.host.grab().toImage()
    desk.cfg["festival_decor"] = False
    without = desk.host.grab().toImage()
    assert with_decor != without


def test_layout_tab_changes_decor_and_back_counter(desk, qapp):
    """紀錄視窗的「佈置」分頁：預覽畫得出來；換已買的款式、後檯設備核取會改到設定檔，選單的核取同步；切分頁不會無限重畫"""
    from PySide6.QtWidgets import QToolButton
    _cash(desk, 200000)
    assert desk.buy_decor("theme_marble") and desk.buy_decor("art_poster") and desk.buy_decor("pos_black")
    desk.use_decor("art_poster")
    desk.open_records("layout")
    dlg = desk.layout_dlg
    pages = dlg.layout_pages
    assert dlg.windowTitle() == "佈置" and dlg.tabs.count() == 3 and dlg.tabs.currentWidget() is pages["counter"]
    assert [dlg.tabs.tabText(i) for i in range(3)] == ["櫃檯", "座位區", "動物"], "櫃檯、座位區、動物分開（動物另一頁：使用者 2026-11-13）"
    animal = {decor.ITEMS[k][1] for k, v in decor.ITEMS.items() if v[0] in decor.CAT_SLOTS + decor.PET_SLOTS}
    for which in ("counter", "seat"):
        names = {b.toolTip() for b in pages[which].findChildren(QToolButton)}
        assert not names & animal, f"{which} 分頁沒有動物"
    pet_names = {b.toolTip() for b in pages["pets"].findChildren(QToolButton)}
    assert "橘虎斑" in pet_names and pet_names <= animal, "動物分頁只有店貓與其他動物"
    from PySide6.QtWidgets import QCheckBox
    fest = next(c for c in pages["counter"].findChildren(QCheckBox) if "節日" in c.text())
    fest.setChecked(False)
    assert desk.cfg["festival_decor"] is False, "節日裝飾的開關在佈置分頁"
    qapp.processEvents()

    def tiles():
        return {b.toolTip(): b for b in dlg.layout_pages["counter"].findChildren(QToolButton)}
    t = tiles()
    assert t["大理石"].isEnabled() and not t["大理石"].isChecked() and t["暖木咖啡廳"].isChecked(), "圖片選項：選中的框起來"
    t["大理石"].click()
    qapp.processEvents()
    assert desk.decor_sel()["counter"] == "marble" and desk.seat_style() == "marble" and tiles()["大理石"].isChecked()
    assert "art_poster" in desk.decor_sel()["paintings"] and tiles()["復古海報"].isChecked()
    tiles()["復古海報"].click()                              # 掛畫是開關：再點一次拿下來
    qapp.processEvents()
    assert "art_poster" not in desk.decor_sel()["paintings"] and not tiles()["復古海報"].isChecked()
    seat = {b.toolTip(): b for b in dlg.layout_pages["seat"].findChildren(QToolButton)}
    assert "復古海報" not in seat and "隨機使用" not in seat, "座位區分頁只有座位區的裝潢"
    assert seat["大理石"].isChecked(), "整體風格兩個分頁都有、選的是同一個"
    rug = [k for k, v in decor.ITEMS.items() if v[0] == "seat_rug"][-1]                 # 第一款是預設（不用買）
    assert desk.buy_decor(rug)
    dlg.tabs.setCurrentIndex(1)
    dlg.refresh_layout()
    assert dlg.tabs.currentIndex() == 1, "重畫後停在原本的分頁"
    t = {b.toolTip(): b for b in dlg.layout_pages["seat"].findChildren(QToolButton)}
    t[decor.ITEMS[rug][1]].click()
    qapp.processEvents()
    assert desk.decor_sel()["seat_rug"] == rug and dlg.tabs.currentIndex() == 1
    from PySide6.QtCore import Qt
    page = dlg.layout_pages["seat"]
    t = {b.toolTip(): b for b in page.findChildren(QToolButton)}
    lamp = t[decor.ITEMS[desk.decor_sel()["seat_lamp"]][1]]
    assert lamp.isChecked() and lamp.testAttribute(Qt.WA_TransparentForMouseEvents), "只有一款的欄位不能點"
    t[decor.ITEMS[rug][1]].click()                           # 點已經選的：不做事、不重建分頁（視窗不會閃）
    qapp.processEvents()
    assert dlg.layout_pages["seat"] is page and desk.decor_sel()["seat_rug"] == rug and t[decor.ITEMS[rug][1]].isChecked()
    assert not desk.seating_preview(300).isNull()
    desk.build_menu()
    assert not hasattr(desk, "back_gear_acts"), "後檯設備只在佈置分頁調整"
    assert "設定 / Setting" in [a.text() for a in desk.menu.actions()]
    dlg.close()


def test_pos_look_follows_selection(desk, qapp):
    _cash(desk)
    assert decor.pos_look(desk.decor_sel())["screen"] == decor.POS_BASE["screen"]
    assert desk.buy_decor("pos_black") and desk.use_decor("pos_black")
    look = decor.pos_look(desk.decor_sel())
    assert look["screen"] == decor.POS_LOOK["pos_black"]["screen"] and look["stand"] == decor.POS_BASE["stand"]
    desk.set_order_mode(True)
    desk.counter_view = True
    desk.host.grab()


def test_machine_icons_follow_machine_color(desk):
    """換了咖啡機配色，佈置與圖鑑的咖啡機圖也跟著換"""
    from cafe_desk.machines import MACHINES
    from cafe_desk.render import gear_icons
    m = MACHINES["desk01"]
    before = gear_icons.machine_icon(desk, m, 96, 72, False, 1.0).toImage()
    _cash(desk)
    assert desk.buy_decor("green_m") and desk.use_decor("green_m")
    after = gear_icons.machine_icon(desk, m, 96, 72, False, 1.0).toImage()
    assert before != after


def test_machine_screen_backdrop_follows_wall_and_cabinet(desk, qapp):
    """整體風格換了牆面與後檯櫃子，操作畫面（咖啡機畫面）的背景也跟著換"""
    desk.counter_view = False
    desk.host.grab()
    before = desk.host.grab().toImage()
    _cash(desk, 200000)
    assert desk.buy_decor("theme_marble") and desk.use_decor("theme_marble")
    assert desk.host.grab().toImage() != before


def test_machine_screen_backdrop_shows_wall_pattern(desk, qapp, monkeypatch):
    """紅磚、地鐵磚、木牆板在咖啡機畫面的背景也畫出紋理（不只換顏色）；背景存成圖，沒變就不重畫"""
    from cafe_desk import desk as desk_mod
    drawn = []
    monkeypatch.setattr(desk_mod, "paint_wall_pattern", lambda p, pat, *a, **kw: drawn.append(pat))
    desk.counter_view = False
    _cash(desk, 10 ** 6)
    for key, pat in (("theme_industrial", "brick"), ("theme_harbor", "subway"), ("theme_study", "panel")):
        assert desk.buy_decor(key) and desk.use_decor(key)
        desk.host.grab()
        desk.host.grab()
        assert drawn.count(pat) == 1, (key, drawn)


def test_machine_screen_backdrop_has_cabinet_drawers(desk, qapp, monkeypatch):
    """咖啡機畫面的檯面下也畫後檯櫃子的抽屜（跟櫃檯畫面同一套），換了櫃子就用新的顏色與把手重畫"""
    cabs = []
    orig = type(desk).paint_back_drawers
    monkeypatch.setattr(type(desk), "paint_back_drawers", lambda self, p, *a: (cabs.append(a[-1]["cab"]), orig(self, p, *a)))
    desk.counter_view = False
    desk._backdrop_cache = None
    desk.host.grab()
    assert cabs and cabs[-1] == decor.palette({}, decor.selection({}, []))["cab"], "預設的暖木抽屜"
    _cash(desk, 200000)
    assert desk.buy_decor("theme_marble") and desk.use_decor("theme_marble")
    desk.host.grab()
    assert cabs[-1] == decor.LOOK["cab_white"]["cab"]


def test_plant_spots_prefer_home_then_free_spot():
    """植物先放偏好的位置，被佔了換同類的空位；原本五款的位置不變；selection 擋掉超過位置數的"""
    assert decor.plant_spots(["plant_pot", "plant_cactus", "plant_vase", "plant_fern", "plant_hang"]) == [
        ("plant_pot", False, 0), ("plant_cactus", False, 1), ("plant_vase", False, 2), ("plant_fern", False, 3), ("plant_hang", True, 0)]
    assert decor.plant_spots(["plant_pot", "plant_succulent", "plant_ivy"]) == [
        ("plant_pot", False, 0), ("plant_succulent", False, 1), ("plant_ivy", True, 1)]
    stand = [k for k, v in decor.ITEMS.items() if v[0] == "plants" and k not in decor.HANGING]
    owned = [f"decor_{k}" for k in decor.ITEMS]
    sel = decor.selection({"plants": stand}, owned)
    assert len(sel["plants"]) == decor.STAND_SPOTS and len(decor.plant_spots(sel["plants"])) == decor.STAND_SPOTS
    assert set(decor.PLANT_HOME) == {k for k, v in decor.ITEMS.items() if v[0] == "plants"}


def test_lamp_cords_pass_behind_menu_boards(desk, qapp, monkeypatch):
    """吊燈的線不蓋到菜單看板：畫吊燈時看板的範圍被裁掉，看板外面照畫"""
    from PySide6.QtCore import QPointF
    from cafe_desk.render import shop
    seen = []
    monkeypatch.setattr(shop, "paint_lamps", lambda p, kind, W: seen.append(p.clipPath()))
    _cash(desk)
    assert desk.buy_decor("pendant") and desk.use_decor("pendant")
    desk.layout_preview(640)
    assert seen
    bx, by, bw, bh = shop.menu_boards()[0]
    assert not seen[-1].contains(QPointF(bx + bw / 2, by + bh / 2))
    assert seen[-1].contains(QPointF(bx + bw / 2, by + bh + 40))


def test_seating_styles_bought_and_painted(desk, qapp, monkeypatch):
    """每個整體風格的座位區都畫得出來（快取跟著換），商店小圖也有；座位區的地板花樣跟櫃檯同一種"""
    from PySide6.QtGui import QImage, QPainter
    from cafe_desk.render import seating
    from cafe_desk.render.icons import decor_icon
    assert desk.seat_style() == "wood"
    _cash(desk, 10 ** 7)
    floors = {"check": "check", "herring": "herring", "marble": "marble"}
    images = set()
    for key, th in decor.THEMES.items():
        if not decor.is_default(key):
            assert desk.buy_decor(key)
        assert desk.use_decor(key) and desk.seat_pal()["key"] == th["seat"]
        pat = decor.LOOK.get(th["floor"], {}).get("floor_pat")
        if pat in floors:
            assert seating.STYLES[th["seat"]]["floor_pat"] == floors[pat], key
        desk.seat_guest(None)
        img = QImage(400, 240, QImage.Format_ARGB32)
        img.fill(0)
        p = QPainter(img)
        desk.paint_seating(p)
        p.end()
        images.add(bytes(img.constBits()))
        assert not decor_icon(key, 48).isNull()
    assert len(images) == len(decor.THEMES), "每個風格的座位區畫出來都不一樣"


def test_seat_decor_items_paint(desk, qapp):
    """座位區裝潢：在商店「裝潢」分頁買，到佈置換；每一款都換上去畫一次座位區（含擴了四級的），植物可以全部同時擺"""
    from PySide6.QtGui import QImage, QPainter
    from cafe_desk import expansion
    from cafe_desk.render.icons import decor_icon
    _cash(desk, 10 ** 7)
    desk.stats.data["owned"] += list(expansion.ORDER)
    desk._seat_slots = None
    for _ in range(6):
        desk.seat_guest(None)
    seat = [k for k, v in decor.ITEMS.items() if v[0] in decor.SEAT_SLOTS]
    for k in seat:
        if not decor.is_default(k):
            assert desk.buy_decor(k), k
        desk.use_decor(k)
        assert not decor_icon(k, 48).isNull()
        img = QImage(500, 300, QImage.Format_ARGB32)
        p = QPainter(img)
        desk.paint_seating(p)
        p.end()
    plants = [k for k, v in decor.ITEMS.items() if v[0] == "seat_plants"]
    assert sorted(desk.decor_sel()["seat_plants"]) == sorted(plants), "座位區植物全部都能擺"
    assert desk.use_decor("slamp_style") and desk.seat_decor()[2] == "slamp_style"
