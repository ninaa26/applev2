"""Spray weather by hour: each hour rated against Oregon State's drift limits, runs of fine hours, the block page."""
from datetime import datetime, timedelta
from unittest import mock

from fastapi.testclient import TestClient
from sqlalchemy import select

from sentinel_server import auth, services, sprayweather
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Block, Trap, WeatherHours

PASSWORD = "correct horse battery"
T0 = datetime(2026, 6, 10, 6)


def _hour(at=T0, temp=60.0, rh=70.0, wind=5.0, rain=0.0, pct=10.0):
    return sprayweather.rate(sprayweather.Hour(at, temp, rh, wind, None, rain, pct))


def test_each_hour_against_the_limits():
    assert _hour().state == "fine" and _hour().why == []
    assert _hour(wind=12).state == "no"
    assert _hour(rain=0.4).state == "no" and _hour(pct=60).state == "no"
    calm = _hour(wind=1)
    assert calm.state == "possible" and "inversion" in calm.why[0]
    assert _hour(temp=78).state == "possible" and _hour(rh=30).state == "possible"
    windy_and_hot = _hour(wind=15, temp=80)
    assert windy_and_hot.state == "no" and len(windy_and_hot.why) == 2  # every reason, the worst first
    assert _hour(temp=None, rh=None, wind=None, pct=None, rain=None).state == "fine"


def test_runs_of_fine_hours():
    winds = [5, 5, 12, 5, 5, 5, 1, 5]
    hours = [_hour(T0 + timedelta(hours=i), wind=w) for i, w in enumerate(winds)]
    assert sprayweather.windows(hours) == [(T0, T0 + timedelta(hours=2)), (T0 + timedelta(hours=3), T0 + timedelta(hours=6))]
    assert sprayweather.windows(hours, min_hours=3) == [(T0 + timedelta(hours=3), T0 + timedelta(hours=6))]
    days = sprayweather.days([_hour(T0 + timedelta(hours=i)) for i in range(30)])
    assert [len(hs) for _, hs in days] == [18, 12]


def test_the_block_page_draws_the_next_two_days():
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        services.create_trap(db, "T1", "North gate", "Block A")
        db.get_one(Trap, "T1").lat, db.get_one(Trap, "T1").lon = 42.45, -76.48
        block_id = db.scalar(select(Block.id))
    now = datetime(2026, 6, 10, 5, 30)
    canned = {"hourly": {"time": [(now.replace(minute=0) + timedelta(hours=i)).isoformat(timespec="minutes")
                                  for i in range(72)],
                         "temperature_2m": [60] * 72, "relative_humidity_2m": [70] * 72,
                         "wind_speed_10m": [5] * 10 + [14] * 62, "wind_gusts_10m": [9] * 72,
                         "precipitation": [0] * 72, "precipitation_probability": [0] * 72}}
    with mock.patch.object(sprayweather.weather, "_get_json", return_value=canned):
        with session_scope() as db:
            assert sprayweather.refresh(db) == 72
            assert db.scalar(select(WeatherHours.place)) == "42.45,-76.48"
    with TestClient(create_app()) as client, mock.patch.object(sprayweather, "local_now", return_value=now):
        client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD})
        page = client.get(f"/blocks/{block_id}").text
        assert "Spray weather, next 48 hours" in page
        assert "Fine to spray: Wed 5 AM to 3 PM." in page
        assert page.count('class="ap-sw-h ') == 48 and "wind 14 mph, over 9" in page


def test_stretches_that_arent_fine_say_why():
    plan = [(5, 0), (14, 0), (15, 0.2), (1, 0), (1, 0), (5, 0)]
    hours = [_hour(T0 + timedelta(hours=i), wind=w, rain=r) for i, (w, r) in enumerate(plan)]
    assert sprayweather.stretches(hours) == [
        ("no", T0 + timedelta(hours=1), T0 + timedelta(hours=3), ["wind over 9 mph", "rain"]),
        ("possible", T0 + timedelta(hours=3), T0 + timedelta(hours=5), ["still air (inversion?)"])]
