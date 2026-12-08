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
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import catches, phenology, scouting
from .models import SPECIES_LABELS, Block, ScoutCheck, Trap
from .services import first_photo_day, lure_catch_dates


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
