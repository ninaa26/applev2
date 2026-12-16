"""Fleet health: battery and signal in words, photos due against photos received, and "heard from" apart
from "last photo", so a camera that misses two photos stands out before it goes silent."""
from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from sentinel_server import health, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture, Card, Checkin, Trap, utcnow

SLOTS = (22 * 60, 2 * 60, 5 * 60)  # three photos a night, local time


def _local(day_offset: int, minute: int, now: datetime) -> datetime:
    """UTC time of that local minute, day_offset days before today."""
    today = health.to_local(now).date() - timedelta(days=day_offset)
    return health.to_utc(datetime(today.year, today.month, today.day, minute // 60, minute % 60, tzinfo=health._tz()))


def _camera(db, tid="T2", hub="H1"):
    if db.get(Trap, hub) is None:
        services.create_trap(db, hub, kind="hub")
    services.create_trap(db, tid, kind="esp32", hub_id=hub)
    trap = db.get(Trap, tid)
    trap.created_at = utcnow() - timedelta(days=40)
    card = Card(trap_id=tid, installed_at=utcnow() - timedelta(days=40))
    db.add(card)
    db.flush()
    return trap, card


def _photos(db, trap, card, now, days=12, skip_last=0, battery=lambda d: 4.1, rssi=-60):
    """Photos at SLOTS for `days` nights, leaving out the newest `skip_last` that were due."""
    times = sorted(t for d in range(days, -1, -1) for m in SLOTS
                   for t in [_local(d, m, now)] if t <= now - health.SLOT_GRACE)
    times = times[:len(times) - skip_last] if skip_last else times
    for i, t in enumerate(times):
        db.add(Capture(trap_id=trap.id, card_id=card.id, uid=f"{trap.id}-{i}", captured_at=t, received_at=t + timedelta(minutes=3),
                       image_path="x.jpg", wake_reason="scheduled", battery_v=battery((now - t).total_seconds() / 86400),
                       meta={"device": {"rssi": rssi, "last_error": None}}, status="processed"))
    db.flush()
    return times


def test_schedule_is_read_off_the_photos_and_survives_midnight():
    now = utcnow()
    times = [_local(d, m, now) for d in range(1, 8) for m in (23 * 60 + 55, 6 * 60)] + [_local(3, 13 * 60, now)]
    times += [_local(d, 5, now) for d in (2, 4, 6)]  # the 23:55 photo some nights slipped past midnight
    slots = health.schedule(times)
    assert len(slots) == 2 and 6 * 60 in slots  # the one-off 13:00 photo isn't a slot
    assert health.schedule(times[:4]) == []  # under 3 days: no schedule yet


def test_a_camera_that_missed_two_photos_stands_out_before_it_goes_silent():
    now = _local(0, 7 * 60, utcnow())  # the morning after a night with the 2:00 and 5:00 photos missing
    with session_scope() as db:
        trap, card = _camera(db)
        _photos(db, trap, card, now, skip_last=2)
        db.add(Checkin(trap_id=trap.id, at=now - timedelta(minutes=20), rssi=-61))  # still checking in
        db.flush()
        h = health.camera(db, trap, now)
        assert not h.silent
        assert len(h.photos["slots"]) == 3
        assert h.photos["missed"] == 2 and h.photos["state"] == "late"
        assert h.problem.startswith("Awake but not sending photos: missed its last 2 photos")
        assert h.heard_at > h.photo_at
        assert h.rank < 9


def test_one_missed_photo_is_only_a_note_and_a_full_record_is_on_time():
    now = _local(0, 6 * 60 + 30, utcnow())  # fixed, so "the last photo" is the same one whenever the test runs
    with session_scope() as db:
        trap, card = _camera(db)
        _photos(db, trap, card, now, skip_last=1)
        h = health.camera(db, trap, now)
        assert h.photos["missed"] == 1 and h.photos["state"] == "on_time"
        assert h.problem == "Missed its last photo"
        trap2, card2 = _camera(db, "T3")
        _photos(db, trap2, card2, now)
        h2 = health.camera(db, trap2, now, history=True)
        assert h2.photos["state"] == "on_time" and h2.photos["missed"] == 0 and h2.problem == ""
        assert h2.photos["share"] == 1.0
        assert h2.photos["windows"][24]["due"] == 3 == h2.photos["windows"][24]["got"]
        assert len(h2.days) == health.HISTORY_DAYS and h2.days[-2]["due"] == 3


def test_battery_is_low_only_when_it_is_also_falling():
    now = utcnow()

    def at(vs):
        return [health.Reading(now - timedelta(days=len(vs) - 1 - i), v, None) for i, v in enumerate(vs)]

    assert health.battery(at([4.15, 4.14, 4.14, 4.13]), False)["words"] == "Battery full"
    steady = health.battery(at([3.55, 3.56, 3.55, 3.55]), False)
    assert steady["state"] == "good" and steady["words"] == "Battery steady"
    low = health.battery(at([3.70, 3.66, 3.62, 3.58, 3.55]), False)
    assert low["state"] == "low" and low["words"].startswith("Battery low, about")
    assert health.battery(at([3.8, 3.7, 3.6, 3.5, 3.38]), False)["state"] == "dead"
    assert health.battery(at([3.55, 3.55, 3.55]), True)["state"] == "dead"  # went quiet on a low reading
    assert health.battery([], False)["state"] == "unknown"


def test_signal_in_words():
    now = utcnow()
    rs = [health.Reading(now - timedelta(hours=i), None, v) for i, v in enumerate([-84, -82, -60, -83])]
    assert health.signal(rs, False, now, now)["words"] == "Weak signal"
    assert health.signal([health.Reading(now, None, -55)], False, now, now)["words"] == "Strong signal"
    assert health.signal(rs, True, now - timedelta(days=2), now)["state"] == "none"


def test_hub_passes_on_check_ins_of_its_own_cameras_only():
    with session_scope() as db:
        hub_key = services.create_trap(db, "H1", kind="hub")
        services.create_trap(db, "H2", kind="hub")
        services.create_trap(db, "T2", kind="esp32", hub_id="H1")
        services.create_trap(db, "T3", kind="esp32", hub_id="H2")
    client = TestClient(create_app())
    at = (utcnow() - timedelta(minutes=5)).isoformat() + "+00:00"
    heard = [{"trap_id": "T2", "at": at, "rssi": -71, "battery_v": 3.9, "error": "cam init 0x105"},
             {"trap_id": "T3", "at": at, "rssi": -50}, "junk", {"trap_id": "T2", "at": "yesterday"}]
    r = client.post("/api/v1/hub/pairing", json={"heard": heard}, headers={"Authorization": f"Bearer {hub_key}"})
    assert r.status_code == 200
    client.post("/api/v1/hub/pairing", json={"heard": heard[:1]}, headers={"Authorization": f"Bearer {hub_key}"})
    with session_scope() as db:
        rows = list(db.query(Checkin))
        assert [(c.trap_id, c.rssi, c.battery_v, c.error) for c in rows] == [("T2", -71, 3.9, "cam init 0x105")]
        assert db.get(Trap, "T2").last_seen_at is not None and db.get(Trap, "T3").last_seen_at is None


def test_missed_photos_with_no_check_in_since_is_not_called_awake():
    now = _local(0, 7 * 60, utcnow())
    with session_scope() as db:
        trap, card = _camera(db)
        _photos(db, trap, card, now, skip_last=2)
        h = health.camera(db, trap, now)
        assert h.photos["state"] == "late" and h.problem == "Missed its last 2 photos"
        assert "Nothing heard from it since its last photo" in h.hint


def test_fleet_page_shows_only_this_farms_cameras_opens_a_tile_and_is_not_public():
    from sqlalchemy import select

    from sentinel_server import auth
    from sentinel_server.models import Membership

    now = utcnow()
    with session_scope() as db:
        for owner, prefix in (("a@farm.test", "A"), ("b@farm.test", "B")):
            user = auth.add_user(db, owner, "correct horse battery", farm_name=f"Farm {prefix}")
            farm_id = db.scalar(select(Membership.farm_id).where(Membership.user_id == user.id))
            services.create_trap(db, f"{prefix}H", kind="hub", farm_id=farm_id)
            services.create_trap(db, f"{prefix}C", f"Cam {prefix}", kind="esp32", hub_id=f"{prefix}H", farm_id=farm_id)
            trap = db.get(Trap, f"{prefix}C")
            card = Card(trap_id=trap.id, installed_at=now - timedelta(days=20))
            db.add(card)
            db.flush()
            _photos(db, trap, card, now, battery=lambda d: 3.5 + 0.04 * d)  # falling: low
            db.add(Checkin(trap_id=trap.id, at=now - timedelta(minutes=10)))  # heard from, whatever the hour
    client = TestClient(create_app())
    assert client.post("/login", data={"email": "a@farm.test", "password": "correct horse battery"},
                       follow_redirects=False).status_code == 303
    page = client.get("/fleet").text
    assert "Cam A" in page and "Cam B" not in page
    assert "Battery low, about" in page
    low = client.get("/fleet?show=battery:low").text
    assert "Battery low: 1 camera" in low and "Cam A" in low
    assert "Cam A" not in client.get("/fleet?show=battery:dead").text
    assert "<form" not in page.split('<main', 1)[1].split('</main>')[0]
    with TestClient(create_app()) as visitor:  # not logged in: a logged-in person sees their farm from anywhere
        assert visitor.get("/fleet", headers={"Tailscale-Funnel-Request": "1"}).status_code == 403


def test_history_page_draws_30_days_and_keeps_to_the_viewers_farm():
    from sqlalchemy import select

    from sentinel_server import auth, fleetchart
    from sentinel_server.models import Membership

    now = utcnow()
    with session_scope() as db:
        for owner, prefix in (("a@farm.test", "A"), ("b@farm.test", "B")):
            user = auth.add_user(db, owner, "correct horse battery", farm_name=f"Farm {prefix}")
            farm_id = db.scalar(select(Membership.farm_id).where(Membership.user_id == user.id))
            services.create_trap(db, f"{prefix}H", kind="hub", farm_id=farm_id)
            services.create_trap(db, f"{prefix}C", f"Cam {prefix}", kind="esp32", hub_id=f"{prefix}H", farm_id=farm_id)
            trap = db.get(Trap, f"{prefix}C")
            trap.created_at = now - timedelta(days=20)
            card = Card(trap_id=trap.id, installed_at=now - timedelta(days=20))
            db.add(card)
            db.flush()
            _photos(db, trap, card, now, days=12, skip_last=1, rssi=-83)
            db.add(Checkin(trap_id=trap.id, at=now - timedelta(minutes=10), rssi=-83))  # heard from, whatever the hour
        h, rows = fleetchart.days_of(db, db.get(Trap, "AC"), now)
        assert len(rows) == health.HISTORY_DAYS and rows[-2]["rssi"] == -83 and rows[-2]["battery"] == 4.1
        charts = fleetchart.charts(rows)
        assert [c["key"] for c in charts] == ["photos", "battery", "signal"]
        assert charts[1]["wide"].path.startswith("M") and not charts[0]["wide"].empty
        assert sum(b["short"] for b in charts[0]["wide"].bars) >= 1  # the day with the missed photo
    client = TestClient(create_app())
    client.post("/login", data={"email": "a@farm.test", "password": "correct horse battery"})
    page = client.get("/fleet/AC")
    assert page.status_code == 200 and "Weak signal" in page.text and "<svg" in page.text
    assert client.get("/fleet/BC").status_code == 404  # another farm's camera
    assert client.get("/fleet/AH").status_code == 404  # a hub has no photo history
    with TestClient(create_app()) as visitor:  # not logged in: a logged-in person sees their farm from anywhere
        assert visitor.get("/fleet/AC", headers={"Tailscale-Funnel-Request": "1"}).status_code == 403


def test_counts_from_a_camera_that_stopped_or_missed_a_day_are_marked():
    now = _local(0, 7 * 60, utcnow())
    today = health.to_local(now).date()
    windows = {"today": (today, today), "d7": (today - timedelta(days=6), today),
               "old": (today - timedelta(days=13), today - timedelta(days=7)), "season": (today.replace(month=1, day=1), today)}
    with session_scope() as db:
        trap, card = _camera(db)
        _photos(db, trap, card, now, skip_last=2)  # the 2:00 and 5:00 photos missing
        d = health.doubts(health.camera(db, trap, now, history=True), windows, now)
        assert d["today"].startswith("No photo for") and d["season"].startswith("No photo for")
        assert "old" not in d  # a full week before
        trap2, card2 = _camera(db, "T3")
        times = _photos(db, trap2, card2, now)
        gone = [t for t in times if health.to_local(t).date() == today - timedelta(days=9)]
        db.query(Capture).filter(Capture.trap_id == "T3", Capture.captured_at.in_(gone)).delete()  # a whole day lost
        d2 = health.doubts(health.camera(db, trap2, now, history=True), windows, now)
        assert set(d2) == {"old"} and d2["old"].startswith("From ")
