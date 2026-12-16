"""The orchard's chart for one pest on the Weekly catches page: each week the average per trap over the traps
with a photo, Cornell's threshold colours and lines, and the degree days of the farm's earliest biofix."""
from datetime import datetime, time, timedelta

from fastapi.testclient import TestClient

from sentinel_server import catches, chart, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture, Track, Trap, WeatherDay, utcnow


def _photo(db, trap_id, day, moths=0):
    card = services.open_card(db, trap_id) or services.start_new_card(db, trap_id)
    at = min(utcnow() - timedelta(minutes=5), datetime.combine(day, time(16)))
    cap = Capture(trap_id=trap_id, card_id=card.id, uid=f"{trap_id}-{day}", captured_at=at, received_at=at,
                  image_path="x.jpg", status="processed", width=100, height=100)
    db.add(cap)
    db.flush()
    for _ in range(moths):
        db.add(Track(card_id=card.id, first_seen_at=at, last_seen_at=at, first_capture_id=cap.id, x1=0, y1=0, x2=1,
                     y2=1, status="confirmed", review_status="auto", species="CM", species_conf=0.95))


def _setup():
    """Last full week: A caught 8, B caught 2, C had no photo; this week A caught 1. A's biofix is the earliest."""
    today = services.local_date(utcnow())
    last_week = catches.week_ending(today) - timedelta(days=7)
    with session_scope() as db:
        for tid, block in (("A", "Block 1"), ("B", "Block 1"), ("C", "Block 2")):
            services.create_trap(db, tid, f"Trap {tid}", block, kind="pi")
        db.get_one(Trap, "A").biofix_date = today - timedelta(days=30)
        db.get_one(Trap, "B").biofix_date = today - timedelta(days=20)
        _photo(db, "A", last_week - timedelta(days=2), moths=8)
        _photo(db, "B", last_week - timedelta(days=2), moths=2)
        _photo(db, "A", today, moths=1)
        _photo(db, "C", today)
        for age in range(60):
            db.add(WeatherDay(source="newa:Test", day=today - timedelta(days=age), tmax_f=70.0, tmin_f=50.0))
    return today, last_week


def test_each_week_is_the_average_over_traps_with_a_photo():
    today, last_week = _setup()
    with session_scope() as db:
        traps = services.camera_traps(db)
        oc = chart.build_orchard(db, traps, "CM", today - timedelta(days=34), today)
        assert oc is not None and oc.n_traps == 3 and oc.unit == "week" and "3 traps" in oc.title
        week = {b.end: b for b in oc.bars}
        assert week[last_week].n == 5 and week[last_week].sure == 10  # (8 + 2) / 2: C had no photo, so not 0
        assert week[last_week].level == "act" and oc.lines == [(3.0, "watch"), (5.0, "act")]
        assert week[catches.week_ending(today)].n == 0.5  # A's 1 and C's 0 this week
        assert oc.trap.id == "A" and oc.biofix == today - timedelta(days=30) and oc.dd[today] == 310
        assert sorted(m.kind for m in oc.markers) == ["biofix", "first"] and not oc.bands  # A set its biofix by hand
        assert chart.build_orchard(db, traps, "OBLR", today - timedelta(days=27), today) is None  # no OBLR traps


def test_the_chart_on_the_weekly_page_public_too():
    _, last_week = _setup()
    with TestClient(create_app()) as visitor:
        page = visitor.get("/weeks?species=CM&span=4", headers={"Tailscale-Funnel-Request": "1"}).text
        assert 'id="orchard-chart"' in page and page.count('<svg class="ap-tchart') == 2
        assert "Across the orchard: average a trap each week" in page and "<form" not in page
        assert "/traps//photos" not in page  # the orchard's bars aren't links to one trap's photos
        table = page[page.index("The chart's numbers"):]
        assert f"{(last_week - timedelta(days=6)).strftime('%b %-d')} to {last_week.strftime('%b %-d')}" in table
        assert visitor.get("/weeks?species=CM&span=season", headers={"Tailscale-Funnel-Request": "1"}).status_code == 200
