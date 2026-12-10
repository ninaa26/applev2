"""Records for audits (stage 13b): what Eco Apple auditors and the Elements of IPM list ask a grower to keep,
filled in from the traps, printable (so also PDFs).

- The weekly scouting report: date, block, trap, pest, the week's catch, the threshold used, biofix and degree
  days, and who checked (the camera's photos, and the people who confirmed or fixed its counts that week).
- The season record per block: every week's counts per trap, the biofix dates, sampling results, sprays and
  harvest damage.
- The NEWA biofix record sheet: a row per block and trap, a biofix date per species.

Traps taken out of the orchard stay in the records for the weeks they took photos.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import catches, compare, phenology, thresholds
from .models import PESTS, Block, Capture, Card, Correction, Review, ScoutCheck, Spray, Track, Trap, User
from .services import all_traps, local_date, own_biofix, weather_days


def cameras(db: Session, farms) -> list[Trap]:
    """Every camera trap of the farm, removed ones included."""
    return [t for t in all_traps(db, farms) if t.kind != "hub"]


def biofix_dd(db: Session, trap: Trap, on: date) -> tuple[date | None, float | None]:
    """The trap's biofix for that season (a person's date, else its first sustained catch) and the degree days
    from it to `on`."""
    biofix = own_biofix(db, trap, on.year)
    model = phenology.MODELS.get(trap.lure)
    if biofix is None or model is None or biofix > on:
        return biofix, None
    dd, missing = phenology.cumulative_dd(weather_days(db, trap.id)[0], biofix, on, model.base_f)
    return biofix, None if missing else dd


def checked_by(db: Session, trap: Trap, week: date) -> list[str]:
    """The people who confirmed or fixed the trap's counts during the week (local Monday to Sunday)."""
    # A day wider either side in UTC, then exact on the local day.
    start = datetime.combine(week - timedelta(days=7), datetime.min.time())
    end = datetime.combine(week + timedelta(days=2), datetime.min.time())
    acts = list(db.execute(select(Review.user_id, Review.created_at).join(Track, Review.track_id == Track.id)
                           .join(Card, Track.card_id == Card.id)
                           .where(Card.trap_id == trap.id, Review.created_at >= start, Review.created_at < end)))
    acts += list(db.execute(select(Correction.user_id, Correction.created_at)
                            .join(Capture, Correction.capture_id == Capture.id)
                            .where(Capture.trap_id == trap.id, Correction.created_at >= start,
                                   Correction.created_at < end)))
    ids = {uid for uid, at in acts if uid is not None and week - timedelta(days=6) <= local_date(at) <= week}
    if not ids:
        return []
    return [u.name or u.email for u in db.scalars(select(User).where(User.id.in_(ids)).order_by(User.name))]


@dataclass
class ScoutRow:
    trap: Trap
    block: str
    pest: str
    catch: float | None
    level: thresholds.Level
    biofix: date | None
    dd: float | None
    last_photo: date | None
    checked: list[str]


def scouting(db: Session, traps: list[Trap], week: date) -> list[ScoutRow]:
    rows = []
    for t in traps:
        n = catches.trap_weeks(db, t, t.lure, [week]).counts.get(week)
        if t.retired_at is not None and n is None:
            continue  # gone and silent that week
        days = [local_date(at) for at in db.scalars(select(Capture.captured_at).where(
            Capture.trap_id == t.id, Capture.captured_at >= datetime.combine(week - timedelta(days=7), datetime.min.time()),
            Capture.captured_at < datetime.combine(week + timedelta(days=2), datetime.min.time())))]
        last_day = max((d for d in days if week - timedelta(days=6) <= d <= week), default=None)
        biofix, dd = biofix_dd(db, t, week)
        rows.append(ScoutRow(t, t.block.name if t.block else "No block", t.lure, n,
                             thresholds.rule(db, t).level(n, week), biofix, dd,
                             last_day,
                             checked_by(db, t, week)))
    rows.sort(key=lambda r: (r.block == "No block", r.block, PESTS.index(r.pest) if r.pest in PESTS else 9,
                             (r.trap.name or r.trap.id).lower()))
    return rows


def scouting_rows(rows: list[ScoutRow], week: date) -> tuple[list[str], list[list]]:
    """The scouting report for the download (exports.as_csv or as_xlsx)."""
    head = ["week start", "week end", "block", "trap", "trap name", "pest", "catch", "reading", "watch at",
            "act at", "biofix", "DD since biofix", "DD base F", "last photo", "checked by"]
    out = []
    for r in rows:
        model = phenology.MODELS.get(r.pest)
        out.append([(week - timedelta(days=6)).isoformat(), week.isoformat(), r.block, r.trap.id, r.trap.name, r.pest,
                    "-" if r.catch is None else r.catch, r.level.state or "no threshold",
                    "" if r.level.watch is None else f"{r.level.watch:g}", "" if r.level.act is None else f"{r.level.act:g}",
                    r.biofix.isoformat() if r.biofix else "", "" if r.dd is None else round(r.dd),
                    model.base_f if model else "", r.last_photo.isoformat() if r.last_photo else "",
                    "; ".join(["camera", *r.checked])])
    return head, out


@dataclass
class Season:
    block: Block
    year: int
    weeks: list[date]
    traps: list[dict]  # trap, counts per week, total, biofix
    checks: list[ScoutCheck]
    sprays: list[Spray]


def season(db: Session, block: Block, year: int, today: date) -> Season:
    """May to September, widened to any week of the year the block's traps took photos."""
    weeks = compare.weeks_for(year, "year", today)
    watched = {w for t in block.traps if t.kind != "hub"
               for w, n in (catches.trap_weeks(db, t, t.lure, weeks).counts.items() if weeks else []) if n is not None}
    usual = compare.weeks_for(year, "season", today)
    lo, hi = min(watched | set(usual[:1]), default=None), max(watched | set(usual[-1:]), default=None)
    weeks = [w for w in weeks if lo and hi and lo <= w <= hi]
    rows = []
    for t in sorted((t for t in block.traps if t.kind != "hub"), key=lambda t: (t.lure, t.name or t.id)):
        counts = catches.trap_weeks(db, t, t.lure, weeks).counts if weeks else {}
        if t.retired_at is not None and all(v is None for v in counts.values()):
            continue
        rows.append({"trap": t, "counts": [counts.get(w) for w in weeks],
                     "total": sum(v for v in counts.values() if v is not None), "biofix": own_biofix(db, t, year)})
    checks = [c for c in db.scalars(select(ScoutCheck).where(ScoutCheck.block_id == block.id).order_by(ScoutCheck.on))
              if c.on.year == year]
    sprays = [s for s in db.scalars(select(Spray).where(Spray.block_id == block.id).order_by(Spray.on))
              if s.on.year == year]
    return Season(block, year, weeks, rows, checks, sprays)


def biofix_sheet(db: Session, traps: list[Trap], year: int) -> list[dict]:
    """NEWA's biofix record sheet: a row per trap, by block, with the first capture and the biofix (first
    sustained capture, or a person's date) in its species' columns."""
    rows = []
    for t in traps:
        if t.lure not in PESTS:
            continue
        c = catches.capture_dates(db, t, year)
        if t.retired_at is not None and not c["first"]:
            continue
        rows.append({"block": t.block.name if t.block else "No block", "trap": t, "species": t.lure,
                     "first": c["first"], "biofix": c["sustained"],
                     "how": "" if not c["sustained"] else "set by a person" if c["sustained_set"] else "from the catches"})
    rows.sort(key=lambda r: (r["block"] == "No block", r["block"], (r["trap"].name or r["trap"].id).lower()))
    return rows
