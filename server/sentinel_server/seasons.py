"""Seasons (stage 12a): one season against the one before, for the winter planning a grower does.

- Each trap's season total of its pest, by block, two years side by side: which blocks carry the pressure.
- Mating disruption: the catch per trap in disrupted blocks against the rest, both years. A block counts as
  disrupted in a year if it is disrupted now and was from that year on (its start date, when entered).
- Catch against damage: each block's catch per trap next to its OFM fruit checks and harvest damage.
- Each trap's first catch, sustained catch (NEWA's biofix rule), peak week and how spread out the flight
  was (the weeks holding the middle 80% of the catch), in words.

A season here is the calendar year: the traps' catches from January to December.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import catches, phenology, scouting
from .models import SPECIES_LABELS, Block, ScoutCheck, Trap
from .services import first_photo_day, lure_catch_dates, own_biofix, weather_days


@dataclass
class TrapSeason:
    trap: Trap
    total: int
    last_total: int | None  # None: the trap took no photo that year
    first: date | None
    sustained: date | None
    peak: date | None  # the Sunday ending the week with the most moths
    peak_n: int
    spread: str


@dataclass
class BlockSeason:
    name: str
    block: Block | None
    traps: list[TrapSeason]
    disrupted: bool
    disrupted_last: bool
    fruit: ScoutCheck | None = None  # the year's worst OFM fruit check
    harvest: ScoutCheck | None = None

    @property
    def per_trap(self) -> float:
        return sum(t.total for t in self.traps) / len(self.traps)

    @property
    def per_trap_last(self) -> float | None:
        had = [t.last_total for t in self.traps if t.last_total is not None]
        return sum(had) / len(had) if had else None


def disrupted_in(block: Block | None, year: int) -> bool:
    return bool(block and block.disrupted and (block.disrupted_on is None or block.disrupted_on.year <= year))


def flight(dates: list[date]) -> tuple[date | None, int, str]:
    """(peak week, its count, the spread in words) from a season's catch dates."""
    if not dates:
        return None, 0, ""
    weeks = Counter(catches.week_ending(d) for d in dates)
    peak, peak_n = max(weeks.items(), key=lambda kv: (kv[1], -kv[0].toordinal()))
    if len(dates) < 5:
        return peak, peak_n, "Too few moths to say how spread out the flight was."
    ordered = sorted(dates)
    lo, hi = ordered[len(ordered) // 10], ordered[-(len(ordered) // 10) - 1]
    span = (catches.week_ending(hi) - catches.week_ending(lo)).days // 7 + 1
    words = ("tight: most moths came within " if span <= 3 else "spread out: most moths came over ") + \
        f"{span} week{'s' if span > 1 else ''}, {lo:%b %-d} to {hi:%b %-d}."
    return peak, peak_n, words[0].upper() + words[1:]


def had_photos(db: Session, trap: Trap, year: int) -> bool:
    return first_photo_day(db, trap.id, year) is not None


def build(db: Session, traps: list[Trap], pest: str, year: int) -> list[BlockSeason]:
    """The pest's traps grouped by block, blocks with the most moths per trap first."""
    groups: dict[str, list[TrapSeason]] = {}
    block_of: dict[str, Block | None] = {}
    for t in traps:
        if t.lure != pest:
            continue
        this = lure_catch_dates(db, t, season=year)
        if not this and not had_photos(db, t, year):
            continue
        last = lure_catch_dates(db, t, season=year - 1)
        peak, peak_n, spread = flight(this)
        ts = TrapSeason(t, len(this), len(last) if last or had_photos(db, t, year - 1) else None,
                        this[0] if this else None, phenology.sustained_biofix(this), peak, peak_n, spread)
        name = t.block.name if t.block else "No block"
        groups.setdefault(name, []).append(ts)
        block_of[name] = t.block
    out = []
    for name, rows in groups.items():
        b = block_of[name]
        bs = BlockSeason(name, b, sorted(rows, key=lambda r: -r.total), disrupted_in(b, year), disrupted_in(b, year - 1))
        if b is not None:
            checks = [c for c in db.scalars(select(ScoutCheck).where(ScoutCheck.block_id == b.id)) if c.on.year == year]
            fruit = [c for c in checks if c.kind == "ofm_fruit"]
            harvest = [c for c in checks if c.kind == "harvest"]
            bs.fruit = max(fruit, key=scouting.share) if fruit else None
            bs.harvest = max(harvest, key=lambda c: c.on) if harvest else None
        out.append(bs)
    return sorted(out, key=lambda b: -b.per_trap)


def disruption(blocks: list[BlockSeason]) -> dict | None:
    """Catch per trap in disrupted blocks against the rest, this year and last; None if all are one kind."""
    def per_trap(rows: list[TrapSeason], last: bool) -> float | None:
        vals = [v for r in rows if (v := r.last_total if last else r.total) is not None]
        return sum(vals) / len(vals) if vals else None
    on = [t for b in blocks if b.disrupted for t in b.traps]
    off = [t for b in blocks if not b.disrupted for t in b.traps]
    if not on or not off:
        return None
    on_last = [t for b in blocks if b.disrupted_last for t in b.traps]
    off_last = [t for b in blocks if not b.disrupted_last for t in b.traps]
    return {"on": per_trap(on, False), "off": per_trap(off, False), "n_on": len(on), "n_off": len(off),
            "on_last": per_trap(on_last, True) if on_last else None,
            "off_last": per_trap(off_last, True) if off_last else None}


def change(now: float, before: float | None) -> str:
    """'up 40%', 'down 12%', 'about the same', or '' when there's nothing to compare with."""
    if before is None:
        return ""
    if before == 0:
        return "none last year" if now else "none either year"
    pct = round(100 * (now - before) / before)
    return "about the same" if abs(pct) < 10 else f"{'up' if pct > 0 else 'down'} {abs(pct)}%"


def label(pest: str) -> str:
    return SPECIES_LABELS.get(pest, pest)


# The model check (stage 12c): did the season go the way the degree-day model said?

LOW = 0.25  # a flight has ended once a week's catch falls to a quarter of its peak or less
MIN_PEAK = 3  # fewer moths than this at the top isn't called a flight


def flights(dates: list[date]) -> list[date]:
    """The week (its ending Sunday) each flight started, read off the weekly catch: a flight starts at the first
    week with a catch, and a new one when, after the catch fell to a quarter of the flight's peak or less, it
    rises again to at least 2 and twice that low. A rule of thumb for reading the catch, not a published one."""
    if not dates:
        return []
    weeks = Counter(catches.week_ending(d) for d in dates)
    first, last = min(weeks), max(weeks)
    series = [(first + timedelta(weeks=i), weeks.get(first + timedelta(weeks=i), 0))
              for i in range((last - first).days // 7 + 1)]
    starts, peak, low = [first], 0, None
    for w, n in series:
        if low is not None and n >= 2 and n >= 2 * low:
            if peak >= MIN_PEAK:
                starts.append(w)
            peak, low = n, None
            continue
        peak = max(peak, n)
        if peak >= MIN_PEAK and n <= LOW * peak:
            low = n if low is None else min(low, n)
    return starts


@dataclass
class TrapModel:
    trap: Trap
    biofix: date | None
    flights: list[date]
    second_dd: float | None  # degree days from biofix to the week the second flight started
    predicted: date | None  # the day the model's next flight was due, from the weather
    days_off: int | None  # seen minus predicted, in days (positive: later than the model)


def due_on(days: dict[date, tuple[float, float]], start: date, dd: float, base_f: float, end: date) -> date | None:
    """The first day the degree days from `start` reached `dd`, or None by `end` (or with no weather)."""
    total, d = 0.0, start
    while d <= end:
        if d not in days:
            return None
        total += phenology.be_degree_days(*days[d], base_f)
        if total >= dd:
            return d
        d += timedelta(days=1)
    return None


def model_check(db: Session, traps: list[Trap], pest: str, year: int, today: date) -> dict | None:
    model = phenology.MODELS.get(pest)
    if model is None:
        return None
    nxt = next((m for m in model.milestones if m.short == "Next flight"), None)
    rows = []
    for t in traps:
        if t.lure != pest:
            continue
        caught = lure_catch_dates(db, t, season=year)
        if not caught:
            continue
        biofix = own_biofix(db, t, year)
        starts = flights(caught)
        second_dd = predicted = days_off = None
        if biofix:
            days, _ = weather_days(db, t.id)
            end = min(date(year, 12, 31), today)
            if len(starts) > 1 and starts[1] - timedelta(days=6) > biofix:
                dd, missing = phenology.cumulative_dd(days, biofix, starts[1] - timedelta(days=6), model.base_f)
                second_dd = None if missing else dd
            if nxt:
                predicted = due_on(days, biofix, nxt.dd, model.base_f, end)
                if predicted and len(starts) > 1:
                    days_off = (starts[1] - timedelta(days=6) - predicted).days
        rows.append(TrapModel(t, biofix, starts, second_dd, predicted, days_off))
    if not rows:
        return None
    fixed = sorted((r.biofix, r.trap) for r in rows if r.biofix)
    return {"rows": rows, "next": nxt, "model": model,
            "earliest": fixed[0] if fixed else None, "latest": fixed[-1] if len(fixed) > 1 else None,
            "spread": (fixed[-1][0] - fixed[0][0]).days if len(fixed) > 1 else None,
            "most_flights": max(len(r.flights) for r in rows)}
