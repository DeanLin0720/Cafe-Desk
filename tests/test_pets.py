"""其他動物（pets.py、render/pets.py）：狗、兔子在座位區地上、鳥在櫃檯的鳥鞦韆；可以跟店貓同時養、不搶位置"""
from PySide6.QtGui import QImage, QPainter

from cafe_desk import decor, expansion, pets
from cafe_desk.layout import TOP_PAD, WIN_H
from cafe_desk.render import pets as art


def _rich(desk):
    desk.stats.data["revenue_total"] += 10 ** 7
    desk.stats.data["owned"] += list(expansion.ORDER)
    desk._seat_slots = None


class _Order:
    regular = 2


def _adopt(desk, *keys):
    for k in keys:
        assert desk.buy_decor(k)
        desk.use_decor(k)


def test_pets_are_decor_items_and_cost_money(desk):
    _rich(desk)
    for slot in decor.PET_SLOTS:
        keys = [k for k, v in decor.ITEMS.items() if v[0] == slot]
        assert decor.is_default(keys[0]) and (keys[0].endswith("_none") or slot == "bird_swing"), "預設款是不養（鳥鞦韆預設是木頭的）"
        for k in keys[1:]:
            spent = desk.stats.data["spent"]
            assert desk.buy_decor(k)
            assert desk.stats.data["spent"] == spent + decor.price_of(k)
    assert not desk.pet_owned("dog") and not desk.pet_owned("rabbit") and not desk.pet_owned("bird"), "買了不會自動換上"
    desk.use_decor("dog_blacktan")
    assert desk.pet_owned("dog") and desk.pet_look("dog") == "dog_blacktan"


def test_floor_pets_and_cat_never_share_a_spot(desk):
    _rich(desk)
    _adopt(desk, "dog_tan", "rabbit_lop", "bird_budgie", "tree_tall")
    for i in range(3):
        desk.seated.append({"t": 1e9, "slot": i * 2, "cup": {"order": _Order()}, "prop": "book", "jacket": None,
                            "born": 0, "seed": 0.3})
    dog, rabbit, bird = desk.pets["dog"], desk.pets["rabbit"], desk.pets["bird"]
    dog.rnd.seed(3)
    rabbit.rnd.seed(4)
    bird.rnd.seed(5)
    desk.cat.rnd.seed(6)
    dog_pets = hops = 0
    spots = set()
    img = QImage(int(desk._scene_w), WIN_H + TOP_PAD, QImage.Format_ARGB32)
    for i in range(20 * 60 * 60):                       # 一小時
        desk.step_cat(0.05)
        desk.step_pets(0.05)
        here = [c for c in (desk.cat.claims(), dog.claims(), rabbit.claims()) if c]
        allc = [n for c in here for n in c]
        assert len(allc) == len(set(allc)), "兩隻動物不會待在（或走向）同一個位置"
        dog_pets += dog.pet_since is not None
        hops += bird.state == "hop"
        spots.add(rabbit.spot)
        assert -0.6 <= bird.u <= 0.6 and abs(bird.angle) < 30
        if i % 3000 == 0:
            p = QPainter(img)
            p.translate(0, TOP_PAD)
            desk.counter_view = desk.seat_view = True
            desk.paint_seating(p)
            desk.seat_view = False
            desk.paint_counter(p)
            p.end()
    assert dog_pets > 0, "狗會去找熟客討摸"
    assert hops > 0 and len(spots) >= 2, "鳥會在鞦韆上跳、兔子會換位置"


def test_pet_poses_draw(qapp):
    img = QImage(300, 300, QImage.Format_ARGB32)
    for coat in art.DOGS:
        for pose in ("walk", "stand", "sit", "lie", "sleep"):
            img.fill(0)
            p = QPainter(img)
            art.paint_dog(p, 150, 280, 400, 1, pose, 1.0, coat, phase=1.0, wagging=True)
            p.end()
            assert img.pixelColor(150, int(280 - {"walk": 0.3, "stand": 0.3, "sit": 0.2}.get(pose, 0.1) * 400)).alpha() > 0, (coat, pose)
    for coat in art.RABBITS:
        for pose in ("walk", "sit", "sleep", "groom"):
            img.fill(0)
            p = QPainter(img)
            art.paint_rabbit(p, 150, 280, 800, -1, pose, 1.0, coat, phase=1.5)
            p.end()
            assert img.pixelColor(150, 200).alpha() > 0, (coat, pose)
    for kind in art.BIRDS:
        for pose in ("perch", "preen", "sleep", "flap"):
            img.fill(0)
            p = QPainter(img)
            art.paint_bird(p, 150, 280, 1200, 1, pose, 1.0, kind)
            p.end()
            assert img.pixelColor(150, int(280 - 0.065 * 1200 * art.BIRDS[kind]["size"])).alpha() > 0, (kind, pose)


def test_unowned_pets_stay_hidden_and_restart(desk):
    _rich(desk)
    assert desk.seat_pet_extras() == [] and desk.seat_pet_extras(preview=True) == []
    _adopt(desk, "dog_cream")
    for _ in range(40):
        desk.step_pets(0.05)
    assert desk.pets["dog"].state != "start" and len(desk.seat_pet_extras()) == 1
    desk.use_decor("dog_none")
    desk.step_pets(0.05)
    assert desk.pets["dog"].state == "start" and desk.seat_pet_extras() == [], "收起來了：下次養從頭找位置"


def test_bird_hop_keeps_frames_lively_in_counter_view(desk):
    _rich(desk)
    _adopt(desk, "bird_java")
    desk.set_order_mode(True)
    desk.counter_view, desk.seat_view = True, False
    b = desk.pets["bird"]
    b.timer = 0.0
    b.rnd.seed(1)
    seen = False
    for _ in range(200):
        desk.step_pets(0.05)
        if b.state == "hop":
            seen = True
            assert desk.pets_walking()
    assert seen
    b.state, b.pose, b.angle, b.vel = "rest", "sleep", 0.0, 0.0
    assert not desk.pets_moving()
    desk.seat_view = True
    b.state = "hop"
    assert not desk.pets_walking(), "看座位區時鳥不算"


def test_floor_pet_walk_strides_with_distance():
    pet = pets.FloorPet("dog")

    class W:
        def pet_spots(self, kind):
            from cafe_desk.shopcat import Spot
            return {"a": Spot(0.0, 0.0, 100.0, k=1.0), "b": Spot(300.0, 0.0, 100.0, k=1.0)}

        def pet_claimed(self, me):
            return set()

        def cat_floor(self, k):
            return 0.0, 100.0
    w = W()
    pet._arrive("a", w.pet_spots("dog")["a"])
    pet.s = 100.0
    pet._go("b", w.pet_spots("dog")["b"])
    while pet.state == "walk":
        pet.update(0.05, w)
    import math
    assert abs(pet.phase / (2 * math.pi) * pets.FLOOR["dog"]["stride"] - 3.0) < 0.05, "走 3 公尺＝步伐數 × 一步的長度"


def test_each_kept_animal_brings_a_few_more_customers(desk, monkeypatch):
    """每養一種動物（狗、兔子、鳥）客流 +pets.TRAFFIC：營業中來客間隔除以 1＋加總；店貓不算、買了沒養（不養）也不算"""
    from cafe_desk import orders
    _rich(desk)
    monkeypatch.setattr(orders, "arrival_gap", lambda rnd=None, level=1: 100.0)
    desk.set_order_mode(True)
    desk.busy = lambda: True                          # 咖啡師不接單，只看來客

    def gap():
        desk.arrive_in = 0.0
        desk.update_queue(0.0)
        return desk.arrive_in
    base = gap()
    assert desk.perk("traffic") == 0.0, "只有店貓：沒有加成"
    assert desk.buy_decor("dog_tan")
    assert desk.perk("traffic") == 0.0, "買了還沒養（佈置選不養）不算"
    desk.use_decor("dog_tan")
    assert desk.perk("traffic") == pets.TRAFFIC
    _adopt(desk, "rabbit_white", "bird_budgie")
    assert abs(desk.perk("traffic") - 3 * pets.TRAFFIC) < 1e-9
    assert abs(gap() - base / (1 + 3 * pets.TRAFFIC)) < 1e-6, "三種都養：客人多 6%"
    assert desk.perk("patience") == expansion.perk(desk.stats.data["owned"], "patience"), "其他加成照舊是擴店的"


def _draw(fn):
    img = QImage(200, 200, QImage.Format_ARGB32)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    fn(p)
    p.end()
    return img


def test_pet_collars_match_the_cat_styles_and_draw(desk):
    """狗、兔子、鳥也能戴店貓那四款項圈：每種動物一欄，預設不戴；戴了畫出來不一樣、不影響客流加成"""
    for kind, slot in art.COLLAR_SLOT.items():
        assert slot in decor.PET_SLOTS and slot in decor.SINGLE and slot not in decor.PET_ANIMAL_SLOTS
        keys = [k for k, v in decor.ITEMS.items() if v[0] == slot]
        assert decor.is_default(keys[0]) and keys[0].endswith("_none")
        assert sorted(decor.pet_collar(k) for k in keys) == sorted(k for k in __import__(
            "cafe_desk.render.cat", fromlist=["COLLARS"]).COLLARS), "跟店貓同四款"
    draws = {"dog": lambda col, pose: (lambda q: art.paint_dog(q, 80, 190, 300, 1, pose, 0.0, "dog_tan", collar=col)),
             "rabbit": lambda col, pose: (lambda q: art.paint_rabbit(q, 90, 190, 600, 1, pose, 0.0, "rabbit_white", collar=col)),
             "bird": lambda col, pose: (lambda q: art.paint_bird(q, 100, 190, 1200, 1, pose, 0.0, "bird_budgie", collar=col))}
    poses = {"dog": ("sit", "stand", "walk", "lie", "sleep"), "rabbit": ("sit", "walk", "groom", "sleep"),
             "bird": ("perch", "preen", "sleep", "flap")}
    for kind, fn in draws.items():
        for pose in poses[kind]:
            bare = _draw(fn(None, pose))
            for col in ("collar_bell", "collar_bandana"):
                assert _draw(fn(col, pose)) != bare, (kind, pose, col)
    _rich(desk)
    _adopt(desk, "dog_tan")
    assert desk.pet_collar("dog") is None
    _adopt(desk, "dog_collar_bandana", "bird_collar_bell")
    assert desk.pet_collar("dog") == "collar_bandana" and desk.pet_collar("bird") == "collar_bell"
    assert desk.perk("traffic") == pets.TRAFFIC, "項圈不算多養一種"


def test_pet_beds_are_used_for_sleeping_and_not_shared(desk):
    """狗窩、兔子窩（使用者 2026-11-13「其他動物也新增可用設備」）：放了窩，一開始就睡在窩裡、之後也會回窩睡；
    別的動物不會去睡；鳥鞦韆換款式。都在佈置的動物頁、不影響客流"""
    for slot in art.GEAR_SLOT.values():
        assert slot in decor.PET_SLOTS and slot in decor.SINGLE and slot not in decor.PET_ANIMAL_SLOTS
    _rich(desk)
    desk.set_order_mode(True)
    desk.set_view_lock("seating") if hasattr(desk, "set_view_lock") else None
    _adopt(desk, "dog_tan", "rabbit_white", "bird_budgie")
    assert desk.pet_gear("dog") is None and desk.pet_gear("bird") == "bswing_wood"
    assert art.BED_NAME["dog"] not in desk.pet_spots("dog")
    _adopt(desk, "dogbed_house", "rhouse_hut", "bswing_ring")
    spots = desk.pet_spots("dog")
    assert spots[art.BED_NAME["dog"]].bed and art.BED_NAME["dog"] not in desk.pet_spots("rabbit")
    assert art.BED_NAME["rabbit"] not in spots
    dog = desk.pets["dog"]
    dog.state = "start"
    dog.update(0.1, desk)
    assert dog.spot == art.BED_NAME["dog"] and dog.pose == "sleep" and desk.pet_in_bed("dog", dog)
    extras = desk.seat_pet_extras()
    assert sum(1 for k, _fn in extras if k == art.PET_BEDS["dog"][1]) >= 1
    img = QImage(1100, WIN_H + TOP_PAD, QImage.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    for _k, fn in extras:
        fn(p)
    desk.paint_counter_bird(p, 1100)
    p.end()
    dog.timer = 0.0                                          # 睡夠了起來走，之後換位置有機會回窩
    back = 0
    for _ in range(4000):
        dog.update(0.25, desk)
        if dog.spot == art.BED_NAME["dog"] and dog.state == "rest":
            back += 1
    assert back > 0
    assert desk.perk("traffic") == 3 * pets.TRAFFIC or abs(desk.perk("traffic") - 3 * pets.TRAFFIC) < 1e-9


class _Guest:
    regular = 0
    party = None
    inspector = False

    def __init__(self, name):
        self.name = name


def _seat_all(desk):
    slots = desk.seat_slots()
    for i in range(len(slots)):
        desk.seated.append({"t": 1e9, "slot": i, "cup": {"order": _Guest("客人%d" % i)}, "prop": "book",
                            "jacket": None, "born": 0, "seed": 0.1 + 0.8 * i / len(slots)})
    return slots


def _pet_at(desk, a, name, kind):
    sp = desk.cat_guests()[name] if kind == "cat" else desk.pet_spots(kind)[name]
    a.zone = "seating"
    a._arrive(name, sp)
    a.state, a.pet_since, a._fetch_plan = "rest", a.t - 1.0, 0
    a.timer = 30.0


def test_seated_guests_reach_down_to_pet_and_remember_the_animal(desk):
    """人與動物互動（使用者 2026-11-13）：側面、背面座位的客人彎腰伸手摸；被陪過的客人記住名字，
    下次來點單小費 +PET_TIP（只用一次）"""
    _rich(desk)
    _adopt(desk, "dog_tan", "rabbit_white")
    slots = _seat_all(desk)
    names = [n for n in desk.cat_guests() if slots[int(n[2:])]["view"] in ("side", "back")]
    assert len(names) >= 2
    dog, rab = desk.pets["dog"], desk.pets["rabbit"]
    _pet_at(desk, dog, names[0], "dog")
    _pet_at(desk, rab, names[1], "rabbit")
    from cafe_desk.render import people
    for n, a in ((names[0], dog), (names[1], rab)):
        r = desk.guest_reach(int(n[2:]))
        assert r is not None, n
        if r["view"] == "side":                           # 側身往下彎，不是整個人往後倒；搆得到
            assert abs(r["tilt"]) <= art.REACH_TILT["side"] + 1e-9 and 0 <= r["crouch"] <= art.REACH_CROUCH["side"] + 1e-9
            sh, hand = r["sh"], r["hand"]
            assert ((hand[0] - sh[0]) ** 2 + (hand[1] - sh[1]) ** 2) ** 0.5 <= people.REACH * r["long"] + 1e-6
            assert r["back"] == (hand[0] < 0), "動物在椅子後面：轉頭看後面"
    for u in (1.0, 3.5, 5.0):                             # 摸頭、餵零食的時候都畫得出來
        dog.pet_since = rab.pet_since = dog.t - u
        img = QImage(int(desk._scene_w), WIN_H + TOP_PAD, QImage.Format_ARGB32_Premultiplied)
        p = QPainter(img)
        desk.counter_view = desk.seat_view = True
        desk.paint_seating(p)
        p.end()
    desk.pet_interactions()
    fr = desk.pet_friends()
    assert "客人%s" % names[0][2:] in fr and "客人%s" % names[1][2:] in fr
    o = _Guest("客人%s" % names[0][2:])
    assert desk.friend_bonus([o]) and abs(o.tip_k - (1 + pets.PET_TIP)) < 1e-9
    assert o.name not in desk.pet_friends()
    assert not desk.friend_bonus([_Guest(o.name)]), "名字用掉了"
    desk.pet_bonus(o)
    assert abs(o.tip_k - (1 + pets.PET_TIP)) < 1e-9, "一杯只加一次"


def test_dog_fetch_runs_out_and_brings_the_ball_back(desk):
    """狗跟客人玩丟球：球丟到走道上 → 狗跑去咬 → 跑回來放下，幾輪後結束、球收掉"""
    _rich(desk)
    _adopt(desk, "dog_tan")
    slots = _seat_all(desk)
    name = next(n for n in desk.cat_guests() if slots[int(n[2:])]["view"] == "side")
    dog = desk.pets["dog"]
    _pet_at(desk, dog, name, "dog")
    assert dog._start_fetch(desk, 2)
    assert dog.state == "fetch" and dog.ball["where"] == "air" and dog.moving()
    seen = set()
    for _ in range(20 * 60):
        dog.update(0.05, desk)
        if dog.fetch is None:
            break
        seen.add((dog.fetch["phase"], dog.ball["where"]))
        assert dog.ball["k"] >= min(pets.FETCH_MIN_K, desk.pet_spots("dog")[name].k) - 1e-6
    assert dog.fetch is None and dog.ball is None and dog.spot == name and dog.state == "rest"
    assert {("run", "floor"), ("back", "mouth"), ("drop", "floor")} <= seen
    desk.seated.clear()                                   # 客人走了：球也收掉
    _seat_all(desk)
    _pet_at(desk, dog, name, "dog")
    assert dog._start_fetch(desk, 3)
    desk.seated.clear()
    dog.update(0.05, desk)
    assert dog.fetch is None and dog.ball is None


def test_bird_greets_counter_customers_once(desk):
    """鸚鵡在客人點單結帳時打招呼（熟客說「又見面了！」），那張單小費 +PET_TIP；不養鳥就沒有"""
    a = _Guest("甲")
    desk.bird_greet([a])
    assert not getattr(a, "pet_tip", False)
    _rich(desk)
    _adopt(desk, "bird_budgie")
    b = desk.pets["bird"]
    a.regular = 2
    desk.bird_greet([a])
    assert b.saying()[0] in pets.greet_pool(2, "afternoon", "sunny") or b.saying()[0] in [
        x for v in list(pets.GREET_PART.values()) + list(pets.GREET_WEATHER.values()) for x in v]
    assert abs(a.tip_k - (1 + pets.PET_TIP)) < 1e-9 and b.moving()
    desk.bird_greet([a])
    assert abs(a.tip_k - (1 + pets.PET_TIP)) < 1e-9
    for _ in range(int(pets.SAY_T / 0.05) + 2):
        b.update(0.05)
    assert b.saying() is None
    img = QImage(1100, WIN_H + TOP_PAD, QImage.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    desk.bird_greet([_Guest("乙")])
    b.update(0.05)
    desk.paint_counter_bird(p, 1100)
    p.end()


def test_petted_animals_react_and_the_ball_bounces(desk):
    """被摸的反應：狗抬頭瞇眼、店貓抬頭閉眼、兔子坐起來耳朵往後貼（吃零食時張眼）；球在空中影子畫在地上"""
    from cafe_desk.render import cat as cat_art
    dog = lambda w: (lambda q: art.paint_dog(q, 80, 190, 300, 1, "sit", 0.5, "dog_tan", 1.0, 0.0, w))
    assert _draw(dog("pet")) != _draw(dog(True))
    cat = lambda pose: (lambda q: cat_art._paint_cat(q, 100, 190, 400, 1, pose, 0.0))
    assert _draw(cat("pet")) != _draw(cat("sit"))
    rab = lambda pose: (lambda q: art.paint_rabbit(q, 100, 190, 500, 1, pose, 0.0, "rabbit_white"))
    assert _draw(rab("beg")) != _draw(rab("beg_eat")) != _draw(rab("groom"))
    high = _draw(lambda q: art.paint_ball(q, 100, 60, 300, floor=190))
    low = _draw(lambda q: art.paint_ball(q, 100, 190, 300, floor=190))
    assert high.pixelColor(100, 191).alpha() > 0 and high != low, "影子留在地上"


def test_dog_patrols_the_front_aisle(desk):
    """狗換位置時有時沿著前面走道巡一圈：經過幾個點、每個停下來聞一聞，不跟別的動物搶位置"""
    _rich(desk)
    _adopt(desk, "dog_tan")
    dog = desk.pets["dog"]
    dog.rnd.seed(11)
    routes = sniffs = 0
    was = False
    for _ in range(20 * 60 * 30):
        desk.step_pets(0.05)
        on = bool(dog._patrol)
        routes += on and not was
        was = on
        sniffs += dog.state == "trans" and dog.pose == "stand" and dog.spot in art.FLOOR_SPOTS
    assert routes >= 1 and sniffs > 0
    assert not dog._patrol or dog.state in ("walk", "trans")


def test_bird_greetings_vary_and_know_old_friends():
    """鸚鵡不會只說同一句：看熟客等級、時段、天氣挑，連兩次不說同一句；老朋友會叫名字"""
    import random
    rnd = random.Random(1)
    last, seen = None, set()
    for _ in range(200):
        t = pets.pick_greet(rnd, 1, "morning", "rain", last)
        assert t != last
        seen.add(t)
        last = t
    assert {"早安！", "下雨了耶！", "又見面了！", "今天也來啦！"} <= seen
    assert not set(pets.GREETS) & seen, "熟客說認得他的話"
    assert any("{name}" in t for t in pets.greet_pool(3))
    assert set(pets.GREETS) <= set(pets.greet_pool(0, "afternoon", None))


def test_lying_rabbit_ears_have_no_holes():
    """耳朵往後貼（趴著睡、坐起來被摸）跟頭重疊的地方不會因為方向相反變成洞"""
    from PySide6.QtCore import QPointF
    from cafe_desk.render.cat import _area
    assert _area(art._rabbit_ear(0, 0, 0.019, 0.068, -97)) != 0, "公尺尺度的小曲線也算得出方向"
    lk = art._look(art.RABBITS, "rabbit_white")
    for ears in ("flat", "back"):
        hx, hy = 0.1, -0.165
        path, _f, _l = art._rabbit_head(lk, hx, hy, ears=ears)
        ear = art._rabbit_ear(hx - 0.074, hy - 0.016, 0.019, 0.068, -97) if ears == "flat" else \
            art._rabbit_ear(hx - 0.046, hy + 0.02, 0.019, 0.068, -144)
        holes = [(x, y) for x in [hx - 0.05 + i * 0.004 for i in range(20)] for y in [hy - 0.04 + j * 0.004 for j in range(20)]
                 if ear.contains(QPointF(x, y)) and not path.contains(QPointF(x, y))]
        assert not holes, (ears, holes[:3])
