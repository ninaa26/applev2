"""Weekly catches: "-" for a week with no photo and 0 for a watched week with no catch, block averages per trap,
moths a day, first and sustained capture, and downloads that match the page."""
import csv
import io
import re
from datetime import datetime, time, timedelta

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from sentinel_server import auth, catches, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture, Track, Trap, utcnow

PASSWORD = "correct horse battery"


def _at(d) -> datetime:
    return datetime.combine(d, time(16, 0))  # 16:00 UTC: the same day in New York


def _setup() -> list:
    """T1 and T2 in Block A, T3 in Block B (an OFM trap). Weeks W[0..2] are the last three, W[2] this one.
    T1: photos in W0 and W2 but none in W1; 3 CM in W0. T2: photos every day; 1 CM in W1."""
    today = services.local_date(utcnow())
    w = catches.weeks_back(3, today)
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        services.create_trap(db, "T1", "North gate", "Block A", kind="pi")
        services.create_trap(db, "T2", "Pond row", "Block A", kind="pi")
        services.create_trap(db, "T3", "Peach edge", "Block B", lure="OFM", kind="pi")
        for tid in ("T1", "T2", "T3"):
            card = services.start_new_card(db, tid)
            card.installed_at = _at(w[0] - timedelta(days=7))
            days = [w[0] - timedelta(days=6) + timedelta(days=i) for i in range((today - w[0]).days + 7)]
            for d in days:
                if tid == "T1" and w[1] - timedelta(days=6) <= d <= w[1]:
                    continue  # offline all of week 1
                db.add(Capture(trap_id=tid, card_id=card.id, uid=f"{tid}{d}", captured_at=_at(d), image_path="x.jpg",
                               status="processed", width=100, height=100))
            db.flush()

            def moth(day, tid=tid, card=card):
                cap = db.query(Capture).filter_by(trap_id=tid, uid=f"{tid}{day}").one()
                db.add(Track(card_id=card.id, first_seen_at=cap.captured_at, last_seen_at=cap.captured_at,
                             first_capture_id=cap.id, x1=0, y1=0, x2=1, y2=1, status="confirmed",
                             review_status="auto", species="CM", species_conf=0.95))
            if tid == "T1":
                for _ in range(3):
                    moth(w[0] - timedelta(days=2))
            if tid == "T2":
                moth(w[1] - timedelta(days=3))
    return w


def _login(client: TestClient) -> None:
    assert client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD},
                       follow_redirects=False).status_code == 303


def test_a_dash_for_a_week_with_no_photo_and_zero_for_a_quiet_week():
    w = _setup()
    with session_scope() as db:
        t1 = catches.trap_weeks(db, db.get_one(Trap, "T1"), "CM", w)
        t2 = catches.trap_weeks(db, db.get_one(Trap, "T2"), "CM", w)
        assert t1.counts == {w[0]: 3, w[1]: None, w[2]: 0}
        assert t2.counts == {w[0]: 0, w[1]: 1, w[2]: 0}
        a = catches.average([t1, t2], w[1])
        assert (a.value, a.traps) == (1.0, 1)  # T1 wasn't watched: not counted as 0
        assert catches.average([t1, t2], w[0]).value == 1.5  # an average per trap, never a sum
        per_day = catches.trap_weeks(db, db.get_one(Trap, "T1"), "CM", w, per_day=True)
        assert per_day.counts[w[0]] == round(3 / 7, 1)


def test_the_week_table_page():
    _setup()
    with TestClient(create_app()) as client:
        _login(client)
        page = client.get("/weeks?span=4").text
        assert "Codling moth, moths a week per trap" in page
        assert "Block A" in page and "North gate" in page and "Peach edge" not in page  # an OFM trap
        assert "1 trap with another lure" in page
        row = page[page.index("North gate"):page.index("Pond row")]
        assert re.search(r'title="No usable photo that week">–', row)
        assert "1.0<span class=\"ap-of\"" in page  # Block A in week 1: the average of 1 trap
        assert "Oriental fruit moth" in client.get("/weeks?species=OFM").text
        assert "moths a day" in client.get("/weeks?per=day").text


def test_the_weekly_download_matches_the_page():
    w = _setup()
    start = (w[0] - timedelta(days=6)).isoformat()
    with TestClient(create_app()) as client:
        _login(client)
        r = client.get(f"/export/weekly.csv?species=CM&start={start}")
        assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
        rows = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
        got = {(x["trap"], x["week ending"]): x["moths"] for x in rows if x["trap"] in ("T1", "T2")}
        assert got == {("T1", w[0].isoformat()): "3", ("T1", w[1].isoformat()): "-", ("T1", w[2].isoformat()): "0",
                       ("T2", w[0].isoformat()): "0", ("T2", w[1].isoformat()): "1", ("T2", w[2].isoformat()): "0"}
        assert {x["block"] for x in rows} == {"Block A", "Block B"}

        book = load_workbook(io.BytesIO(client.get(f"/export/weekly.xlsx?species=CM&start={start}").content))
        sheet = [list(r) for r in book.active.iter_rows(values_only=True)]
        assert sheet[0][:6] == ["block", "trap", "trap name", "species", "week ending", "moths"]
        assert ["Block A", "T1", "North gate", "CM", w[1].isoformat(), "-", 0] in sheet

        daily = list(csv.reader(io.StringIO(client.get(f"/export/daily.csv?start={start}").content.decode("utf-8-sig"))))
        t1_offline = [x for x in daily if x[1] == "T1" and x[3] == (w[1] - timedelta(days=2)).isoformat()][0]
        assert t1_offline[4] == "no" and t1_offline[5] == "-"

        biofix = list(csv.DictReader(io.StringIO(client.get("/export/biofix.csv").content.decode("utf-8-sig"))))
        t1 = [x for x in biofix if x["trap"] == "T1"][0]
        assert t1["first capture"] == (w[0] - timedelta(days=2)).isoformat() and t1["species"] == "CM"

        assert client.get("/export/weekly.csv?start=2026-13-01").status_code == 422
        assert client.get("/export/nope.csv").status_code == 404


def test_downloads_stay_with_the_farm():
    _setup()
    with session_scope() as db:
        auth.add_user(db, "b@other.test", PASSWORD, name="Bo", farm_name="Berry Lane")
    with TestClient(create_app()) as client:
        assert client.post("/login", data={"email": "b@other.test", "password": PASSWORD},
                           follow_redirects=False).status_code == 303
        body = client.get("/export/daily.csv").content.decode("utf-8-sig")
        assert "T1" not in body and body.startswith("block,trap")
        assert client.get("/export/daily.csv?trap=T1").status_code == 404
    with TestClient(create_app()) as visitor:
        assert visitor.get("/export/daily.csv", headers={"Tailscale-Funnel-Request": "1"}).status_code == 403
        r = visitor.get("/weeks", headers={"Tailscale-Funnel-Request": "1"})
        assert r.status_code == 200 and "/export/" not in r.text  # the table is public, the downloads aren't
