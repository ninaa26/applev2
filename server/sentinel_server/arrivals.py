"""When moths arrived (stage 14a): what only a camera can tell. Each counted moth came between the photo before the
one it first shows in and that photo, so the season's catch can be read by time of day, the first moth of the
season by its night, and a "moth" that came in broad daylight flagged as likely something else.

Why daylight is suspect:
- codling moth mates and lays eggs in about four hours beginning around dusk, and males barely fly below 60 °F
  then (Michigan State University Extension, "Weather can be your ally in managing codling moth");
- oriental fruit moth is active in the field in the 2 to 3 hours before sunset (Baker and Cardé 1979,
  https://ento.psu.edu/files/16bakercarde1979.pdf, summing up earlier field reports).
So an arrival is "by day" only when the whole gap between the two photos falls after sunrise and more than three
hours before sunset. Context only: it never changes a count.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import dusk, sun, weather
from .models import Capture, Track, Trap
from .services import counted_tracks
from .settings import get_settings

BEFORE_SUNSET = timedelta(hours=3)  # OFM flies up to 3 hours before sunset (Baker and Cardé 1979)
DUSK_FLIERS = ("CM", "OFM")


def _local(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC).astimezone(ZoneInfo(get_settings().timezone)).replace(tzinfo=None)


@dataclass
class Arrival:
    track: Track
    after: datetime | None  # the photo before (local); None when it is the liner's first photo
    seen: datetime  # the photo it first shows in (local)
    by_day: bool

    @property
    def when(self) -> str:
        """'the night of Jun 3 to 4', 'Jun 3, 4 PM to 7:30 PM', or 'by the first photo, Jun 3 7 AM'."""
        if self.after is None:
            return f"by the liner's first photo, {self.seen:%b %-d} {_clock(self.seen)}"
        if self.after.date() != self.seen.date():
            if self.seen - self.after > timedelta(hours=36):
                return f"between {self.after:%b %-d} {_clock(self.after)} and {self.seen:%b %-d} {_clock(self.seen)}"
            end = f"{self.seen:%-d}" if self.seen.month == self.after.month else f"{self.seen:%b %-d}"
            return f"the night of {self.after:%b %-d} to {end}"
        return f"{self.seen:%b %-d}, {_clock(self.after)} to {_clock(self.seen)}"

    @property
    def slot(self) -> str:
        """The time of day of the gap, for adding up a season: '10 PM to 7 AM'."""
        return f"{_clock(self.after)} to {_clock(self.seen)}" if self.after else f"before {_clock(self.seen)}"


def _clock(dt: datetime) -> str:
    """The photo's slot, to the quarter hour: cameras wake a minute or so after the time on the schedule."""
    dt = (dt + timedelta(minutes=7, seconds=30)).replace(second=0, microsecond=0)
    dt -= timedelta(minutes=dt.minute % 15)
    return dt.strftime("%-I %p") if dt.minute == 0 else dt.strftime("%-I:%M %p")


def by_day(after_utc: datetime, seen_utc: datetime, where: tuple[float, float] | None) -> bool:
    """The whole gap is after sunrise and more than three hours before sunset, on one day."""
    if where is None or _local(after_utc).date() != _local(seen_utc).date():
        return False
    t = sun.times(_local(seen_utc).date(), *where)
    return t is not None and after_utc >= t[0] and seen_utc <= t[1] - BEFORE_SUNSET


def season(db: Session, trap: Trap, year: int) -> list[Arrival]:
    """The trap's counted moths of its lure species that first showed in the year, oldest first."""
    tracks = [t for t in counted_tracks(db, trap.id) if t.label == trap.lure and _local(t.first_seen_at).year == year]
    if not tracks:
        return []
    shots = sorted(db.scalars(select(Capture.captured_at).where(Capture.trap_id == trap.id)))
    firsts = {c.id: c for c in db.scalars(select(Capture).where(Capture.id.in_({t.first_capture_id for t in tracks})))}
    where = weather.location(db, trap)
    out = []
    for t in tracks:
        cap = firsts.get(t.first_capture_id)
        seen = cap.captured_at if cap else t.first_seen_at
        before = [s for s in shots if s < seen]
        card_start = before[-1] if before else None
        after = card_start if cap is None or _same_card(db, cap, card_start) else None
        out.append(Arrival(t, _local(after) if after else None, _local(seen),
                           trap.lure in DUSK_FLIERS and after is not None and by_day(after, seen, where)))
    out.sort(key=lambda a: a.seen)
    return out


def _same_card(db: Session, cap: Capture, at: datetime | None) -> bool:
    """The photo before was of the same liner (a moth on a fresh liner came some time before its first photo)."""
    if at is None:
        return False
    prev = db.scalar(select(Capture.card_id).where(Capture.trap_id == cap.trap_id, Capture.captured_at == at).limit(1))
    return prev == cap.card_id


@dataclass
class Night:
    day: date
    dusk_f: float | None  # the temperature at sunset
    moths: int  # that came in the photos from that evening to the next noon


@dataclass
class Summary:
    first: Arrival | None
    slots: list[tuple[str, int, bool]]  # gap, moths, by day
    total: int
    daytime: int
    nights: list[Night]  # the last NIGHTS, oldest first
    cold: int  # of those, dusks under dusk.CM_FLIGHT_F


NIGHTS = 14


def nights(db: Session, trap: Trap, got: list[Arrival], today: date) -> list[Night]:
    first = today - timedelta(days=NIGHTS)
    temps = dusk.for_trap(db, trap, first, today - timedelta(days=1))
    per: Counter[date] = Counter()
    for a in got:
        per[(a.seen - timedelta(hours=12)).date()] += a.track.n_insects  # 7 PM to next noon: that evening's
    return [Night(d, temps.get(d), per[d]) for d in (first + timedelta(days=i) for i in range(NIGHTS))]


def summary(db: Session, trap: Trap, year: int | None = None, today: date | None = None) -> Summary:
    today = today or _local(datetime.now(UTC).replace(tzinfo=None)).date()
    year = year or today.year
    got = season(db, trap, year)
    counts: Counter[tuple[str, bool]] = Counter()
    order: dict[str, datetime] = {}
    for a in got:
        counts[(a.slot, a.by_day)] += a.track.n_insects
        order.setdefault(a.slot, a.seen.replace(year=2000, month=1, day=1))
    slots = sorted(((s, n, d) for (s, d), n in counts.items()), key=lambda x: (order[x[0]], x[2]))
    recent = nights(db, trap, got, today) if year == today.year else []
    return Summary(got[0] if got else None, slots, sum(a.track.n_insects for a in got),
                   sum(a.track.n_insects for a in got if a.by_day), recent,
                   sum(1 for n in recent if n.dusk_f is not None and n.dusk_f < dusk.CM_FLIGHT_F))
