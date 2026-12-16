"""A trap's degree-day table, like NEWA's: each day's high, low and degree days, the running total from
Jan 1 and from biofix, for a few days either side of today with the forecast days marked; and whether this
season is ahead of or behind last year and the normal.

Measured days come from services.weather_days (a NEWA station, the trap's own sensor, or Open-Meteo's past
days); the days after today from Open-Meteo's forecast (daily_weather.py). Last year and the normal are
always Open-Meteo's, at the trap's place, so the three are compared like for like.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy.orm import Session

from . import daily_weather, phenology
from .models import Trap
from .services import local_date, phenology_status, utcnow, weather_days

BEFORE, AFTER = 5, 6  # rows either side of today, as NEWA shows


@dataclass
class Row:
    day: date
    high: float | None
    low: float | None
    dd: float | None  # that day's degree days
    since_jan1: float | None
    since_biofix: float | None
    forecast: bool


def _days(db: Session, trap: Trap) -> tuple[dict[date, tuple[float, float]], dict[date, tuple[float, float]], str]:
    """Measured days (with Open-Meteo's past days filling any gaps in them), the forecast, and the source."""
    where = daily_weather.trap_place(db, trap)
    measured, source = weather_days(db, trap.id)
    model = daily_weather.past(db, where)
    if model and not source.startswith("om:"):
        filled = sum(1 for d in model if d not in measured and d.year == local_date(utcnow()).year)
        measured = {**model, **measured}
        if filled:
            source += "+om"
    return measured, daily_weather.forecast(db, where), source


def table(db: Session, trap: Trap, start: date | None = None, end: date | None = None) -> dict:
    """Rows from start to end (default: BEFORE days before today to AFTER after), with the totals carried
    from Jan 1 and from biofix. A day with no temperatures has no figure, and the totals after it are left
    out rather than shown short."""
    model = phenology.MODELS.get(trap.lure)
    if model is None:
        return {"rows": [], "model": None}
    today = local_date(utcnow())
    start = start or today - timedelta(days=BEFORE)
    end = end or today + timedelta(days=AFTER)
    measured, forecast, source = _days(db, trap)
    status = phenology_status(db, trap) or {}
    biofix = status.get("biofix")
    rows, jan1_total, bf_total, gap = [], 0.0, 0.0, False
    d = date(start.year, 1, 1)
    while d <= end:
        temps = measured.get(d) if d <= today else forecast.get(d)
        temps = temps or (measured.get(d) if d > today else None)
        dd = phenology.be_degree_days(*temps, model.base_f) if temps else None
        if dd is None and d < today:
            gap = True
        if dd is not None:
            jan1_total += dd
            if biofix and d >= biofix:
                bf_total += dd
        if d >= start:
            rows.append(Row(d, temps[0] if temps else None, temps[1] if temps else None,
                            round(dd, 1) if dd is not None else None,
                            None if gap or dd is None else round(jan1_total),
                            None if not biofix or d < biofix or dd is None else round(bf_total),
                            forecast=d > today))
        d += timedelta(days=1)
    return {"rows": rows, "model": model, "biofix": biofix, "source": source, "today": today,
            "has_forecast": any(r.forecast and r.dd is not None for r in rows), "gap": gap}


def _total(days: dict[date, tuple[float, float]], start: date, end: date, base: float) -> float | None:
    """DD from start to end, or None when more than a tenth of the days are missing."""
    got = [phenology.be_degree_days(*days[start + timedelta(days=i)], base)
           for i in range((end - start).days + 1) if start + timedelta(days=i) in days]
    return sum(got) if len(got) >= 0.9 * ((end - start).days + 1) else None


def _reached(days: dict[date, tuple[float, float]], year: int, target: float, base: float) -> date | None:
    total, d = 0.0, date(year, 1, 1)
    while d.year == year:
        if d in days:
            total += phenology.be_degree_days(*days[d], base)
            if total >= target:
                return d
        d += timedelta(days=1)
    return None


def ahead_behind(db: Session, trap: Trap, base: float = 50) -> dict | None:
    """DD from Jan 1 to today against the same date last year and the average of the ten years before this
    one, and about how many days ahead (+) or behind (-) of each that is. None without the history."""
    today = local_date(utcnow())
    hist = daily_weather.past(db, daily_weather.trap_place(db, trap))
    if not hist:
        return None
    measured, _ = weather_days(db, trap.id)
    now_days = {**hist, **measured}  # this season: the trap's own measured days where there are any
    jan1 = date(today.year, 1, 1)
    this_year = _total(now_days, jan1, today, base)
    if this_year is None:
        return None

    def same_day(year: int) -> date:
        try:
            return today.replace(year=year)
        except ValueError:  # Feb 29
            return today.replace(year=year, day=28)

    last_year = _total(hist, date(today.year - 1, 1, 1), same_day(today.year - 1), base)
    years = [y for y in range(today.year - daily_weather.NORMAL_YEARS, today.year)]
    totals = [t for y in years if (t := _total(hist, date(y, 1, 1), same_day(y), base)) is not None]
    normal = sum(totals) / len(totals) if len(totals) >= daily_weather.NORMAL_YEARS * 0.8 else None

    def days_ahead(year: int) -> int | None:
        """That year reached this year's total on `when`: later than today's date means this year is ahead."""
        when = _reached(hist, year, this_year, base)
        return (when - same_day(year)).days if when else None

    normal_days = None
    if normal is not None:
        diffs = [a for y in years if (a := days_ahead(y)) is not None]
        normal_days = round(sum(diffs) / len(diffs)) if diffs else None
    return {"base": base, "this_year": round(this_year), "last_year": round(last_year) if last_year is not None else None,
            "last_year_days": days_ahead(today.year - 1) if last_year is not None else None,
            "normal": round(normal) if normal is not None else None, "normal_days": normal_days,
            "years": len(totals)}


SOURCES = {
    "CM": "NEWA's apple insect quick guide (May 2024) and Cornell's codling moth fact sheet",
    "OFM": "UC IPM's oriental fruit moth model (Croft et al. 1980, Rice et al. 1984)",
    "OBLR": "NEWA's apple insect quick guide (May 2024)",
}
GUESS_DAYS = 30  # past this, a date from one week's rate would be a guess dressed as a forecast
NO_CURVES = ("Cornell and NEWA publish these as single points in degree days, not as a share of the flight or of "
             "egg hatch, and give no spread around them; so the page shows the points and when this trap reaches "
             "each one.")


def coming_events(db: Session, trap: Trap) -> dict:
    """Each milestone of the trap's model with when it was reached, or when it is expected: on a forecast
    day if the forecast reaches it, else at this week's rate (marked as a rougher guess)."""
    model = phenology.MODELS.get(trap.lure)
    status = phenology_status(db, trap) or {}
    biofix = status.get("biofix")
    if model is None or biofix is None:
        return {"events": [], "biofix": biofix, "model": model}
    today = local_date(utcnow())
    measured, forecast, _ = _days(db, trap)
    reached: dict[float, tuple[date, str]] = {}
    total, d = 0.0, biofix
    last = today + timedelta(days=max([0, *[(k - today).days for k in forecast]]))
    while d <= last:
        temps = measured.get(d) if d < today else forecast.get(d) or measured.get(d)
        if temps:
            total += phenology.be_degree_days(*temps, model.base_f)
        for m in model.milestones:
            if m.dd not in reached and total >= m.dd:
                reached[m.dd] = (d, "reached" if d < today else "forecast")
        d += timedelta(days=1)
    ahead = [phenology.be_degree_days(*v, model.base_f) for k, v in forecast.items() if k >= today]
    rate = sum(ahead) / len(ahead) if ahead else phenology.recent_dd_per_day(measured, today, model.base_f)
    events = []
    for m in model.milestones:
        if m.dd in reached:
            on, how = reached[m.dd]
        elif rate and rate >= 0.5:
            on, how = last + timedelta(days=round((m.dd - total) / rate)), "rate"
            if on > today + timedelta(days=GUESS_DAYS):  # a rate doesn't hold that long: no date
                on, how = None, "far"
        else:
            on, how = None, "unknown"
        events.append({"milestone": m, "on": on, "how": how})
    return {"events": events, "biofix": biofix, "model": model, "source": SOURCES.get(trap.lure, ""),
            "dd_now": round(status.get("dd") or 0)}
