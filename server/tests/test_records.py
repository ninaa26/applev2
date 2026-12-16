"""Records for audits: the weekly scouting report (catch, threshold used, biofix, DD, who checked), its CSV, a
block's season record, NEWA's biofix sheet, and removed traps kept in them."""
import csv
import io
import itertools
from datetime import date, datetime, time, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from sentinel_server import auth, catches, records, report, services, sprays
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Block, Capture, Review, Track, Trap, utcnow

PASSWORD = "correct horse battery"
_n = itertools.count()


def _photo(db, trap_id, day, moths=0):
    card = services.open_card(db, trap_id) or services.start_new_card(db, trap_id, at=datetime.combine(day, time(8)))
    at = datetime.combine(day, time(17))
    cap = Capture(trap_id=trap_id, card_id=card.id, uid=f"{trap_id}-{next(_n)}", captured_at=at, received_at=at,
                  image_path="x.jpg", status="processed", width=100, height=100)
    db.add(cap)
    db.flush()
    tracks = [Track(card_id=card.id, first_seen_at=at, last_seen_at=at, first_capture_id=cap.id, x1=0, y1=0, x2=1,
                    y2=1, status="confirmed", review_status="auto", species="CM", species_conf=0.95) for _ in range(moths)]
    db.add_all(tracks)
    db.flush()
    return tracks


def _farm() -> date:
    """Last full week: North gate 6 CM (Sam confirmed one on Wednesday), Shed removed but with a photo that week,
    Old pole removed before it. Returns the week's Sunday."""
    week = report.last_full_week(services.local_date(utcnow()))
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        sam = auth.add_user(db, "scout@farm.test", PASSWORD, name="Sam", role="scout")
        services.create_trap(db, "T1", "North gate", "Block A")
        services.create_trap(db, "T2", "Shed", "Block A")
        services.create_trap(db, "T3", "Old pole", "Block A")
        tracks = _photo(db, "T1", week - timedelta(days=4), 6)
        db.add(Review(track_id=tracks[0].id, label="CM", user_id=sam.id,
                      created_at=datetime.combine(week - timedelta(days=4), time(18))))
        _photo(db, "T2", week - timedelta(days=3), 1)
        _photo(db, "T3", week - timedelta(weeks=3), 2)
        for tid in ("T2", "T3"):
            db.get_one(Trap, tid).retired_at = utcnow()
    return week


def test_the_scouting_report_and_its_csv():
    week = _farm()
    with session_scope() as db:
        rows = records.scouting(db, records.cameras(db, None), week)
        assert [r.trap.id for r in rows] == ["T1", "T2"]  # Old pole is gone and was silent that week
        gate = rows[0]
        assert (gate.catch, gate.level.state, gate.level.act, gate.checked) == (6, "act", 5, ["Sam"])
        assert gate.last_photo == week - timedelta(days=4)
        assert records.checked_by(db, db.get_one(Trap, "T1"), week + timedelta(weeks=1)) == []
        head, out = records.scouting_rows(rows, week)
        line = dict(zip(head, out[0], strict=True))
        assert (line["catch"], line["act at"], line["checked by"]) == (6, "5", "camera; Sam")


def test_the_season_record_and_the_biofix_sheet():
    week = _farm()
    with session_scope() as db:
        block = db.scalar(select(Block))
        sprays.add(db, block, {"product": "Altacor", "pest": "CM"}, week, None)
        s = records.season(db, block, week.year, services.local_date(utcnow()))
        assert week in s.weeks and catches.week_ending(date(week.year, 6, 1)) in s.weeks
        gate = next(r for r in s.traps if r["trap"].id == "T1")
        assert gate["counts"][s.weeks.index(week)] == 6 and gate["total"] == 6
        assert [x.product for x in s.sprays] == ["Altacor"]
        sheet = records.biofix_sheet(db, records.cameras(db, None), week.year)
        assert [r["trap"].id for r in sheet] == ["T1", "T3", "T2"]  # by name; removed traps with a catch stay
        assert sheet[0]["first"] == week - timedelta(days=4) and sheet[0]["biofix"] is None


def test_the_pages():
    week = _farm()
    with TestClient(create_app()) as client:
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get(f"/records?week={week}").text
        assert "North gate" in page and "since removed" in page and "Camera; Sam" in page
        assert "act at 5, watch at 3" in page
        r = client.get(f"/records/scouting.csv?week={week}")
        assert f"scouting-report-{week}.csv" in r.headers["content-disposition"]
        assert next(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))[0] == "week start"
        assert "Weekly counts" in client.get("/records?show=season").text
        assert "first capture" in client.get(f"/records?show=biofix&year={week.year}").text
        assert client.get("/records?week=soon").status_code == 422
        assert client.get("/records?show=nonsense&year=1999").status_code == 200
    with TestClient(create_app()) as visitor:
        assert visitor.get("/records", headers={"Tailscale-Funnel-Request": "1"}).status_code == 403
