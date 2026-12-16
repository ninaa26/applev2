"""Queries shared by the API and the dashboard."""

from __future__ import annotations

import hashlib
import re
import secrets
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.orm import Session

from . import phenology
from .models import (
    LURE_TYPES,
    NOT_CATCHES,
    PESTS,
    SPECIES_LABELS,
    Block,
    Capture,
    Card,
    Detection,
    Event,
    Farm,
    Favourite,
    HubClaim,
    Lure,
    PendingCamera,
    Track,
    Trap,
    WeatherDay,
    utcnow,
)
from .pipeline.track import AUTO_THRESHOLD
from .settings import get_settings


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def new_api_key() -> str:
    return secrets.token_urlsafe(24)


TRAP_KINDS = {"esp32": "ESP32 camera", "hub": "Hub (no camera)", "pi": "Raspberry Pi camera"}
HUB_KINDS = ("hub", "pi")  # what an ESP32 camera can send its photos through
SEEN_EVERY = timedelta(minutes=5)  # how stale last_seen_at may get before a request writes it again


# `farms` below: the farm ids whose traps to include (auth.Viewer.farms); None includes every trap.
Farms = frozenset[int] | None


def on_farms(q, farms: Farms, column=Trap.farm_id):
    """Keep only the rows of these farms' traps."""
    return q if farms is None else q.where(column.in_(farms))


def all_traps(db: Session, farms: Farms = None) -> list[Trap]:
    """Every trap and hub, taken out of the orchard ones last."""
    return list(db.scalars(on_farms(select(Trap), farms).order_by(Trap.retired_at.is_not(None), Trap.id)))


def active_traps(db: Session, farms: Farms = None) -> list[Trap]:
    """Everything in the orchard that has a key, hubs included."""
    return list(db.scalars(on_farms(select(Trap).where(Trap.retired_at.is_(None)), farms).order_by(Trap.id)))


def camera_traps(db: Session, farms: Farms = None) -> list[Trap]:
    """Traps that take photos: the ones with counts, liners and a row on the overview."""
    return [t for t in active_traps(db, farms) if t.kind != "hub"]


def hubs(db: Session, farms: Farms = None) -> list[Trap]:
    return [t for t in active_traps(db, farms) if t.kind == "hub"]


def note_seen(trap: Trap) -> None:
    """Remember that the device just used its key. Written at most every SEEN_EVERY, since a hub asks every minute."""
    now = utcnow()
    if trap.last_seen_at is None or now - trap.last_seen_at >= SEEN_EVERY:
        trap.last_seen_at = now


def next_trap_id(db: Session) -> str:
    """T1, T2, ...: one past the highest number in use, retired traps included (their ids stay taken)."""
    nums = [int(t[1:]) for t in db.scalars(select(Trap.id)) if t[:1] == "T" and t[1:].isdigit()]
    return f"T{max(nums, default=0) + 1}"


def create_trap(db: Session, trap_id: str, name: str = "", block: str = "", lure: str = "CM",
                kind: str = "pi", hub_id: str | None = None, lat: float | None = None, lon: float | None = None,
                farm_id: int | None = None) -> str:
    """Register a trap on a farm and return its API key (only its hash is stored, so this is the one chance to
    see it). An ESP32 camera goes on its hub's farm, which must be this one when one is given."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", trap_id):
        raise ValueError("trap id: letters, digits, _ and - only (max 32)")
    if db.get(Trap, trap_id) is not None:
        raise ValueError(f"trap {trap_id} already exists")
    if lure not in phenology.MODELS:
        raise ValueError(f"unknown lure {lure!r}")
    if kind not in TRAP_KINDS:
        raise ValueError(f"unknown kind {kind!r}")
    if kind == "esp32":
        hub = db.get(Trap, hub_id or "")
        if hub is None or hub.kind not in HUB_KINDS or hub.retired_at is not None \
                or (farm_id is not None and hub.farm_id != farm_id):
            raise ValueError("an ESP32 camera needs a hub in the orchard: add the hub first")
        farm_id = hub.farm_id
    key = new_api_key()
    farm_id = farm_id if farm_id is not None else _only_farm(db)
    found = block_named(db, farm_id, block)
    db.add(Trap(id=trap_id, name=name, block_id=found.id if found else None, lure=lure, kind=kind,
                hub_id=hub_id if kind == "esp32" else None, api_key_hash=hash_key(key), lat=lat, lon=lon,
                farm_id=farm_id))
    db.flush()  # the trap row before the event that points at it
    db.add(Event(trap_id=trap_id, kind="trap_added", payload={"note": f"{TRAP_KINDS[kind]}{f' via {hub_id}' if kind == 'esp32' else ''}"}))
    db.flush()
    return key


def blocks(db: Session, farms: Farms = None) -> list[Block]:
    return list(db.scalars(on_farms(select(Block), farms, Block.farm_id).order_by(Block.name)))


def block_named(db: Session, farm_id: int | None, name: str) -> Block | None:
    """The farm's block with this name, made if it is new; None for an empty name."""
    name = " ".join(name.split())[:120]
    if not name:
        return None
    same_farm = Block.farm_id.is_(None) if farm_id is None else Block.farm_id == farm_id
    found = db.scalar(select(Block).where(same_farm, func.lower(Block.name) == name.lower()))
    if found is None:
        found = Block(farm_id=farm_id, name=name)
        db.add(found)
        db.flush()
        db.add(Event(kind="block_added", farm_id=farm_id, payload={"note": name}))
    return found


def move_trap(db: Session, trap: Trap, name: str) -> None:
    """Put a trap in the block with this name (made if new), or in none."""
    new = block_named(db, trap.farm_id, name)
    if (new.id if new else None) != trap.block_id:
        trap.block_id = new.id if new else None
        db.add(Event(trap_id=trap.id, kind="trap_moved", payload={"note": new.name if new else "No block"}))


BLOCK_FIELDS = ("name", "cultivar", "acres", "disrupted", "disruption_product", "disrupted_on")


def update_block(db: Session, block: Block, **values: Any) -> None:
    """Change a block's details, recording what changed. A name already used on the farm is refused."""
    name = " ".join(str(values.get("name", block.name)).split())[:120]
    if not name:
        raise ValueError("A block needs a name.")
    clash = db.scalar(select(Block.id).where(Block.farm_id == block.farm_id, Block.id != block.id,
                                             func.lower(Block.name) == name.lower()))
    if clash is not None:
        raise ValueError(f"This farm already has a block called {name}.")
    values["name"] = name
    if not values.get("disrupted", block.disrupted):
        values.update(disruption_product="", disrupted_on=None)
    changed = [f for f in BLOCK_FIELDS if f in values and getattr(block, f) != values[f]]
    for f in changed:
        setattr(block, f, values[f])
    if changed:
        db.add(Event(kind="block_changed", farm_id=block.farm_id,
                     payload={"note": f"{block.name}: {', '.join(f.replace('_', ' ') for f in changed)}"}))


# Which lure types each pest's traps take
LURE_KINDS_FOR = {"CM": ("1X", "10X", "L2", "CM-DA"), "OFM": ("1X", "L2"), "OBLR": ("OBLR",)}
LURE_SOON_DAYS = 7  # a lure this close to the end of its life shows as due soon


def lure_life(farm: Farm | None, kind: str) -> int:
    """Days a lure of this type lasts on this farm."""
    days = (farm.lure_days or {}).get(kind) if farm is not None else None
    return int(days) if days else LURE_TYPES[kind][1]


def current_lure(db: Session, trap_id: str) -> Lure | None:
    return db.scalar(select(Lure).where(Lure.trap_id == trap_id, Lure.taken_out_on.is_(None))
                     .order_by(Lure.put_in_on.desc(), Lure.id.desc()).limit(1))


def record_lure(db: Session, trap: Trap, species: str, kind: str, on: date) -> Lure:
    """A new lure went into the trap on this day: the last one comes out, and the trap's pest follows it."""
    if species not in PESTS:
        raise ValueError(f"unknown pest {species!r}")
    if kind not in LURE_KINDS_FOR[species]:
        raise ValueError(f"A {SPECIES_LABELS[species].lower()} trap takes a "
                         f"{' or '.join(LURE_TYPES[k][0] for k in LURE_KINDS_FOR[species])} lure.")
    if on > local_date(utcnow()):
        raise ValueError("A lure can't go in after today.")
    if trap.kind == "hub":
        raise ValueError("A hub has no camera and no lure.")
    old = current_lure(db, trap.id)
    if old is not None:
        old.taken_out_on = max(on, old.put_in_on)
    lure = Lure(trap_id=trap.id, species=species, kind=kind, put_in_on=on)
    db.add(lure)
    if trap.lure != species:
        trap.lure = species
    db.add(Event(trap_id=trap.id, kind="lure_changed",
                 payload={"note": f"{SPECIES_LABELS[species]}, {LURE_TYPES[kind][0]}, {on.strftime('%b %-d')}"}))
    db.flush()
    return lure


def lure_status(db: Session, trap: Trap, today: date | None = None) -> dict:
    """How the lure in the trap is doing: state is "none" (not entered), "ok", "soon" (a week or less left)
    or "overdue"; with the lure, its age, its life and the days left."""
    lure = current_lure(db, trap.id)
    if lure is None:
        return {"state": "none", "lure": None}
    today = today or local_date(utcnow())
    life = lure_life(db.get(Farm, trap.farm_id) if trap.farm_id else None, lure.kind)
    age = (today - lure.put_in_on).days
    left = life - age
    state = "overdue" if left < 0 else "soon" if left <= LURE_SOON_DAYS else "ok"
    return {"state": state, "lure": lure, "age": age, "life": life, "left": left,
            "label": LURE_TYPES[lure.kind][0], "due": lure.put_in_on + timedelta(days=life)}


def set_lure_days(db: Session, farm: Farm, days: dict[str, int]) -> None:
    """The farm's own lure lives; a type left at its usual figure is not stored."""
    farm.lure_days = {k: int(v) for k, v in days.items() if k in LURE_TYPES and int(v) != LURE_TYPES[k][1]}
    db.add(Event(kind="lure_days_set", farm_id=farm.id,
                 payload={"note": ", ".join(f"{k} {v} days" for k, v in farm.lure_days.items()) or "usual figures"}))


ACRES_PER_TRAP_DISRUPTED = 5  # Cornell: at least one trap per 5 acres in a block under mating disruption


def block_advice(block: Block) -> list[tuple[str, str]]:
    """What Cornell's trap placement advice says about this block as it is set up: (warn or info, text)."""
    out = []
    cameras = [t for t in block.traps if t.retired_at is None and t.kind != "hub"]
    if block.disrupted and block.acres:
        need = max(1, -(-int(block.acres * 100) // (ACRES_PER_TRAP_DISRUPTED * 100)))
        if len(cameras) < need:
            out.append(("warn", f"Under mating disruption Cornell suggests at least one trap per {ACRES_PER_TRAP_DISRUPTED} "
                       f"acres: this {block.acres:g}-acre block needs {need} and has {len(cameras)}."))
    if block.disrupted:
        out.append(("info", "Dispensers mask the lure, so catches here read lower than in a block without them. "
                   "Disrupted blocks are usually trapped with a high-load (10X) or CM-DA lure."))
    return out


def _only_farm(db: Session) -> int | None:
    """A trap added with no farm given (the command line) goes on the farm if there is just one."""
    ids = list(db.scalars(select(Farm.id).limit(2)))
    return ids[0] if len(ids) == 1 else None


def retire_trap(db: Session, trap: Trap) -> list[str]:
    """Take a trap out of the orchard: its key stops working. A hub holds its cameras' keys, so removing one
    (lost, stolen, replaced) also stops theirs, and drops its pairing state; those cameras pair again with
    the hub they are near now. Returns the cameras whose keys were stopped."""
    trap.retired_at = utcnow()
    db.add(Event(trap_id=trap.id, kind="trap_removed", payload={"note": trap.name}))
    stopped = []
    if trap.kind in HUB_KINDS:
        for cam in db.scalars(select(Trap).where(Trap.hub_id == trap.id, Trap.kind == "esp32", Trap.retired_at.is_(None))):
            cam.api_key_hash = hash_key(new_api_key())  # a key no one has
            db.add(Event(trap_id=cam.id, kind="key_stopped", payload={"note": f"hub {trap.id} removed"}))
            stopped.append(cam.id)
        db.execute(delete(PendingCamera).where(PendingCamera.hub_id == trap.id))
        db.execute(delete(HubClaim).where(HubClaim.trap_id == trap.id))
    return stopped


def restore_trap(db: Session, trap: Trap) -> None:
    trap.retired_at = None
    db.add(Event(trap_id=trap.id, kind="trap_restored", payload={"note": trap.name}))


def set_kind(db: Session, trap: Trap, kind: str) -> None:
    """Turn a Pi camera trap into a hub with no camera, or back. ESP32 cameras keep their kind."""
    if trap.kind not in HUB_KINDS or kind not in HUB_KINDS:
        raise ValueError("only a Raspberry Pi can switch between 'pi' (camera) and 'hub' (no camera)")
    if trap.kind != kind:
        trap.kind = kind
        db.add(Event(trap_id=trap.id, kind="trap_changed", payload={"note": TRAP_KINDS[kind]}))


def request_photo(trap: Trap) -> None:
    if trap.kind != "esp32" or trap.retired_at is not None:
        raise ValueError("only an ESP32 camera in the orchard can be asked for a photo")
    trap.photo_requested_at = utcnow()


def photo_requests(db: Session, hub_id: str) -> dict[str, str]:
    """ESP32 traps on this hub with a photo asked for on the dashboard: {trap_id: when it was asked, UTC}."""
    return {t.id: t.photo_requested_at.replace(tzinfo=UTC).isoformat()  # type: ignore[union-attr]  # the query keeps only set ones
            for t in db.scalars(select(Trap).where(
        Trap.hub_id == hub_id, Trap.kind == "esp32", Trap.retired_at.is_(None), Trap.photo_requested_at.is_not(None)))}


def hub_nodes(db: Session, hub_id: str) -> dict[str, str]:
    """ESP32 traps that upload through this hub: {trap_id: api_key_hash}."""
    return {t.id: t.api_key_hash for t in db.scalars(select(Trap).where(
        Trap.hub_id == hub_id, Trap.kind == "esp32", Trap.retired_at.is_(None)))}


def orchard_summary(db: Session, traps: list[Trap], farms: Farms = None) -> dict:
    """Totals over the orchard's traps (these farms'), for the top of the overview."""
    week: Counter = Counter()
    for t in traps:
        week.update(week_counts(db, t.id))
    daily: list[dict] = []
    for t in traps:
        for i, d in enumerate(daily_counts(db, t.id)):
            if i == len(daily):
                daily.append({"date": d["date"], "counts": Counter()})
            daily[i]["counts"].update(d["counts"])
    health = [trap_health(db, t)["state"] for t in traps]
    day_ago = utcnow() - timedelta(days=1)
    photos_24h = db.scalar(select(func.count(Capture.id)).where(
        Capture.trap_id.in_([t.id for t in traps]), Capture.received_at >= day_ago)) if traps else 0
    return {
        "week": week, "daily": daily, "peak": max([sum(r["counts"].values()) for r in daily] + [1]),
        "reporting": sum(s in ("online", "error") for s in health), "n_traps": len(traps),
        "problems": sum(s in ("offline", "error") for s in health), "photos_24h": photos_24h,
        "pending": len(pending_reviews(db, farms=farms)),
    }


def local_date(dt_utc: datetime) -> date:
    return dt_utc.replace(tzinfo=UTC).astimezone(ZoneInfo(get_settings().timezone)).date()


def open_card(db: Session, trap_id: str) -> Card | None:
    return db.scalar(
        select(Card).where(Card.trap_id == trap_id, Card.removed_at.is_(None)).order_by(Card.installed_at.desc())
    )


CARD_FULL_DETECTIONS = 60  # beyond this many things stuck on a liner, counting gets less accurate: swap it


def liner_fullness(db: Session, card: Card | None) -> dict | None:
    """How full the liner is, from its newest processed photo: the things stuck on it (insects and debris)
    against CARD_FULL_DETECTIONS, and the share of the photo their boxes cover. None before any photo."""
    if card is None:
        return None
    cap = db.scalar(select(Capture).where(Capture.card_id == card.id, Capture.status == "processed",
                                          Capture.ignored_at.is_(None))
                    .order_by(Capture.captured_at.desc()).limit(1))
    if cap is None:
        return None
    boxes = [(d.x2 - d.x1) * (d.y2 - d.y1) for d in cap.detections]
    area = (cap.width or 0) * (cap.height or 0)
    n = len(boxes)
    return {"n": n, "limit": CARD_FULL_DETECTIONS, "share": min(1.0, n / CARD_FULL_DETECTIONS),
            "covered": min(1.0, sum(boxes) / area) if area else None, "full": n >= CARD_FULL_DETECTIONS,
            "at": cap.captured_at}


BATTERY_LOW_V = 3.6  # one Li-ion cell at roughly a fifth left; not yet measured on our cameras

# Where each pest's trap goes, and how far apart (Cornell's advice for apple blocks).
PLACEMENT = {"CM": "on the upwind edge, in the top third of the canopy", "OFM": "5 to 6 ft up",
             "OBLR": "about 60 ft into the block"}
SPACING = "About 160 ft between traps for one pest, 60 ft between traps for different pests."

# When each pest's traps go up (Cornell): CM by bloom, OFM by pink, OBLR by June 1 (about 700 DD43 from Jan 1).
HANG_BY = {"CM": "by bloom", "OFM": "by pink", "OBLR": "by June 1, or about 700 degree days (base 43 °F) from Jan 1"}


def starred(db: Session, user_id: int | None) -> set[str]:
    return set(db.scalars(select(Favourite.trap_id).where(Favourite.user_id == user_id))) if user_id else set()


def toggle_star(db: Session, user_id: int, trap_id: str) -> bool:
    """Star the trap for this person, or unstar it; True when it is now starred."""
    row = db.get(Favourite, (user_id, trap_id))
    if row is not None:
        db.delete(row)
        return False
    db.add(Favourite(user_id=user_id, trap_id=trap_id))
    return True


def preseason(db: Session, farms: Farms = None) -> list[dict]:
    """Every camera trap with what it needs before the season: charging, a lure, a liner, or a look because
    it has gone quiet. Traps that need something come first."""
    out: list[tuple[tuple, dict[str, Any]]] = []
    for trap in camera_traps(db, farms):
        health = trap_health(db, trap)
        card = open_card(db, trap.id)
        lure = lure_status(db, trap)
        full = liner_fullness(db, card)
        battery = health["last"].battery_v if health.get("last") else None
        needs = []
        if battery is not None and battery < BATTERY_LOW_V:
            needs.append(f"Charge the battery ({battery:.2f} V)")
        if health["state"] in ("offline", "never"):
            needs.append("Check the camera: no recent photo")
        if lure["state"] == "none":
            needs.append("Put in a lure and record it")
        elif lure["state"] in ("overdue", "soon"):
            needs.append(f"New lure ({lure['label']}, due {lure['due'].strftime('%b %-d')})")
        if card is None:
            needs.append("Put in a liner and record it")
        elif (full and full["full"]) or (utcnow() - card.installed_at).days > get_settings().liner_max_days:
            needs.append("New liner")
        key = (not needs, trap.block.name if trap.block else "~", trap.id)
        out.append((key, {"trap": trap, "needs": needs, "battery": battery, "lure": lure}))
    return [row for _, row in sorted(out, key=lambda kr: kr[0])]


NOTE_KINDS = {"note": "Note", "spray": "Spray", "upkeep": "Trap fixed or moved"}


def add_note(db: Session, traps: list[Trap], kind: str, text: str, on: date) -> None:
    """A note, spray or fix written on one or more traps of a farm: one event on each, with the same text."""
    text = " ".join(text.split())[:300]
    if kind not in NOTE_KINDS:
        raise ValueError(f"unknown kind of note {kind!r}")
    if not text:
        raise ValueError("Write what the note says.")
    if on > local_date(utcnow()):
        raise ValueError("A note can't be for a day after today.")
    if not traps:
        raise ValueError("Pick at least one trap.")
    for trap in traps:
        db.add(Event(trap_id=trap.id, kind=f"note_{kind}",
                     payload={"note": text, "on": on.isoformat(), "with": [t.id for t in traps if t is not trap]}))


def card_at(db: Session, trap_id: str, at: datetime) -> Card | None:
    """The liner that was in the trap at `at`: the last one put in at or before then. A photo older than every
    liner on record (it waited in a queue while the first one was opened) goes on the first."""
    return db.scalar(
        select(Card).where(Card.trap_id == trap_id, Card.installed_at <= at).order_by(Card.installed_at.desc(), Card.id.desc())
    ) or db.scalar(select(Card).where(Card.trap_id == trap_id).order_by(Card.installed_at, Card.id))


def start_new_card(db: Session, trap_id: str, at: datetime | None = None, note: str = "",
                   lure: str | None = None) -> Card:
    """`lure`: a new lure went in with the liner (the trap's lure changes from this liner on)."""
    at = at or utcnow()
    trap = db.get(Trap, trap_id)
    assert trap is not None  # callers pass a trap that exists
    if lure is not None and lure not in phenology.MODELS:
        raise ValueError(f"unknown lure {lure!r}")
    current = open_card(db, trap_id)
    if current is not None:
        current.removed_at = at
        current.lure = current.lure or trap.lure
    if lure:
        trap.lure = lure
    card = Card(trap_id=trap_id, installed_at=at, note=note, lure=trap.lure)
    db.add(card)
    db.add(Event(trap_id=trap_id, kind="new_card", payload={"note": note}, at=at))
    db.flush()
    return card


def previous_card(db: Session, card: Card) -> Card | None:
    return db.scalar(
        select(Card).where(Card.trap_id == card.trap_id, Card.id != card.id, Card.installed_at <= card.installed_at)
        .order_by(Card.installed_at.desc(), Card.id.desc())
    )


def undo_new_card(db: Session, card: Card, why: str) -> Card | None:
    """Fold a card that turned out not to be a new liner back into the one before it. Returns that card."""
    before = previous_card(db, card)
    if before is None:
        return None
    for row in list(db.scalars(select(Capture).where(Capture.card_id == card.id))) + \
            list(db.scalars(select(Track).where(Track.card_id == card.id))):
        row.card_id = before.id
    before.removed_at = None
    db.add(Event(trap_id=card.trap_id, kind="new_card_ignored", payload={"note": why}, at=card.installed_at))
    db.flush()
    db.delete(card)
    db.flush()
    return before


def counted_tracks(db: Session, trap_id: str, since: datetime | None = None) -> list[Track]:
    """Confirmed moths that count as catches (not rejected, not bycatch or debris), after a person's corrections
    to whole photos (photo_corrections)."""
    q = (
        select(Track)
        .join(Card, Track.card_id == Card.id)
        .where(Card.trap_id == trap_id, Track.status == "confirmed", Track.review_status != "rejected")
    )
    fixed = list(db.scalars(select(Capture).where(
        Capture.trap_id == trap_id, or_(Capture.ignored_at.is_not(None), Capture.count_fix.is_not(None)))))
    if since is not None and not fixed:
        q = q.where(Track.first_seen_at >= since)
    tracks = [t for t in db.scalars(q) if t.label not in NOT_CATCHES]
    if fixed:
        tracks = photo_corrections(db, tracks, fixed)
        if since is not None:
            tracks = [t for t in tracks if t.first_seen_at >= since]
    return tracks


_TRACK_COLUMNS = [c.key for c in Track.__table__.columns]


def _copy(t: Track, **changes: Any) -> Track:
    """A stand-in for a track with some fields changed, for counting only: never added to the session."""
    return Track(**{**{k: getattr(t, k) for k in _TRACK_COLUMNS}, **changes})


def photo_corrections(db: Session, tracks: list[Track], fixed: list[Capture]) -> list[Track]:
    """The catches once a person's corrections to whole photos are applied:

    - A photo left out of the counts (ignored, a junk photo): an insect first seen in it counts from the next
      photo it is in, and not at all if it is in no other.
    - A count typed in for a photo (count_fix, {species: n}): the insects of that species first seen in it are
      replaced by n of them.
    """
    ignored = {c.id for c in fixed if c.ignored_at is not None}
    if ignored:
        moved = [t for t in tracks if t.first_capture_id in ignored]
        later: dict[int, tuple[datetime, int]] = {}
        if moved:
            rows = db.execute(select(Detection.track_id, Capture.captured_at, Capture.id)
                              .join(Capture, Detection.capture_id == Capture.id)
                              .where(Detection.track_id.in_([t.id for t in moved]), Capture.ignored_at.is_(None),
                                     Capture.status == "processed")
                              .order_by(Capture.captured_at))
            for track_id, at, cap_id in rows:
                if track_id is not None:  # the query keeps only these tracks' boxes
                    later.setdefault(track_id, (at, cap_id))
        tracks = [t if t.first_capture_id not in ignored else
                  _copy(t, first_seen_at=later[t.id][0], first_capture_id=later[t.id][1])
                  for t in tracks if t.first_capture_id not in ignored or t.id in later]
    for cap in fixed:
        if cap.ignored_at is not None or not cap.count_fix:
            continue
        species = set(cap.count_fix)
        tracks = [t for t in tracks if not (t.first_capture_id == cap.id and t.label in species)]
        for sp, n in cap.count_fix.items():
            if n > 0:
                tracks.append(Track(card_id=cap.card_id, first_seen_at=cap.captured_at, last_seen_at=cap.captured_at,
                                    first_capture_id=cap.id, x1=0, y1=0, x2=0, y2=0, status="confirmed",
                                    species=sp, species_conf=0.0, reviewed_label=sp, review_status="confirmed",
                                    n_insects=int(n)))
    return tracks


def daily_counts(db: Session, trap_id: str, days: int = 30) -> list[dict]:
    """Per local day: new catches by label, for the last `days` days (oldest first)."""
    today = local_date(utcnow())
    start = today - timedelta(days=days - 1)
    since = datetime.combine(start - timedelta(days=1), datetime.min.time())
    buckets: dict[date, Counter] = defaultdict(Counter)
    for t in counted_tracks(db, trap_id, since):
        d = local_date(t.first_seen_at)
        if d >= start:
            buckets[d][t.label] += t.n_insects
    return [{"date": start + timedelta(days=i), "counts": dict(buckets[start + timedelta(days=i)])} for i in range(days)]


def week_counts(db: Session, trap_id: str) -> Counter:
    since = utcnow() - timedelta(days=7)
    out: Counter = Counter()
    for t in counted_tracks(db, trap_id, since):
        out[t.label] += t.n_insects
    return out


AUDIT_EVERY = 10  # one in this many automatic labels is also shown to a person


def pending_reviews(db: Session, trap_id: str | None = None, farms: Farms = None) -> list[Track]:
    """Insects for a person to look at: everything the model wasn't sure of, plus a spot check of what it was
    sure of. Without the spot check a confident mistake is never seen, so it is never corrected, never becomes
    training data, and nobody knows how often the automatic count is wrong."""
    q = select(Track).join(Card, Track.card_id == Card.id).where(
        Track.status == "confirmed", Track.reviewed_label.is_(None),
        or_(Track.review_status.in_(["review", "unknown"]),
            and_(Track.review_status == "auto", Track.id % AUDIT_EVERY == 0)),
    )
    if trap_id:
        q = q.where(Card.trap_id == trap_id)
    if farms is not None:
        q = q.join(Trap, Card.trap_id == Trap.id).where(Trap.farm_id.in_(farms))
    return list(db.scalars(q.order_by(Track.first_seen_at)))


def spot_checks(db: Session, trap_id: str) -> dict:
    """How the spot-checked automatic labels held up: {"checked": n, "agreed": k}. The share that agreed is
    the best estimate there is of how right the unchecked automatic counts are."""
    done = [t for t in db.scalars(select(Track).join(Card, Track.card_id == Card.id).where(
        Card.trap_id == trap_id, Track.id % AUDIT_EVERY == 0, Track.species_conf >= AUTO_THRESHOLD,
        or_(Track.reviewed_label.is_not(None), Track.review_status == "rejected")))]
    return {"checked": len(done), "agreed": sum(t.reviewed_label == t.species for t in done)}


def last_capture(db: Session, trap_id: str) -> Capture | None:
    return db.scalar(select(Capture).where(Capture.trap_id == trap_id).order_by(Capture.captured_at.desc()))


def hub_health(trap: Trap) -> dict:
    """A hub has no photos: it is online while it keeps asking for its camera list."""
    if trap.last_seen_at is None:
        return {"state": "never", "label": "Not heard from yet", "last": None, "seen_at": None}
    age_min = (utcnow() - trap.last_seen_at).total_seconds() / 60
    # note_seen writes at most every SEEN_EVERY, so allow for that on top of the limit.
    limit = get_settings().hub_offline_after_min + SEEN_EVERY.total_seconds() / 60
    return {"state": "online" if age_min <= limit else "offline", "age_h": age_min / 60, "last": None,
            "seen_at": trap.last_seen_at}


def trap_health(db: Session, trap: Trap) -> dict:
    if trap.kind == "hub":
        return hub_health(trap)
    last = last_capture(db, trap.id)
    if last is None:
        return {"state": "never", "label": "No photos yet", "last": None}
    age_h = (utcnow() - last.received_at).total_seconds() / 3600
    state = "online" if age_h <= get_settings().offline_after_h else "offline"
    err = (last.meta or {}).get("device", {}).get("last_error")
    failed = last.status == "failed"
    # Shown when the dashboard's "Error" is hovered; clicking it opens the photo, or the trap's page.
    reason = "; ".join(r for r in (f"Camera reported: {err}" if err else "",
                                   f"Newest photo failed: {last.error or 'no reason saved'}" if failed else "") if r)
    return {
        "state": "error" if (state == "online" and (err or failed)) else state,
        "age_h": age_h,
        "last": last,
        "device_error": err,
        "reason": reason,
        "reason_url": f"/captures/{last.id}" if failed else f"/traps/{trap.id}",
    }


def weather_days(db: Session, trap_id: str) -> tuple[dict[date, tuple[float, float]], str]:
    """Prefer an imported NEWA station file; then the trap's own temperature readings; then Open-Meteo's
    past days at the trap's place (an ESP32 camera has no sensor)."""
    rows = list(db.scalars(select(WeatherDay).where(WeatherDay.source.like("newa:%"))))
    if rows:
        return {r.day: (r.tmax_f, r.tmin_f) for r in rows}, rows[0].source
    readings = [
        (local_date(c.captured_at), c.temp_c)
        for c in db.scalars(select(Capture).where(Capture.trap_id == trap_id, Capture.temp_c.is_not(None)))
    ]
    own = phenology.daily_extremes_f(readings)  # type: ignore[arg-type]  # the query keeps only set temp_c
    if own:
        return own, f"trap:{trap_id}"
    from . import daily_weather  # it reads traps through this module

    trap = db.get(Trap, trap_id)
    where = daily_weather.trap_place(db, trap) if trap else None
    model = daily_weather.past(db, where)
    if model:
        return model, daily_weather.past_source(where)  # type: ignore[arg-type]  # set when there are days
    return own, f"trap:{trap_id}"


def lure_catch_dates(db: Session, trap: Trap, card_ids: set[int] | None = None, sure_only: bool = False,
                     season: int | None = None) -> list[date]:
    """Local date of each catch of the trap's lure species, one entry per insect: the lure in the trap
    when it was caught (its liner's), so catches from before a lure change keep their meaning. `sure_only`
    leaves out catches whose species is still the model's unsure guess (waiting in the review queue);
    `season` keeps only catches from that calendar year."""
    lure_of = {c.id: c.lure or trap.lure for c in db.scalars(select(Card).where(Card.trap_id == trap.id))}
    return sorted(d for t in counted_tracks(db, trap.id)
                  if t.label == trap.lure == lure_of[t.card_id] and (card_ids is None or t.card_id in card_ids)
                  and (not sure_only or t.reviewed or t.review_status == "auto")
                  for d in [local_date(t.first_seen_at)] if season is None or d.year == season
                  for _ in range(t.n_insects))


def first_photo_day(db: Session, trap_id: str, season: int) -> date | None:
    """The local day of the trap's first photo in that season: when it went out, as far as the server knows."""
    first = db.scalar(select(func.min(Capture.captured_at)).where(
        Capture.trap_id == trap_id, Capture.captured_at >= datetime(season, 1, 1) - timedelta(days=1),
        Capture.captured_at < datetime(season + 1, 1, 2)))
    if first is None:
        return None
    d = local_date(first)
    return d if d.year == season else None


def own_biofix(db: Session, trap: Trap, season: int) -> date | None:
    """The trap's biofix from its own record alone: a person's date for the season, else its first sustained
    catch. Not the block's (that would go round in circles between neighbours)."""
    if trap.biofix_date and trap.biofix_date.year == season:
        return trap.biofix_date
    return phenology.sustained_biofix(lure_catch_dates(db, trap, season=season))


def block_biofix(db: Session, trap: Trap, season: int, exclude: str | None = None) -> tuple[date, Trap] | None:
    """The earliest biofix among the other traps with the same lure in the trap's block, and which trap."""
    if trap.block_id is None:
        return None
    found = [(d, t) for t in db.scalars(select(Trap).where(Trap.block_id == trap.block_id, Trap.lure == trap.lure,
                                                           Trap.kind != "hub", Trap.retired_at.is_(None)))
             if t.id != exclude and (d := own_biofix(db, t, season))]
    return min(found, key=lambda x: x[0]) if found else None


def phenology_status(db: Session, trap: Trap) -> dict | None:
    model = phenology.MODELS.get(trap.lure)
    if model is None:
        return None
    today = local_date(utcnow())
    # A biofix belongs to one season: last year's catches must not start this year's clock.
    catch_dates = lure_catch_dates(db, trap, season=today.year)
    auto = phenology.sustained_biofix(catch_dates)
    # A person's date wins (one false catch can start the clock early), for the season it was set in.
    by_person = trap.biofix_date if trap.biofix_date and trap.biofix_date.year == today.year else None
    # A trap hung after its block's biofix can't find the biofix in its own catches (the flight had already
    # begun), so it takes the block's date and its degree days start where the block's are.
    hung = first_photo_day(db, trap.id, today.year)
    neighbour = block_biofix(db, trap, today.year, exclude=trap.id)
    inherited = neighbour if neighbour and hung and hung > neighbour[0] else None
    biofix = by_person or (inherited[0] if inherited else None) or auto
    days, source = weather_days(db, trap.id)
    out: dict[str, Any] = {"model": model, "biofix": biofix, "biofix_auto": auto, "biofix_set": by_person is not None,
           "catches": len(catch_dates), "weather_source": source, "hung": hung,
           "biofix_from": inherited[1] if inherited and not by_person else None}
    # The biofix starts the season's clock, so say when it rests on catches nobody has confirmed.
    sure = lure_catch_dates(db, trap, sure_only=True, season=today.year)
    out["unsure_catches"] = len(catch_dates) - len(sure)
    out["biofix_sure"] = phenology.sustained_biofix(sure)
    if biofix:
        dd, missing = phenology.cumulative_dd(days, biofix, today, model.base_f)
        out.update(dd=dd, missing_days=missing, next=phenology.next_milestone(model, dd))
    out["outlook"] = phenology.outlook(model, biofix, out.get("dd"), days, today)
    if trap.lure == "OFM":
        jan1 = date(today.year, 1, 1)
        out["dd_jan1"], out["missing_jan1"] = phenology.cumulative_dd(days, jan1, today, model.base_f)
    return out

