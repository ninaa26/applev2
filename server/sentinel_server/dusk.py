"""The air temperature at sunset each day at each trap place (stage 14a): codling moth mates and lays eggs in the
hours from dusk, and males barely fly when it is under 60 °F then (Michigan State University Extension, "Weather
can be your ally in managing codling moth"). So a week of cold dusks explains a low catch.

From Open-Meteo's hourly temperature (the forecast API with its last 92 days: a weather model, not a station), at
the hour nearest sunset (sun.py). The worker refreshes it with the daily weather; days already kept stay.
"""

from __future__ import annotations

import urllib.parse
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import daily_weather, sun, weather
from .models import Trap, WeatherDusk
from .services import camera_traps, local_date

PAST_DAYS = 92  # as far back as Open-Meteo's forecast API goes
CM_FLIGHT_F = 60.0  # MSU Extension


def _fetch(lat: float, lon: float) -> dict[datetime, float]:
    q = urllib.parse.urlencode({"latitude": lat, "longitude": lon, "past_days": PAST_DAYS, "forecast_days": 1,
                                "hourly": "temperature_2m", "temperature_unit": "fahrenheit", "timezone": "GMT"})
    h = weather._get_json(f"{weather.OPEN_METEO}?{q}")["hourly"]
    return {datetime.fromisoformat(t): v for t, v in zip(h["time"], h["temperature_2m"]) if v is not None}


def at_sunset(hourly_utc: dict[datetime, float], lat: float, lon: float) -> dict[date, float]:
    """Each local day's temperature at the hour nearest its sunset."""
    out = {}
    days = sorted({local_date(t) for t in hourly_utc})
    for d in days:
        t = sun.times(d, lat, lon)
        if t is None:
            continue
        hour = (t[1] + timedelta(minutes=30)).replace(minute=0, second=0, microsecond=0)
        if hour in hourly_utc:
            out[d] = hourly_utc[hour]
    return out


def refresh(db: Session) -> int:
    places = {p for t in camera_traps(db) if (p := daily_weather.trap_place(db, t))}
    n = 0
    for where in sorted(places):
        lat, lon = (float(x) for x in where.split(","))
        temps = at_sunset(_fetch(lat, lon), lat, lon)
        have = {r.day: r for r in db.scalars(select(WeatherDusk).where(WeatherDusk.place == where,
                                                                        WeatherDusk.day.in_(list(temps))))}
        for d, f in temps.items():
            if d in have:
                have[d].temp_f = f
            else:
                db.add(WeatherDusk(place=where, day=d, temp_f=f))
        n += len(temps)
    return n


def for_trap(db: Session, trap: Trap, first: date, last: date) -> dict[date, float]:
    where = daily_weather.trap_place(db, trap)
    if not where:
        return {}
    return {r.day: r.temp_f for r in db.scalars(select(WeatherDusk).where(
        WeatherDusk.place == where, WeatherDusk.day >= first, WeatherDusk.day <= last))}
