"""店貓（shopcat.py、render/cat.py）：在櫃檯與座位區之間晃、找熟客、配件（毛色、項圈、貓窩、貓跳台）"""
import collections

from PySide6.QtGui import QImage, QPainter

from cafe_desk import decor, expansion
from cafe_desk.layout import TOP_PAD, WIN_H
from cafe_desk.render import cat as cat_art


def _rich(desk):
    desk.stats.data["revenue_total"] += 10 ** 7
    desk.stats.data["owned"] += list(expansion.ORDER)
    desk._seat_slots = None


class _Order:
    regular = 2


def test_cat_wanders_both_zones_and_visits_regulars(desk):
    _rich(desk)
    desk.buy_decor("tree_tall")
    desk.use_decor("tree_tall")
    desk.seated.append({"t": 1e9, "slot": 2, "cup": {"order": _Order()}, "prop": "book", "jacket": None, "born": 0, "seed": 0.3})
    c = desk.cat
    c.rnd.seed(5)
    zones, spots = collections.Counter(), collections.Counter()
    pets = 0
    img = QImage(int(desk._scene_w), WIN_H + TOP_PAD, QImage.Format_ARGB32)
    for i in range(20 * 60 * 90):                       # 一個半小時
        desk.step_cat(0.05)
        zones[c.zone] += 1
        if c.state == "rest":
            spots[c.spot] += 1
        pets += c.pet_since is not None
        if i % 1500 == 0:
            p = QPainter(img)
            p.translate(0, TOP_PAD)
            desk.paint_counter(p)
            desk.paint_seating(p)
            p.end()
    assert zones["counter"] and zones["seating"], "兩區都會去"
    assert any(n.startswith("tree") for n in spots), "會上貓跳台"
    assert pets > 0 and "g:2" in spots, "會去找內用的熟客討摸"
    assert all(0.0 <= v for v in (c.alpha, c.s))


def test_bed_spot_and_window_spot_depend_on_decor(desk):
    _rich(desk)
    sp = desk.cat_spots("counter")
    assert not sp["bed"].bed and "window" in sp
    desk.buy_decor("bed_basket")
    desk.use_decor("bed_basket")
    for k in ("plant_pot", "plant_cactus"):                 # 窗下後檯擺了植物：貓就不坐那裡
        desk.buy_decor(k)
        desk.use_decor(k)
    sp = desk.cat_spots("counter")
    assert sp["bed"].bed and "sleep" in sp["bed"].kinds
    assert "window" not in sp
    from cafe_desk import shopcat
    c = shopcat.ShopCat()
    c.update(0.05, desk)
    assert c.spot == "bed" and c.pose == "sleep", "有貓窩：一開始睡在窩裡"


def test_guest_spot_hidden_behind_front_row_is_skipped(desk):
    """後排客人旁邊正好被前一排的桌椅擋住：店貓、狗、兔子都不去（去了只露出一點頭）"""
    _rich(desk)
    for slot in (0, 2):
        desk.seated.append({"t": 1e9, "slot": slot, "cup": {"order": _Order()}, "prop": "book", "jacket": None, "born": 0, "seed": 0.3})
    g = desk.cat_guests()
    assert "g:2" in g and "g:0" not in g
    assert "g:0" not in desk.pet_spots("dog") and "g:2" in desk.pet_spots("dog")


def test_guest_leaving_ends_petting(desk):
    _rich(desk)
    desk.seated.append({"t": 1e9, "slot": 2, "cup": {"order": _Order()}, "prop": "book", "jacket": None, "born": 0, "seed": 0.3})
    c = desk.cat
    c.zone = "seating"
    c.update(0.05, desk)
    g = desk.cat_guests()
    assert g["g:2"].regular
    c._arrive("g:2", g["g:2"])
    assert c.pet_since is not None and c.moving()
    desk.seated.clear()
    c.update(0.05, desk)
    assert c.pet_since is None and c.state != "rest", "客人走了就不待在那裡"


def test_cat_accessories_render_and_cost_money(desk):
    _rich(desk)
    keys = [k for k, v in decor.ITEMS.items() if v[0] in decor.CAT_SLOTS]
    assert {decor.ITEMS[k][0] for k in keys} == set(decor.CAT_SLOTS)
    looks = set()
    for k in keys:
        if not decor.is_default(k):
            spent = desk.stats.data["spent"]
            assert desk.buy_decor(k)
            assert desk.stats.data["spent"] == spent + decor.price_of(k)
        desk.use_decor(k)
        assert desk.cat_look()[decor.CAT_SLOTS.index(decor.ITEMS[k][0])] == k
        img = desk.layout_preview(500) if decor.ITEMS[k][0] != "cat_tree" else None
        if img is not None:
            looks.add(bytes(img.constBits())[: img.sizeInBytes()].__hash__())
    assert len(looks) >= 8, "毛色、項圈、貓窩都看得出來"
    pic = QImage(200, 200, QImage.Format_ARGB32)
    p = QPainter(pic)
    for pose in ("sit", "sleep", "walk", "groom", "jump"):
        for coat in cat_art.COATS:
            cat_art.paint_cat(p, 100, 180, 300, -1, pose, 1.0, coat, "collar_bow", phase=2.0, tilt=10)
    p.end()


def test_cat_keeps_frames_lively_only_when_moving(desk):
    c = desk.cat
    desk.step_cat(0.05)
    desk.counter_view, desk.seat_view = True, False
    c.state, c.pose, c.pet_since, c.zone, c.alpha = "rest", "sleep", None, "counter", 1.0
    assert not desk.cat_moving()
    c.state = "walk"
    assert desk.cat_moving()
    c.zone = "seating"
    assert not desk.cat_moving(), "貓在別的區：看不到就不用加快"


def test_walk_eases_and_strides_with_distance(desk):
    from cafe_desk import shopcat
    for dur in (0.8, 2.0, 6.0):
        xs = [shopcat.ease_walk(i / 200, dur) for i in range(201)]
        assert xs[0] == 0.0 and abs(xs[-1] - 1.0) < 1e-9
        assert all(b >= a for a, b in zip(xs, xs[1:])), "一直往前，不會倒退"
        steps = [b - a for a, b in zip(xs, xs[1:])]
        assert steps[0] < steps[100] and steps[-1] < steps[100], "起步、停下比中間慢"
    c = shopcat.ShopCat()
    c.s, c.phase = 100.0, 0.0
    c._stride(shopcat.STRIDE_M * 100.0)
    assert abs(c.phase - 2 * 3.141592653589793) < 1e-6, "走一個步伐的距離，腳剛好擺一輪"


def test_walking_cat_gets_60fps(desk):
    from cafe_desk.desk import FRAME_ACTIVE
    c = desk.cat
    desk.step_cat(0.05)
    desk.counter_view, desk.seat_view = True, False
    c.state, c.pose, c.zone, c.alpha = "walk", "walk", "counter", 1.0
    assert desk.cat_walking() and desk.wanted_interval() == FRAME_ACTIVE


def test_queued_regular_pets_cat_on_counter(desk):
    from cafe_desk.orders import Order
    desk.set_order_mode(True)
    desk.order = Order(1, "A", "latte", paid=False)
    desk.queue = [Order(2, "B", "latte", paid=False), Order(3, "C", "latte", paid=False, regular=2)]
    g = desk.cat_guests("counter")
    assert list(g) == ["g:c%d" % id(desk.queue[1])], "只有排隊的熟客（不是第一位、不是一般客人）"
    c = desk.cat
    c.update(0.05, desk)
    name = next(iter(g))
    c._arrive(name, g[name])
    who = {e["key"]: e for e in desk.counter_crowd(desk._scene_w)}
    me = who[id(desk.queue[1])]
    assert me["reach"] == 1.0 and me["side"] == 1 and abs(me["hand"][0] - c.x) < 0.1 * c.s, "伸右手摸貓"
    assert who[id(desk.queue[0])]["reach"] == 0.0
    desk.queue[1].regular = 0                                  # 不是熟客了（或輪到他結帳）：貓起身離開
    for _ in range(40):
        c.update(0.05, desk)
    assert c.pet_since is None and (c.state != "rest" or c.spot != name)


def test_cat_stands_up_before_walking_and_settles_after(desk):
    c = desk.cat
    c.update(0.05, desk)
    c.zone = "seating"
    sp = desk.cat_spots("seating")
    c._arrive("rug", sp["rug"])
    c.pose, c.timer = "sleep", 0.01
    c.rnd.seed(3)
    poses = []
    for _ in range(200):
        c.update(0.05, desk)
        if not poses or poses[-1] != c.pose:
            poses.append(c.pose)
    assert poses[:3] == ["sit", "stand", "walk"] or poses[:3] == ["sit", "stand", "jump"], poses
    i = poses.index("walk") if "walk" in poses else poses.index("jump")
    assert poses[i + 1] == "stand", "走到了先站一下再坐"


def _cat_height(size):
    """畫一隻坐著的貓，回傳不透明的像素有幾列高"""
    img = QImage(200, 200, QImage.Format_ARGB32)
    img.fill(0)
    p = QPainter(img)
    cat_art.paint_cat(p, 100, 190, 300 * size, 1, "sit", 0.0)
    p.end()
    rows = [y for y in range(200) if any(img.pixelColor(x, y).alpha() > 0 for x in range(0, 200, 2))]
    return rows[-1] - rows[0]


def test_cat_size_scales_drawing_and_stride(desk):
    _rich(desk)
    assert [cat_art.SIZES[k] for k in ("size_small", "size_normal", "size_big")] == sorted(cat_art.SIZES.values())
    h = {k: _cat_height(v) for k, v in cat_art.SIZES.items()}
    assert h["size_small"] < h["size_normal"] < h["size_big"]
    assert desk.buy_decor("size_big")
    desk.use_decor("size_big")
    desk.step_cat(0.05)
    c = desk.cat
    assert c.size == cat_art.SIZES["size_big"] and desk.cat_size() == c.size
    c.phase = 0.0
    c._stride(c.s)                                      # 走一公尺：大貓的步伐大，腳步比較少
    big = c.phase
    c.size, c.phase = 1.0, 0.0
    c._stride(c.s)
    assert big < c.phase


def test_guest_spots_behind_big_plant_or_tree_are_skipped(desk):
    """右前方大植物、左前方貓跳台擋住的客人旁邊：動物不去"""
    from cafe_desk.render.cat import PLANT_LEFT, TREE_X, TREE_HALF
    _rich(desk)
    for slot in range(len(desk.seat_slots())):
        desk.seated.append({"t": 1e9, "slot": slot, "cup": {"order": _Order()}, "prop": "book", "jacket": None, "born": 0, "seed": 0.3})
    g = desk.cat_guests()
    assert g and all(sp.x <= PLANT_LEFT for sp in g.values())
    look = desk.cat_look()
    desk.cat_look = lambda: (*look[:4], "tree_tall")
    assert all(abs(sp.x - TREE_X) >= TREE_HALF for sp in desk.cat_guests().values())
