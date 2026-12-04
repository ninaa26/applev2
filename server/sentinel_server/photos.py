"""One liner photo as a person looks at it: its boxes, its caption and the photos either side of it.

Each box is one of:

- new: an insect first seen in this photo (thick box). Counted when it is seen again (`counted`).
- before: an insect counted in an earlier photo of the liner, found again in this one.
- missed: an insect counted earlier that the detector didn't find in this photo. Still counted: a moth on
  glue doesn't leave, so the box is drawn where it was last seen.

Insects a person marked "not an insect" aren't drawn.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from . import services
from .models import NOT_CATCHES, Capture, Detection, Track, Trap
from .pipeline.worker import GLARE_WARN
from .services import CARD_FULL_DETECTIONS


@dataclass
class Box:
    x1: float
    y1: float
    x2: float
    y2: float
    kind: str  # new | before | missed
    label: str  # species, or "unclassified"
    conf: float  # how sure the model is of the species (0 when a person set it)
    counted: bool  # in the catch counts (seen in two photos, an insect, not rejected)
    reviewed: bool  # a person labelled it
    n: int = 1  # insects it stands for
    track_id: int | None = None
    det_id: int | None = None

    @property
    def sure(self) -> str:
        """The species and how sure, for the box's tag: "CM 92%", or "CM ✓" when a person said so."""
        short = {"other_moth": "Other moth", "other_insect": "Insect", "debris": "Debris", "unclassified": "?"}
        name = short.get(self.label, self.label)
        if self.n > 1:
            name = f"{self.n}× {name}"
        if self.reviewed:
            return f"{name} ✓"
        return f"{name} {self.conf * 100:.0f}%" if self.conf else name


def photo_boxes(db: Session, cap: Capture) -> list[Box]:
    tracks = {t.id: t for t in db.scalars(select(Track).where(Track.card_id == cap.card_id))}
    out: list[Box] = []
    found = set()
    for d in cap.detections:
        t = tracks.get(d.track_id) if d.track_id else None
        if t is not None and t.review_status == "rejected":
            continue
        found.add(d.track_id)
        new = t is None or t.first_capture_id == cap.id
        out.append(_box(d, t, "new" if new else "before"))
    if cap.status == "processed":
        for t in tracks.values():
            if t.id not in found and t.status == "confirmed" and t.review_status != "rejected" \
                    and t.first_seen_at < cap.captured_at:
                out.append(_box(t, t, "missed"))
    return out


def _box(shape: Detection | Track, t: Track | None, kind: str) -> Box:
    return Box(shape.x1, shape.y1, shape.x2, shape.y2, kind, label=t.label if t else "unclassified",
               conf=0.0 if t is None or t.reviewed else t.species_conf,
               counted=t is not None and t.status == "confirmed" and t.label not in NOT_CATCHES,
               reviewed=t is not None and t.reviewed, n=t.n_insects if t else shape.n_insects,  # type: ignore[union-attr]
               track_id=t.id if t else None, det_id=shape.id if isinstance(shape, Detection) else None)


def species_counts(boxes: list[Box]) -> list[dict]:
    """Insects counted on the liner as of this photo, by species (the trap's pests first), with how many are
    new in this photo. A liner with both CM and OFM on it counts for both."""
    total: Counter = Counter()
    new: Counter = Counter()
    for b in boxes:
        if b.counted:
            total[b.label] += b.n
            if b.kind == "new":
                new[b.label] += b.n
    order = ["CM", "OFM", "OBLR", "other_moth", "unclassified"]
    return [{"label": k, "n": total[k], "new": new[k]}
            for k in sorted(total, key=lambda k: order.index(k) if k in order else len(order))]


def quality(cap: Capture) -> tuple[str, str]:
    """(ok | warn | wait, words) about whether the photo can be trusted."""
    if cap.status == "new":
        return "wait", "Waiting to be processed"
    if cap.status == "failed":
        why = (cap.error or "").removeprefix("photo not used: ")
        return "warn", f"Not used: {why}" if why else "Not used"
    glare = (cap.meta or {}).get("glare")
    if glare is not None and glare > GLARE_WARN:
        return "warn", f"Some glare ({glare * 100:.0f}% of the liner washed out)"
    return "ok", "Good"


def _before(cap: Capture):
    return or_(Capture.captured_at < cap.captured_at, and_(Capture.captured_at == cap.captured_at, Capture.id < cap.id))


def _after(cap: Capture):
    return or_(Capture.captured_at > cap.captured_at, and_(Capture.captured_at == cap.captured_at, Capture.id > cap.id))


def neighbours(db: Session, cap: Capture) -> dict:
    """Where the photo sits among the trap's photos: its number, how many there are, and the ones before and after."""
    same = Capture.trap_id == cap.trap_id
    prev = db.scalar(select(Capture).where(same, _before(cap))
                     .order_by(Capture.captured_at.desc(), Capture.id.desc()).limit(1))
    nxt = db.scalar(select(Capture).where(same, _after(cap)).order_by(Capture.captured_at, Capture.id).limit(1))
    n_before = db.scalar(select(func.count(Capture.id)).where(same, _before(cap))) or 0
    total = db.scalar(select(func.count(Capture.id)).where(same)) or 0
    return {"prev": prev, "next": nxt, "index": n_before + 1, "total": total}


def gap(earlier: datetime, later: datetime) -> str:
    """"3 days" or "5 h": the time between two photos, in words."""
    hours = (later - earlier).total_seconds() / 3600
    if hours < 1:
        return f"{max(1, round(hours * 60))} min"
    if hours < 20:
        return f"{round(hours)} h"
    days = round(hours / 24)
    return f"{days} day{'s' if days != 1 else ''}"


def caption(db: Session, cap: Capture, trap: Trap, boxes: list[Box]) -> dict:
    """What the caption under a photo says: its trap, count, how full, quality and time since the photo before."""
    around = neighbours(db, cap)
    n_things = sum(1 for b in boxes if b.kind != "missed")
    lure = next((s for s in species_counts(boxes) if s["label"] == trap.lure), {"n": 0, "new": 0})
    return {
        **around, "quality": quality(cap), "species": species_counts(boxes), "lure": lure,
        "full": {"n": n_things, "limit": CARD_FULL_DETECTIONS, "share": min(1.0, n_things / CARD_FULL_DETECTIONS)},
        "since": gap(around["prev"].captured_at, cap.captured_at) if around["prev"] else None,
        "kinds": Counter(b.kind for b in boxes),
    }


def problem(cap: Capture) -> str | None:
    """Why a person should look at this photo, or None: it wasn't used, it has glare, or the camera reported an
    error with it."""
    state, words = quality(cap)
    if state == "warn":
        return words
    err = ((cap.meta or {}).get("device") or {}).get("last_error")
    return f"The camera reported: {err}" if err else None


def waiting(db: Session, trap_id: str, caps: list[Capture]) -> dict[int, int]:
    """Insects waiting for a person to look at them, per photo they are in (photos with none left out)."""
    pending = [t.id for t in services.pending_reviews(db, trap_id)]
    if not pending or not caps:
        return {}
    out: Counter = Counter()
    for cap_id, _ in db.execute(select(Detection.capture_id, Detection.track_id).distinct().where(
            Detection.capture_id.in_([c.id for c in caps]), Detection.track_id.in_(pending))):
        out[cap_id] += 1
    return dict(out)


def thumb_counts(db: Session, trap: Trap, caps: list[Capture]) -> dict[int, tuple[int, int]]:
    """For each photo: moths of the trap's lure species new in it, and on its liner as of it, after every
    correction (the counts the rest of the site uses)."""
    tracks = [t for t in services.counted_tracks(db, trap.id) if t.label == trap.lure]
    out = {}
    for c in caps:
        new = sum(t.n_insects for t in tracks if t.first_capture_id == c.id)
        on = sum(t.n_insects for t in tracks if t.card_id == c.card_id and t.first_seen_at <= c.captured_at)
        out[c.id] = (new, on)
    return out
