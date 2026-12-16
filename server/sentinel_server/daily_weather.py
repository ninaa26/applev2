"""Daily high and low air temperatures at each trap's location from Open-Meteo (https://open-meteo.com: free,
no key; a weather model and reanalysis, not a station), for what the season's own readings can't give:

- the forecast for the next week, so the degree-day line and table can run past today;
- last year and the ten years before it, so the page can say whether this season is ahead or behind.

Kept in WeatherDay: past days as "om:<lat>,<lon>", the forecast as "omf:<lat>,<lon>" (replaced each time).
The worker refreshes them every few hours (`refresh`); pages only read the table, never the network.
Measured degree days still come from an imported NEWA station or the trap's own sensor first
(services.weather_days); Open-Meteo's past days are used only where there is neither.
"""

from __future__ import annotations

import logging
import urllib.parse
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import weather
from .models import Trap, WeatherDay
from .services import camera_traps, local_date, utcnow
from .settings import get_settings

log = logging.getLogger(__name__)

ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
FORECAST = weather.OPEN_METEO
YEARS_BACK = 11  # last year and the ten before it, for the normal
FORECAST_DAYS = 7
NORMAL_YEARS = 10


def place(lat: float, lon: float) -> str:
    return f"{lat:.2f},{lon:.2f}"  # about a kilometre: traps in one orchard share their weather


def past_source(where: str) -> str:
    return f"om:{where}"


def forecast_source(where: str) -> str:
    return f"omf:{where}"


def trap_place(db: Session, trap: Trap) -> str | None:
    loc = weather.location(db, trap)
    return place(*loc) if loc else None


def _daily(url: str, params: dict) -> dict[date, tuple[float, float]]:
    q = urllib.parse.urlencode({**params, "daily": "temperature_2m_max,temperature_2m_min",
                                "temperature_unit": "fahrenheit", "timezone": get_settings().timezone})
    d = weather._get_json(f"{url}?{q}")["daily"]
    return {date.fromisoformat(t): (hi, lo) for t, hi, lo in zip(d["time"], d["temperature_2m_max"],
                                                                   d["temperature_2m_min"])
            if hi is not None and lo is not None}


def _store(db: Session, source: str, days: dict[date, tuple[float, float]]) -> int:
    have = {r.day: r for r in db.scalars(select(WeatherDay).where(WeatherDay.source == source,
                                                                  WeatherDay.day.in_(list(days))))}
    for d, (hi, lo) in days.items():
        row = have.get(d)
        if row is None:
            db.add(WeatherDay(source=source, day=d, tmax_f=hi, tmin_f=lo))
        else:
            row.tmax_f, row.tmin_f = hi, lo
    return len(days)


def refresh(db: Session) -> int:
    """For each place with traps: the history once (and any gap since), then the last week and the forecast."""
    today = local_date(utcnow())
    places = {p for t in camera_traps(db) if (p := trap_place(db, t))}
    n = 0
    for where in sorted(places):
        lat, lon = (float(x) for x in where.split(","))
        last = db.scalar(select(WeatherDay.day).where(WeatherDay.source == past_source(where))
                         .order_by(WeatherDay.day.desc()).limit(1))
        first_wanted = date(today.year - YEARS_BACK, 1, 1)
        archive_end = today - timedelta(days=6)  # the archive runs about five days behind
        start = (last + timedelta(days=1)) if last else first_wanted
        if start <= archive_end:
            n += _store(db, past_source(where), _daily(ARCHIVE, {"latitude": lat, "longitude": lon,
                                                                 "start_date": start.isoformat(),
                                                                 "end_date": archive_end.isoformat()}))
        recent = _daily(FORECAST, {"latitude": lat, "longitude": lon, "past_days": 7,
                                   "forecast_days": FORECAST_DAYS + 1})
        n += _store(db, past_source(where), {d: v for d, v in recent.items() if d < today})
        db.execute(delete(WeatherDay).where(WeatherDay.source == forecast_source(where)))
        n += _store(db, forecast_source(where), {d: v for d, v in recent.items() if d >= today})
    return n


def days(db: Session, where: str, source: str) -> dict[date, tuple[float, float]]:
    return {r.day: (r.tmax_f, r.tmin_f) for r in db.scalars(select(WeatherDay).where(WeatherDay.source == source))}


def past(db: Session, where: str | None) -> dict[date, tuple[float, float]]:
    return days(db, where, past_source(where)) if where else {}


def forecast(db: Session, where: str | None) -> dict[date, tuple[float, float]]:
    today = local_date(utcnow())
    if not where:
        return {}
    return {d: v for d, v in days(db, where, forecast_source(where)).items() if d >= today}
