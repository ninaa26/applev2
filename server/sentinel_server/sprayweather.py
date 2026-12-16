"""Spray weather by hour (stage 13d): each hour of the next two days at a block's place called fine, possible or
not advised for spraying, with the reasons, from Open-Meteo's hourly forecast.

The limits are Oregon State University Extension's "Reduce pesticide drift" (EM 8934, Jepson, 2007):
- "Spray at wind speeds of 2–9 mph" and "Never spray when wind speeds exceed 9 mph";
- spray at "temperatures of less than 70°F": drops "evaporate rapidly, particularly above 70°F and when
  humidity is less than 40 percent";
- "Do not spray in inversion conditions": still, stable air, which Ohio State's FABE-535 (2022) puts on clear,
  calm nights and early mornings. Under 2 mph is read as a possible inversion.
Rain is ours, not theirs: rain in the hour (or a 50% chance or more) is not advised, since it washes the spray
off; how long a product needs to dry is on its label.

The forecast's wind is at 10 m, above the canopy, from a weather model: a guide for planning, not a reading at
the sprayer. The worker refreshes it with the daily weather; pages only read the table.
"""

from __future__ import annotations

import logging
import urllib.parse
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import daily_weather, weather
from .models import Block, WeatherHours
from .services import camera_traps, utcnow
from .settings import get_settings

log = logging.getLogger(__name__)

HOURS = 48
WIND_MIN, WIND_MAX = 2.0, 9.0  # mph (OSU EM 8934)
WARM_F = 70.0  # OSU EM 8934
DRY_RH = 40.0  # percent (OSU EM 8934)
RAIN_PCT = 50  # ours


@dataclass
class Hour:
    at: datetime  # local, naive
    temp_f: float | None
    rh: float | None
    wind: float | None
    gust: float | None
    rain_mm: float | None
    rain_pct: float | None
    state: str = "fine"  # fine, possible, no
    why: list[str] = field(default_factory=list)  # each reason with its numbers, for the hour
    kinds: list[str] = field(default_factory=list)  # the same reasons, short, for a run of hours


def rate(h: Hour) -> Hour:
    no: list[tuple[str, str]] = []
    maybe: list[tuple[str, str]] = []
    if h.wind is not None:
        if h.wind > WIND_MAX:
            no.append((f"wind {h.wind:.0f} mph, over {WIND_MAX:g}", f"wind over {WIND_MAX:g} mph"))
        elif h.wind < WIND_MIN:
            maybe.append((f"wind under {WIND_MIN:g} mph: still air, check for an inversion", "still air (inversion?)"))
    if (h.rain_mm or 0) > 0 or (h.rain_pct or 0) >= RAIN_PCT:
        no.append((f"rain, {h.rain_mm:.1f} mm forecast" if (h.rain_mm or 0) > 0 else f"{h.rain_pct:.0f}% chance of rain",
                   "rain"))
    if h.temp_f is not None and h.temp_f > WARM_F:
        maybe.append((f"{h.temp_f:.0f}°F: drops evaporate and drift above {WARM_F:g}", f"over {WARM_F:g} °F"))
    if h.rh is not None and h.rh < DRY_RH:
        maybe.append((f"humidity {h.rh:.0f}%: under {DRY_RH:g}% drops evaporate", f"humidity under {DRY_RH:g}%"))
    h.state = "no" if no else "possible" if maybe else "fine"
    h.why = [w for w, _ in no + maybe]
    h.kinds = [k for _, k in no + maybe]
    return h


def _fetch(lat: float, lon: float) -> list[dict]:
    q = urllib.parse.urlencode({
        "latitude": lat, "longitude": lon, "forecast_days": 3, "timezone": get_settings().timezone,
        "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_gusts_10m,precipitation,"
                  "precipitation_probability",
        "temperature_unit": "fahrenheit", "wind_speed_unit": "mph"})
    h = weather._get_json(f"{weather.OPEN_METEO}?{q}")["hourly"]
    keys = (("temp_f", "temperature_2m"), ("rh", "relative_humidity_2m"), ("wind", "wind_speed_10m"),
            ("gust", "wind_gusts_10m"), ("rain_mm", "precipitation"), ("rain_pct", "precipitation_probability"))
    return [{"t": t, **{k: (h.get(src) or [None] * len(h["time"]))[i] for k, src in keys}}
            for i, t in enumerate(h["time"])]


def refresh(db: Session) -> int:
    """Each trap place's hourly forecast."""
    places = {p for t in camera_traps(db) if (p := daily_weather.trap_place(db, t))}
    n = 0
    for where in sorted(places):
        lat, lon = (float(x) for x in where.split(","))
        hours = _fetch(lat, lon)
        row = db.scalar(select(WeatherHours).where(WeatherHours.place == where))
        if row is None:
            db.add(WeatherHours(place=where, hours=hours, fetched_at=utcnow()))
        else:
            row.hours, row.fetched_at = hours, utcnow()
        n += len(hours)
    return n


def block_place(db: Session, block: Block) -> str | None:
    for t in block.traps:
        if t.retired_at is None and t.kind != "hub" and (p := daily_weather.trap_place(db, t)):
            return p
    return None


def local_now() -> datetime:
    return utcnow().replace(tzinfo=UTC).astimezone(ZoneInfo(get_settings().timezone)).replace(tzinfo=None)


def for_block(db: Session, block: Block) -> dict:
    """What the block page draws: the rated hours by day, the fine runs, and when the forecast was fetched."""
    hours, fetched = forecast(db, block_place(db, block), local_now())
    return {"days": days(hours), "fine": windows(hours), "other": stretches(hours), "fetched": fetched, "have_place": bool(block_place(db, block))}


def forecast(db: Session, where: str | None, now_local: datetime) -> tuple[list[Hour], datetime | None]:
    """The rated hours from this hour on, HOURS of them, and when the forecast was fetched (UTC)."""
    row = db.scalar(select(WeatherHours).where(WeatherHours.place == where)) if where else None
    if row is None:
        return [], None
    start = now_local.replace(minute=0, second=0, microsecond=0)
    out = []
    for r in row.hours:
        at = datetime.fromisoformat(r["t"])
        if start <= at < start + timedelta(hours=HOURS):
            out.append(rate(Hour(at, r.get("temp_f"), r.get("rh"), r.get("wind"), r.get("gust"), r.get("rain_mm"),
                                 r.get("rain_pct"))))
    return out, row.fetched_at


def windows(hours: list[Hour], state: str = "fine", min_hours: int = 2) -> list[tuple[datetime, datetime]]:
    """Runs of at least `min_hours` hours in a row in that state: (first hour, the hour after the last)."""
    out: list[tuple[datetime, datetime]] = []
    run: list[Hour] = []
    for h in [*hours, None]:
        if h is not None and h.state == state and (not run or h.at == run[-1].at + timedelta(hours=1)):
            run.append(h)
            continue
        if len(run) >= min_hours:
            out.append((run[0].at, run[-1].at + timedelta(hours=1)))
        run = [h] if h is not None and h.state == state else []
    return out


def stretches(hours: list[Hour]) -> list[tuple[str, datetime, datetime, list[str]]]:
    """Each run of hours that aren't fine, in one state: the state, first hour, the hour after the last, and the
    short reasons in the run, in the order they first come."""
    out: list[tuple[str, datetime, datetime, list[str]]] = []
    for h in hours:
        if h.state == "fine":
            continue
        last = out[-1] if out else None
        if last and last[0] == h.state and last[2] == h.at:
            out[-1] = (last[0], last[1], h.at + timedelta(hours=1), last[3] + [k for k in h.kinds if k not in last[3]])
        else:
            out.append((h.state, h.at, h.at + timedelta(hours=1), list(h.kinds)))
    return out


def days(hours: list[Hour]) -> list[tuple[datetime, list[Hour]]]:
    """The hours grouped by day, for drawing a row a day."""
    out: list[tuple[datetime, list[Hour]]] = []
    for h in hours:
        if not out or out[-1][0].date() != h.at.date():
            out.append((h.at, []))
        out[-1][1].append(h)
    return out
