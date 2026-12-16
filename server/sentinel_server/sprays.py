"""Spray notes (stage 13a): date, block, product and target pest, and how many days the product lasts, with the
reason attached: for each of the block's traps for that pest, its biofix, degree days and catch in the week of
the spray, read when the note was written. Each spray is a mark on those traps' timing charts, with a bar for
the days it lasts.

A note for reading the chart and for why a spray was made, not the legal pesticide record: rates, re-entry and
pre-harvest intervals and the applicator stay in the grower's own system.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import catches, phenology, thresholds
from .models import PESTS, SPECIES_LABELS, Block, Event, Spray, Trap
from .services import phenology_status, weather_days

TARGETS = {**{p: SPECIES_LABELS[p] for p in PESTS}, "": "Something else"}
MAX_LASTS = 60


def reason(db: Session, block: Block, pest: str, on: date) -> list[dict]:
    """Each working trap in the block for the pest: biofix, DD from it to the spray day, the catch that week."""
    out = []
    week = catches.week_ending(on)
    for t in block.traps:
        if t.retired_at is not None or t.kind == "hub" or t.lure != pest:
            continue
        status = phenology_status(db, t) or {}
        biofix = status.get("biofix")
        dd = None
        if biofix and biofix <= on:
            total, missing = phenology.cumulative_dd(weather_days(db, t.id)[0], biofix, on,
                                                     phenology.MODELS[pest].base_f)
            dd = None if missing else total
        n = catches.trap_weeks(db, t, pest, [week]).counts.get(week)
        out.append({"trap": t.id, "name": t.name or t.id, "biofix": biofix.isoformat() if biofix else None,
                    "dd": round(dd) if dd is not None else None, "week": week.isoformat(), "catch": n,
                    "level": thresholds.rule(db, t).level(n, week).state})
    return out


def add(db: Session, block: Block, form: dict[str, str], on: date, user_id: int | None) -> Spray:
    product = " ".join(form.get("product", "").split())[:120]
    if not product:
        raise ValueError("Write the product sprayed.")
    pest = form.get("pest", "")
    if pest not in TARGETS:
        raise ValueError("Pick the pest it was for.")
    text = form.get("lasts", "").strip()
    if text and (not text.isdigit() or not 1 <= int(text) <= MAX_LASTS):
        raise ValueError(f"How long it lasts: a whole number of days, 1 to {MAX_LASTS}, or leave it empty.")
    s = Spray(farm_id=block.farm_id, block_id=block.id, on=on, product=product, pest=pest,
              lasts_days=int(text) if text else None, note=" ".join(form.get("note", "").split())[:300],
              reason=reason(db, block, pest, on) if pest else [], user_id=user_id)
    db.add(s)
    db.add(Event(farm_id=block.farm_id, user_id=user_id, kind="spray_added",
                 payload={"note": f"{block.name}: {product} on {on:%b %-d}"
                                  + (f" for {SPECIES_LABELS[pest].lower()}" if pest else "")}))
    db.flush()
    return s


def remove(db: Session, s: Spray, block: Block, user_id: int | None) -> None:
    db.add(Event(farm_id=block.farm_id, user_id=user_id, kind="spray_removed",
                 payload={"note": f"{block.name}: {s.product} on {s.on:%b %-d}"}))
    db.delete(s)
    db.flush()


def until(s: Spray) -> date | None:
    """The last day the product covers, counting the spray day as the first."""
    return s.on + timedelta(days=s.lasts_days - 1) if s.lasts_days else None


def for_block(db: Session, block: Block) -> list[Spray]:
    return list(db.scalars(select(Spray).where(Spray.block_id == block.id).order_by(Spray.on.desc(), Spray.id.desc())))


def for_trap(db: Session, trap: Trap) -> list[Spray]:
    """The block's sprays for this trap's pest, or for no pest in particular."""
    if trap.block_id is None:
        return []
    return list(db.scalars(select(Spray).where(Spray.block_id == trap.block_id, Spray.pest.in_((trap.lure, "")))
                           .order_by(Spray.on)))


def why(r: dict) -> str:
    """One trap's reading, as a sentence part: 'North gate: 6 that week (over the act figure), biofix Jun 1,
    380 DD'."""
    bits = [f"{r['name']}: " + ("no photo that week" if r["catch"] is None else f"{r['catch']:g} that week")
            + {"act": " (over the act figure)", "watch": " (at the watch figure)",
               "disrupted": " (disruption may be failing)"}.get(r["level"], "")]
    if r["biofix"]:
        bits.append(f"biofix {date.fromisoformat(r['biofix']):%b %-d}")
        if r["dd"] is not None:
            bits.append(f"{r['dd']} DD")
    else:
        bits.append("no biofix yet")
    return ", ".join(bits)

