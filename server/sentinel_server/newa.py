"""The nearest NEWA weather station to each trap, as a second degree-day line beside our own (Semios shows the
nearest station the same way): a check of our numbers against a real place growers already use.

NEWA (newa.cornell.edu) has no documented public API. Its own site reads two addresses, which this uses:
the station list (each station's id, place, owner and whether it is active) and a station's hourly and
daily data. We ask rarely: the list once a week, each station's days once every few hours (the worker's
daily-weather pass), the whole season once and then only the last few days. Pages never call NEWA; they read
what the worker stored. If NEWA stops answering, the line just isn't drawn.

Stored in WeatherDay as "newa-near:<station id>", apart from "newa:" (a station file someone imported for
the trap's own degree days, which services.weather_days uses first).
"""

from __future__ import annotations

import json
import logging
import ssl
import time
import urllib.request
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import weather
from .models import Trap, WeatherDay
from .services import camera_traps, local_date, utcnow
from .settings import get_settings

log = logging.getLogger(__name__)

STATIONS_URL = "https://newa.rcc-acis.workers.dev/v0/stations"
DATA_URL = "https://hrly.nrcc.cornell.edu/stnHrly"
LIST_DAYS = 7  # how old the stored station list may get before it is fetched again
MAX_KM = 40  # further than this, a station says little about the orchard's own weather
TIMEOUT_S = 30
PREFIX = "newa-near:"


def _tls() -> ssl.SSLContext:
    """certifi's roots when it is installed: NEWA's data server chains to SSL.com's 2022 root, which some
    systems' own lists (macOS's, for one) don't have yet."""
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _list_file():
    return get_settings().data_dir / "newa_stations.json"


def _post(url: str, body: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",  # noqa: S310
                                 headers={"User-Agent": weather.USER_AGENT, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S, context=_tls()) as r:  # noqa: S310 (NEWA's https data address)
        return json.load(r)


def _get(url: str) -> list:
    req = urllib.request.Request(url, headers={"User-Agent": weather.USER_AGENT})  # noqa: S310
    with urllib.request.urlopen(req, timeout=TIMEOUT_S, context=_tls()) as r:  # noqa: S310 (NEWA's https station list)
        return json.load(r)


def station_list(fetch: bool = False) -> list[dict]:
    """NEWA's stations, from the stored copy; fetched again when `fetch` and the copy is a week old."""
    path = _list_file()
    if fetch and (not path.exists() or time.time() - path.stat().st_mtime > LIST_DAYS * 86400):
        got = _get(STATIONS_URL)
        if isinstance(got, list) and got:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(got))
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return []


def nearest(stations: list[dict], lat: float, lon: float) -> dict | None:
    """The nearest active station that measures temperature, within MAX_KM, with its distance in km."""
    best = None
    for s in stations:
        if not s.get("activeStatus") or "temp" not in (s.get("elems") or {}) or s.get("lat") is None:
            continue
        km = weather._km(lat, lon, s["lat"], s["lon"])
        if km <= MAX_KM and (best is None or km < best["km"]):
            best = {**s, "km": round(km, 1)}
    return best


def for_trap(db: Session, trap: Trap, stations: list[dict] | None = None) -> dict | None:
    loc = weather.location(db, trap)
    if not loc:
        return None
    return nearest(station_list() if stations is None else stations, *loc)


def _num(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if f != f else f  # NaN


def fetch_days(station_id: str, start: date) -> dict[date, tuple[float, float]]:
    """A station's daily high and low (°F) from `start` to now, as NEWA works them out from its hours."""
    got = _post(DATA_URL, {"sid": station_id, "sdate": start.strftime("%Y%m%d") + "00", "edate": "now"})
    fields = got.get("dlyFields") or []
    if not {"date", "maxt", "mint"} <= set(fields):
        return {}
    i_d, i_hi, i_lo = fields.index("date"), fields.index("maxt"), fields.index("mint")
    out = {}
    for row in got.get("dlyData") or []:
        hi, lo = _num(row[i_hi]), _num(row[i_lo])
        if hi is not None and lo is not None:
            out[date.fromisoformat(str(row[i_d])[:10])] = (hi, lo)
    return out


def refresh(db: Session) -> int:
    """For each trap's nearest station: the season once, then the last few days again (late hours fill in)."""
    stations = station_list(fetch=True)
    wanted = {s["id"] for t in camera_traps(db) if (s := for_trap(db, t, stations))}
    today = local_date(utcnow())
    n = 0
    for sid in sorted(wanted):
        source = PREFIX + sid
        last = db.scalar(select(WeatherDay.day).where(WeatherDay.source == source, WeatherDay.day >= date(today.year, 1, 1))
                         .order_by(WeatherDay.day.desc()).limit(1))
        start = (last - timedelta(days=3)) if last else date(today.year, 1, 1)
        try:
            days = fetch_days(sid, start)
        except Exception:
            log.exception("NEWA station %s: no data", sid)
            continue
        have = {r.day: r for r in db.scalars(select(WeatherDay).where(WeatherDay.source == source,
                                                                      WeatherDay.day.in_(list(days))))}
        for d, (hi, lo) in days.items():
            if d >= today:  # today isn't over: its high and low aren't yet the day's
                continue
            if d in have:
                have[d].tmax_f, have[d].tmin_f = hi, lo
            else:
                db.add(WeatherDay(source=source, day=d, tmax_f=hi, tmin_f=lo))
            n += 1
    return n


def days(db: Session, station_id: str) -> dict[date, tuple[float, float]]:
    return {r.day: (r.tmax_f, r.tmin_f)
            for r in db.scalars(select(WeatherDay).where(WeatherDay.source == PREFIX + station_id))}
