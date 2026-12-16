"""The Orchard page's count table ("?" for a silent trap, never 0), finding and sorting traps, and the counts at
the top of a trap page."""
import re
from datetime import datetime, time, timedelta

from fastapi.testclient import TestClient

from sentinel_server import auth, catches, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture, Track, Trap, utcnow

PASSWORD = "correct horse battery"


def _setup():
    """Block A: T1 (CM, 2 moths today, 1 ten days ago) and T2 (CM, silent for 20 days). Block B: T3 (OFM, a photo
    today and nothing caught)."""
    today = services.local_date(utcnow())
    now = utcnow()
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        services.create_trap(db, "T1", "North gate", "Block A", kind="pi")
        services.create_trap(db, "T2", "Pond row", "Block A", kind="pi")
        services.create_trap(db, "T3", "Peach edge", "Block B", lure="OFM", kind="pi")
        for tid, ages in (("T1", (0, 10)), ("T2", (20,)), ("T3", (0,))):
            card = services.start_new_card(db, tid)
            card.installed_at = now - timedelta(days=30)
            for age in ages:
                d = today - timedelta(days=age)
                # today's photo is always recent (a fixed hour in UTC is half a day old on an evening run)
                at = now - timedelta(minutes=5) if age == 0 else datetime.combine(d, time(16, 0))
                cap = Capture(trap_id=tid, card_id=card.id, uid=f"{tid}-{age}", captured_at=at, received_at=at,
                              image_path="x.jpg", status="processed", width=100, height=100)
                db.add(cap)
                db.flush()
                if tid == "T1":
                    for _ in range(2 if age == 0 else 1):
                        db.add(Track(card_id=card.id, first_seen_at=at, last_seen_at=at, first_capture_id=cap.id,
                                     x1=0, y1=0, x2=1, y2=1, status="confirmed", review_status="auto",
                                     species="CM", species_conf=0.95))
    return today


def _login(client: TestClient) -> None:
    assert client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD},
                       follow_redirects=False).status_code == 303


def test_a_silent_trap_counts_as_unknown_not_zero():
    today = _setup()
    with session_scope() as db:
        t1 = catches.trap_counts(db, db.get_one(Trap, "T1"), today)
        t2 = catches.trap_counts(db, db.get_one(Trap, "T2"), today)
        assert (t1.counts["today"], t1.counts["d7"], t1.counts["d14"]) == (2, 2, 3)
        assert t1.counts["season"] == (3 if (today - timedelta(days=10)).year == today.year else 2)
        assert t2.counts["today"] is None and t2.counts["d7"] is None and t2.counts["d14"] is None
        assert t2.last_heard == today - timedelta(days=20)
        table = catches.count_table(db, [db.get_one(Trap, t) for t in ("T1", "T2", "T3")], today)
        a = dict(table[0]["avg"]["d7"])["CM"]
        assert table[0]["block"] == "Block A" and (a.value, a.traps, a.of) == (2.0, 1, 2)  # T2 left out, not 0
        assert dict(table[1]["avg"]["today"])["OFM"].value == 0.0


def test_the_count_table_on_the_orchard_page():
    today = _setup()
    with TestClient(create_app()) as client:
        _login(client)
        page = client.get("/").text
        table = page[page.index('id="counts"'):page.index('id="week"')]
        assert "Past 14 days" in table and "Block A" in table and "Block B" in table
        pond = table[table.index("Pond row"):]
        assert re.search(r'class="ap-silent"[^>]*>\? <span class="sub">last ' + (today - timedelta(days=20)).strftime("%b %-d"), pond)
        assert "2.0<span class=\"ap-of\"" in table  # Block A's CM average, of 1 trap
        assert "of 3 traps sent a photo in the last 24 hours" in table


def test_finding_and_sorting_traps():
    _setup()
    with TestClient(create_app()) as client:
        _login(client)

        def listed(url: str) -> list[str]:
            page = client.get(url).text
            part = page[page.index('id="traps"'):page.index("Recent events")]
            return re.findall(r'class="name" href="/traps/(T\d)"', part)

        assert listed("/") == ["T1", "T2", "T3"]
        assert listed("/?q=pond") == ["T2"] and listed("/?q=t3") == ["T3"]
        assert listed("/?sort=name") == ["T1", "T3", "T2"]  # North gate, Peach edge, Pond row
        assert listed("/?sort=last") == ["T2", "T1", "T3"]  # oldest photo first
        assert listed("/?sort=catch")[0] == "T1"
        assert listed("/?only=silent") == ["T2"]
        page = client.get("/").text
        assert re.search(r"Silent <b>1</b>", page) and re.search(r"All <b>3</b>", page)
        assert "No trap matches" in client.get("/?q=zzz").text
        assert client.get("/?sort=bogus&only=bogus").status_code == 200


def test_the_top_of_a_trap_page():
    _setup()
    with TestClient(create_app()) as client:
        _login(client)
        page = client.get("/traps/T1").text
        assert re.search(r'class="big">2</span> <span class="ap-body">new codling moths today', page)
        assert "3 on this liner" in page
        silent = client.get("/traps/T2").text
        assert 'class="big">?</span>' in silent and "no usable photo yet, last heard" in silent
