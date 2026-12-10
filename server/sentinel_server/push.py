"""Push alerts to phones (stage 15c): the same alerts as email, each as it comes, to every phone or browser a
person turned them on for on their Account page. Web Push: the browser's own push service carries a message
encrypted for that phone, signed with this server's key (VAPID), so nothing about the farm is readable on the way.

The server's key is made once and kept in data_dir/vapid.pem. Each phone starts from the alerts after it was
turned on (no backlog), takes the kinds the person picked for email (or every kind when they have none set),
skips alerts they marked seen, and is dropped when its push service says it is gone (404/410).
On iPhones, push works once the site is added to the home screen (iOS 16.4 and later).
"""

from __future__ import annotations

import base64
import json
import logging
from datetime import datetime, timedelta

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid  # type: ignore[import-untyped]
from pywebpush import WebPushException, webpush  # type: ignore[import-untyped]
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import alerts
from .models import Alert, AlertPref, AlertSeen, Membership, PushSub, User, utcnow
from .settings import get_settings

log = logging.getLogger(__name__)

FRESH_HOURS = 6  # an alert older than this isn't pushed (a phone that was off doesn't get yesterday's)
MAX_PER_PHONE = 3  # more at once become one "N alerts" message


def _key_path():
    return get_settings().data_dir / "vapid.pem"


def vapid() -> Vapid:
    path = _key_path()
    if not path.is_file():
        v = Vapid()
        v.generate_keys()
        path.parent.mkdir(parents=True, exist_ok=True)
        v.save_key(str(path))
        path.chmod(0o600)
    return Vapid.from_file(str(path))


def public_key() -> str:
    """The key a browser needs to subscribe (applicationServerKey), base64url."""
    raw = vapid().public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def label(user_agent: str) -> str:
    ua = user_agent.lower()
    kind = ("iPhone" if "iphone" in ua else "iPad" if "ipad" in ua else "Android phone" if "android" in ua
            else "Mac" if "mac os" in ua else "Windows computer" if "windows" in ua else "browser")
    app = next((b for b in ("Edg", "Firefox", "Chrome", "Safari") if b.lower() in ua), "")
    return f"{kind}, {'Edge' if app == 'Edg' else app}" if app and kind not in ("iPhone", "iPad") else kind


def subscribe(db: Session, user_id: int, endpoint: str, p256dh: str, auth: str, user_agent: str) -> PushSub:
    if not endpoint.startswith("https://") or not p256dh or not auth:
        raise ValueError("That browser didn't give a push address.")
    sub = db.scalar(select(PushSub).where(PushSub.endpoint == endpoint))
    if sub is None:
        sub = PushSub(endpoint=endpoint[:1000])
        db.add(sub)
    sub.user_id, sub.p256dh, sub.auth, sub.label = user_id, p256dh[:200], auth[:100], label(user_agent)
    sub.after_alert_id = db.scalar(select(func.max(Alert.id))) or 0
    db.flush()
    return sub


def unsubscribe(db: Session, user_id: int, endpoint: str = "", sub_id: int | None = None) -> None:
    q = select(PushSub).where(PushSub.user_id == user_id)
    q = q.where(PushSub.id == sub_id) if sub_id is not None else q.where(PushSub.endpoint == endpoint)
    for s in db.scalars(q):
        db.delete(s)
    db.flush()


def for_user(db: Session, user_id: int) -> list[PushSub]:
    return list(db.scalars(select(PushSub).where(PushSub.user_id == user_id).order_by(PushSub.created_at)))


def _deliver(sub: PushSub, message: dict) -> bool:
    """False when the push service says this phone is gone."""
    site = get_settings().public_url or "https://localhost"
    try:
        webpush({"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}}, json.dumps(message),
                vapid_private_key=vapid(), vapid_claims={"sub": site}, ttl=FRESH_HOURS * 3600, timeout=10)
    except WebPushException as e:
        code = getattr(e.response, "status_code", None)
        if code in (404, 410):
            return False
        log.warning("push to %s failed: %s", sub.label or sub.id, e)
    return True


def message(rows: list[Alert]) -> dict:
    if len(rows) == 1:
        a = rows[0]
        return {"title": a.title, "body": a.detail, "url": f"/traps/{a.trap_id}" if a.trap_id else "/alerts"}
    kinds = sorted({alerts.KINDS.get(a.kind, a.kind).lower() for a in rows})
    return {"title": f"{len(rows)} alerts", "body": ", ".join(kinds), "url": "/alerts"}


def waiting(db: Session, sub: PushSub, user: User, now: datetime) -> list[Alert]:
    farms = list(db.scalars(select(Membership.farm_id).where(Membership.user_id == user.id)))
    if not farms:
        return []
    pref = db.scalar(select(AlertPref).where(AlertPref.user_id == user.id))
    q = select(Alert).where(Alert.id > sub.after_alert_id, Alert.farm_id.in_(farms), Alert.quiet.is_(False),
                            Alert.at >= now - timedelta(hours=FRESH_HOURS),
                            Alert.id.not_in(select(AlertSeen.alert_id).where(AlertSeen.user_id == user.id)))
    if pref is not None and pref.kinds:
        q = q.where(Alert.kind.in_(pref.kinds))
    return list(db.scalars(q.order_by(Alert.at, Alert.id)))


def send_due(db: Session, now: datetime | None = None) -> int:
    """Push each phone its new alerts. Returns how many messages went."""
    now = now or utcnow()
    sent = 0
    top = db.scalar(select(func.max(Alert.id))) or 0
    for sub in list(db.scalars(select(PushSub))):
        user = db.get(User, sub.user_id)
        if user is None or user.disabled_at is not None:
            db.delete(sub)
            continue
        rows = waiting(db, sub, user, now)
        sub.after_alert_id = max(sub.after_alert_id, top)
        if not rows:
            continue
        batches = [[r] for r in rows] if len(rows) <= MAX_PER_PHONE else [rows]
        for batch in batches:
            if not _deliver(sub, message(batch)):
                db.delete(sub)
                break
            sent += 1
            sub.last_sent_at = now
    db.flush()
    return sent


def test(sub: PushSub) -> bool:
    return _deliver(sub, {"title": "Apple Pi", "body": "Push alerts work on this phone.", "url": "/account"})
