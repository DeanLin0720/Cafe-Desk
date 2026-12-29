"""天氣與營業時段（weather.py）：每天固定、依季節、只小幅影響營業；窗外的畫面"""
import datetime
import statistics

from cafe_desk import weather, orders
from cafe_desk.drinks import DRINKS


def _days(month, n=60, year=2026):
    start = datetime.date(year, month, 1)
    return [start + datetime.timedelta(days=i) for i in range(n)]


def test_same_day_same_weather_and_seasons_differ():
    d = datetime.date(2026, 7, 12)
    assert weather.day_weather(d) == weather.day_weather(d), "同一天開幾次都一樣"
    summer = {k for d in _days(6, 90) for k in weather.day_weather(d)}
    winter = {k for d in _days(12, 1) + _days(1, 59) for k in weather.day_weather(d)}
    assert "cold" not in summer and "heat" not in winter
    assert "heat" in summer and "cold" in winter
    plum = sum(weather.day_weather(d)[0] == "rain" for d in _days(5, 60))
    autumn = sum(weather.day_weather(d)[0] == "rain" for d in _days(9, 60))
    assert plum > autumn, "梅雨季雨比較多"


def test_afternoon_can_change(monkeypatch):
    monkeypatch.delenv("CAFE_DESK_WEATHER", raising=False)
    days = _days(7, 120)
    changed = [d for d in days if len(set(weather.day_weather(d))) == 2]
    assert changed, "有些天下午會變天"
    d = changed[0]
    am, pm = weather.day_weather(d)
    assert weather.current(d, 9) == am and weather.current(d, weather.AFTERNOON) == pm


def test_dayparts_follow_clock_and_balance():
    assert weather.daypart(8) == "morning" and weather.daypart(12) == "lunch" and weather.daypart(15) == "afternoon"
    assert weather.daypart(18) == "evening" and weather.daypart(23) == "night" and weather.daypart(3) == "night"
    open_hours = [weather.PART_GAP[weather.daypart(h)] for h in range(8, 23)]
    assert abs(statistics.mean(open_hours) - 1.0) < 0.05, "營業時間平均起來客人數量大致不變"
    for kind in weather.KINDS:
        for part in weather.PART_NAMES:
            k = weather.arrival_k(kind, part)
            assert 0.7 <= k <= 1.5, "只小幅影響"
            p = weather.to_go_p(orders.TO_GO_P, kind, part)
            assert 0.03 <= p <= 0.95


def test_drink_mix_moves_with_weather_and_time():
    iced, hot = DRINKS["iced_latte"], DRINKS["latte"]
    assert weather.drink_k(iced, "heat", "lunch") > weather.drink_k(iced, "cold", "lunch")
    assert weather.drink_k(hot, "cold", "lunch") > weather.drink_k(hot, "heat", "lunch")
    assert weather.drink_k(DRINKS["americano"], "cloudy", "morning") > weather.drink_k(DRINKS["americano"], "cloudy", "lunch")
    assert weather.drink_k(DRINKS["hot_cocoa"], "cloudy", "night") > weather.drink_k(DRINKS["hot_cocoa"], "cloudy", "lunch")
    assert weather.sit_k("storm") > weather.sit_k("rain") > weather.sit_k("sunny") == 1.0


def test_env_override(monkeypatch):
    monkeypatch.setenv("CAFE_DESK_WEATHER", "storm")
    monkeypatch.setenv("CAFE_DESK_HOUR", "7")
    assert weather.current() == "storm" and weather.daypart() == "morning"


def test_windows_draw_every_weather(desk, monkeypatch):
    from cafe_desk import expansion
    desk.stats.data["owned"] += list(expansion.ORDER)
    desk._seat_slots = None
    seen = set()
    for kind in weather.KINDS:
        for hour in ("10", "18", "22"):
            monkeypatch.setenv("CAFE_DESK_WEATHER", kind)
            monkeypatch.setenv("CAFE_DESK_HOUR", hour)
            a, b = desk.layout_preview(400), desk.seating_preview(400)
            seen.add((a.pixel(30, 60), b.pixel(60, 140)))
    assert len(seen) > 8, "天氣與時段讓窗外看起來不一樣"


def test_menu_line_and_rain_ambience(desk, monkeypatch):
    monkeypatch.setenv("CAFE_DESK_WEATHER", "rain")
    monkeypatch.setenv("CAFE_DESK_HOUR", "15")
    desk.build_menu()
    assert "雨天" in desk.act_weather.text() and "午後" in desk.act_weather.text()
    played = []
    monkeypatch.setattr(desk.sound, "ambience", lambda kind, vol: played.append(kind))
    desk.ambience = "cafe"
    desk.tick()
    assert played and played[-1] == "rain", "下雨天的咖啡廳環境音換成雨聲"


def test_weather_notice_once_a_day(desk, monkeypatch):
    toasts = []
    monkeypatch.setattr(desk, "toast", lambda text, *a, **k: toasts.append(text))
    monkeypatch.setattr(desk, "business", lambda: True)
    monkeypatch.setenv("CAFE_DESK_WEATHER", "heat")
    monkeypatch.setenv("CAFE_DESK_HOUR", "12")
    desk.check_weather()
    desk.check_weather()
    assert len(toasts) == 1 and "熱浪" in toasts[0]
    monkeypatch.setenv("CAFE_DESK_WEATHER", "storm")
    desk.check_weather()
    assert len(toasts) == 2 and "變天" in toasts[1]
    monkeypatch.setenv("CAFE_DESK_HOUR", "18")
    desk.check_weather()
    assert len(toasts) == 3 and "傍晚" in toasts[2]


def test_thunder_follows_each_flash_once(desk, monkeypatch):
    from cafe_desk.render import weather_fx
    played = []
    monkeypatch.setattr(desk.sound, "once", lambda name, vol=0.6: played.append(name))
    monkeypatch.setenv("CAFE_DESK_WEATHER", "storm")
    monkeypatch.setenv("CAFE_DESK_HOUR", "15")
    desk.counter_view = True
    n, t0 = weather_fx.strike(1000.0)
    assert weather_fx.flash(t0 + 0.01) > 0.5, "strike() 的時間就是閃電"
    at = t0 + weather_fx.thunder_delay(n)
    assert not desk.update_thunder(at - 0.05), "閃電之後隔一下才打雷"
    assert desk.update_thunder(at + 0.02) and played == ["thunder"]
    assert not desk.update_thunder(at + 0.3), "一次閃電只打一次雷"
    n2, t2 = weather_fx.strike(t0 + weather_fx.FLASH_PERIOD)
    assert desk.update_thunder(t2 + weather_fx.thunder_delay(n2) + 0.1), "下一次閃電照樣打"
    monkeypatch.setenv("CAFE_DESK_WEATHER", "rain")
    assert not desk.update_thunder(t2 + weather_fx.FLASH_PERIOD + 2.9), "一般下雨沒有閃電也沒有雷"
    monkeypatch.setenv("CAFE_DESK_WEATHER", "storm")
    desk.counter_view = False
    n3, t3 = weather_fx.strike(t2 + 2 * weather_fx.FLASH_PERIOD)
    assert not desk.update_thunder(t3 + weather_fx.thunder_delay(n3) + 0.1), "看不到窗外（咖啡機畫面）不打雷"
