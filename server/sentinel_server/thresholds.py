"""Catch thresholds: two numbers per pest, "watch" and "act", in moths per trap per week. They colour every
count on the site (fine, watch, act) and decide when a week adds a spray window.

They start at Cornell's figures and are settings of the block, so a grower can change them for one block.
Every change is an event with the old and new values, so the value in use for any past week can be read
back from the history (an audit item).

- Codling moth: act at 5 a trap a week. Under mating disruption a 1X lure is masked by the dispensers, so
  any catch reads "disruption may be failing" instead of being compared with 5.
- Oriental fruit moth: act at 30 in the first flight, then 10.
- Obliquebanded leafroller: no trap threshold; the decision comes from sampling terminals.

The watch figures are ours (about half the act figure), not Cornell's. All of these were set on the small
traps the network uses; ours is a large delta and there is no published correction.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Block, Event, Trap

DEFAULTS: dict[str, dict[str, float]] = {
    "CM": {"watch": 3, "act": 5},
    "OFM": {"watch": 15, "act": 30, "watch_later": 5, "act_later": 10},
}
FIELDS = {"CM": ("watch", "act"), "OFM": ("watch", "act", "watch_later", "act_later")}
LABELS = {"watch": "Watch at", "act": "Act at", "watch_later": "Watch at, later flights",
          "act_later": "Act at, later flights"}
SMALL_TRAP_NOTE = ("Thresholds were set on the small traps Cornell's network uses. Ours is a large delta and "
                   "there is no published correction, so read them as a guide.")
NO_THRESHOLD = {"OBLR": "There is no trap threshold for obliquebanded leafroller: the decision comes from "
                        "sampling growing terminals for larvae."}
OFM_TIMING = ("A high week does not mean spray today: Cornell times it 3 to 4 days after the peak catch, or "
              "7 days after the flight starts.")
PETE_DD = (200, 250)  # CCE's Modified PETE: a codling moth week over threshold adds a spray 200-250 DD50 later


def for_block(block: Block | None, pest: str) -> dict[str, float] | None:
    """The thresholds in use for a pest in this block (Cornell's when the block has none of its own)."""
    if pest not in DEFAULTS:
        return None
    own = (block.thresholds or {}).get(pest, {}) if block else {}
    return {k: float(own.get(k, v)) for k, v in DEFAULTS[pest].items()}


def set_for_block(db: Session, block: Block, values: dict[str, dict[str, float]]) -> None:
    """Save a block's thresholds. Watch must be below act; figures equal to Cornell's are not stored, so a
    later change to the defaults reaches them."""
    new: dict[str, dict[str, float]] = {}
    for pest, fields in FIELDS.items():
        got = {f: float(values.get(pest, {}).get(f, DEFAULTS[pest][f])) for f in fields}
        if any(v < 0 or v > 10000 for v in got.values()):
            raise ValueError("A threshold is a number of moths, from 0 up.")
        for w, a in (("watch", "act"), ("watch_later", "act_later")):
            if w in got and got[w] >= got[a]:
                raise ValueError(f"{pest}: watch ({got[w]:g}) has to be below act ({got[a]:g}).")
        own = {f: v for f, v in got.items() if v != DEFAULTS[pest][f]}
        if own:
            new[pest] = own
    if new == (block.thresholds or {}):
        return
    old = {p: for_block(block, p) for p in FIELDS}
    block.thresholds = new
    db.add(Event(kind="thresholds_set", farm_id=block.farm_id, payload={
        "note": f"{block.name}: " + "; ".join(f"{p} watch {t['watch']:g}, act {t['act']:g}"
                                             + (f" (later {t['watch_later']:g}, {t['act_later']:g})" if p == "OFM" else "")
                                             for p in FIELDS if (t := for_block(block, p))),
        "block_id": block.id, "old": old, "new": {p: for_block(block, p) for p in FIELDS}}))


@dataclass
class Level:
    state: str  # ok, watch, act, disrupted; "" when there is no threshold
    act: float | None = None
    watch: float | None = None
    text: str = ""


def level(n: float | None, pest: str, block: Block | None, *, later_flight: bool = False,
          masked: bool = False) -> Level:
    """How one trap's week of catches reads against its block's thresholds. masked: a 1X codling moth lure in
    a disrupted block, where any catch is a warning."""
    t = for_block(block, pest)
    if n is None or t is None:
        return Level("")
    if masked:
        return Level("disrupted" if n > 0 else "ok", 0, 0,
                     "Disruption may be failing: a 1X lure in a disrupted block shouldn't catch." if n > 0 else "")
    act, watch = (t["act_later"], t["watch_later"]) if later_flight and "act_later" in t else (t["act"], t["watch"])
    if n >= act:
        return Level("act", act, watch, f"At or over {act:g} a trap a week")
    if n >= watch:
        return Level("watch", act, watch, f"At or over {watch:g}, the watch figure")
    return Level("ok", act, watch)


def masked(db: Session, trap: Trap) -> bool:
    """A 1X codling moth lure in a block under mating disruption."""
    from .services import current_lure

    if trap.lure != "CM" or not (trap.block and trap.block.disrupted):
        return False
    lure = current_lure(db, trap.id)
    return lure is None or lure.kind == "1X"


OFM_NEXT_FLIGHT_DD = 965  # phenology.MODELS["OFM"]: the next generation's moths start flying


def later_flight_from(db: Session, trap: Trap) -> date | None:
    """For an oriental fruit moth trap: the day the first flight ended (965 DD45 after biofix), after which
    the lower "later flights" thresholds apply. None while still in the first flight, or for other pests."""
    from .phenology import be_degree_days
    from .services import local_date, phenology_status, utcnow, weather_days

    if trap.lure != "OFM":
        return None
    status = phenology_status(db, trap)
    if not status or not status.get("biofix"):
        return None
    days, _ = weather_days(db, trap.id)
    total, d, today = 0.0, status["biofix"], local_date(utcnow())
    while d <= today:
        if d in days:
            total += be_degree_days(*days[d], 45)
            if total >= OFM_NEXT_FLIGHT_DD:
                return d
        d += timedelta(days=1)
    return None


@dataclass
class TrapRule:
    """What a trap's catches are read against: computed once per page, then applied to any week."""
    trap: Trap
    masked: bool
    later_from: date | None

    def level(self, n: float | None, week_end: date | None = None) -> Level:
        later = self.later_from is not None and (week_end is None or week_end > self.later_from)
        return level(n, self.trap.lure, self.trap.block, later_flight=later, masked=self.masked)


def rule(db: Session, trap: Trap) -> TrapRule:
    return TrapRule(trap, masked(db, trap), later_flight_from(db, trap))


def history(db: Session, block: Block) -> list[Event]:
    events = db.scalars(select(Event).where(Event.kind == "thresholds_set", Event.farm_id == block.farm_id)
                        .order_by(Event.at.desc()))
    return [e for e in events if (e.payload or {}).get("block_id") == block.id]


def pete_windows(weekly: dict[date, float | None], act: float, days: dict[date, tuple[float, float]],
                 today: date) -> list[dict]:
    """Codling moth weeks over the act threshold, each with its Modified PETE spray window: 200-250 DD50
    after the week ends. Gives the DD so far, the state (coming, open, past) and the dates when known."""
    from .phenology import be_degree_days

    out = []
    for week_end, n in sorted(weekly.items()):
        if n is None or n < act or week_end > today:
            continue
        total, opened, closed = 0.0, None, None
        d = week_end + timedelta(days=1)
        while d <= today:
            if d in days:
                total += be_degree_days(*days[d], 50)
            if opened is None and total >= PETE_DD[0]:
                opened = d
            if closed is None and total >= PETE_DD[1]:
                closed = d
            d += timedelta(days=1)
        state = "past" if closed else "open" if opened else "coming"
        out.append({"week": week_end, "catch": n, "dd": round(total), "state": state, "opened": opened,
                    "closed": closed})
    return out
