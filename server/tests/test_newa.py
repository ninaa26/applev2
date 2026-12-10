"""The nearest NEWA station as a second degree-day line: picking the station, storing its days (season once,
then the last few), and the line, caption and table column on the trap's chart. NEWA itself is faked."""
import json
from datetime import date, datetime, timedelta

from fastapi.testclient import TestClient

from sentinel_server import auth, chart, newa, services
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Trap, WeatherDay, utcnow
from sentinel_server.pipeline import worker

PASSWORD = "correct horse battery"
STATIONS = [
    {"id": "near off", "name": "Closed", "lat": 42.451, "lon": -76.481, "activeStatus": False, "elems": {"temp": 23}},
    {"id": "near norain", "name": "Rain only", "lat": 42.451, "lon": -76.481, "activeStatus": True, "elems": {"prcp": 5}},
    {"id": "ithaca newa", "name": "Ithaca", "lat": 42.46, "lon": -76.49, "activeStatus": True, "elems": {"temp": 23},
     "affiliation": "Cornell"},
    {"id": "far newa", "name": "Far away", "lat": 43.5, "lon": -76.48, "activeStatus": True, "elems": {"temp": 23}},
]


def _fake_newa(monkeypatch):
    """NEWA stand-in: the list above, and a station day of 64/44 °F (BE DD50 about 4) for every day asked for."""
    calls = []

    def get(url):
        calls.append(url)
        return STATIONS

    def post(url, body):
        calls.append(body["sdate"])
        start = datetime.strptime(body["sdate"][:8], "%Y%m%d").date()
        today = services.local_date(utcnow())
        rows = [[f"{start + timedelta(days=i)}T23:59:59-05:00", "0.00", "64.0", "44.0"]
                for i in range((today - start).days + 1)]
        return {"dlyFields": ["date", "prcp", "maxt", "mint"], "dlyData": rows}

    monkeypatch.setattr(newa, "_get", get)
    monkeypatch.setattr(newa, "_post", post)
    return calls


def _setup():
    today = services.local_date(utcnow())
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        services.create_trap(db, "T1", "North gate", "Block A", kind="pi")
        trap = db.get_one(Trap, "T1")
        trap.lat, trap.lon = 42.45, -76.48
        trap.biofix_date = today - timedelta(days=10) if today.timetuple().tm_yday > 15 else None
        for age in range(40):
            db.add(WeatherDay(source="newa:Imported", day=today - timedelta(days=age), tmax_f=70.0, tmin_f=50.0))
    return today


def test_the_nearest_active_station_that_measures_temperature():
    assert newa.nearest(STATIONS, 42.45, -76.48)["id"] == "ithaca newa"
    assert newa.nearest(STATIONS, 42.45, -76.48)["km"] < 2
    assert newa.nearest(STATIONS, 40.0, -76.48) is None  # nothing within MAX_KM
    assert newa._num("M") is None and newa._num("NaN") is None and newa._num("61.5") == 61.5


def test_refresh_stores_the_season_once_then_the_last_days(monkeypatch):
    today = _setup()
    calls = _fake_newa(monkeypatch)
    with session_scope() as db:
        n = newa.refresh(db)
    assert n == (today - date(today.year, 1, 1)).days  # every day of the season to yesterday; today isn't over
    assert calls[0] == newa.STATIONS_URL and calls[1] == f"{today.year}0101" + "00"
    assert json.loads(newa._list_file().read_text())[2]["id"] == "ithaca newa"
    with session_scope() as db:
        assert newa.days(db, "ithaca newa")[today - timedelta(days=1)] == (64.0, 44.0)
        assert today not in newa.days(db, "ithaca newa")
        newa.refresh(db)  # the list is fresh, so not fetched again; the days from three before the last
    assert calls[2] == (today - timedelta(days=4)).strftime("%Y%m%d") + "00" and len(calls) == 3


def test_the_line_on_the_chart_and_its_caption(monkeypatch):
    today = _setup()
    _fake_newa(monkeypatch)
    with session_scope() as db:
        newa.refresh(db)
        trap = db.get_one(Trap, "T1")
        if trap.biofix_date is None:
            return
        c = chart.build(db, trap, today - timedelta(days=6), today)
        assert c.station["id"] == "ithaca newa" and c.dd_station[today - timedelta(days=1)] > 0
        assert c.dd_station[today - timedelta(days=1)] < c.dd[today - timedelta(days=1)]  # cooler than ours
        assert chart.geometry(c, 360)["station_path"].startswith("M")
    with TestClient(create_app()) as client:
        assert client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD},
                           follow_redirects=False).status_code == 303
        page = client.get("/traps/T1?period=7").text
        assert "NEWA's Ithaca station, 1" in page or "NEWA's Ithaca station, 0" in page
        assert 'data-series="newa"' in page and "tc-newa s-newa" in page and "<th scope=\"col\" class=\"n\">NEWA Ithaca</th>" in page


def test_no_newa_no_line_and_the_worker_carries_on(monkeypatch):
    today = _setup()

    def broken(*_):
        raise OSError("NEWA is down")

    monkeypatch.setattr(newa, "_get", broken)
    monkeypatch.setattr(newa, "_post", broken)
    monkeypatch.setattr(worker.daily_weather, "refresh", lambda db: 0)
    monkeypatch.setattr(worker.sprayweather, "refresh", lambda db: 0)
    monkeypatch.setattr(worker.dusk, "refresh", lambda db: 0)
    assert worker.refresh_daily_weather() == 0  # logged, not raised
    with session_scope() as db:
        c = chart.build(db, db.get_one(Trap, "T1"), today - timedelta(days=6), today)
        assert c.station is None and not c.dd_station
