"""Catches per trap per week and per day, the way Cornell's trap network tables them.

Two rules run through all of it:

- "–" is not 0. A week (or day) with no usable photo from the trap was not watched, so it has no count
  (None here, a dash on the page and in downloads). A watched week that caught nothing is 0.
- Traps are never added together. A block or orchard figure is the average per trap over the traps that
  were watched, with how many traps that is.

Weeks run Monday to Sunday and are named by the Sunday they end on, as the network publishes them.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import phenology
from .models import PESTS, Capture, Trap
from .services import counted_tracks, local_date, lure_catch_dates, utcnow


def week_ending(d: date) -> date:
    """The Sunday that ends d's Monday-to-Sunday week."""
    return d + timedelta(days=6 - d.weekday())


def weeks_back(n: int, today: date | None = None) -> list[date]:
    """The week-ending dates of the last n weeks, oldest first; the last one is this week (still running)."""
    end = week_ending(today or local_date(utcnow()))
    return [end - timedelta(weeks=i) for i in range(n - 1, -1, -1)]


def season_weeks(today: date | None = None) -> list[date]:
    """Every week of this calendar year so far."""
    today = today or local_date(utcnow())
    first = week_ending(date(today.year, 1, 1))
    return [first + timedelta(weeks=i) for i in range((week_ending(today) - first).days // 7 + 1)]


def watched_days(db: Session, trap_id: str, start: date, end: date) -> set[date]:
    """Local days from start to end (inclusive) with at least one usable (processed) photo from the trap."""
    since = datetime.combine(start - timedelta(days=1), datetime.min.time())
    until = datetime.combine(end + timedelta(days=2), datetime.min.time())
    rows = db.scalars(select(Capture.captured_at).where(Capture.trap_id == trap_id, Capture.status == "processed",
                                                        Capture.captured_at >= since, Capture.captured_at < until))
    return {d for d in map(local_date, rows) if start <= d <= end}


def daily_catches(db: Session, trap_id: str, start: date, end: date) -> dict[date, Counter]:
    """New catches per local day by label, start to end inclusive (days with none are left out)."""
    since = datetime.combine(start - timedelta(days=1), datetime.min.time())
    out: dict[date, Counter] = defaultdict(Counter)
    for t in counted_tracks(db, trap_id, since):
        d = local_date(t.first_seen_at)
        if start <= d <= end:
            out[d][t.label] += t.n_insects
    return out


@dataclass
class TrapWeeks:
    trap: Trap
    counts: dict[date, float | None]  # week ending -> moths (or moths a day); None: not watched that week
    days: dict[date, int] = field(default_factory=dict)  # week ending -> days with a usable photo


def trap_weeks(db: Session, trap: Trap, species: str, weeks: list[date], per_day: bool = False) -> TrapWeeks:
    """One trap's catch of a species for each week (None when no photo that week). per_day divides each week's
    catch by the days it was watched, for tables kept in moths per trap per day."""
    start, end = weeks[0] - timedelta(days=6), weeks[-1]
    seen = watched_days(db, trap.id, start, end)
    daily = daily_catches(db, trap.id, start, end)
    counts: dict[date, float | None] = {}
    days: dict[date, int] = {}
    for w in weeks:
        in_week = [w - timedelta(days=i) for i in range(7)]
        n_days = sum(d in seen for d in in_week)
        days[w] = n_days
        if not n_days:
            counts[w] = None
            continue
        total = sum(daily[d][species] for d in in_week)
        counts[w] = round(total / n_days, 1) if per_day else total
    return TrapWeeks(trap, counts, days)


@dataclass
class Average:
    value: float | None  # per trap; None when no trap was watched
    traps: int  # traps it is the average of


def average(rows: list[TrapWeeks], week: date) -> Average:
    vals = [r.counts[week] for r in rows if r.counts.get(week) is not None]
    return Average(round(sum(vals) / len(vals), 1) if vals else None, len(vals))  # type: ignore[arg-type]


def week_table(db: Session, traps: list[Trap], species: str, weeks: list[date], per_day: bool = False) -> list[dict]:
    """The network's week table: blocks (by name, traps with no block last), each with its traps and the
    average per trap for each week."""
    groups: dict[str, list[Trap]] = defaultdict(list)
    for t in traps:
        groups[t.block.name if t.block else ""].append(t)
    out = []
    for name in sorted(groups, key=lambda n: (n == "", n.lower())):
        rows = [trap_weeks(db, t, species, weeks, per_day) for t in sorted(groups[name], key=lambda t: t.id)]
        out.append({"block": name, "rows": rows, "avg": {w: average(rows, w) for w in weeks}})
    return out


def capture_dates(db: Session, trap: Trap, season: int | None = None) -> dict:
    """First capture (the first moth of the trap's lure species this season) and sustained capture (the
    biofix rule: catches on consecutive weeks), kept apart as the network does. A date a person set wins
    for the sustained one."""
    season = season or local_date(utcnow()).year
    dates = lure_catch_dates(db, trap, season=season)
    auto = phenology.sustained_biofix(dates)
    set_by_person = trap.biofix_date if trap.biofix_date and trap.biofix_date.year == season else None
    return {"species": trap.lure, "first": dates[0] if dates else None, "sustained": set_by_person or auto,
            "sustained_set": set_by_person is not None}


SPECIES_CHOICES = PESTS
