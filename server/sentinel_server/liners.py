"""A trap's liners (stage 12b): every sticky liner it has had, each with its dates, what it caught and its last
photo, and a time-lapse of one liner filling: the last good photo of each day, with the count as of it.

Each liner is counted against the lure that was in with it (Card.lure), so a trap whose lure changed still
reads its old liners right.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Capture, Card, Trap
from .services import counted_tracks, local_date


@dataclass
class Liner:
    card: Card
    number: int  # 1 for the trap's first liner
    lure: str
    start: datetime
    end: datetime | None  # None: still in the trap
    pest: int  # moths of its lure's species
    all_moths: int  # moths of every kind counted on it
    photos: int
    last: Capture | None

    @property
    def days(self) -> int | None:
        return (local_date(self.end) - local_date(self.start)).days if self.end else None


@dataclass
class Frame:
    capture: Capture
    day: date
    pest: int  # on the liner as of this photo
    all_moths: int


def _good(db: Session, card: Card) -> list[Capture]:
    return list(db.scalars(select(Capture).where(Capture.card_id == card.id, Capture.status == "processed",
                                                 Capture.ignored_at.is_(None)).order_by(Capture.captured_at)))


def history(db: Session, trap: Trap) -> list[Liner]:
    """The trap's liners, newest first."""
    cards = sorted(trap.cards, key=lambda c: c.installed_at)
    tracks = counted_tracks(db, trap.id)
    out = []
    for i, card in enumerate(cards):
        lure = card.lure or trap.lure
        mine = [t for t in tracks if t.card_id == card.id]
        caps = _good(db, card)
        # A liner is out when it was taken out, or when the next went in if nobody said.
        end = card.removed_at or (cards[i + 1].installed_at if i + 1 < len(cards) else None)
        out.append(Liner(card, i + 1, lure, card.installed_at, end, sum(t.n_insects for t in mine if t.label == lure),
                         sum(t.n_insects for t in mine), len(caps), caps[-1] if caps else None))
    return out[::-1]


def frames(db: Session, trap: Trap, card: Card) -> list[Frame]:
    """The last good photo of each day the liner was in, with what was on it by then."""
    lure = card.lure or trap.lure
    tracks = [t for t in counted_tracks(db, trap.id) if t.card_id == card.id]
    by_day: dict[date, Capture] = {}
    for c in _good(db, card):
        by_day[local_date(c.captured_at)] = c  # oldest first, so the day's last photo wins
    out = []
    for day, c in sorted(by_day.items()):
        seen = [t for t in tracks if t.first_seen_at <= c.captured_at]
        out.append(Frame(c, day, sum(t.n_insects for t in seen if t.label == lure), sum(t.n_insects for t in seen)))
    return out
