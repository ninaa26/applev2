"""The weekly report (stage 8): one farm's week, Monday to Sunday, for the grower, the scout and their
extension contact. Highlights first (what crossed a threshold, what is due, what needs fixing), then each trap
with its catch against the threshold, last week's, its degree-day sentence and a link to its page.

It is a page (/report, printable, so also a PDF) and an email sent on Mondays at SEND_HOUR to every member
who has confirmed their address and kept the weekly report on, and to the farm's report contact if it has
one. It doubles as the record of why a spray was made: a past week's counts, thresholds and alerts read the same
later (timing and upkeep, which are as of today, are shown only for the latest week).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import alert_mail, alerts, catches, mail, thresholds
from .models import SPECIES_LABELS, Alert, AlertPref, Farm, Membership, Trap, User, utcnow
from .services import camera_traps, liner_fullness, local_date, lure_status, open_card, phenology_status, trap_health
from .settings import get_settings

log = logging.getLogger(__name__)

SEND_WEEKDAY = 0  # Monday
SEND_HOUR = 7  # local
SENT_WHEN = "Mondays at 7 am"


@dataclass
class TrapLine:
    trap: Trap
    count: float | None  # this week's catch of the trap's pest (None: no photo all week)
    last: float | None
    level: thresholds.Level
    outlook: str = ""
    todo: list[str] = field(default_factory=list)


@dataclass
class Report:
    farm: Farm
    week: date  # the Sunday the week ends
    lines: list[TrapLine]
    highlights: list[Alert]
    todo: list[tuple[Trap, str]]
    pests: list[dict]

    @property
    def start(self) -> date:
        return self.week - timedelta(days=6)

    @property
    def title(self) -> str:
        return f"{self.farm.name}: the week of {self.start:%b %-d} to {self.week:%b %-d}"


def last_full_week(today: date) -> date:
    """The Sunday ending the most recent week that is over."""
    return catches.week_ending(today) - timedelta(weeks=1)


def build(db: Session, farm: Farm, week: date, now: datetime | None = None) -> Report:
    now = now or utcnow()
    # Timing and upkeep are as of now, so they're only shown for the latest week (or the one still running).
    recent = week >= last_full_week(local_date(now))
    lines: list[TrapLine] = []
    todo: list[tuple[Trap, str]] = []
    for t in camera_traps(db, frozenset({farm.id})):
        tw = catches.trap_weeks(db, t, t.lure, [week - timedelta(weeks=1), week]).counts
        n, last = tw.get(week), tw.get(week - timedelta(weeks=1))
        line = TrapLine(trap=t, count=n, last=last, level=thresholds.rule(db, t).level(n, week))
        pheno = phenology_status(db, t) if recent else None
        if pheno and pheno.get("outlook"):
            line.outlook = pheno["outlook"]["headline"]
        if n is None:
            line.todo.append("No photo all week: check the camera")
        if recent:
            lure = lure_status(db, t)
            if lure and lure.get("state") in ("overdue", "soon"):
                line.todo.append("Change the lure" + (" (overdue)" if lure["state"] == "overdue" else " soon"))
            full = liner_fullness(db, open_card(db, t.id))
            if full and full.get("full"):
                line.todo.append("Change the liner: it's full")
            if trap_health(db, t)["state"] in ("offline", "never"):
                line.todo.append("Camera not heard from")
        todo += [(t, s) for s in line.todo]
        lines.append(line)
    # What happened that week, by the day it happened (an alert noticed late is still that week's), quiet
    # ones included: this is the record, not a notification.
    highlights = list(db.scalars(select(Alert).where(
        Alert.farm_id == farm.id, Alert.on >= week - timedelta(days=6), Alert.on <= week,
        Alert.kind.in_(("threshold", "disrupted", "first_catch", "biofix", "milestone", "milestone_soon")))))
    highlights.sort(key=lambda a: (-alerts.SEVERITY.index(a.level), a.at))
    pests = []
    for sp in sorted({ln.trap.lure for ln in lines}):
        mine = [ln for ln in lines if ln.trap.lure == sp]
        counted = [ln.count for ln in mine if ln.count is not None]
        pests.append({"pest": sp, "label": SPECIES_LABELS.get(sp, sp), "traps": len(mine), "reporting": len(counted),
                      "total": sum(counted), "act": sum(ln.level.state in ("act", "disrupted") for ln in mine),
                      "watch": sum(ln.level.state == "watch" for ln in mine)})
    order = {"disrupted": 0, "act": 1, "watch": 2}
    lines.sort(key=lambda ln: (order.get(ln.level.state, 3), (ln.trap.name or ln.trap.id).lower()))
    return Report(farm=farm, week=week, lines=lines, highlights=highlights, todo=todo, pests=pests)


def _n(x: float | None) -> str:
    return "no photo" if x is None else f"{x:g}"


def text(r: Report) -> str:
    """The email: the same report as plain text."""
    site = get_settings().public_url
    out = [r.title, ""]
    for p in r.pests:
        bits = [f"{p['total']:g} in {p['reporting']} of {p['traps']} traps"]
        if p["act"]:
            bits.append(f"{p['act']} at or over the act figure")
        if p["watch"]:
            bits.append(f"{p['watch']} at the watch figure")
        out.append(f"{p['label']}: " + ", ".join(bits))
    out.append("")
    if r.highlights:
        out.append("This week")
        out += [f"- {a.title}" for a in r.highlights]
        out.append("")
    if r.todo:
        out.append("To do")
        out += [f"- {t.name or t.id}: {s}" for t, s in r.todo]
        out.append("")
    out.append("Each trap (this week, last week)")
    for ln in r.lines:
        state = {"act": " - over the act figure", "disrupted": " - disruption may be failing",
                 "watch": " - at the watch figure"}.get(ln.level.state, "")
        out.append(f"- {ln.trap.name or ln.trap.id}, {SPECIES_LABELS.get(ln.trap.lure, ln.trap.lure)}: "
                   f"{_n(ln.count)}, {_n(ln.last)}{state}")
        if ln.outlook:
            out.append(f"  {ln.outlook}")
        if site:
            out.append(f"  {site}/traps/{ln.trap.id}")
    out.append("")
    if site:
        out.append(f"The report as a page, to print or save as PDF: {site}/report?week={r.week}")
    out.append(f"Sent {SENT_WHEN}. Stop it on your Account page.")
    return "\n".join(out) + "\n"


def recipients(db: Session, farm: Farm) -> list[str]:
    """Members with a confirmed address who keep the weekly report on, and the farm's report contact."""
    to = []
    rows = db.execute(select(User, AlertPref).join(Membership, Membership.user_id == User.id)
                      .join(AlertPref, AlertPref.user_id == User.id).where(Membership.farm_id == farm.id))
    for user, p in rows:
        if user.disabled_at is None and p.weekly and alert_mail.confirmed(user, p):
            to.append(user.email)
    if farm.report_to and farm.report_to not in to:
        to.append(farm.report_to)
    return to


def send_due(db: Session, now: datetime | None = None) -> int:
    """On Monday from SEND_HOUR, each farm's report for the week just over, once. Returns emails sent."""
    now = now or utcnow()
    local = now.replace(tzinfo=UTC).astimezone(ZoneInfo(get_settings().timezone))
    today = local.date()
    if local.weekday() != SEND_WEEKDAY or local.hour < SEND_HOUR:
        return 0
    sent = 0
    for farm in db.scalars(select(Farm)):
        if farm.report_sent_on == today:
            continue
        farm.report_sent_on = today
        if not camera_traps(db, frozenset({farm.id})):
            continue
        r = build(db, farm, last_full_week(today), now)
        body = text(r)
        for to in recipients(db, farm):
            mail.send(to, r.title, body)
            sent += 1
    db.flush()
    return sent
