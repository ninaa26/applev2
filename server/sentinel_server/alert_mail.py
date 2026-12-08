"""Alerts by email (stage 8): each person picks which kinds they hear about and how (each as it comes, one
digest a day at an hour they pick, or none), and nothing goes to an address until it is confirmed.

The worker calls send_due() every few minutes. Each alert goes to a person once (AlertSent); one the person
has already marked seen on the Alerts page isn't sent. Wording fits the size: one or two traps of a kind get
their details, more get one line naming them.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import alerts, mail
from .auth import _new_token, _token_id
from .models import Alert, AlertPref, AlertSeen, AlertSent, EmailConfirm, Membership, Trap, User, utcnow
from .services import local_date
from .settings import get_settings

log = logging.getLogger(__name__)

HOW = {"digest": "One email a day", "each": "Each alert as it comes (checked every 15 minutes)", "off": "No email"}
HOURS = range(5, 22)  # digest hours offered: 5 am to 9 pm
CONFIRM_DAYS = 2
FRESH_HOURS = 36  # an alert older than this isn't emailed (turning email on doesn't send last month's)
DETAILS_UP_TO = 2  # traps of one kind told in full; more get one line naming them


def pref(db: Session, user_id: int) -> AlertPref:
    """The person's choices; everything, as a daily digest at 7 am, until they change them."""
    p = db.get(AlertPref, user_id)
    if p is None:
        p = AlertPref(user_id=user_id, how="digest", hour=7, kinds=list(alerts.KINDS), confirmed_email="", weekly=True)
        db.add(p)
        db.flush()
    return p


def confirmed(user: User, p: AlertPref) -> bool:
    return bool(p.confirmed_at) and p.confirmed_email == user.email


def start_confirm(db: Session, user: User) -> str:
    """A link's token to confirm the person's address. Earlier unused ones stop working."""
    for old in db.scalars(select(EmailConfirm).where(EmailConfirm.user_id == user.id, EmailConfirm.used_at.is_(None))):
        old.expires_at = min(old.expires_at, utcnow())
    token, token_hash = _new_token()
    db.add(EmailConfirm(token_hash=token_hash, user_id=user.id, email=user.email,
                        expires_at=utcnow() + timedelta(days=CONFIRM_DAYS)))
    db.flush()
    return token


def confirm(db: Session, token: str) -> User | None:
    """Mark the address confirmed. None if the link is unknown, used, expired, or for an address the account
    no longer has."""
    c = db.get(EmailConfirm, _token_id(token)) if token else None
    if c is None or c.used_at is not None or c.expires_at <= utcnow():
        return None
    user = db.get_one(User, c.user_id)
    if user.email != c.email:
        return None
    c.used_at = utcnow()
    p = pref(db, user.id)
    p.confirmed_email, p.confirmed_at = user.email, utcnow()
    return user


def save(db: Session, user_id: int, how: str, hour: int, kinds: list[str], weekly: bool = True) -> AlertPref:
    if how not in HOW:
        raise ValueError("Pick how you'd like alerts.")
    if hour not in HOURS:
        raise ValueError("Pick an hour for the daily email.")
    p = pref(db, user_id)
    p.how, p.hour, p.kinds, p.weekly = how, hour, [k for k in alerts.KINDS if k in set(kinds)], weekly
    return p


def waiting(db: Session, user: User, p: AlertPref, now: datetime) -> list[Alert]:
    """Alerts on the person's farms, of kinds they picked, recent, not yet emailed to them or seen by them."""
    farms = list(db.scalars(select(Membership.farm_id).where(Membership.user_id == user.id)))
    if not farms or not p.kinds:
        return []
    done = select(AlertSent.alert_id).where(AlertSent.user_id == user.id)
    seen = select(AlertSeen.alert_id).where(AlertSeen.user_id == user.id)
    return list(db.scalars(select(Alert).where(
        Alert.farm_id.in_(farms), Alert.kind.in_(p.kinds), Alert.quiet.is_(False),
        Alert.at >= now - timedelta(hours=FRESH_HOURS), Alert.id.not_in(done), Alert.id.not_in(seen))
        .order_by(Alert.at, Alert.id)))


def compose(db: Session, rows: list[Alert], how: str) -> tuple[str, str]:
    """Subject and body. One alert: its title is the subject. More: a count by kind, most pressing first."""
    site = get_settings().public_url
    by: dict[str, list[Alert]] = {}
    for a in rows:
        by.setdefault(a.kind, []).append(a)
    kinds = sorted(by, key=lambda k: -max(alerts.SEVERITY.index(a.level) for a in by[k]))
    if len(rows) == 1:
        subject = rows[0].title
    else:
        subject = f"{len(rows)} alerts: " + ", ".join(f"{len(by[k])} {alerts.KINDS.get(k, k).lower()}" for k in kinds)
    lines = ["Today's alerts from Apple Pi." if how == "digest" else "New from Apple Pi.", ""]
    for k in kinds:
        group = by[k]
        traps = len({a.trap_id for a in group})
        lines.append(f"{alerts.KINDS.get(k, k)}{f' ({traps} traps)' if traps > 1 else ''}")
        if len(group) <= DETAILS_UP_TO:
            for a in group:
                lines.append(f"- {a.title}")
                lines.append(f"  {a.detail}")
                if site and a.trap_id:
                    lines.append(f"  {site}/traps/{a.trap_id}")
        else:
            names = [t.name or t.id for t in db.scalars(select(Trap).where(Trap.id.in_({a.trap_id for a in group})))]
            lines.append(f"- {', '.join(sorted(names))}")
            lines.append(f"  {group[0].detail}")
        lines.append("")
    if site:
        lines.append(f"Every alert, and marking them seen: {site}/alerts")
    lines.append("Change what you hear about, or stop these emails, on your Account page"
                 + (f": {site}/account" if site else "."))
    return subject[:200], "\n".join(lines) + "\n"


def due(p: AlertPref, now: datetime) -> bool:
    """Time to email this person: always for "each"; for the digest, once a day from their hour on."""
    if p.how == "each":
        return True
    local_hour = now.replace(tzinfo=UTC).astimezone(ZoneInfo(get_settings().timezone)).hour  # now is naive UTC
    return p.how == "digest" and local_hour >= p.hour and p.last_digest_on != local_date(now)


def send_due(db: Session, now: datetime | None = None) -> int:
    """Email everyone whose time has come. Returns how many emails went (or were written to the outbox)."""
    now = now or utcnow()
    sent = 0
    for p in list(db.scalars(select(AlertPref).where(AlertPref.how != "off", AlertPref.confirmed_at.is_not(None)))):
        user = db.get(User, p.user_id)
        if user is None or user.disabled_at is not None or not confirmed(user, p) or not due(p, now):
            continue
        if p.how == "digest":
            p.last_digest_on = local_date(now)  # today's digest is done, even when there was nothing to say
        rows = waiting(db, user, p, now)
        if not rows:
            continue
        subject, body = compose(db, rows, p.how)
        mail.send(user.email, subject, body)
        for a in rows:
            db.add(AlertSent(alert_id=a.id, user_id=user.id, at=now))
        sent += 1
        db.flush()
    return sent
