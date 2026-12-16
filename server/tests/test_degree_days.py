"""Daily weather from Open-Meteo (history and forecast, stored per place), the degree-day table with forecast
rows, the chart following the forecast, ahead or behind last year and the normal, and the CSV."""
import csv
import io
from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from sentinel_server import auth, chart, daily_weather, degree_days, services, weather
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Trap, WeatherDay, utcnow

PASSWORD = "correct horse battery"


def _fake_open_meteo(monkeypatch, this_year=(70.0, 50.0), other_years=(66.0, 50.0)):
    """Open-Meteo stand-in: 10 DD50 a day this year, 8 a day in every other year; the forecast 15 a day."""
    calls = []

    def get_json(url):
        calls.append(url)
        q = dict(p.split("=", 1) for p in url.split("?", 1)[1].split("&"))
        today = services.local_date(utcnow())
        if "archive" in url:
            a, b = date.fromisoformat(q["start_date"]), date.fromisoformat(q["end_date"])
        else:
            a, b = today - timedelta(days=int(q["past_days"])), today + timedelta(days=int(q["forecast_days"]) - 1)
        days = [a + timedelta(days=i) for i in range((b - a).days + 1)]
        temps = [(75.0, 55.0) if d >= today else this_year if d.year == today.year else other_years for d in days]
        return {"daily": {"time": [d.isoformat() for d in days], "temperature_2m_max": [t[0] for t in temps],
                          "temperature_2m_min": [t[1] for t in temps]}}

    monkeypatch.setattr(weather, "_get_json", get_json)
    return calls


def _setup():
    today = services.local_date(utcnow())
    with session_scope() as db:
        auth.add_user(db, "owner@farm.test", PASSWORD, name="Olive", farm_name="Apple Hill")
        services.create_trap(db, "T1", "North gate", "Block A", kind="pi")
        trap = db.get_one(Trap, "T1")
        trap.lat, trap.lon = 42.4501, -76.4802
        trap.biofix_date = today - timedelta(days=20) if today.timetuple().tm_yday > 30 else None
    return today


def test_refresh_stores_history_and_the_forecast_once_per_place(monkeypatch):
    today = _setup()
    calls = _fake_open_meteo(monkeypatch)
    with session_scope() as db:
        services.create_trap(db, "T2", "Next door", "Block A", kind="pi")
        t2 = db.get_one(Trap, "T2")
        t2.lat, t2.lon = 42.4499, -76.4798  # rounds to the same place: fetched once
        daily_weather.refresh(db)
    assert sum("archive" in c for c in calls) == 1 and sum("forecast" in c for c in calls) == 1
    where = daily_weather.place(42.45, -76.48)
    with session_scope() as db:
        past = daily_weather.past(db, where)
        assert min(past) == date(today.year - daily_weather.YEARS_BACK, 1, 1) and max(past) == today - timedelta(days=1)
        fc = daily_weather.forecast(db, where)
        assert min(fc) == today and len(fc) == daily_weather.FORECAST_DAYS + 1
        daily_weather.refresh(db)  # again: only the last week and the forecast, no duplicate rows
    assert sum("archive" in c for c in calls) == 1
    with session_scope() as db:
        assert db.scalar(select(func.count()).select_from(WeatherDay).where(
            WeatherDay.source == daily_weather.past_source(where), WeatherDay.day == today - timedelta(days=2))) == 1


def test_the_table_carries_totals_and_marks_the_forecast(monkeypatch):
    today = _setup()
    _fake_open_meteo(monkeypatch)
    with session_scope() as db:
        daily_weather.refresh(db)
        trap = db.get_one(Trap, "T1")
        assert services.weather_days(db, "T1")[1].startswith("om:")  # no station or sensor: the model's days
        t = degree_days.table(db, trap)
        rows = {r.day: r for r in t["rows"]}
        assert len(t["rows"]) == degree_days.BEFORE + 1 + degree_days.AFTER
        y = rows[today - timedelta(days=1)]
        assert y.dd == 10.0 and not y.forecast and y.since_jan1 == 10 * (today - date(today.year, 1, 1)).days
        tomorrow = rows[today + timedelta(days=1)]
        assert tomorrow.forecast and tomorrow.dd == 15.0
        if trap.biofix_date:
            assert rows[today - timedelta(days=1)].since_biofix == 10 * 20  # the biofix day counts
            c = chart.build(db, trap, today - timedelta(days=6), today)
            assert c.forecast and c.dd_projected[today + timedelta(days=1)] - c.dd[today] == 15.0


def test_ahead_of_last_year_and_the_normal(monkeypatch):
    today = _setup()
    _fake_open_meteo(monkeypatch)  # 10 DD a day this year against 8 in every other
    with session_scope() as db:
        daily_weather.refresh(db)
        a = degree_days.ahead_behind(db, db.get_one(Trap, "T1"))
    n = (today - date(today.year, 1, 1)).days + 1
    assert a["this_year"] == 10 * (n - 1)  # to yesterday: today isn't over, so it isn't in the past days yet
    assert a["last_year"] == 8 * n and 8 * n <= a["normal"] <= 8 * (n + 1)  # leap years have a day more and a["years"] == daily_weather.NORMAL_YEARS
    if today.timetuple().tm_yday < 280:  # otherwise the other years never reach this year's total
        assert a["normal_days"] > 0 and a["last_year_days"] == a["normal_days"]


def test_the_page_section_and_the_download(monkeypatch):
    today = _setup()
    _fake_open_meteo(monkeypatch)
    with session_scope() as db:
        daily_weather.refresh(db)
    with TestClient(create_app()) as client:
        assert client.post("/login", data={"email": "owner@farm.test", "password": PASSWORD},
                           follow_redirects=False).status_code == 303
        page = client.get("/traps/T1").text
        assert 'id="degree-days"' in page and "forecast days from Open-Meteo" in page
        assert "Open-Meteo&#39;s model at the trap&#39;s place" in page and "by this date last year" in page
        rows = list(csv.DictReader(io.StringIO(client.get("/traps/T1/degree-days.csv").content.decode("utf-8-sig"))))
        assert rows[0]["date"] == date(today.year, 1, 1).isoformat() and rows[-1]["forecast"] == "yes"
    with TestClient(create_app()) as visitor:
        assert visitor.get("/traps/T1/degree-days.csv", headers={"Tailscale-Funnel-Request": "1"}).status_code == 403


def test_no_history_means_no_comparison():
    _setup()
    with session_scope() as db:
        assert degree_days.ahead_behind(db, db.get_one(Trap, "T1")) is None


def test_coming_events_are_reached_forecast_or_guessed_at_this_week_s_rate(monkeypatch):
    today = _setup()
    _fake_open_meteo(monkeypatch)
    with session_scope() as db:
        daily_weather.refresh(db)
        trap = db.get_one(Trap, "T1")
        if trap.biofix_date is None:
            return
        c = degree_days.coming_events(db, trap)  # 200 DD to yesterday, then 15 a day forecast (today 215)
    got = {e["milestone"].dd: (e["how"], e["on"]) for e in c["events"]}
    assert got[50][0] == "reached" and got[100][0] == "reached"
    assert got[220] == ("forecast", today + timedelta(days=1)) and got[250] == ("forecast", today + timedelta(days=3))
    assert got[1260] == ("far", None)  # 15 a day would take two months: no date
