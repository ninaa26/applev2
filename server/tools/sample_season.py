"""Add a sample farm that shows a whole season, made from real weekly card photos, to a server's data folder.

    SENTINEL_DATA_DIR=data .venv/bin/python tools/sample_season.py BOXES.csv PHOTOS_DIR [--farm NAME]

What it is made from: the Cornell AgriTech (Geneva, NY) 2026 weekly trap cards in
ml/data/real_liners/cornell_field_cards (geneva_2026.csv: one photo per trap per week, Apr 17 to Oct 1), and BOXES.csv,
the insects our YOLO detector and v1 species classifier found on each one (photo, date, lure, width, height,
x1, y1, x2, y2, conf, label, label_conf; made with the same models as ml/prelabel_liners.py, nothing checked by
a person). PHOTOS_DIR holds those photos, at any size.

What it makes, on a new farm that is not public:
- three camera traps (CM, OFM, OBLR) placed at Geneva, so the worker fetches that place's real 2026 weather
  and NEWA station data, and the degree days, biofix and stages are worked out as for any trap;
- one liner per weekly card, put in the day the card before it came out, with a photo every morning. The last
  photo of each liner is the real card; on the ones before it the insects that hadn't arrived yet are painted
  out (OpenCV inpainting), each insect arriving on a random morning of its week. Each photo is cropped to the
  card, as the trap's camera would see it;
- the species: a moth on a pheromone trap is counted as that trap's pest (the lure draws almost only its own
  species, and the classifier was trained on camera crops, not phone photos of cards); everything else keeps
  the classifier's label;
- every insect checked by a person, as after a season, except up to three uncertain ones per trap left on the
  Review page; lures changed every eight weeks, and three sample spray notes.

The real photos and weather make it look like a season; the arrival days, lures and sprays are invented, and
the spray notes say "sample". Nothing is ever sent to the traps it makes: their keys are random and thrown away.
It refuses to run if the farm already exists.
"""

from __future__ import annotations

import argparse
import csv
import random
import secrets
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import cv2
import numpy as np
from sqlalchemy import select

from sentinel_server import services
from sentinel_server.db import init_db, session_scope
from sentinel_server.models import Block, Capture, Card, Detection, Event, Farm, Lure, Spray, Track, Trap
from sentinel_server.settings import get_settings

MODEL = "sample-season"
LONG_SIDE = 1600  # about what the trap camera sends
MOTHS = {"CM", "OFM", "OBLR", "other_moth"}
PHOTO_HOUR = 6  # each morning, after the night's flight
GENEVA = (42.8770, -77.0305)  # Cornell AgriTech's orchards, Geneva NY

# id, name, block, pest, offset from the orchard's middle (degrees)
TRAPS = [("CU1", "Codling moth, west row", "Block 1", "CM", (0.0006, -0.0010)),
         ("CU2", "Oriental fruit moth, peach edge", "Block 2", "OFM", (-0.0008, 0.0007)),
         ("CU3", "Leafroller, hedgerow", "Block 1", "OBLR", (0.0011, 0.0004))]
BLOCKS = [("Block 1", "Honeycrisp", 4.5), ("Block 2", "Gala, next to peaches", 3.0)]
# block, date, product, pest, days it lasts
SPRAYS = [("Block 1", date(2026, 6, 9), "Altacor", "CM", 14), ("Block 1", date(2026, 7, 29), "Delegate", "CM", 10),
          ("Block 2", date(2026, 7, 14), "Assail", "OFM", 10)]


def checked(insect: dict, last_card: bool, left: dict) -> dict:
    """The season is over, so its insects have been checked; up to three per trap that the model was unsure of,
    on its last liner, still wait on the Review page."""
    if last_card and insect["conf"] < 0.5 and left["n"] < 3:
        left["n"] += 1
        return {"review_status": "review"}
    return {"review_status": "confirmed", "reviewed_label": insect["species"]}


def utc(day: date, hour: int, tz: ZoneInfo) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=tz).astimezone(UTC).replace(tzinfo=None)


def load(path: Path) -> np.ndarray:
    from PIL import Image, ImageOps

    with Image.open(path) as im:
        rgb = np.asarray(ImageOps.exif_transpose(im).convert("RGB"))
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def card_box(img: np.ndarray) -> tuple[int, int, int, int] | None:
    """The white card's bounding box (x1, y1, x2, y2) in a phone photo, a little wider; None if none stands out.
    (The server's own card_outline looks for the trap's coloured walls, which these photos don't have.)"""
    f = min(1.0, 800 / max(img.shape[:2]))
    g = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY), (9, 9), 0)
    _, m = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    n, _, stats, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        return None
    k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    x, y, w, h, area = stats[k]
    if area < 0.15 * m.size or area > 0.97 * m.size:
        return None
    pad = 0.02 * max(w, h)
    H, W = img.shape[:2]
    return (max(0, int((x - pad) / f)), max(0, int((y - pad) / f)), min(W, int((x + w + pad) / f)), min(H, int((y + h + pad) / f)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("boxes", type=Path)
    ap.add_argument("photos", type=Path)
    ap.add_argument("--farm", default="Cornell orchard, 2026 season (sample)")
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args(argv)
    rnd = random.Random(args.seed)
    settings = get_settings()
    tz = ZoneInfo(settings.timezone)
    cards: dict[str, dict[date, dict]] = defaultdict(dict)  # pest -> card date -> {photo, size, boxes}
    with open(args.boxes, newline="") as f:
        for r in csv.DictReader(f):
            c = cards[r["lure"]].setdefault(date.fromisoformat(r["date"]), {
                "photo": r["photo"], "size": (int(r["width"]), int(r["height"])), "boxes": []})
            if r["x1"]:
                c["boxes"].append((*(float(r[k]) for k in ("x1", "y1", "x2", "y2")), r["label"], float(r["label_conf"])))
    init_db()
    with session_scope() as db:
        if db.scalar(select(Farm).where(Farm.name == args.farm)):
            raise SystemExit(f"{args.farm!r} is already there")
        farm = Farm(name=args.farm, public=False)
        db.add(farm)
        db.flush()
        blocks = {name: Block(farm_id=farm.id, name=name, cultivar=cv, acres=acres) for name, cv, acres in BLOCKS}
        db.add_all(blocks.values())
        hub = Trap(id="CUH", name="Packing shed hub", kind="hub", lure="CM", farm_id=farm.id,
                   api_key_hash=services.hash_key(secrets.token_urlsafe(24)), lat=GENEVA[0], lon=GENEVA[1])
        db.add(hub)
        db.flush()
        photos = 0
        for tid, name, block, pest, (dlat, dlon) in TRAPS:
            weeks = sorted(cards[pest])
            start = weeks[0] - timedelta(days=7)
            trap = Trap(id=tid, name=name, block_id=blocks[block].id, lure=pest, kind="esp32", hub_id=hub.id,
                        farm_id=farm.id, lat=GENEVA[0] + dlat, lon=GENEVA[1] + dlon, firmware_version="0.3.3",
                        api_key_hash=services.hash_key(secrets.token_urlsafe(24)), created_at=utc(start, 9, tz))
            db.add(trap)
            db.flush()
            for put_in in range(0, (weeks[-1] - start).days, 56):
                d = start + timedelta(days=put_in)
                db.add(Lure(trap_id=tid, species=pest, kind="L2", put_in_on=d,  # the last comes out with the trap
                            taken_out_on=min(d + timedelta(days=56), weeks[-1])))
            db.flush()
            installed = start
            unsure = {"n": 0}  # insects left for the Review page on this trap
            for out_on in weeks:
                c = cards[pest][out_on]
                card = Card(trap_id=tid, installed_at=utc(installed, 10, tz), removed_at=utc(out_on, 10, tz), lure=pest)
                db.add(card)
                db.flush()
                db.add(Event(trap_id=tid, farm_id=farm.id, kind="new_card", payload={"note": ""}, at=card.installed_at))
                img = load(args.photos / c["photo"])
                fx = img.shape[1] / c["size"][0]  # boxes were measured on the full-size photo
                ox, oy = 0, 0
                if crop := card_box(img):  # just the card, as the trap's camera sees it
                    ox, oy = crop[0], crop[1]
                    img = img[crop[1]:crop[3], crop[0]:crop[2]]
                s = min(1.0, LONG_SIDE / max(img.shape[:2]))
                img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else img
                h, w = img.shape[:2]
                days = [installed + timedelta(days=i) for i in range(1, (out_on - installed).days + 1)]
                insects = []
                for x1, y1, x2, y2, label, conf in c["boxes"]:
                    box = tuple(((v * fx) - o) * s for v, o in ((x1, ox), (y1, oy), (x2, ox), (y2, oy)))
                    if not (0 <= (box[0] + box[2]) / 2 < w and 0 <= (box[1] + box[3]) / 2 < h):
                        continue  # off the card
                    species = pest if label in MOTHS else label
                    insects.append({"box": box, "species": species, "conf": conf, "arrives": rnd.choice(days)})
                last_card = out_on == weeks[-1]
                caps = []
                for day in days:
                    at = utc(day, PHOTO_HOUR, tz) + timedelta(seconds=rnd.randint(20, 200))
                    rel = Path(tid) / f"{at:%Y/%m/%d}" / f"{at:%Y%m%dT%H%M%SZ}_{tid}.jpg"
                    later = [i for i in insects if i["arrives"] > day]
                    frame = img
                    if later:
                        mask = np.zeros((h, w), np.uint8)
                        for i in later:
                            x1, y1, x2, y2 = i["box"]
                            pad = 0.25 * max(x2 - x1, y2 - y1)
                            cv2.rectangle(mask, (int(x1 - pad), int(y1 - pad)), (int(x2 + pad), int(y2 + pad)), 255, -1)
                        frame = cv2.inpaint(img, mask, 7, cv2.INPAINT_TELEA)
                    dest = settings.media_dir / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    cv2.imwrite(str(dest), frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
                    cap = Capture(trap_id=tid, card_id=card.id, uid=rel.stem, captured_at=at, received_at=at + timedelta(minutes=1),
                                  image_path=str(rel), width=w, height=h, wake_reason="scheduled",
                                  battery_v=round(rnd.uniform(3.9, 4.1), 2), status="processed",
                                  processed_at=at + timedelta(minutes=2), model_version=MODEL,
                                  meta={"device": {"last_error": None, "rssi": rnd.randint(-70, -58), "sw_version": "0.3.3"}})
                    db.add(cap)
                    caps.append((day, cap))
                    photos += 1
                db.flush()
                for i in insects:
                    seen = [cap for day, cap in caps if day >= i["arrives"]]
                    x1, y1, x2, y2 = i["box"]
                    track = Track(card_id=card.id, first_seen_at=seen[0].captured_at, last_seen_at=seen[-1].captured_at,
                                  first_capture_id=seen[0].id, n_seen=len(seen), status="confirmed",
                                  confirmed_at=seen[0].captured_at, x1=x1, y1=y1, x2=x2, y2=y2,
                                  prob_sum={i["species"]: i["conf"]}, n_classified=1, species=i["species"],
                                  species_conf=i["conf"], **checked(i, last_card, unsure))
                    db.add(track)
                    db.flush()
                    for cap in seen:
                        db.add(Detection(capture_id=cap.id, track_id=track.id, x1=x1, y1=y1, x2=x2, y2=y2,
                                         det_conf=0.9, probs={i["species"]: i["conf"]}, model_version=MODEL))
                installed = out_on
            trap.last_seen_at = caps[-1][1].received_at
            print(f"{tid} ({pest}): {len(weeks)} liners, {start} to {weeks[-1]}")
        hub.last_seen_at = max(t.last_seen_at for t in db.scalars(select(Trap).where(Trap.farm_id == farm.id)) if t.last_seen_at)
        for block, on, product, pest, lasts in SPRAYS:
            db.add(Spray(farm_id=farm.id, block_id=blocks[block].id, on=on, product=product, pest=pest, lasts_days=lasts,
                         note="sample"))
    print(f"{args.farm}: {photos} photos written to {settings.media_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
