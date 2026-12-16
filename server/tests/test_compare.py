"""Comparing traps: a line per trap or per block, gaps for weeks with no photo, the season or the whole year,
and the page (public like Weekly catches, with no forms)."""
import itertools
from datetime import date, datetime, time, timedelta

from fastapi.testclient import TestClient

from sentinel_server import auth, catches, compare, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture, Track, utcnow

PASSWORD = "correct horse battery"
_n = itertools.count()


def _photo(db, trap_id, day, moths=0):
    card = services.open_card(db, trap_id) or services.start_new_card(db, trap_id, at=datetime.combine(day, time(8)))
    at = datetime.combine(day, time(17))
    cap = Capture(trap_id=trap_id, card_id=card.id, uid=f"{trap_id}-{next(_n)}", captured_at=at, received_at=at,
                  image_path="x.jpg", status="processed", width=100, height=100)
    db.add(cap)
    db.flush()
    for _ in range(moths):
        db.add(Track(card_id=card.id, first_seen_at=at, last_seen_at=at, first_capture_id=cap.id, x1=0, y1=0, x2=1,
                     y2=1, status="confirmed", review_status="auto", species="CM", species_conf=0.95))


def _three_weeks():
    """T1 and T2 in Block A, T3 in Block B; three weeks back to last week, T2 missing the middle one."""
    last = catches.week_ending(services.local_date(utcnow())) - timedelta(weeks=1)
    weeks = [last - timedelta(weeks=2), last - timedelta(weeks=1), last]
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        services.create_trap(db, "T1", "North gate", "Block A", kind="pi")
        services.create_trap(db, "T2", "Pond row", "Block A", kind="pi")
        services.create_trap(db, "T3", "Shed", "Block B", kind="pi")
        for i, w in enumerate(weeks):
            _photo(db, "T1", w - timedelta(days=2), moths=2 * (i + 1))  # 2, 4, 6
            if i != 1:
                _photo(db, "T2", w - timedelta(days=2), moths=4)  # 4, -, 4
            _photo(db, "T3", w - timedelta(days=2), moths=1)
    return weeks


def test_a_line_per_trap_with_a_gap_for_a_missed_week():
    weeks = _three_weeks()
    with session_scope() as db:
        c = compare.build(db, services.camera_traps(db), "CM", weeks)
        assert [(s.name, s.values) for s in c.series] == [("North gate", [2, 4, 6]), ("Pond row", [4, None, 4]),
                                                          ("Shed", [1, 1, 1])]
        assert c.act == 5 and c.ymax == 6 and c.has_data
        g = compare.geometry(c, 860)
        pond = g["lines"][1]
        assert pond["paths"] == [] and len(pond["dots"]) == 2  # two single weeks either side of the gap
        assert len(g["lines"][0]["paths"]) == 1 and g["lines"][0]["paths"][0].count("L") == 2
        assert [t for _, t in g["yticks"]] == ["0", "3", "6"]  # whole numbers


def test_a_line_per_block_is_the_average_over_traps_with_a_photo():
    weeks = _three_weeks()
    with session_scope() as db:
        c = compare.build(db, services.camera_traps(db), "CM", weeks, by="block")
        assert [(s.name, s.values, s.n_traps) for s in c.series] == [("Block A", [3, 4, 5], 2), ("Block B", [1, 1, 1], 1)]


def test_weeks_for_the_season_and_the_year():
    today = date(2026, 7, 1)
    season = compare.weeks_for(2026, "season", today)
    assert season[0] == date(2026, 5, 3) and season[-1] == date(2026, 7, 5)  # stops at this week
    assert compare.weeks_for(2025, "season", today)[-1] == date(2025, 10, 5)  # the week holding Sep 30
    assert compare.weeks_for(2027, "season", today) == []
    assert compare.weeks_for(2026, "year", today)[0] == date(2026, 1, 4)


def test_the_page_falls_back_to_the_whole_year_and_filters_by_block():
    weeks = _three_weeks()
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get("/compare").text
        today = services.local_date(utcnow())
        in_season = any(w in compare.weeks_for(today.year, "season", today) for w in weeks)
        assert ('aria-current="page">May to September' in page) == in_season
        assert "North gate" in page and "Shed" in page and "act figure of 5" in page
        page = client.get("/compare?span=year&block=Block+B").text
        assert "Shed" in page and "North gate" not in page
        page = client.get("/compare?span=year&by=block").text
        assert "Block A</a> <span class=\"ap-caption\">(2 traps)" in page
        assert client.get("/compare?year=1999&span=nonsense&by=nonsense").status_code == 200
    with TestClient(create_app()) as visitor:  # public, like Weekly catches
        page = visitor.get("/compare?span=year", headers={"Tailscale-Funnel-Request": "1"}).text
        assert "North gate" in page and "<form" not in page
