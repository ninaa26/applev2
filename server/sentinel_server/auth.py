"""Logging in: people, their passwords, their logged-in browsers, and what their role lets them do.

Until the first person is added (`sentinel-server add-user`), the dashboard works as before: open, or behind
SENTINEL_DASHBOARD_PASSWORD. From then on every page asks for a login.
"""

from __future__ import annotations

import hashlib
import secrets
import time
from dataclasses import dataclass, field
from datetime import timedelta

from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import ROLES, Farm, LoginSession, Membership, User, utcnow

COOKIE = "ap_session"
SESSION_IDLE = timedelta(days=30)  # a browser not used for this long is logged out
TOUCH_EVERY = timedelta(hours=1)  # how often last_used_at is written, so reading a page isn't always a write
MIN_PASSWORD, MAX_PASSWORD = 10, 200
WRONG_LIMIT, WRONG_WINDOW_S = 10, 600  # 10 wrong passwords in 10 minutes locks that address and that account

_hasher = PasswordHash.recommended()  # Argon2id
# Checked against when the email is unknown, so a wrong email takes as long as a wrong password.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))

# What each action needs. An admin may do everything; "see" is any logged-in member.
ACTIONS = {
    "act": {"owner", "scout"},  # review insects, record a liner, ask for a photo
    "manage": {"owner"},  # set up traps and hubs, firmware, biofix, locations
}


def normal_email(email: str) -> str:
    return email.strip().lower()


def hash_password(password: str) -> str:
    check_password(password)
    return _hasher.hash(password)


def check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"Use at least {MIN_PASSWORD} characters.")
    if len(password) > MAX_PASSWORD:
        raise ValueError(f"Use at most {MAX_PASSWORD} characters.")


def has_users(db: Session) -> bool:
    return db.scalar(select(User.id).limit(1)) is not None


def add_user(db: Session, email: str, password: str, name: str = "", role: str | None = "owner",
             farm_name: str = "", is_admin: bool = False) -> User:
    """Add a person, on the farm named (made if there is none by that name; the only farm if no name is
    given and there is just one)."""
    email = normal_email(email)
    if "@" not in email or len(email) > 254:
        raise ValueError(f"{email!r} isn't an email address.")
    if db.scalar(select(User).where(User.email == email)):
        raise ValueError(f"{email} already has an account.")
    if role is not None and role not in ROLES:
        raise ValueError(f"Unknown role {role!r}: use one of {', '.join(ROLES)}.")
    user = User(email=email, name=name.strip()[:80], password_hash=hash_password(password), is_admin=is_admin)
    db.add(user)
    db.flush()
    if role is not None:
        db.add(Membership(user_id=user.id, farm_id=farm_for(db, farm_name).id, role=role))
        db.flush()
    return user


def farm_for(db: Session, name: str = "") -> Farm:
    farms = list(db.scalars(select(Farm).order_by(Farm.id)))
    if name.strip():
        found = next((f for f in farms if f.name.lower() == name.strip().lower()), None)
        if found is None:
            found = Farm(name=name.strip()[:120])
            db.add(found)
            db.flush()
        return found
    if len(farms) > 1:
        raise ValueError("There is more than one farm: say which one.")
    if not farms:
        farms.append(Farm(name="Our orchard"))
        db.add(farms[0])
        db.flush()
    return farms[0]


def set_password(db: Session, email: str, password: str, keep: str = "") -> User:
    """A new password logs out every browser but the one with session id `keep`."""
    user = db.scalar(select(User).where(User.email == normal_email(email)))
    if user is None:
        raise ValueError(f"No account for {email}.")
    user.password_hash = hash_password(password)
    for s in db.scalars(select(LoginSession).where(LoginSession.user_id == user.id, LoginSession.id != keep)):
        db.delete(s)
    return user


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == normal_email(email)))
    if user is None or user.disabled_at is not None:
        _hasher.verify(password, _DUMMY_HASH)
        return None
    ok, new_hash = _hasher.verify_and_update(password, user.password_hash)
    if not ok:
        return None
    if new_hash:  # hashed with older settings: keep the stronger one
        user.password_hash = new_hash
    return user


def _token_id(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: Session, user: User, ip: str = "", user_agent: str = "") -> str:
    """Log a browser in; returns the token for its cookie."""
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(id=_token_id(token), user_id=user.id, csrf=secrets.token_urlsafe(24),
                        ip=ip[:64], user_agent=user_agent[:200]))
    user.last_login_at = utcnow()
    return token


def session_for(db: Session, token: str) -> LoginSession | None:
    if not token:
        return None
    s = db.get(LoginSession, _token_id(token))
    if s is None:
        return None
    now = utcnow()
    if now - s.last_used_at > SESSION_IDLE or s.user.disabled_at is not None:
        db.delete(s)
        return None
    if now - s.last_used_at > TOUCH_EVERY:
        s.last_used_at = now
    return s


def end_session(db: Session, token: str) -> None:
    if token and (s := db.get(LoginSession, _token_id(token))):
        db.delete(s)


@dataclass(frozen=True)
class Viewer:
    """Who is looking at a page, and what they may do."""

    name: str = ""
    user_id: int | None = None
    role: str | None = None  # owner, scout, consultant; "admin" for us; None for a public visitor
    farm: str = ""
    session_id: str = ""
    csrf: str = ""
    public: bool = False
    rights: frozenset[str] = field(default_factory=frozenset)

    def can(self, action: str) -> bool:
        return action in self.rights


PUBLIC = Viewer(public=True)
# Before anyone has an account: the whole team shares the dashboard (and its password, if one is set).
TEAM = Viewer(role="owner", rights=frozenset(ACTIONS))


def viewer_for(db: Session, s: LoginSession) -> Viewer:
    user = s.user
    member = db.scalar(select(Membership).where(Membership.user_id == user.id).order_by(Membership.farm_id))
    role = "admin" if user.is_admin else (member.role if member else None)
    rights = frozenset(ACTIONS) if user.is_admin else frozenset(a for a, roles in ACTIONS.items() if role in roles)
    return Viewer(name=user.name or user.email, user_id=user.id, role=role, farm=member.farm.name if member else "",
                  session_id=s.id, csrf=s.csrf, rights=rights)


class Throttle:
    """Wrong passwords per key (an address, an account) in the last WRONG_WINDOW_S seconds."""

    def __init__(self) -> None:
        self.wrong: dict[str, list[float]] = {}

    def wait(self, *keys: str) -> int:
        """Seconds to wait before trying again (0: go ahead)."""
        now = time.monotonic()
        longest = 0
        for key in keys:
            recent = [t for t in self.wrong.get(key, ()) if now - t < WRONG_WINDOW_S]
            if recent:
                self.wrong[key] = recent
            else:
                self.wrong.pop(key, None)  # so the table doesn't grow with every address ever seen
            if len(recent) >= WRONG_LIMIT:
                longest = max(longest, int(WRONG_WINDOW_S - (now - recent[0])) + 1)
        return longest

    def fail(self, *keys: str) -> None:
        now = time.monotonic()
        for key in keys:
            self.wrong.setdefault(key, []).append(now)
