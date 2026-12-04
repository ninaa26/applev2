"""How each camera is doing, in words: battery and its trend, signal, photos received against photos due,
and when it was last heard from apart from when it last sent a photo. The fleet page (/fleet) is built from
this, and so are the marks on counts from a camera that may have missed catches.

Nothing here is configured per camera. When photos are due is read off the camera's own recent photos (the
times of day it sent one on most days), so it follows whatever schedule its hub gives it. A camera with too
few days of photos to tell has no schedule yet, and is judged only by how long ago its last photo was.
"""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Capture, Checkin, Trap, utcnow
from .services import BATTERY_LOW_V, hub_health, local_date
from .settings import get_settings

# One Li-ion cell: about 4.2 V charged, 3.7 V for most of its life, and the camera browns out near 3.4 V.
# Not yet measured on our cameras; the ESP32 firmware doesn't read its battery yet, so its traps say so.
BATTERY_FULL_V = 4.0
BATTERY_DEAD_V = 3.4
FALLING_V_PER_DAY = 0.01  # steeper than this over the last week counts as falling
LOW_DAYS_LEFT = 7  # falling this fast, with this few days left at the current rate, is "low" even above BATTERY_LOW_V
# Wi-Fi signal in dBm: above -67 is solid; below -80 photos start to fail or take several tries.
SIGNAL_STRONG_DBM = -67
SIGNAL_WEAK_DBM = -80
CHECKIN_EVERY = timedelta(minutes=10)  # the most often a camera's check-in is stored

LATE_AFTER = 2  # photos missed in a row before a camera is "late": the point of stage 11
MISSING_AFTER = timedelta(hours=96)  # no photo for this long: "missing"
SLOT_WINDOW = timedelta(minutes=45)  # a photo this close to a due time counts for it
SLOT_GRACE = timedelta(hours=1)  # a due photo isn't missed until this long after its time (hub queue, upload)
LEARN_DAYS = 14  # photos from this far back set the schedule
HISTORY_DAYS = 30
MARK_SHARE = 0.9  # a count made from fewer of its due photos than this gets a mark

# The tiles at the top of the fleet page: (group, state, words), in order.
TILES = [
    ("battery", "good", "Battery good"), ("battery", "low", "Battery low"), ("battery", "dead", "Battery flat"),
    ("signal", "strong", "Signal strong"), ("signal", "weak", "Signal weak"), ("signal", "none", "Not heard from"),
    ("photos", "on_time", "Photos on time"), ("photos", "late", "Missing photos"), ("photos", "missing", "No photo in 4 days"),
]


def _tz() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


def to_local(dt_utc: datetime) -> datetime:
    return dt_utc.replace(tzinfo=UTC).astimezone(_tz())


def to_utc(dt_local: datetime) -> datetime:
    return dt_local.astimezone(UTC).replace(tzinfo=None)


def ago(td: timedelta) -> str:
    """'40 minutes', '5 hours', '3 days': how long, in the unit people would say."""
    mins = td.total_seconds() / 60
    if mins < 90:
        n = max(1, round(mins))
        return f"{n} minute{'s' if n != 1 else ''}"
    if mins < 48 * 60:
        return f"{round(mins / 60)} hours"
    return f"{round(mins / 1440)} days"


# ------------------------------------------------------------------ readings


@dataclass
class Reading:
    at: datetime
    battery_v: float | None
    rssi: int | None


def _rssi(meta: dict | None) -> int | None:
    dev = (meta or {}).get("device") or {}
    v = dev.get("rssi") if isinstance(dev, dict) else None
    return v if isinstance(v, int) and -120 < v < 0 else None


def readings(db: Session, trap_id: str, since: datetime) -> list[Reading]:
    """Battery and signal from the camera's photos and check-ins since then, oldest first."""
    out = [Reading(c.captured_at, c.battery_v, _rssi(c.meta)) for c in db.scalars(
        select(Capture).where(Capture.trap_id == trap_id, Capture.captured_at >= since))]
    out += [Reading(c.at, c.battery_v, c.rssi) for c in db.scalars(
        select(Checkin).where(Checkin.trap_id == trap_id, Checkin.at >= since))]
    return sorted(out, key=lambda r: r.at)


def slope_per_day(points: list[tuple[datetime, float]]) -> float | None:
    """Least-squares change per day, or None with under 3 points or under 2 days between first and last."""
    if len(points) < 3 or (points[-1][0] - points[0][0]) < timedelta(days=2):
        return None
    t0 = points[0][0]
    xs = [(t - t0).total_seconds() / 86400 for t, _ in points]
    ys = [v for _, v in points]
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    den = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / den if den else None


def battery(rs: list[Reading], silent: bool) -> dict[str, Any]:
    """state good/low/dead/unknown and the words for it. "Low" only when the battery is also falling: a
    reading that sits under the line but holds steady is a cell that reads low, not one about to stop."""
    pts = [(r.at, r.battery_v) for r in rs if r.battery_v is not None]
    if not pts:
        return {"state": "unknown", "words": "No battery reading", "v": None, "slope": None, "days_left": None,
                "hint": "This camera doesn't report its battery yet."}
    at, v = pts[-1]
    week = [(t, x) for t, x in pts if t >= at - timedelta(days=7)]
    slope = slope_per_day(week)  # type: ignore[arg-type]  # pts keeps only set readings
    falling = slope is not None and slope <= -FALLING_V_PER_DAY
    days_left = max(0.0, (v - BATTERY_DEAD_V) / -slope) if falling and slope else None
    out: dict[str, Any] = {"v": v, "slope": slope, "days_left": days_left, "falling": falling, "hint": ""}
    if v <= BATTERY_DEAD_V or (silent and v < BATTERY_LOW_V):
        out.update(state="dead", words="Battery flat",
                   hint=f"Last reading {v:.2f} V{' before it went quiet' if silent else ''}. Charge or swap the battery.")
    elif falling and (v < BATTERY_LOW_V or (days_left is not None and days_left <= LOW_DAYS_LEFT)):
        left = f", about {math.ceil(days_left)} day{'s' if math.ceil(days_left) != 1 else ''} left" if days_left is not None else ""
        out.update(state="low", words=f"Battery low{left}",
                   hint=f"{v:.2f} V and falling {-slope:.2f} V a day. Charge or swap it on your next visit.")  # type: ignore[operator]
    elif v >= BATTERY_FULL_V:
        out.update(state="good", words="Battery full")
    elif v < BATTERY_LOW_V:
        out.update(state="good", words="Battery steady", hint=f"Reads {v:.2f} V but has held there for a week.")
    elif falling:
        out.update(state="good", words="Battery good, running down")
    else:
        out.update(state="good", words="Battery good")
    return out


def signal(rs: list[Reading], silent: bool, heard_at: datetime | None, now: datetime) -> dict[str, Any]:
    """state strong/weak/none/unknown, from the middle of the last day's readings (one bad wake doesn't flip it)."""
    if silent:
        since = f"since {ago(now - heard_at)} ago" if heard_at else "yet"
        return {"state": "none", "words": "Not heard from", "dbm": None, "hint": f"Nothing {since}."}
    pts = [(r.at, r.rssi) for r in rs if r.rssi is not None]
    if not pts:
        return {"state": "unknown", "words": "Signal not reported", "dbm": None, "hint": ""}
    last_at = pts[-1][0]
    dbm = round(statistics.median(x for t, x in pts if t >= last_at - timedelta(days=1)))
    if dbm >= SIGNAL_STRONG_DBM:
        return {"state": "strong", "words": "Strong signal", "dbm": dbm, "hint": ""}
    if dbm >= SIGNAL_WEAK_DBM:
        return {"state": "strong", "words": "Good signal", "dbm": dbm, "hint": ""}
    return {"state": "weak", "words": "Weak signal", "dbm": dbm,
            "hint": "Photos may fail or come late. Move the camera or the hub closer, or turn the camera to face the hub."}


# ------------------------------------------------------------------ when photos are due


def schedule(times: list[datetime]) -> list[int]:
    """The times of day (minutes after local midnight) the camera sends a photo on most days, read off the
    UTC times of its recent scheduled photos. Empty with photos on under 3 days."""
    local = [to_local(t) for t in times]
    days = {t.date() for t in local}
    if len(days) < 3:
        return []
    mins = sorted((t.hour * 60 + t.minute, t.date()) for t in local)
    groups: list[list[tuple[int, date]]] = []
    for m, d in mins:
        if groups and m - groups[-1][-1][0] <= 40:
            groups[-1].append((m, d))
        else:
            groups.append([(m, d)])
    if len(groups) > 1 and groups[0][0][0] + 1440 - groups[-1][-1][0] <= 40:  # around midnight
        groups[0] = [(m - 1440, d) for m, d in groups.pop()] + groups[0]
    need = max(2, len(days) / 2)
    return sorted(round(statistics.median(m for m, _ in g)) % 1440 for g in groups if len({d for _, d in g}) >= need)


def due_times(slots: list[int], start: datetime, end: datetime) -> list[datetime]:
    """UTC times photos were due in [start, end)."""
    if not slots:
        return []
    out = []
    day = to_local(start).date() - timedelta(days=1)
    last = to_local(end).date()
    tz = _tz()
    while day <= last:
        for m in slots:
            t = to_utc(datetime(day.year, day.month, day.day, m // 60, m % 60, tzinfo=tz))
            if start <= t < end:
                out.append(t)
        day += timedelta(days=1)
    return out


def quiet_limit(slots: list[int]) -> timedelta:
    """How long a camera may go unheard before it counts as silent: offline_after_h, or longer for one whose
    schedule has a longer gap (photos only at night leave most of the day quiet), plus SLOT_GRACE."""
    limit = timedelta(hours=get_settings().offline_after_h)
    if slots:
        gaps = [b - a for a, b in zip(slots, slots[1:] + [slots[0] + 1440], strict=True)]
        limit = max(limit, timedelta(minutes=max(gaps)) + SLOT_GRACE)
    return limit


def met(due: list[datetime], photos: list[datetime]) -> list[bool]:
    """Whether a photo came for each due time (each photo counts for one due time at most)."""
    left = sorted(photos)
    out = []
    for t in due:
        hit = next((p for p in left if abs(p - t) <= SLOT_WINDOW), None)
        if hit is not None:
            left.remove(hit)
        out.append(hit is not None)
    return out


# ------------------------------------------------------------------ one camera


@dataclass
class Health:
    trap: Trap
    heard_at: datetime | None  # any sign of life: a photo, a check-in, a request with its key
    photo_at: datetime | None  # when the newest photo was taken
    silent: bool  # not heard from for quiet_limit
    battery: dict
    signal: dict
    photos: dict  # state on_time/late/missing, missed in a row, received of due in 24/48/96 h and 30 days
    problem: str = ""  # one line on what is wrong, "" when nothing
    hint: str = ""  # what to check for it
    error: str | None = None  # the camera's own last error, or why the newest photo failed
    rank: int = 0  # for sorting: worst first
    days: list[dict] = field(default_factory=list)  # 30 days of {day, due, got}

    def state(self, group: str) -> str:
        return {"battery": self.battery, "signal": self.signal, "photos": self.photos}[group]["state"]


def camera(db: Session, trap: Trap, now: datetime | None = None, history: bool = False) -> Health:
    now = now or utcnow()
    since = now - timedelta(days=HISTORY_DAYS)
    caps = list(db.scalars(select(Capture).where(Capture.trap_id == trap.id, Capture.captured_at >= since - timedelta(days=1))
                           .order_by(Capture.captured_at)))
    newest = caps[-1] if caps else db.scalar(select(Capture).where(Capture.trap_id == trap.id).order_by(Capture.captured_at.desc()))
    last_check = db.scalar(select(Checkin).where(Checkin.trap_id == trap.id).order_by(Checkin.at.desc()))
    heard = [t for t in (trap.last_seen_at, last_check.at if last_check else None, newest.received_at if newest else None) if t]
    heard_at = max(heard) if heard else None
    photo_at = newest.captured_at if newest else None
    shots = [c.captured_at for c in caps]
    slots = schedule([c.captured_at for c in caps if c.captured_at >= now - timedelta(days=LEARN_DAYS)
                      and c.wake_reason != "requested"])
    silent = heard_at is None or now - heard_at > quiet_limit(slots)
    rs = readings(db, trap.id, since)
    h = Health(trap=trap, heard_at=heard_at, photo_at=photo_at, silent=silent,
               battery=battery(rs, silent), signal=signal(rs, silent, heard_at, now), photos={})

    start = max(since, trap.created_at or since, caps[0].captured_at - SLOT_WINDOW if caps else now)
    due = due_times(slots, start, now - SLOT_GRACE)
    hits = met(due, shots)
    after = [t for t in due if photo_at is None or t > photo_at + SLOT_WINDOW]
    missed = len(after) if slots else None
    windows = {}
    for hours in (24, 48, 96):
        sel = [ok for t, ok in zip(due, hits, strict=True) if t >= now - timedelta(hours=hours)]
        windows[hours] = {"due": len(sel), "got": sum(sel), "photos": sum(t >= now - timedelta(hours=hours) for t in shots)}
    share = sum(hits) / len(due) if due else None
    if photo_at is None or now - photo_at > MISSING_AFTER:
        state = "missing"
    elif missed is not None:
        state = "late" if missed >= LATE_AFTER else "on_time"
    else:  # no schedule yet: by how long ago the last photo was
        state = "late" if now - photo_at > timedelta(hours=get_settings().offline_after_h) else "on_time"
    h.photos = {"state": state, "missed": missed, "slots": slots, "windows": windows, "share": share,
                "due_30": len(due), "got_30": sum(hits), "per_day": len(slots)}
    if history:
        per: dict[date, list[bool]] = defaultdict(list)
        for t, ok in zip(due, hits, strict=True):
            per[local_date(t)].append(ok)
        today = local_date(now)
        h.days = [{"day": d, "due": len(per[d]), "got": sum(per[d])}
                  for d in (today - timedelta(days=i) for i in range(HISTORY_DAYS - 1, -1, -1))]

    err = (newest.meta or {}).get("device", {}).get("last_error") if newest else None
    if last_check and last_check.error and (newest is None or last_check.at > newest.captured_at):
        err = last_check.error
    failed = newest is not None and newest.status == "failed"
    h.error = err or (f"Newest photo couldn't be used: {newest.error or 'no reason saved'}" if failed and newest else None)
    _say_problem(h, now, failed)
    return h


def _say_problem(h: Health, now: datetime, failed: bool) -> None:
    """The one thing to tell someone about this camera, and what to check. Worst first."""
    p, b, s = h.photos, h.battery, h.signal
    since_photo = f"{ago(now - h.photo_at)} ago" if h.photo_at else "never"
    if h.heard_at is None:
        h.rank, h.problem = 0, "Not heard from yet"
        h.hint = "Check it is switched on, has been added to its hub, and is within Wi-Fi range of the hub."
    elif h.silent:
        h.rank, h.problem = 1, f"Not heard from in {ago(now - h.heard_at)}"
        if b["state"] == "dead":
            h.hint = f"The battery is probably flat: its last reading was {b['v']:.2f} V. Charge or swap it."
        elif s.get("dbm") is None and h.battery.get("v") is None:
            h.hint = "Check the hub is on, then the camera's power and battery."
        else:
            h.hint = "Check its hub is online first (it stops every camera behind it), then the camera's battery and power lead."
    elif p["state"] in ("late", "missing"):
        missed = (f"Missed its last {p['missed']} photos" if p.get("missed") else
                  f"No photo for {ago(now - h.photo_at)}" if h.photo_at else "No photo yet")
        # Awake: heard from since its last photo (a check-in through the hub), so power and signal are fine.
        awake = h.photo_at is None or h.heard_at > h.photo_at + timedelta(minutes=15)
        h.rank = 2
        if awake:
            h.problem = f"Awake but not sending photos: {missed[0].lower()}{missed[1:]}"
            h.hint = (f"It checked in {ago(now - h.heard_at)} ago, so it has power and signal. Check its error, that "
                      "nothing covers the lens, and ask it for a photo from its page.")
        else:
            h.problem = missed
            h.hint = (f"Nothing heard from it since its last photo, {since_photo}. Check its hub is online, then the "
                      "camera's battery and power lead. It shows as not heard from once it has been quiet for a day.")
    elif failed or h.error:
        h.rank, h.problem = 3, "Problem with its newest photo" if failed else "The camera reported a problem"
        h.hint = (h.error or "") + (". Open the photo to see what went wrong." if failed else "")
    elif b["state"] == "low":
        h.rank, h.problem, h.hint = 4, b["words"], b["hint"]
    elif s["state"] == "weak":
        h.rank, h.problem, h.hint = 5, f"Weak signal ({s['dbm']} dBm)", s["hint"]
    elif p.get("missed") == 1:
        h.rank, h.problem = 6, "Missed its last photo"
        h.hint = "One missed photo is usually a slow upload. Two in a row and it shows as missing photos."
    else:
        h.rank = 9


# ------------------------------------------------------------------ the fleet


def fleet(db: Session, cameras: list[Trap], hubs: list[Trap], now: datetime | None = None) -> dict[str, Any]:
    """Every camera's health, worst first, the tile counts and the hubs."""
    now = now or utcnow()
    rows = sorted((camera(db, t, now) for t in cameras), key=lambda h: (h.rank, h.trap.id))
    tiles = [{"group": g, "state": st, "words": w, "n": sum(h.state(g) == st for h in rows)} for g, st, w in TILES]
    hub_rows = [{"trap": hub, "health": hub_health(hub), "cameras": [h for h in rows if h.trap.hub_id == hub.id]} for hub in hubs]
    return {"rows": rows, "tiles": tiles, "hubs": hub_rows, "unknown": {
        g: sum(h.state(g) == "unknown" for h in rows) for g in ("battery", "signal")}}


def note_checkins(db: Session, hub: Trap, heard: list) -> int:
    """A hub's report of when each of its cameras last checked in, with the signal and battery it gave.
    Only the hub's own cameras; one row per camera every CHECKIN_EVERY at most. Returns how many were kept."""
    kept = 0
    now = utcnow()
    for w in heard[:200]:
        if not isinstance(w, dict):
            continue
        trap = db.get(Trap, str(w.get("trap_id", ""))[:32])
        if trap is None or trap.hub_id != hub.id or trap.retired_at is not None:
            continue
        try:
            at = datetime.fromisoformat(str(w["at"]))
        except (KeyError, ValueError):
            continue
        at = at.astimezone(UTC).replace(tzinfo=None) if at.tzinfo else at
        if at > now + timedelta(minutes=5) or at < now - timedelta(days=7):
            continue
        last = db.scalar(select(Checkin.at).where(Checkin.trap_id == trap.id).order_by(Checkin.at.desc()))
        if last is not None and at < last + CHECKIN_EVERY:
            continue
        rssi = w.get("rssi") if isinstance(w.get("rssi"), int) and -120 < w["rssi"] < 0 else None
        bv = w.get("battery_v") if isinstance(w.get("battery_v"), int | float) and 2 < w["battery_v"] < 6 else None
        err = w.get("error")
        db.add(Checkin(trap_id=trap.id, at=at, rssi=rssi, battery_v=bv, error=str(err)[:200] if err else None))
        if trap.last_seen_at is None or at > trap.last_seen_at:
            trap.last_seen_at = at
        kept += 1
    db.flush()
    return kept


# ------------------------------------------------------------------ how far to trust a count


def doubts(h: Health, windows: dict[Any, tuple[date, date]], now: datetime) -> dict[Any, str]:
    """Why a count over each window (first and last local day) may be wrong, for the windows where it may.
    Moths stay on the liner, so a missed photo loses no catches: they are counted on the next photo, only
    perhaps on a later day. What a missing photo does lose is everything since the last one, so a window
    reaching up to today from a camera that has stopped sending photos may be low."""
    out: dict[Any, str] = {}
    today = local_date(now)
    per = {r["day"]: r for r in h.days}
    stopped = h.photos.get("state") in ("late", "missing") or (h.silent and h.photo_at is not None)
    for key, (first, last) in windows.items():
        if stopped and last >= today and h.photo_at is not None:
            out[key] = (f"No photo for {ago(now - h.photo_at)}: moths caught since then aren't counted yet, "
                        "so this may be low.")
            continue
        if first < today - timedelta(days=HISTORY_DAYS - 1):
            continue  # older than the photo record kept here (the season): not judged
        rows = [r for d, r in per.items() if first <= d <= last]
        due, got = sum(r["due"] for r in rows), sum(r["got"] for r in rows)
        # A stray missed photo moves nothing much; under 90% received, or a whole day without, is worth a mark.
        if due and (got < MARK_SHARE * due or any(r["due"] and not r["got"] for r in rows)):
            out[key] = (f"From {got} of {due} photos due. Moths stay on the liner and are counted on the next "
                        "photo, so some may be counted a day late.")
    return out


def count_doubts(db: Session, traps: list[Trap], windows: dict[Any, tuple[date, date]],
                 now: datetime | None = None) -> dict[str, dict[str, Any]]:
    """doubts() for each trap that has any: {trap_id: {"windows": {window: why}, "note": the one to show
    under the table (a camera that stopped sending photos first)}}."""
    now = now or utcnow()
    out = {}
    for t in traps:
        d = doubts(camera(db, t, now, history=True), windows, now)
        if d:
            whys = list(d.values())
            out[t.id] = {"windows": d, "note": next((w for w in whys if w.startswith("No photo")), whys[0])}
    return out
