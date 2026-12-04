"""The trap's timing chart: bars with "no photo" kept apart from 0, unconfirmed catches, running total and 7-day
average, weekly bars with threshold lines, degree days since biofix with a projection, markers, the two
drawings, the table under it, and the picture download."""
import re
from datetime import datetime, time, timedelta

from fastapi.testclient import TestClient

from sentinel_server import auth, chart, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture, Track, Trap, WeatherDay, utcnow

PASSWORD = "correct horse battery"


def _setup():
    """T1 (CM, Block A): a photo every day for 100 days except days 3-4 ago; 2 sure moths 2 days ago, 1 unsure
    yesterday, 6 in a week 70 days ago; biofix set 80 days ago; NEWA weather at 10 DD50 a day."""
    today = services.local_date(utcnow())
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        services.create_trap(db, "T1", "North gate", "Block A", kind="pi")
        trap = db.get_one(Trap, "T1")
        trap.biofix_date = today - timedelta(days=80)
        card = services.start_new_card(db, "T1")
        card.installed_at = datetime.combine(today - timedelta(days=100), time(12))
        caps = {}
        for age in range(100):
            if age in (3, 4):
                continue
            d = today - timedelta(days=age)
            at = min(utcnow() - timedelta(minutes=5), datetime.combine(d, time(16)))
            caps[age] = Capture(trap_id="T1", card_id=card.id, uid=f"c{age}", captured_at=at, received_at=at,
                                image_path="x.jpg", status="processed", width=100, height=100)
            db.add(caps[age])
        db.flush()
        for age, n, status in ((2, 2, "auto"), (1, 1, "review"), (70, 6, "auto")):
            for _ in range(n):
                db.add(Track(card_id=card.id, first_seen_at=caps[age].captured_at, last_seen_at=caps[age].captured_at,
                             first_capture_id=caps[age].id, x1=0, y1=0, x2=1, y2=1, status="confirmed",
                             review_status=status, species="CM", species_conf=0.95 if status == "auto" else 0.6))
        for age in range(120):
            db.add(WeatherDay(source="newa:Test", day=today - timedelta(days=age), tmax_f=70.0, tmin_f=50.0))
    return today


def _login(client: TestClient) -> None:
    assert client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD},
                       follow_redirects=False).status_code == 303


def test_daily_bars_keep_no_photo_apart_from_zero():
    today = _setup()
    with session_scope() as db:
        c = chart.build(db, db.get_one(Trap, "T1"), today - timedelta(days=6), today)
        by_day = {b.start: b for b in c.bars}
        assert c.unit == "day" and len(c.bars) == 7
        assert by_day[today - timedelta(days=3)].n is None and by_day[today - timedelta(days=5)].n == 0
        two = by_day[today - timedelta(days=2)]
        assert (two.n, two.sure, two.unsure) == (2, 2, 0)
        one = by_day[today - timedelta(days=1)]
        assert (one.n, one.unsure) == (1, 1) and by_day[today].today
        assert c.stats["new"] == 3 and c.stats["missing"] == 2 and c.stats["unsure"] == 1
        total = chart.build(db, db.get_one(Trap, "T1"), today - timedelta(days=6), today, "total")
        assert [b.n for b in total.bars][-3:] == [2, 3, 3]
        avg = chart.build(db, db.get_one(Trap, "T1"), today - timedelta(days=6), today, "avg")
        assert avg.bars[-1].n == round(3 / 5, 1)  # 3 moths over the 5 days of the last 7 with a photo


def test_degree_days_since_biofix_are_projected_past_today():
    today = _setup()
    with session_scope() as db:
        c = chart.build(db, db.get_one(Trap, "T1"), today - timedelta(days=29), today)
        assert c.biofix == today - timedelta(days=80) and c.rate == 10
        assert c.dd[today] == 810  # 81 days at 10 DD50, counting the biofix day
        assert len(c.dd_projected) == chart.PROJECT_DAYS and c.dd_projected[today + timedelta(days=1)] == 820
        assert [m.kind for m in c.markers if m.kind in ("biofix", "first")] == []  # both before this window
        g = chart.geometry(c, 360)
        assert g["narrow"] and len(g["xlabels"]) <= 5 and g["proj_path"].startswith("M")
        assert chart.geometry(c, 860)["milestones"] == []  # every CM milestone was passed before this window
        early = chart.build(db, db.get_one(Trap, "T1"), today - timedelta(days=85), today - timedelta(days=50))
        assert [m["on"] for m in chart.geometry(early, 860)["milestones"]][:1] == [today - timedelta(days=76)]  # 50 DD


def test_weekly_bars_carry_threshold_levels_and_lines():
    today = _setup()
    with session_scope() as db:
        c = chart.build(db, db.get_one(Trap, "T1"), today - timedelta(days=100), today)
        assert c.unit == "week" and c.lines == [(3.0, "watch"), (5.0, "act")]
        hot = [b for b in c.bars if b.level == "act"]
        assert len(hot) == 1 and hot[0].n == 6
        assert any(m.kind == "biofix" for m in c.markers) and any(m.kind == "liner" for m in c.markers)
        assert c.bands  # the week over 5 opened a Modified PETE window 20-25 days later


def test_the_chart_on_the_trap_page_and_as_a_picture():
    today = _setup()
    with TestClient(create_app()) as client:
        _login(client)
        page = client.get("/traps/T1?period=7").text
        assert "Codling moth: 3 new in this period" in page
        assert page.count('<svg class="ap-tchart') == 2  # a narrow and a wide drawing
        assert "no usable photo" in page and "1 not yet confirmed" in page
        assert f'/traps/T1/photos?from={(today - timedelta(days=2)).isoformat()}&amp;to=' in page
        table = page[page.index("Every number in the chart"):]
        assert re.search(r"– <span class=\"ap-faint\">no photo</span>", table) and "(projected)" in table
        assert "Running total" in client.get("/traps/T1?period=7&mode=total").text
        chosen = client.get(f"/traps/T1?period=dates&start={(today - timedelta(days=99)).isoformat()}"
                            f"&end={today.isoformat()}").text
        assert "per week" in chosen and "Act 5" in chosen
        assert client.get("/traps/T1?period=dates&start=nonsense&end=x").status_code == 200
        r = client.get("/traps/T1/chart.svg?period=7")
        assert r.headers["content-type"].startswith("image/svg+xml") and "attachment" in r.headers["content-disposition"]
        assert r.text.startswith("<?xml") and 'xmlns="http://www.w3.org/2000/svg"' in r.text
        photos = client.get(f"/traps/T1/photos?from={(today - timedelta(days=2)).isoformat()}").text
        assert "1 photo from" in photos
        assert "0 photos from" in client.get(f"/traps/T1/photos?from={(today - timedelta(days=3)).isoformat()}").text
    with TestClient(create_app()) as visitor:
        page = visitor.get("/traps/T1", headers={"Tailscale-Funnel-Request": "1"}).text
        assert "<form" not in page and "ap-tchart" in page


def test_stage_strip_and_temperature_band():
    today = _setup()
    with session_scope() as db:
        early = chart.build(db, db.get_one(Trap, "T1"), today - timedelta(days=85), today - timedelta(days=50))
        # 10 DD50 a day from the biofix 80 days ago (the biofix day counts): 50 on its 5th day, 220 on its 22nd
        assert [(a, b, name) for a, b, name in early.stages] == [
            (today - timedelta(days=80), today - timedelta(days=77), "1st flight"),
            (today - timedelta(days=76), today - timedelta(days=60), "Egg laying"),
            (today - timedelta(days=59), today - timedelta(days=50), "Egg hatch")]
        assert early.temps[today - timedelta(days=60)] == (70.0, 50.0) and not early.temps_forecast
        g = chart.geometry(early, 360)
        assert len(g["stages"]) == 3 and g["temp"]["lo"] == 50 and g["temp"]["hi"] == 70
        assert g["xlabel_y"] > g["temp"]["y"] + g["temp"]["h"] and g["strip_y"] >= 0
        assert chart.stage_at("OBLR", 600) == "Larvae in terminals" and chart.stage_at("PC", 10) == ""
        assert chart.span_temps(early.temps, today - timedelta(days=60), today - timedelta(days=54)) == (70.0, 50.0)
    with TestClient(create_app()) as client:
        _login(client)
        page = client.get("/traps/T1?period=7").text
        assert 'class="s-stages"' in page and 'class="s-temps"' in page and "Low, high °F" in page
        assert "Stage, from degree days since biofix: 2nd generation" not in page  # 810 DD: still egg hatch
        assert "Stage, from degree days since biofix: Egg hatch" in page and "<td class=\"n\">50, 70</td>" in page
