"""Scouting checks per block (stage 10): what people see on the trees, next to what the traps say.

- Bloom stages: the day a block reached green tip, pink, bloom and petal fall. Petal fall times oriental fruit
  moth's first generation and starts the plum curculio clock; pink opens leafroller sampling.
- OFM fruit checks (July and late August): fruit looked at and fruit damaged, as a share.
- Harvest damage: fruit sampled, stings and entries. The only check on whether the season's decisions worked.

- Leafroller sequential sampling: trees of 10 sites until the stop lines say treat or don't (oblr.py).
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import oblr
from .models import Block, Event, ScoutCheck

STAGES = {"green_tip": "Green tip", "pink": "Pink", "bloom": "Bloom", "petal_fall": "Petal fall"}
KINDS = {"bloom": "Bloom stage", "ofm_fruit": "OFM fruit check", "harvest": "Harvest damage",
         "oblr": "Leafroller sampling"}
MAX_FRUIT = 100_000


def _count(text: str, what: str) -> int:
    try:
        n = int(text.strip())
    except ValueError:
        raise ValueError(f"{what}: give a whole number.") from None
    if not 0 <= n <= MAX_FRUIT:
        raise ValueError(f"{what}: 0 to {MAX_FRUIT}.")
    return n


def record(db: Session, block: Block, kind: str, on: date, form: dict[str, str], user_id: int | None) -> ScoutCheck:
    """Store one check from the block page's forms. Raises ValueError with a sentence for the person."""
    if kind == "bloom":
        stage = form.get("stage", "")
        if stage not in STAGES:
            raise ValueError("Pick a bloom stage.")
        data: dict = {"stage": stage}
        # One date per stage a season: a second entry corrects the first.
        for old in db.scalars(select(ScoutCheck).where(ScoutCheck.block_id == block.id, ScoutCheck.kind == "bloom")):
            if old.data.get("stage") == stage and old.on.year == on.year:
                db.delete(old)
    elif kind == "ofm_fruit":
        fruit, damaged = _count(form.get("fruit", ""), "Fruit looked at"), _count(form.get("damaged", ""), "Fruit damaged")
        if not fruit or damaged > fruit:
            raise ValueError("Fruit damaged can't be more than fruit looked at, and at least one fruit is needed.")
        data = {"fruit": fruit, "damaged": damaged}
    elif kind == "harvest":
        fruit = _count(form.get("fruit", ""), "Fruit sampled")
        stings, entries = _count(form.get("stings", "0") or "0", "Stings"), _count(form.get("entries", "0") or "0", "Entries")
        if not fruit or stings + entries > fruit:
            raise ValueError("Stings and entries are counted on the fruit sampled, so they can't add up to more.")
        data = {"fruit": fruit, "stings": stings, "entries": entries}
    elif kind == "oblr":
        plan = oblr.PLANS.get(form.get("plan", ""))
        if plan is None:
            raise ValueError("Pick bloom or summer sampling.")
        trees = oblr.parse_trees(form.get("trees", ""))
        result, sampled, infested = oblr.decide(plan, trees)
        if result == "continue":
            raise ValueError("Keep sampling: the count hasn't reached a stop line yet.")
        if oblr.decide(plan, trees[:-1])[0] != "continue":
            raise ValueError("The sample had already stopped before the last tree. Start it again.")
        data = {"plan": plan.key, "trees": trees, "sampled": sampled, "infested": infested, "result": result}
    else:
        raise ValueError("Unknown check.")
    c = ScoutCheck(farm_id=block.farm_id, block_id=block.id, kind=kind, on=on, data=data,
                   note=" ".join(form.get("note", "").split())[:500], user_id=user_id)
    db.add(c)
    db.add(Event(farm_id=block.farm_id, user_id=user_id, kind=f"scout_{kind}", payload={"note": f"{block.name}: {summary(c)}"}))
    db.flush()
    return c


def share(c: ScoutCheck) -> float:
    """Damaged fruit as a percentage."""
    d = c.data
    hit = d.get("damaged", d.get("stings", 0) + d.get("entries", 0))
    return 100 * hit / d["fruit"] if d.get("fruit") else 0.0


def reading(c: ScoutCheck) -> tuple[str, str]:
    """(level, words) for an OFM fruit check: the plan's bands of under 2% and over 5%."""
    pct = share(c)
    if pct < 2:
        return "ok", "Under 2% damaged: low."
    if pct <= 5:
        return "watch", "2 to 5% damaged."
    return "act", "Over 5% damaged: oriental fruit moth needs attention next season."


def summary(c: ScoutCheck) -> str:
    d = c.data
    if c.kind == "bloom":
        return f"{STAGES[d['stage']]} on {c.on:%b %-d}"
    if c.kind == "oblr":
        return (f"Leafroller, {oblr.PLANS[d['plan']].label.lower()}: {d['infested']} of {d['sampled']} sites, "
                f"{oblr.RESULTS[d['result']].lower()}")
    if c.kind == "ofm_fruit":
        return f"{d['damaged']} of {d['fruit']} fruit damaged ({share(c):.1f}%)"
    return f"{d['stings']} stings and {d['entries']} entries in {d['fruit']} fruit ({share(c):.1f}%)"


def for_block(db: Session, block: Block, year: int) -> dict:
    checks = list(db.scalars(select(ScoutCheck).where(ScoutCheck.block_id == block.id)
                             .order_by(ScoutCheck.on.desc(), ScoutCheck.id.desc())))
    this_year = [c for c in checks if c.on.year == year]
    bloom = {c.data["stage"]: c for c in this_year if c.kind == "bloom"}
    return {"bloom": [(k, label, bloom.get(k)) for k, label in STAGES.items()],
            "fruit": [c for c in this_year if c.kind == "ofm_fruit"],
            "oblr": [c for c in this_year if c.kind == "oblr"],
            "harvest": [c for c in checks if c.kind == "harvest"]}  # every year: comparing seasons is the point
