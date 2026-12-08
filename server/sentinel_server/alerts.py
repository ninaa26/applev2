"""Alerts: what a grower or scout should hear about, worked out from the traps every few minutes (the worker)
and kept in the Alert table, each thing once.

What is checked, per camera trap:
- a week's catch at the watch or act figure, or any catch on a 1X codling moth lure in a disrupted block;
- the season's first catch, and the biofix (again if it moves);
- a degree-day milestone coming in the next few days on the forecast, and reached;
- photos late or missing (once per outage), the battery low and still falling, the liner full, the lure due.

Quiet by default (stage 8): each alert has a key naming what it is about, so it is made once and never again
the next day. Something already older than RECENT_DAYS when the server first notices it is stored quiet: it
won't be made again, but it isn't shown or sent either (a fresh install mustn't open with a season's alerts).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import catches, degree_days, health, thresholds
from .models import SPECIES_LABELS, Alert, AlertSeen, Trap, utcnow
from .services import camera_traps, liner_fullness, local_date, lure_status, open_card, phenology_status

log = logging.getLogger(__name__)

RECENT_DAYS = 3  # older than this when first noticed: kept quiet
SOON_DAYS = 3  # a milestone this many days ahead on the forecast is worth a heads-up
AGAIN_AFTER_DAYS = 14  # a camera, battery, liner or lure problem that comes back after this long is new again
SHOWN_DAYS = 30  # the alerts page shows this far back
SEVERITY = ("info", "fix", "watch", "act")  # least to most pressing

KINDS = {
    "threshold": "Over a threshold",
    "disrupted": "Disruption may be failing",
    "first_catch": "First catch",
    "biofix": "Biofix",
    "milestone_soon": "Coming up",
    "milestone": "Degree-day milestone",
    "photos": "Photos late or missing",
    "battery": "Battery low",
    "liner": "Liner full",
    "lure": "Lure due",
}


@dataclass
class Found:
    key: str
    kind: str
    level: str
    title: str
    detail: str
    on: date


def _name(t: Trap) -> str:
    return t.name or t.id


def _pest(t: Trap) -> str:
    return SPECIES_LABELS.get(t.lure, t.lure).lower()


def for_trap(db: Session, trap: Trap, now: datetime) -> list[Found]:
    today = local_date(now)
    out: list[Found] = []
    name, pest = _name(trap), _pest(trap)

    # This week and last week against the block's thresholds: watch, act, or a 1X lure in a disrupted block.
    weeks = catches.weeks_back(2, today)
    counts = catches.trap_weeks(db, trap, trap.lure, weeks).counts
    rule = thresholds.rule(db, trap)
    for w in weeks:
        n = counts.get(w)
        lv = rule.level(n, w)
        on = min(w, today)
        if lv.state == "disrupted":
            out.append(Found(f"disrupted:{trap.id}:{w}", "disrupted", "act",
                             f"{name}: {n:g} {pest} on a 1X lure in a disrupted block",
                             "Dispensers should mask a 1X lure, so a catch can mean the disruption is failing. "
                             "Check the block's dispensers and scout for damage.", on))
        elif lv.state in ("watch", "act"):
            fig = lv.act if lv.state == "act" else lv.watch
            out.append(Found(f"threshold:{trap.id}:{w}:{lv.state}", "threshold", lv.state,
                             f"{name}: {n:g} {pest} in the week to {w:%b %-d}, "
                             f"{'at' if n == fig else 'over'} the {lv.state} figure of {fig:g}",
                             thresholds.OFM_TIMING if trap.lure == "OFM" else
                             "Cornell's figure for a trap a week; see the trap's page for the spray timing.", on))

    dates = catches.capture_dates(db, trap, today.year)
    if dates["first"]:
        out.append(Found(f"first:{trap.id}:{today.year}", "first_catch", "info",
                         f"{name}: first {pest} of the season", f"Caught {dates['first']:%b %-d}. The biofix "
                         "follows once catches keep up two weeks running.", dates["first"]))

    status = phenology_status(db, trap) or {}
    biofix = status.get("biofix")
    if biofix:
        how = ("set by a person" if status.get("biofix_set") else
               "taken from the block's other traps" if status.get("biofix_from") else "from the catches")
        # Keyed on the date: a biofix that moves is news again. Noticed when it is found, not on its date.
        out.append(Found(f"biofix:{trap.id}:{biofix}", "biofix", "info", f"{name}: {pest} biofix {biofix:%b %-d}",
                         f"The degree-day clock starts here ({how}).",
                         today if biofix >= today - timedelta(days=21) else biofix))
        coming = degree_days.coming_events(db, trap)
        for e in coming["events"]:
            m, when = e["milestone"], e["on"]
            if e["how"] == "reached" and when:
                out.append(Found(f"milestone:{trap.id}:{biofix}:{m.dd:g}", "milestone", "info",
                                 f"{name}: {m.short or m.label} ({m.dd:g} DD), {when:%b %-d}", m.label, when))
            elif e["how"] == "forecast" and when and when <= today + timedelta(days=SOON_DAYS):
                days = (when - today).days
                out.append(Found(f"soon:{trap.id}:{biofix}:{m.dd:g}", "milestone_soon", "watch",
                                 f"{name}: {m.short or m.label} {'today' if days == 0 else 'tomorrow' if days == 1 else f'in {days} days'}"
                                 f" ({when:%a %b %-d})", f"{m.label}. On the weather forecast, {m.dd:g} DD since biofix.", today))

    h = health.camera(db, trap, now)
    if h.photos["state"] in ("late", "missing") and h.photo_at:
        since = local_date(h.photo_at)
        out.append(Found(f"photos:{trap.id}:{h.photo_at:%Y%m%dT%H%M}", "photos", "fix",
                         f"{name}: no photo since {health.to_local(h.photo_at):%b %-d, %-I %p}",
                         " ".join(x for x in (h.problem, h.hint) if x), since))
    if h.battery["state"] in ("low", "dead"):
        out.append(Found(f"battery:{trap.id}:{h.battery['state']}:{today}", "battery", "fix",
                         f"{name}: {h.battery['words'].lower()}", h.battery.get("hint", ""), today))

    card = open_card(db, trap.id)
    full = liner_fullness(db, card)
    if card and full and full["full"]:
        out.append(Found(f"liner:{card.id}", "liner", "fix", f"{name}: liner full ({full['n']} things stuck on it)",
                         "Past this, counts get less accurate. Swap the liner on your next visit.", local_date(full["at"])))
    lure = lure_status(db, trap, today)
    if lure["state"] in ("soon", "overdue"):
        left = lure["left"]
        out.append(Found(f"lure:{lure['lure'].id}:{lure['state']}", "lure", "fix" if left < 0 else "info",
                         f"{name}: lure {'overdue by ' + str(-left) + ' day' + ('s' if left != -1 else '') if left < 0 else 'due ' + format(lure['due'], '%b %-d')}",
                         f"{lure['label']}, in since {lure['lure'].put_in_on:%b %-d}; it lasts about {lure['life']} days.",
                         today if left >= 0 else lure["due"]))
    return out


def _again(db: Session, f: Found, trap_id: str, now: datetime) -> bool:
    """For problems keyed by day (battery): one alert per stretch, not one a day."""
    if f.kind != "battery":
        return True
    prefix = f.key.rsplit(":", 1)[0] + ":"
    return db.scalar(select(func.count()).select_from(Alert).where(
        Alert.trap_id == trap_id, Alert.key.startswith(prefix), Alert.at >= now - timedelta(days=AGAIN_AFTER_DAYS))) == 0


def check(db: Session, now: datetime | None = None) -> list[Alert]:
    """Look over every camera trap and store what is new. Returns the new alerts (quiet ones included)."""
    now = now or utcnow()
    today = local_date(now)
    made: list[Alert] = []
    for trap in camera_traps(db):
        try:
            found = for_trap(db, trap, now)
        except Exception:
            log.exception("alerts: couldn't check %s", trap.id)
            continue
        have = set(db.scalars(select(Alert.key).where(Alert.key.in_([f.key for f in found]))))
        keys = {f.key for f in found}
        for f in found:
            # When a week reaches act straight away, the watch alert for it would only repeat it.
            if f.key in have or (f.key.endswith(":watch") and f.key[:-6] + ":act" in keys | have):
                continue
            if not _again(db, f, trap.id, now):
                continue
            a = Alert(key=f.key, farm_id=trap.farm_id, trap_id=trap.id, kind=f.kind, level=f.level, title=f.title[:300],
                      detail=f.detail[:600], on=f.on, quiet=f.on < today - timedelta(days=RECENT_DAYS), at=now)
            db.add(a)
            made.append(a)
        db.flush()
    return made


def listed(db: Session, farms, user_id: int | None, now: datetime | None = None) -> list[dict]:
    """The alerts page: the last SHOWN_DAYS of alerts that aren't quiet, newest first, each with whether this
    person has seen it."""
    now = now or utcnow()
    q = select(Alert).where(Alert.quiet.is_(False), Alert.at >= now - timedelta(days=SHOWN_DAYS))
    if farms is not None:
        q = q.where(Alert.farm_id.in_(farms))
    rows = list(db.scalars(q.order_by(Alert.at.desc(), Alert.id.desc())))
    seen = set(db.scalars(select(AlertSeen.alert_id).where(AlertSeen.user_id == user_id,
                                                           AlertSeen.alert_id.in_([a.id for a in rows])))) if user_id else set()
    return [{"alert": a, "seen": a.id in seen} for a in rows]


def groups(rows: list[dict]) -> list[dict]:
    """Alerts of one kind made on one day, together: "3 traps over a threshold" rather than three lines."""
    out: list[dict] = []
    by: dict[tuple, dict] = {}
    for r in rows:
        a = r["alert"]
        k = (local_date(a.at), a.kind)
        if k not in by:
            by[k] = {"day": k[0], "kind": a.kind, "label": KINDS.get(a.kind, a.kind), "rows": [], "level": a.level}
            out.append(by[k])
        g = by[k]
        g["rows"].append(r)
        if SEVERITY.index(a.level) > SEVERITY.index(g["level"]):
            g["level"] = a.level
    for g in out:
        g["unseen"] = sum(not r["seen"] for r in g["rows"])
    # Newest day first; within a day the most pressing first (a spray decision before a biofix note).
    out.sort(key=lambda g: (-g["day"].toordinal(), -SEVERITY.index(g["level"])))
    return out


def unseen_count(db: Session, farms, user_id: int | None, now: datetime | None = None) -> int:
    if not user_id:
        return 0
    return sum(not r["seen"] for r in listed(db, farms, user_id, now))


def mark_seen(db: Session, user_id: int, ids: list[int], farms) -> int:
    q = select(Alert).where(Alert.id.in_(ids))
    if farms is not None:
        q = q.where(Alert.farm_id.in_(farms))
    alerts = list(db.scalars(q))
    have = set(db.scalars(select(AlertSeen.alert_id).where(AlertSeen.user_id == user_id,
                                                           AlertSeen.alert_id.in_([a.id for a in alerts]))))
    for a in alerts:
        if a.id not in have:
            db.add(AlertSeen(alert_id=a.id, user_id=user_id))
    return len(alerts) - len(have)
