"""Database tables. All timestamps are naive UTC."""

from __future__ import annotations

from contextvars import ContextVar
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event as sa_event,
    select,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

# Classes the trap classifier can output. PC is not caught in delta traps.
SPECIES = ["CM", "OFM", "OBLR", "other_moth", "other_insect", "debris"]
SPECIES_LABELS = {
    "CM": "Codling moth",
    "OFM": "Oriental fruit moth",
    "OBLR": "Obliquebanded leafroller",
    "other_moth": "Other moth",
    "other_insect": "Other insect (not a moth)",
    "debris": "Debris / not an insect",
    "unclassified": "Insect (not yet classified)",
}
PESTS = ["CM", "OFM", "OBLR"]
NOT_CATCHES = {"other_insect", "debris"}  # kept on the liner record, left out of moth counts


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


# The person whose request is running (set for each request in app.check_form); None for the photo worker,
# a trap's upload or the command line. Events and reviews made meanwhile record it.
ACTOR: ContextVar[int | None] = ContextVar("actor", default=None)


def _actor() -> int | None:
    return ACTOR.get()


class Trap(Base):
    __tablename__ = "traps"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    # The block's name as typed before blocks were their own records (migration 0006 made each a Block).
    # Kept so an older server still reads the database; nothing writes it now.
    old_block: Mapped[str] = mapped_column("block", String(120), default="")
    block_id: Mapped[int | None] = mapped_column(ForeignKey("blocks.id"), nullable=True, index=True)
    lure: Mapped[str] = mapped_column(String(16), default="CM")
    api_key_hash: Mapped[str] = mapped_column(String(64))
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Settings pushed to the device in every upload reply (schedule, camera, led).
    device_config: Mapped[dict] = mapped_column(JSON, default=dict)
    # Areas to ignore, as [x1, y1, x2, y2] fractions of the image (the lure spot).
    mask: Mapped[list] = mapped_column(JSON, default=lambda: [[0.45, 0.46, 0.55, 0.54]])
    # The camera's measured scale at the card centre (px/mm on the straightened photo), e.g. 10.3 for the
    # 130° OV5640 110 mm over the card at 2048 × 1536. Photos whose grid reads far from it are left out.
    # None: each liner's photos are checked against each other instead.
    px_per_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # "esp32" is an ESP32 camera that uploads through hub_id's gateway; "hub" is a Pi with no camera that
    # only relays ESP32 photos; "pi" is a Pi camera trap that uploads by itself (and can also be a hub)
    kind: Mapped[str] = mapped_column(String(16), default="pi", server_default="pi")
    hub_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # Last time the device used its key (a hub asks for its camera list every minute or so).
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # "Take a photo now" from the dashboard (ESP32 cameras): the hub passes it on at the camera's next
    # check-in, and it is cleared when a photo taken after it arrives.
    photo_requested_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Taken out of the orchard from the dashboard: hidden, and its key stops working. Photos are kept.
    retired_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Biofix confirmed or set by a person on the trap page, in place of the one from the catches. It counts
    # for its own season only.
    biofix_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # ESP32 cameras: the firmware version its photos last reported, and the one picked on the dashboard for it
    # to install. Its hub offers the target at each contact until the camera reports running it.
    firmware_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    firmware_target: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # The farm it belongs to; only that farm's people see it. None only before the first farm was made
    # (the first farm takes every trap that has none: auth.farm_for).
    farm_id: Mapped[int | None] = mapped_column(ForeignKey("farms.id"), nullable=True, index=True)
    cards: Mapped[list[Card]] = relationship(back_populates="trap", order_by="Card.installed_at")
    block: Mapped[Block | None] = relationship(back_populates="traps")


class Card(Base):
    """One sticky liner. Counting restarts on every new card."""

    __tablename__ = "cards"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trap_id: Mapped[str] = mapped_column(ForeignKey("traps.id"), index=True)
    installed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    note: Mapped[str] = mapped_column(String(200), default="")
    # The lure in the trap while this liner was in: its catches are read against it, so changing a trap's
    # lure doesn't reinterpret earlier liners. None only on a liner made outside start_new_card.
    lure: Mapped[str | None] = mapped_column(String(16), nullable=True)
    trap: Mapped[Trap] = relationship(back_populates="cards")


class Capture(Base):
    __tablename__ = "captures"
    __table_args__ = (UniqueConstraint("trap_id", "uid"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trap_id: Mapped[str] = mapped_column(ForeignKey("traps.id"), index=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("cards.id"), index=True)
    uid: Mapped[str] = mapped_column(String(80))
    captured_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    image_path: Mapped[str] = mapped_column(String(300))
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    wake_reason: Mapped[str] = mapped_column(String(16), default="")
    temp_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    rh: Mapped[float | None] = mapped_column(Float, nullable=True)
    battery_v: Mapped[float | None] = mapped_column(Float, nullable=True)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="new", index=True)  # new | processed | failed
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(80), nullable=True)
    # A person's corrections (who made each is in Correction): the count of each species new in this photo, typed
    # in when fixing boxes is too slow; left out of every count (a junk photo); its problem dealt with; and
    # every box on it looked over.
    count_fix: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    ignored_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    fixed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    detections: Mapped[list[Detection]] = relationship(back_populates="capture", cascade="all, delete-orphan")


class Track(Base):
    """One insect on one card, followed across photos."""

    __tablename__ = "tracks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("cards.id"), index=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime)
    first_capture_id: Mapped[int] = mapped_column(ForeignKey("captures.id"))
    n_seen: Mapped[int] = mapped_column(Integer, default=1)
    misses: Mapped[int] = mapped_column(Integer, default=0)
    # candidate: seen once; confirmed: seen in 2+ photos (counted); dropped: vanished while a candidate
    status: Mapped[str] = mapped_column(String(16), default="candidate", index=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    x1: Mapped[float] = mapped_column(Float)
    y1: Mapped[float] = mapped_column(Float)
    x2: Mapped[float] = mapped_column(Float)
    y2: Mapped[float] = mapped_column(Float)
    prob_sum: Mapped[dict] = mapped_column(JSON, default=dict)
    n_classified: Mapped[int] = mapped_column(Integer, default=0)
    species: Mapped[str] = mapped_column(String(16), default="unclassified")
    species_conf: Mapped[float] = mapped_column(Float, default=0.0)
    # auto: confident model label; review: needs a person; unknown: model can't tell;
    # confirmed / relabelled by a person; rejected: not an insect
    review_status: Mapped[str] = mapped_column(String(16), default="review", index=True)
    reviewed_label: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # insects this track stands for: >1 when touching insects couldn't be separated (from the
    # latest photo, so if they're told apart later, the new track takes over the extra one)
    n_insects: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    @property
    def label(self) -> str:
        return self.reviewed_label or self.species

    @property
    def reviewed(self) -> bool:
        """A person labelled or rejected it: the model no longer changes its label or count."""
        return self.reviewed_label is not None or self.review_status == "rejected"


class Detection(Base):
    __tablename__ = "detections"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    capture_id: Mapped[int] = mapped_column(ForeignKey("captures.id"), index=True)
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id"), index=True, nullable=True)
    x1: Mapped[float] = mapped_column(Float)
    y1: Mapped[float] = mapped_column(Float)
    x2: Mapped[float] = mapped_column(Float)
    y2: Mapped[float] = mapped_column(Float)
    det_conf: Mapped[float] = mapped_column(Float)
    n_insects: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    probs: Mapped[dict] = mapped_column(JSON, default=dict)
    model_version: Mapped[str] = mapped_column(String(80), default="")
    capture: Mapped[Capture] = relationship(back_populates="detections")


class Review(Base):
    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id"), index=True)
    label: Mapped[str] = mapped_column(String(16))
    reviewer: Mapped[str] = mapped_column(String(60), default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, default=_actor)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Correction(Base):
    """One change a person made on a photo: a box added, moved, relabelled or removed (add, move, label, delete),
    a count typed in (count), the photo left out of the counts or brought back (ignore, unignore), its problem
    marked fixed (fixed) or all its boxes looked over (checked). Label and delete also write a Review, which is
    what training reads."""

    __tablename__ = "corrections"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    capture_id: Mapped[int] = mapped_column(ForeignKey("captures.id"), index=True)
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(16))
    before: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, default=_actor)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class WeatherDusk(Base):
    """The air temperature at sunset on each day at a trap place (dusk.py), from Open-Meteo's hourly model."""

    __tablename__ = "weather_dusk"
    __table_args__ = (UniqueConstraint("place", "day"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    place: Mapped[str] = mapped_column(String(40))
    day: Mapped[date] = mapped_column(Date)
    temp_f: Mapped[float] = mapped_column(Float)


class WeatherHours(Base):
    """The hourly forecast for one trap place (sprayweather.py), replaced on each refresh."""

    __tablename__ = "weather_hours"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    place: Mapped[str] = mapped_column(String(40), unique=True)  # daily_weather.place: "lat,lon" to 2 decimals
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    hours: Mapped[list] = mapped_column(JSON, default=list)  # [{t, temp_f, rh, wind, gust, rain_mm, rain_pct}]


class WeatherDay(Base):
    """Daily max/min air temperature, from the trap's own sensor or an imported NEWA station file."""

    __tablename__ = "weather_days"
    __table_args__ = (UniqueConstraint("source", "day"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(60))  # e.g. "trap:T1" or "newa:Ithaca"
    day: Mapped[date] = mapped_column(Date, index=True)
    tmax_f: Mapped[float] = mapped_column(Float)
    tmin_f: Mapped[float] = mapped_column(Float)


class Event(Base):
    """Things a person might want to be told about (biofix, offline, card full). Alerts read from here."""

    __tablename__ = "events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trap_id: Mapped[str | None] = mapped_column(ForeignKey("traps.id"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # Who did it (None: the server itself, a trap, or before people had accounts), and the farm it is about
    # (its trap's, filled in when it is written; None: the whole server).
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, default=_actor)
    farm_id: Mapped[int | None] = mapped_column(ForeignKey("farms.id"), nullable=True, index=True)


class Alert(Base):
    """Something a person should hear about (alerts.py), made once: `key` says what it is about (the trap,
    the week, the milestone), so the same thing is never made twice. `quiet` alerts were already old when
    the server first noticed them (a fresh install, or a camera that just came back): kept so they aren't
    made again, but not shown or sent."""

    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(200), unique=True)
    farm_id: Mapped[int | None] = mapped_column(ForeignKey("farms.id"), nullable=True, index=True)
    trap_id: Mapped[str | None] = mapped_column(ForeignKey("traps.id"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(40))
    level: Mapped[str] = mapped_column(String(10), default="info")  # info, watch, act, fix
    title: Mapped[str] = mapped_column(String(300))
    detail: Mapped[str] = mapped_column(String(600), default="")
    on: Mapped[date] = mapped_column(Date)  # the day the thing happened (or will: a coming milestone)
    quiet: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class ScoutCheck(Base):
    """Something a person looked at in a block (scouting.py): a bloom stage reached, a fruit check, a harvest
    damage count. What was counted is in data; kind says which."""

    __tablename__ = "scout_checks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    farm_id: Mapped[int | None] = mapped_column(ForeignKey("farms.id"), nullable=True, index=True)
    block_id: Mapped[int] = mapped_column(ForeignKey("blocks.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # bloom, ofm_fruit, harvest
    on: Mapped[date] = mapped_column(Date, index=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    note: Mapped[str] = mapped_column(String(500), default="", server_default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Spray(Base):
    """A spray made on a block (sprays.py): a note for reading the timing chart and for why the spray was made,
    not the legal pesticide record. `reason` keeps each trap's biofix, degree days and catch that week as
    they were when it was written, so it still reads the same if a trap is later removed."""

    __tablename__ = "sprays"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    farm_id: Mapped[int | None] = mapped_column(ForeignKey("farms.id"), nullable=True, index=True)
    block_id: Mapped[int] = mapped_column(ForeignKey("blocks.id"), index=True)
    on: Mapped[date] = mapped_column(Date, index=True)
    product: Mapped[str] = mapped_column(String(120))
    pest: Mapped[str] = mapped_column(String(16), default="", server_default="")  # CM, OFM, OBLR or "" (other)
    lasts_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    note: Mapped[str] = mapped_column(String(300), default="", server_default="")
    reason: Mapped[list] = mapped_column(JSON, default=list)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class PushSub(Base):
    """One phone or browser a person turned push alerts on for (push.py)."""

    __tablename__ = "push_subs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    endpoint: Mapped[str] = mapped_column(String(1000), unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    label: Mapped[str] = mapped_column(String(120), default="")  # "iPhone", "Android phone", ... from the browser
    after_alert_id: Mapped[int] = mapped_column(Integer, default=0)  # alerts up to here are done for this phone
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AlertPref(Base):
    """What one person hears about by email, and how: each alert as it comes, one digest a day at an hour
    they pick, or none. Nothing is sent until the address is confirmed (confirmed_email must match User.email)."""

    __tablename__ = "alert_prefs"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    how: Mapped[str] = mapped_column(String(8), default="digest", server_default="digest")  # each, digest, off
    hour: Mapped[int] = mapped_column(Integer, default=7, server_default="7")  # local hour for the digest
    kinds: Mapped[list] = mapped_column(JSON, default=list)  # alerts.KINDS keys this person wants
    confirmed_email: Mapped[str] = mapped_column(String(254), default="", server_default="")
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_digest_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    weekly: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")  # the Monday report


class EmailConfirm(Base):
    """A link sent to an address to show it is the person's. Only the token's SHA-256 is kept; good for two
    days, once."""

    __tablename__ = "email_confirms"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    email: Mapped[str] = mapped_column(String(254))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AlertSent(Base):
    """An alert went to a person by email: each alert is emailed to a person once."""

    __tablename__ = "alert_sent"
    __table_args__ = (UniqueConstraint("alert_id", "user_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AlertSeen(Base):
    """A person marked an alert seen. Per person: one scout clearing the list doesn't clear the owner's."""

    __tablename__ = "alert_seen"
    __table_args__ = (UniqueConstraint("alert_id", "user_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Checkin(Base):
    """A camera heard from without a photo: the status it gave its hub at the end of a wake, passed on in the
    hub's report. With these, "heard from" and "last photo" are two different times, so a camera that is
    awake but not sending photos shows up (health.py). At most one row per camera every CHECKIN_EVERY."""

    __tablename__ = "checkins"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trap_id: Mapped[str] = mapped_column(ForeignKey("traps.id"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime, index=True)
    rssi: Mapped[int | None] = mapped_column(Integer, nullable=True)  # Wi-Fi signal, dBm
    battery_v: Mapped[float | None] = mapped_column(Float, nullable=True)
    error: Mapped[str | None] = mapped_column(String(200), nullable=True)  # the camera's last_error


class Firmware(Base):
    """An ESP32 camera firmware build (a release build: no trap id or key in it), uploaded on the dashboard.
    The file is data_dir/firmware/<version>.bin. The version is read from the file itself."""

    __tablename__ = "firmware"
    version: Mapped[str] = mapped_column(String(32), primary_key=True)
    size: Mapped[int] = mapped_column(Integer)
    md5: Mapped[str] = mapped_column(String(32))
    sig: Mapped[str] = mapped_column(String(160), default="", server_default="")  # hex ECDSA signature (release.sh)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    note: Mapped[str] = mapped_column(String(200), default="")


class PendingCamera(Base):
    """An ESP32 with no trap id or key yet that asked a hub to be added (pairing). It shows on Set up traps;
    when it is added there (with the secret on its sticker), its new key waits here, sealed with that secret,
    until the hub has handed it to the camera. The plain key is never kept."""

    __tablename__ = "pending_cameras"
    code: Mapped[str] = mapped_column(String(12), primary_key=True)  # last 6 hex digits of its MAC, on its sticker
    hub_id: Mapped[str] = mapped_column(String(32))
    fw: Mapped[str] = mapped_column(String(32), default="")
    rssi: Mapped[int | None] = mapped_column(Integer, nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    proof: Mapped[str] = mapped_column(String(32), default="", server_default="")  # fleet.pairing_proof
    trap_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    api_key: Mapped[str | None] = mapped_column(String(64), nullable=True)  # no longer written (keys go sealed);
    # kept because migrations only add, so an older checkout still runs on this database
    key_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sealed: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON: fleet.seal_key


class HubClaim(Base):
    """A hub added on the dashboard with the pairing code from its sticker. The hub asks with that code
    and gets its trap id and key; the row goes once the hub has used the key."""

    __tablename__ = "hub_claims"
    code: Mapped[str] = mapped_column(String(16), primary_key=True)
    trap_id: Mapped[str] = mapped_column(String(32))
    api_key: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# ---------------------------------------------------------------- people

# What each role may do on a farm (auth.can). An admin (User.is_admin, us) may do everything on every farm.
ROLES = {
    "owner": "Can do everything, and adds people.",
    "scout": "Reviews insects, records liners and asks for photos; can't set up traps.",
    "consultant": "Sees everything, changes nothing.",
}


class User(Base):
    """A person who logs in. The password is kept only as an Argon2id hash."""

    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)  # stored lower-case
    name: Mapped[str] = mapped_column(String(80), default="")
    password_hash: Mapped[str] = mapped_column(String(200))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Turned off: can't log in and its sessions stop working. Kept so the records it made still name it.
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class LoginSession(Base):
    """One browser logged in. The cookie holds a random token; only its SHA-256 is kept here, so a copy of
    the database can't be used to log in."""

    __tablename__ = "login_sessions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # sha256 of the cookie's token
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    csrf: Mapped[str] = mapped_column(String(64))  # sent back in every form
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_used_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    ip: Mapped[str] = mapped_column(String(64), default="")
    user_agent: Mapped[str] = mapped_column(String(200), default="")
    # The farm this browser is looking at, for a person on more than one (None: their first; for an admin
    # with none picked, every farm).
    farm_id: Mapped[int | None] = mapped_column(ForeignKey("farms.id"), nullable=True)
    user: Mapped[User] = relationship()


class Farm(Base):
    __tablename__ = "farms"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # Shown, view-only, to visitors from the internet (the Tailscale Funnel address). The first farm is,
    # since the whole dashboard was before there were farms; any other only when its owner turns it on.
    public: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Days a lure lasts, by lure type, where the farm's lures differ from LURE_TYPES (makers only say "as
    # directed", so a farm sets what its packets say).
    lure_days: Mapped[dict] = mapped_column(JSON, default=dict)
    # The weekly report also goes here (an extension educator, a consultant without an account), and the
    # local day it last went out, so it goes once a week.
    report_to: Mapped[str] = mapped_column(String(254), default="", server_default="")
    report_sent_on: Mapped[date | None] = mapped_column(Date, nullable=True)


class Block(Base):
    """A part of the orchard kept as one: Cornell and audit records are kept per block. A trap belongs to one.
    Mating disruption changes how a catch reads (dispensers mask the lure), so it is recorded with its
    product and the day the dispensers went up."""

    __tablename__ = "blocks"
    __table_args__ = (UniqueConstraint("farm_id", "name"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    farm_id: Mapped[int | None] = mapped_column(ForeignKey("farms.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    cultivar: Mapped[str] = mapped_column(String(120), default="", server_default="")
    acres: Mapped[float | None] = mapped_column(Float, nullable=True)
    disrupted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    disruption_product: Mapped[str] = mapped_column(String(120), default="", server_default="")
    disrupted_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    thresholds: Mapped[dict] = mapped_column(JSON, default=dict)  # pest -> {watch, act, ...}; see thresholds.py
    # Its outline on the map: [[lon, lat], ...], the ring not closed (mapview.parse_shape). None: not drawn.
    shape: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    traps: Mapped[list[Trap]] = relationship(back_populates="block", order_by="Trap.id")


# Lure types: label and the days one lasts before it should be replaced. Cornell gives no fixed life ("as
# directed"); these are the usual packet figures, and a farm can change them (Farm.lure_days).
LURE_TYPES = {
    "1X": ("Standard (1X)", 56),
    "10X": ("High-load (10X), for disrupted blocks", 21),
    "L2": ("Long-life (L2)", 56),
    "CM-DA": ("CM-DA Combo (pear ester)", 56),
    "OBLR": ("Leafroller lure", 28),
}


class Lure(Base):
    """A lure put in a trap: its pest and type, and when it went in and came out. Recording a new one closes the
    last; days left come from its type."""

    __tablename__ = "lures"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trap_id: Mapped[str] = mapped_column(ForeignKey("traps.id"), index=True)
    species: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(16))
    put_in_on: Mapped[date] = mapped_column(Date)
    taken_out_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, default=_actor)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Favourite(Base):
    """A trap someone starred: it goes to the top of their lists."""

    __tablename__ = "favourites"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    trap_id: Mapped[str] = mapped_column(ForeignKey("traps.id"), primary_key=True)


class Invite(Base):
    """Someone asked to join a farm with a role. The link in their email holds a random token; only its
    SHA-256 is kept. Good for INVITE_DAYS, once."""

    __tablename__ = "invites"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id"), index=True)
    email: Mapped[str] = mapped_column(String(254))
    role: Mapped[str] = mapped_column(String(16))
    invited_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    farm: Mapped[Farm] = relationship()


class PasswordReset(Base):
    """A link to set a new password, sent to the account's email (or made by a farm owner to pass on). Only
    the token's SHA-256 is kept; good for an hour (a day when an owner made it), once."""

    __tablename__ = "password_resets"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Membership(Base):
    """A person's role on one farm (ROLES)."""

    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("user_id", "farm_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id"), index=True)
    role: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    farm: Mapped[Farm] = relationship()


@sa_event.listens_for(Event, "before_insert")
def _event_farm(mapper, connection, target: Event) -> None:
    """An event about a trap belongs to the trap's farm."""
    if target.farm_id is None and target.trap_id is not None:
        target.farm_id = connection.scalar(select(Trap.farm_id).where(Trap.id == target.trap_id))
