"""A person's corrections to a photo's boxes, saved from the box editor.

Boxes stand for insects followed across the liner's photos (tracks), so a correction made once holds on every
photo of the liner: a box removed is an insect marked "not an insect", a box relabelled changes the insect's
species, and a box added is a new insect, counted from this photo on. Moving or resizing a box changes only
where it is drawn. Every change is a Correction with who made it; labels and removals are also Reviews, the
training data.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import PESTS, SPECIES, Capture, Card, Correction, Detection, Review, Track, utcnow

PERSON = "person"  # Detection.model_version of a box a person drew
MAX_EDITS = 500
MAX_INSECTS = 50


def _rect(raw: Any, cap: Capture) -> tuple[float, float, float, float]:
    """A box as [x1, y1, x2, y2] in the photo's pixels, put in order and kept on the photo."""
    try:
        x1, y1, x2, y2 = (float(v) for v in raw)
    except (TypeError, ValueError) as e:
        raise ValueError("A box is four numbers.") from e
    w, h = cap.width or 0, cap.height or 0
    x1, x2 = sorted((min(max(x1, 0), w), min(max(x2, 0), w)))
    y1, y2 = sorted((min(max(y1, 0), h), min(max(y2, 0), h)))
    if x2 - x1 < 2 or y2 - y1 < 2:
        raise ValueError("A box must be at least 2 pixels across.")
    return round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)


def _box(obj: Track | Detection) -> dict:
    return {"box": [obj.x1, obj.y1, obj.x2, obj.y2]}


def _label(raw: Any) -> str:
    if raw not in SPECIES:
        raise ValueError(f"unknown label {raw!r}")
    return str(raw)


def _count(raw: Any) -> int:
    try:
        return max(1, min(MAX_INSECTS, int(raw)))
    except (TypeError, ValueError) as e:
        raise ValueError("The number of insects in a box is a whole number.") from e


def apply_edits(db: Session, cap: Capture, edits: list[dict], reviewer: str = "") -> int:
    """Apply the editor's changes to this photo, in order, and return how many there were. Each is a dict:

    {"op": "add", "box": [x1, y1, x2, y2], "label": "CM", "n": 1}
    {"op": "move", "det": id} or {"op": "move", "track": id}, with "box"
    {"op": "label", "track": id, "label": "OFM", "n": 2}
    {"op": "delete", "track": id} (or "det" for a box that follows no insect)

    A box must be on this photo, or (for "track") an insect on its liner. Nothing is saved if one is wrong."""
    if cap.status != "processed" or not cap.width:
        raise ValueError("Only a photo that has been processed has boxes to fix.")
    if len(edits) > MAX_EDITS:
        raise ValueError(f"At most {MAX_EDITS} changes at a time.")
    dets = {d.id: d for d in cap.detections}
    tracks = {t.id: t for t in db.scalars(select(Track).where(Track.card_id == cap.card_id))}

    def track_of(e: dict) -> Track:
        t = tracks.get(e.get("track")) if e.get("track") is not None else None  # type: ignore[arg-type]
        if t is None:
            raise ValueError("That box isn't on this photo's liner.")
        return t

    def det_of(e: dict) -> Detection:
        d = dets.get(e.get("det")) if e.get("det") is not None else None  # type: ignore[arg-type]
        if d is None:
            raise ValueError("That box isn't on this photo.")
        return d

    for e in edits:
        op = e.get("op") if isinstance(e, dict) else None
        if op == "add":
            label, n = _label(e.get("label")), _count(e.get("n", 1))
            x1, y1, x2, y2 = _rect(e.get("box"), cap)
            t = Track(card_id=cap.card_id, first_seen_at=cap.captured_at, last_seen_at=cap.captured_at,
                      first_capture_id=cap.id, x1=x1, y1=y1, x2=x2, y2=y2, status="confirmed",
                      confirmed_at=cap.captured_at, species=label, species_conf=0.0, reviewed_label=label,
                      review_status="confirmed", n_insects=n, prob_sum={})
            db.add(t)
            db.flush()
            d = Detection(capture_id=cap.id, track_id=t.id, x1=x1, y1=y1, x2=x2, y2=y2, det_conf=1.0,
                          n_insects=n, probs={}, model_version=PERSON)
            db.add(d)
            db.flush()
            tracks[t.id], dets[d.id] = t, d
            db.add(Review(track_id=t.id, label=label, reviewer=reviewer))
            db.add(Correction(capture_id=cap.id, track_id=t.id, action="add",
                              after={"box": [x1, y1, x2, y2], "label": label, "n": n}))
        elif op == "move":
            rect = _rect(e.get("box"), cap)
            target: Track | Detection = det_of(e) if e.get("det") is not None else track_of(e)
            before = _box(target)
            target.x1, target.y1, target.x2, target.y2 = rect
            insect = target if isinstance(target, Track) else tracks.get(target.track_id) if target.track_id else None
            if isinstance(target, Detection) and insect is not None and insect.last_seen_at <= cap.captured_at:
                insect.x1, insect.y1, insect.x2, insect.y2 = rect  # its newest photo: the next is matched against this
            db.add(Correction(capture_id=cap.id, track_id=insect.id if insect else None, action="move", before=before,
                              after={"box": list(rect)}))
        elif op == "label":
            t = track_of(e)
            label = _label(e.get("label"))
            before = {"label": t.label, "n": t.n_insects}
            t.reviewed_label, t.review_status = label, "confirmed"
            if e.get("n") is not None:
                t.n_insects = _count(e["n"])
            db.add(Review(track_id=t.id, label=label, reviewer=reviewer))
            db.add(Correction(capture_id=cap.id, track_id=t.id, action="label", before=before,
                              after={"label": label, "n": t.n_insects}))
        elif op == "delete":
            if e.get("track") is not None:
                t = track_of(e)
                t.review_status = "rejected"
                db.add(Review(track_id=t.id, label="reject", reviewer=reviewer))
                db.add(Correction(capture_id=cap.id, track_id=t.id, action="delete",
                                  before={**_box(t), "label": t.label}))
            else:
                d = det_of(e)
                db.add(Correction(capture_id=cap.id, action="delete", before=_box(d)))
                del dets[d.id]
                db.delete(d)
        else:
            raise ValueError(f"unknown change {op!r}")
    db.flush()
    return len(edits)


def last_fixes(db: Session, trap_ids: list[str], since: datetime | None = None) -> dict[str, tuple[int, datetime]]:
    """Who last corrected each trap's counts and when (since `since`): a box fixed on a photo or an insect
    labelled on the Review page. Only changes a logged-in person made."""
    fixes = (select(Capture.trap_id, Correction.user_id, Correction.created_at)
             .join(Capture, Correction.capture_id == Capture.id)
             .where(Capture.trap_id.in_(trap_ids), Correction.user_id.is_not(None)))
    labels = (select(Card.trap_id, Review.user_id, Review.created_at)
              .join(Track, Review.track_id == Track.id).join(Card, Track.card_id == Card.id)
              .where(Card.trap_id.in_(trap_ids), Review.user_id.is_not(None)))
    if since is not None:
        fixes, labels = fixes.where(Correction.created_at >= since), labels.where(Review.created_at >= since)
    out: dict[str, tuple[int, datetime]] = {}
    for trap_id, user_id, at in [*db.execute(fixes), *db.execute(labels)]:
        if trap_id not in out or at > out[trap_id][1]:
            out[trap_id] = (user_id, at)
    return out


def photo_fixes(db: Session, cap: Capture) -> list[Correction]:
    return list(db.scalars(select(Correction).where(Correction.capture_id == cap.id).order_by(Correction.created_at)))



def set_count(db: Session, cap: Capture, typed: dict[str, int | None], from_boxes: dict[str, int]) -> None:
    """A count typed in for this photo: how many of each pest are new in it (since the photo before). A number
    that matches the boxes, or none, leaves that pest to the boxes. `from_boxes`: what the boxes say."""
    if cap.status != "processed":
        raise ValueError("Only a photo that has been processed has a count to fix.")
    fix = {}
    for sp, n in typed.items():
        if sp not in PESTS:
            raise ValueError(f"unknown pest {sp!r}")
        if n is None:
            continue
        if not 0 <= n <= 500:
            raise ValueError("A count is a whole number from 0 to 500.")
        if n != from_boxes.get(sp, 0):
            fix[sp] = n
    if (cap.count_fix or {}) == fix:
        return
    db.add(Correction(capture_id=cap.id, action="count", before=cap.count_fix or {}, after=fix))
    cap.count_fix = fix or None


def set_ignored(db: Session, cap: Capture, ignored: bool) -> None:
    """Leave the photo out of every count (a junk photo), or bring it back."""
    if (cap.ignored_at is not None) == ignored:
        return
    cap.ignored_at = utcnow() if ignored else None
    db.add(Correction(capture_id=cap.id, action="ignore" if ignored else "unignore"))


def mark_fixed(db: Session, cap: Capture) -> None:
    """The photo's problem (blurred, dark, glare, a camera error) has been dealt with."""
    if cap.fixed_at is None:
        cap.fixed_at = utcnow()
        db.add(Correction(capture_id=cap.id, action="fixed"))


def check_all(db: Session, cap: Capture, reviewer: str = "") -> int:
    """A person looked over every box on the photo and agrees with it: each insect on it the model labelled and
    nobody has checked is confirmed as labelled (a Review each). Insects the model couldn't name are left for the
    Review page. Returns how many were confirmed."""
    if cap.status != "processed":
        raise ValueError("Only a photo that has been processed has boxes to check.")
    ids = {d.track_id for d in cap.detections if d.track_id}
    n = 0
    for t in db.scalars(select(Track).where(Track.id.in_(ids))):
        if t.reviewed or t.species == "unclassified":
            continue
        t.reviewed_label, t.review_status = t.species, "confirmed"
        db.add(Review(track_id=t.id, label=t.species, reviewer=reviewer))
        n += 1
    cap.checked_at = utcnow()
    db.add(Correction(capture_id=cap.id, action="checked", after={"n": n}))
    return n
