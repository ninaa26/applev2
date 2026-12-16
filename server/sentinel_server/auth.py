"""Logging in: people, their passwords, their logged-in browsers, and what their role lets them do.

Until the first person is added (`sentinel-server add-user`), the dashboard works as before: open, or behind
SENTINEL_DASHBOARD_PASSWORD. From then on every page asks for a login.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import time
from dataclasses import dataclass, field
from datetime import timedelta

from pwdlib import PasswordHash
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .models import ROLES, Block, Event, Farm, Invite, LoginSession, Membership, PasswordReset, Trap, User, utcnow

COOKIE = "ap_session"
SESSION_IDLE = timedelta(days=30)  # a browser not used for this long is logged out
TOUCH_EVERY = timedelta(hours=1)  # how often last_used_at is written, so reading a page isn't always a write
MIN_PASSWORD, MAX_PASSWORD = 10, 200
# A shared demo account may get a shorter, easy one, but only from the command line (add-user --short-password):
# never through the website's own forms.
MIN_DEMO_PASSWORD = 6
# A username instead of an email, for a shared demo account: no password reset or invite emails reach it.
USERNAME = re.compile(r"[a-z][a-z0-9._-]{2,39}")
WRONG_LIMIT, WRONG_WINDOW_S = 10, 600  # 10 wrong passwords in 10 minutes locks that address and that account
INVITE_DAYS = 7
RESET_SENT = timedelta(hours=1)  # a reset link emailed to the account
RESET_HANDED = timedelta(days=1)  # one a farm owner made to pass on by hand

_hasher = PasswordHash.recommended()  # Argon2id
# Checked against when the email is unknown, so a wrong email takes as long as a wrong password.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))

# What each action needs. An admin may do everything; "see" is any logged-in member.
ACTIONS = {
    "act": {"owner", "scout"},  # review insects, record a liner, ask for a photo
    "manage": {"owner"},  # set up traps and hubs, send firmware to them, biofix, locations
    "fleet": set(),  # upload camera firmware, which every farm can then pick: us only
    "people": {"owner"},  # invite people to the farm, change their role, take them off it
}


def normal_email(email: str) -> str:
    return email.strip().lower()


def hash_password(password: str, short_ok: bool = False) -> str:
    check_password(password, short_ok)
    return _hasher.hash(password)


def check_password(password: str, short_ok: bool = False) -> None:
    least = MIN_DEMO_PASSWORD if short_ok else MIN_PASSWORD
    if len(password) < least:
        raise ValueError(f"Use at least {least} characters.")
    if len(password) > MAX_PASSWORD:
        raise ValueError(f"Use at most {MAX_PASSWORD} characters.")


def has_users(db: Session) -> bool:
    return db.scalar(select(User.id).limit(1)) is not None


def is_username(login: str) -> bool:
    return "@" not in login and USERNAME.fullmatch(login) is not None


def add_user(db: Session, email: str, password: str, name: str = "", role: str | None = "owner",
             farm_name: str = "", is_admin: bool = False, short_ok: bool = False) -> User:
    """Add a person, on the farm named (made if there is none by that name; the only farm if no name is
    given and there is just one). `email` may be a username instead (see USERNAME)."""
    email = normal_email(email)
    if not is_username(email) and ("@" not in email or len(email) > 254):
        raise ValueError(f"{email!r} isn't an email address or a username (letters, digits, . _ -).")
    if db.scalar(select(User).where(User.email == email)):
        raise ValueError(f"{email} already has an account.")
    if role is not None and role not in ROLES:
        raise ValueError(f"Unknown role {role!r}: use one of {', '.join(ROLES)}.")
    user = User(email=email, name=name.strip()[:80], password_hash=hash_password(password, short_ok), is_admin=is_admin)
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
        return found or new_farm(db, name)
    if len(farms) > 1:
        raise ValueError("There is more than one farm: say which one.")
    if not farms:
        farms.append(new_farm(db, "Our orchard"))
    return farms[0]


def new_farm(db: Session, name: str) -> Farm:
    """The first farm is the one the dashboard was before there were farms: it takes every trap that has no
    farm, and stays public (Funnel) as the whole dashboard was. Later farms start private."""
    first = db.scalar(select(Farm.id).limit(1)) is None
    farm = Farm(name=name.strip()[:120], public=first)
    db.add(farm)
    db.flush()
    if first:
        db.execute(update(Trap).where(Trap.farm_id.is_(None)).values(farm_id=farm.id))
        db.execute(update(Block).where(Block.farm_id.is_(None)).values(farm_id=farm.id))
        db.execute(update(Event).where(Event.farm_id.is_(None), Event.trap_id.is_not(None) | Event.kind.like("block_%"))
                   .values(farm_id=farm.id))
    return farm


def set_password(db: Session, email: str, password: str, keep: str = "", short_ok: bool = False) -> User:
    """A new password logs out every browser but the one with session id `keep`."""
    user = db.scalar(select(User).where(User.email == normal_email(email)))
    if user is None:
        raise ValueError(f"No account for {email}.")
    user.password_hash = hash_password(password, short_ok)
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
    farm: str = ""  # the farm being looked at
    farm_id: int | None = None  # where a trap added now goes (None: no farms yet, or an admin on all of them)
    farms: frozenset[int] | None = None  # the farms whose traps it sees; None: every trap
    choices: tuple[tuple[int | None, str], ...] = ()  # farms it can switch to (more than one: a switcher)
    session_id: str = ""
    csrf: str = ""
    public: bool = False
    rights: frozenset[str] = field(default_factory=frozenset)

    def can(self, action: str) -> bool:
        return action in self.rights

    def sees(self, farm_id: int | None) -> bool:
        return self.farms is None or farm_id in self.farms


ANON = Viewer(farms=frozenset())  # not logged in, on a page that doesn't need it (an invite, a reset link)
PUBLIC = Viewer(public=True, farms=frozenset())  # sees nothing; public_viewer says what it may see
# Before anyone has an account: the whole team shares the dashboard (and its password, if one is set).
TEAM = Viewer(role="owner", rights=frozenset(ACTIONS))


def public_viewer(db: Session) -> Viewer:
    """A visitor from the internet: the farms shown to the public (everything, before there were farms)."""
    if db.scalar(select(Farm.id).limit(1)) is None:
        return Viewer(public=True)
    return Viewer(public=True, farms=frozenset(db.scalars(select(Farm.id).where(Farm.public))))


def viewer_for(db: Session, s: LoginSession) -> Viewer:
    """A logged-in person, on the farm their browser picked (or their first). An admin may also pick every
    farm at once (farm_id None), and sees every farm's traps then."""
    user = s.user
    members = {m.farm_id: m for m in db.scalars(select(Membership).where(Membership.user_id == user.id)
                                                .order_by(Membership.farm_id))}
    if user.is_admin:
        farms = list(db.scalars(select(Farm).order_by(Farm.id)))
        farm = next((f for f in farms if f.id == s.farm_id), None)
        choices = ((None, "Every farm"), *((f.id, f.name) for f in farms))
        return Viewer(name=user.name or user.email, user_id=user.id, role="admin", farm=farm.name if farm else "",
                      farm_id=farm.id if farm else None, farms=frozenset({farm.id}) if farm else None,
                      choices=choices if len(farms) > 1 else (), session_id=s.id, csrf=s.csrf,
                      rights=frozenset(ACTIONS))
    member = members.get(s.farm_id) if s.farm_id in members else next(iter(members.values()), None)
    if member is None:  # on no farm: sees nothing and can do nothing until someone adds them to one
        return Viewer(name=user.name or user.email, user_id=user.id, farms=frozenset(), session_id=s.id, csrf=s.csrf)
    return Viewer(name=user.name or user.email, user_id=user.id, role=member.role, farm=member.farm.name,
                  farm_id=member.farm_id, farms=frozenset({member.farm_id}),
                  choices=tuple((m.farm_id, m.farm.name) for m in members.values()) if len(members) > 1 else (),
                  session_id=s.id, csrf=s.csrf,
                  rights=frozenset(a for a, roles in ACTIONS.items() if member.role in roles))


def can_pick(db: Session, s: LoginSession, farm_id: int | None) -> bool:
    """Whether this browser's person may switch to the farm (None: every farm, admins only)."""
    if s.user.is_admin:
        return farm_id is None or db.get(Farm, farm_id) is not None
    return farm_id is not None and db.scalar(select(Membership.id).where(
        Membership.user_id == s.user_id, Membership.farm_id == farm_id)) is not None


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


# ---------------------------------------------------------------- invites, password resets, people on a farm

def _new_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, _token_id(token)


def invite(db: Session, farm_id: int, email: str, role: str, by: int | None = None) -> str:
    """Ask someone to join a farm; returns the token for the link (only its hash is kept). An earlier open
    invite of theirs to this farm stops working."""
    email = normal_email(email)
    if "@" not in email or len(email) > 254:
        raise ValueError(f"{email!r} isn't an email address.")
    if role not in ROLES:
        raise ValueError(f"Unknown role {role!r}.")
    if db.scalar(select(Membership.id).join(User, Membership.user_id == User.id)
                 .where(Membership.farm_id == farm_id, User.email == email)):
        raise ValueError(f"{email} is already on this farm.")
    for old in open_invites(db, farm_id):
        if old.email == email:
            old.expires_at = utcnow()
    token, token_hash = _new_token()
    db.add(Invite(token_hash=token_hash, farm_id=farm_id, email=email, role=role, invited_by=by,
                  expires_at=utcnow() + timedelta(days=INVITE_DAYS)))
    db.add(Event(kind="person_invited", farm_id=farm_id, payload={"note": f"{email}, {role}"}))
    db.flush()
    return token


def open_invites(db: Session, farm_id: int) -> list[Invite]:
    return list(db.scalars(select(Invite).where(Invite.farm_id == farm_id, Invite.accepted_at.is_(None),
                                                Invite.expires_at > utcnow()).order_by(Invite.created_at)))


def invite_for(db: Session, token: str) -> Invite | None:
    """The invite behind a link, while it is still good."""
    inv = db.scalar(select(Invite).where(Invite.token_hash == _token_id(token))) if token else None
    if inv is None or inv.accepted_at is not None or inv.expires_at <= utcnow():
        return None
    return inv


def accept_invite(db: Session, inv: Invite, user: User) -> None:
    """Put the person on the invite's farm with its role (one already on it keeps the role they have)."""
    if not db.scalar(select(Membership.id).where(Membership.user_id == user.id, Membership.farm_id == inv.farm_id)):
        db.add(Membership(user_id=user.id, farm_id=inv.farm_id, role=inv.role))
    inv.accepted_at = utcnow()
    db.add(Event(kind="person_joined", farm_id=inv.farm_id, user_id=user.id, payload={"note": f"{user.email}, {inv.role}"}))
    db.flush()


def cancel_invite(db: Session, farm_id: int, invite_id: int) -> None:
    inv = db.get(Invite, invite_id)
    if inv is None or inv.farm_id != farm_id:
        raise ValueError("No such invite.")
    inv.expires_at = utcnow()
    db.add(Event(kind="invite_cancelled", farm_id=farm_id, payload={"note": inv.email}))


def start_reset(db: Session, user: User, good_for: timedelta = RESET_SENT) -> str:
    """A password-reset link's token. Earlier unused ones stop working."""
    for old in db.scalars(select(PasswordReset).where(PasswordReset.user_id == user.id, PasswordReset.used_at.is_(None))):
        old.expires_at = min(old.expires_at, utcnow())
    token, token_hash = _new_token()
    db.add(PasswordReset(token_hash=token_hash, user_id=user.id, expires_at=utcnow() + good_for))
    db.flush()
    return token


def reset_for(db: Session, token: str) -> PasswordReset | None:
    r = db.get(PasswordReset, _token_id(token)) if token else None
    if r is None or r.used_at is not None or r.expires_at <= utcnow():
        return None
    return r


def user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == normal_email(email)))


def members(db: Session, farm_id: int) -> list[tuple[User, Membership]]:
    rows = db.execute(select(User, Membership).join(Membership, Membership.user_id == User.id)
                      .where(Membership.farm_id == farm_id).order_by(User.name, User.email))
    return [(u, m) for u, m in rows]


def _email(db: Session, user_id: int) -> str:
    return db.get_one(User, user_id).email


def set_public(db: Session, farm_id: int, public: bool) -> None:
    """Show the farm, view-only, to visitors from the internet (the Funnel address), or stop."""
    farm = db.get_one(Farm, farm_id)
    if farm.public != public:
        farm.public = public
        db.add(Event(kind="shared" if public else "unshared", farm_id=farm_id, payload={"note": ""}))


def _owners_left(db: Session, farm_id: int, without: int) -> int:
    return len([m for _, m in members(db, farm_id) if m.role == "owner" and m.user_id != without])


def set_role(db: Session, farm_id: int, user_id: int, role: str) -> None:
    if role not in ROLES:
        raise ValueError(f"Unknown role {role!r}.")
    m = db.scalar(select(Membership).where(Membership.farm_id == farm_id, Membership.user_id == user_id))
    if m is None:
        raise ValueError("They aren't on this farm.")
    if m.role == "owner" and role != "owner" and not _owners_left(db, farm_id, user_id):
        raise ValueError("A farm needs an owner: make someone else owner first.")
    if m.role != role:
        db.add(Event(kind="role_changed", farm_id=farm_id, payload={"note": f"{_email(db, user_id)}: {m.role} to {role}"}))
    m.role = role


def remove_member(db: Session, farm_id: int, user_id: int) -> None:
    m = db.scalar(select(Membership).where(Membership.farm_id == farm_id, Membership.user_id == user_id))
    if m is None:
        raise ValueError("They aren't on this farm.")
    if m.role == "owner" and not _owners_left(db, farm_id, user_id):
        raise ValueError("A farm needs an owner: make someone else owner first.")
    db.add(Event(kind="person_removed", farm_id=farm_id, payload={"note": _email(db, user_id)}))
    db.delete(m)
    for s in db.scalars(select(LoginSession).where(LoginSession.user_id == user_id, LoginSession.farm_id == farm_id)):
        s.farm_id = None  # their browser falls back to another farm of theirs, if any
