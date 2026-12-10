"""Add a sample farm that shows a whole season, made from real trap card photos, to a server's data folder.

    SENTINEL_DATA_DIR=data .venv/bin/python tools/sample_season.py WEEKLY.csv PHOTOS_DIR \\
        [--extra EXTRA.csv] [--owner farmer1] [--until 2026-07-22] [--replace]

What it is made from, all in ml/data/real_liners/cornell_field_cards:
- WEEKLY.csv: the Cornell AgriTech (Geneva, NY) 2026 weekly cards (geneva_2026.csv: one photo per trap per week,
  Apr 17 to Oct 1) with the insects our YOLO detector and v1 species classifier found on each (photo, date, lure,
  width, height, x1, y1, x2, y2, conf, label, label_conf; the same models as ml/prelabel_liners.py, nothing
  checked by a person);
- EXTRA.csv, optional: the same for the undated 2026 cards from the team Drive (drive_2026.csv), which become a
  second trap for each pest. Each is given a stretch of the season, the busiest card the stretch when the first
  trap caught most;
- PHOTOS_DIR holds the photos, at any size.

What it makes, on a new farm that is not public:
- three blocks with their outlines on the map, a hub and a camera trap per pest per card set (CM, OFM, OBLR),
  placed at Geneva, so the server fetches that place's real 2026 weather and NEWA data (this script does it once
  itself) and works out degree days, biofix and stages as for any trap;
- a liner per card, put in the day the one before it came out, with a photo every morning. The last photo of
  each liner is the real card; on the ones before it the insects that hadn't arrived yet are painted out (OpenCV
  inpainting), each arriving on a random morning. Each photo is cropped to the card, as the trap's camera sees it;
- the species: a moth on a pheromone trap is counted as that trap's pest (the lure draws almost only its own
  species, and the classifier was trained on camera crops, not phone photos of cards); everything else keeps the
  classifier's label. Insects are checked by a person a day or so after they arrive, except up to three uncertain
  new ones per trap left on the Review page;
- the people: --owner (an existing account) as owner, and a made-up scout and consultant with random passwords
  nobody is told, who change liners and lures, check insects and record bloom, fruit checks and harvest damage;
- lures changed every eight weeks, six spray notes (marked "sample"), check-ins for the last days, and the
  season's alerts, made by the server's own rules (alerts.for_trap) a week at a time.

--until stops the season on that day as if it were still going (the last liner still in, the newest insects
waiting for review, the next week's weather as the forecast): run it, and the server, under tools/as_of.py
with the same day, on a copy of the data, to show a day in the middle of the season. --replace first deletes a
farm of this name that this script made (every trap's id starts with CU), keeping its people.

The real photos and weather make it look like a season; arrival days, lures, sprays, scouting and people are
invented. Nothing is ever sent to the traps it makes: their keys are random and thrown away.

It is safe to run beside a live server: it commits a liner at a time and never holds the database while it
works on photos or downloads, so the cameras' uploads get in between. A run that stops partway leaves part of
a farm; run it again with --replace.
"""

from __future__ import annotations

import argparse
import csv
import random
import secrets
import shutil
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import cv2
import numpy as np
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from sentinel_server import alerts, auth, daily_weather, mapview, newa, scouting, services
from sentinel_server.db import init_db, session_scope
from sentinel_server.models import (
    Alert,
    AlertSeen,
    AlertSent,
    Block,
    Capture,
    Card,
    Checkin,
    Correction,
    Detection,
    Event,
    Farm,
    Favourite,
    Invite,
    LoginSession,
    Lure,
    Membership,
    Review,
    ScoutCheck,
    Spray,
    Track,
    Trap,
    User,
    WeatherDay,
)
from sentinel_server.settings import get_settings

MODEL = "sample-season"
LONG_SIDE = 1600  # about what the trap camera sends
MOTHS = {"CM", "OFM", "OBLR", "other_moth"}
PHOTO_HOUR = 6  # each morning, after the night's flight
PREFIX = "CU"  # every trap this script makes

# Orchard rows north of Geneva NY (where Cornell AgriTech is): name, cultivar, (south, west, north, east)
BLOCKS = [("North Honeycrisp", "Honeycrisp", (42.8931, -77.0090, 42.8949, -77.0070)),
          ("East Gala", "Gala", (42.8931, -77.0068, 42.8949, -77.0036)),
          ("Peach edge", "Gala, next to the peaches", (42.8931, -77.0115, 42.8947, -77.0099))]
# id, name, block, pest, (lat, lon), card set
TRAPS = [("CU1", "Codling moth, west row", "North Honeycrisp", "CM", (42.8942, -77.0086), "weekly"),
         ("CU2", "Oriental fruit moth, peach row", "Peach edge", "OFM", (42.8943, -77.0111), "weekly"),
         ("CU3", "Leafroller, hedgerow", "North Honeycrisp", "OBLR", (42.8935, -77.0074), "weekly"),
         ("CU4", "Codling moth, east row", "East Gala", "CM", (42.8944, -77.0054), "extra"),
         ("CU5", "Oriental fruit moth, south end", "Peach edge", "OFM", (42.8934, -77.0103), "extra"),
         ("CU6", "Leafroller, middle row", "East Gala", "OBLR", (42.8935, -77.0043), "extra")]
HUB = ("CUH", "Packing shed hub", (42.8946, -77.0104))
RSSI = {"CU1": -61, "CU2": -66, "CU3": -72, "CU4": -58, "CU5": -69, "CU6": -64}  # Wi-Fi signal at each, dBm
# block, date, product, pest, days it lasts
SPRAYS = [("North Honeycrisp", date(2026, 6, 9), "Altacor", "CM", 14), ("East Gala", date(2026, 6, 10), "Altacor", "CM", 14),
          ("North Honeycrisp", date(2026, 6, 24), "Intrepid", "OBLR", 14), ("Peach edge", date(2026, 7, 14), "Assail", "OFM", 10),
          ("North Honeycrisp", date(2026, 7, 29), "Delegate", "CM", 10), ("East Gala", date(2026, 7, 30), "Delegate", "CM", 10)]
BLOOM = [("green_tip", date(2026, 4, 13)), ("pink", date(2026, 4, 29)), ("bloom", date(2026, 5, 5)),
         ("petal_fall", date(2026, 5, 15))]
OFM_FRUIT = [("Peach edge", date(2026, 7, 16), 100, 0), ("Peach edge", date(2026, 8, 13), 100, 2)]
HARVEST = [("East Gala", date(2026, 9, 9), 500, 5, 0), ("Peach edge", date(2026, 9, 11), 500, 7, 2),
           ("North Honeycrisp", date(2026, 9, 17), 500, 3, 1)]
PEOPLE = [("sam.ortiz@example.org", "Sam Ortiz", "scout"), ("dana.lee@example.org", "Dana Lee", "consultant")]


def utc(day: date, hour: int, tz: ZoneInfo, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=tz).astimezone(UTC).replace(tzinfo=None)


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


def read_cards(path: Path, dated: bool) -> dict[str, list[dict]]:
    """pest -> cards, each {photo, size, date, boxes}; dated ones in date order."""
    by: dict[tuple, dict] = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            key = (r["lure"], r["date"] if dated else r["photo"])
            c = by.setdefault(key, {"pest": r["lure"], "photo": r["photo"], "size": (int(r["width"]), int(r["height"])),
                                    "date": date.fromisoformat(r["date"]) if dated else None, "boxes": []})
            if r["x1"]:
                c["boxes"].append((*(float(r[k]) for k in ("x1", "y1", "x2", "y2")), r["label"], float(r["label_conf"])))
    out: dict[str, list[dict]] = defaultdict(list)
    for c in by.values():
        out[c["pest"]].append(c)
    for cards in out.values():
        cards.sort(key=lambda c: (c["date"] or date.min, c["photo"]))
    return out


def moths(card: dict) -> int:
    return sum(b[4] in MOTHS for b in card["boxes"])


def weekly_plan(cards: list[dict]) -> list[tuple[date, date, dict]]:
    """(put in, taken out, card): each card out on its date, in since the one before came out."""
    plan, put_in = [], cards[0]["date"] - timedelta(days=7)
    for c in cards:
        plan.append((put_in, c["date"], c))
        put_in = c["date"]
    return plan


def spread_plan(cards: list[dict], like: list[tuple[date, date, dict]]) -> list[tuple[date, date, dict]]:
    """Undated cards over the same season as `like`, in equal stretches: the card with the most moths gets the
    stretch in which `like` caught most, and so on down."""
    start, end = like[0][0], like[-1][1]
    edges = [start + timedelta(days=round(i * (end - start).days / len(cards))) for i in range(len(cards) + 1)]
    stretches = list(zip(edges, edges[1:], strict=False))
    caught = [sum(moths(c) for _, out, c in like if a < out <= b) for a, b in stretches]
    order = sorted(range(len(stretches)), key=lambda i: -caught[i])
    by_moths = sorted(cards, key=lambda c: -moths(c))
    given = dict(zip(order, by_moths, strict=False))
    return [(a, b, given[i]) for i, (a, b) in enumerate(stretches)]


def replace_farm(db: Session, name: str, media: Path) -> list[tuple[int, str]]:
    """Delete a farm this script made, and everything on it; returns its people (user id, role) to put back."""
    farm = db.scalar(select(Farm).where(Farm.name == name))
    if farm is None:
        return []
    traps = list(db.scalars(select(Trap.id).where(Trap.farm_id == farm.id)))
    if any(not t.startswith(PREFIX) for t in traps):
        raise SystemExit(f"{name!r} has traps this script didn't make ({', '.join(traps)}): not deleting it")
    people = [(m.user_id, m.role) for m in db.scalars(select(Membership).where(Membership.farm_id == farm.id))]
    cards = select(Card.id).where(Card.trap_id.in_(traps))
    caps = select(Capture.id).where(Capture.trap_id.in_(traps))
    tracks = select(Track.id).where(Track.card_id.in_(cards))
    farm_alerts = select(Alert.id).where(Alert.farm_id == farm.id)
    for stmt in (delete(Review).where(Review.track_id.in_(tracks)), delete(Correction).where(Correction.capture_id.in_(caps)),
                 delete(Detection).where(Detection.capture_id.in_(caps)), delete(Track).where(Track.card_id.in_(cards)),
                 delete(Capture).where(Capture.trap_id.in_(traps)), delete(Card).where(Card.trap_id.in_(traps)),
                 delete(Checkin).where(Checkin.trap_id.in_(traps)), delete(Lure).where(Lure.trap_id.in_(traps)),
                 delete(Favourite).where(Favourite.trap_id.in_(traps)),
                 delete(AlertSeen).where(AlertSeen.alert_id.in_(farm_alerts)),
                 delete(AlertSent).where(AlertSent.alert_id.in_(farm_alerts)),
                 delete(Alert).where((Alert.farm_id == farm.id) | Alert.trap_id.in_(traps)),
                 delete(Event).where((Event.farm_id == farm.id) | Event.trap_id.in_(traps)),
                 delete(Spray).where(Spray.farm_id == farm.id), delete(ScoutCheck).where(ScoutCheck.farm_id == farm.id),
                 delete(Invite).where(Invite.farm_id == farm.id),
                 update(Trap).where(Trap.farm_id == farm.id).values(hub_id=None),
                 delete(Trap).where(Trap.farm_id == farm.id), delete(Block).where(Block.farm_id == farm.id),
                 delete(Membership).where(Membership.farm_id == farm.id),
                 update(LoginSession).where(LoginSession.farm_id == farm.id).values(farm_id=None)):
        db.execute(stmt)
    db.delete(farm)
    db.flush()
    for t in traps:
        shutil.rmtree(media / t, ignore_errors=True)
    print(f"deleted the old {name!r}: {len(traps)} traps")
    return people


def person(db: Session, email: str, name: str) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if user is None:  # a password nobody is told: these people never log in
        user = auth.add_user(db, email, secrets.token_urlsafe(24), name=name, role=None)
    return user


def fetch_weather(db: Session, until: date | None) -> None:
    """The traps' weather now, rather than on the worker's next pass, so the season's alerts can use it. With
    --until, the week after that day from the archive stands in for the forecast."""
    for attempt in range(3):  # a long history download sometimes times out; what was stored is kept
        try:
            n = daily_weather.refresh(db)
            db.commit()
            print(f"weather: {n} days from Open-Meteo, {newa.refresh(db)} from NEWA")
            db.commit()
            break
        except Exception as e:  # noqa: BLE001
            db.commit()  # keep what came in
            print(f"weather not fetched ({e}){', trying again' if attempt < 2 else ''}")
    else:
        print("no weather now, so no season alerts: the worker fetches it later, but run this again for the alerts")
        return
    if until is None:
        return
    for where in {daily_weather.place(lat, lon) for _, _, _, _, (lat, lon), _ in TRAPS}:
        lat, lon = (float(x) for x in where.split(","))
        # The archive runs days behind "today", so the last week before the day comes from it too.
        days = daily_weather._daily(daily_weather.ARCHIVE, {"latitude": lat, "longitude": lon,
                                                           "start_date": (until - timedelta(days=10)).isoformat(),
                                                           "end_date": (until + timedelta(days=7)).isoformat()})
        db.execute(delete(WeatherDay).where(WeatherDay.source == daily_weather.forecast_source(where)))
        db.execute(delete(WeatherDay).where(WeatherDay.source == daily_weather.past_source(where),
                                            WeatherDay.day >= until - timedelta(days=10)))
        for d, (hi, lo) in days.items():
            source = daily_weather.past_source(where) if d < until else daily_weather.forecast_source(where)
            db.add(WeatherDay(source=source, day=d, tmax_f=hi, tmin_f=lo))


def replay_alerts(db: Session, traps: list[Trap], first: date, last: date, tz: ZoneInfo) -> int:
    """The season's alerts, as the server's own rules would have made them, looking a week at a time."""
    days, d = [], first + timedelta(days=7)
    while d < last:
        days.append(d)
        d += timedelta(days=7)
    made = 0
    for day in [*days, last]:
        now = utc(day, 18, tz)
        for trap in traps:
            found = alerts.for_trap(db, trap, now)
            have = set(db.scalars(select(Alert.key).where(Alert.key.in_([f.key for f in found]))))
            keys = {f.key for f in found}
            for f in found:
                if f.key in have or (f.key.endswith(":watch") and f.key[:-6] + ":act" in keys | have) or f.on > day:
                    continue
                if f.kind == "biofix" and date.fromisoformat(f.key.rsplit(":", 1)[1]) > day:
                    continue  # the biofix is worked out from the whole season: not news before it happens
                db.add(Alert(key=f.key, farm_id=trap.farm_id, trap_id=trap.id, kind=f.kind, level=f.level,
                             title=f.title[:300], detail=f.detail[:600], on=f.on,
                             quiet=f.on < day - timedelta(days=alerts.RECENT_DAYS), at=now))
                made += 1
            db.flush()
        db.commit()
    return made


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("weekly", type=Path)
    ap.add_argument("photos", type=Path)
    ap.add_argument("--extra", type=Path, help="undated cards: a second trap per pest")
    ap.add_argument("--farm", default="Cornell orchard, 2026 season (sample)")
    ap.add_argument("--owner", default="", help="an existing account (email or username) to own the farm")
    ap.add_argument("--until", type=date.fromisoformat, help="stop the season on this day, as if it were still going")
    ap.add_argument("--replace", action="store_true", help="delete a farm of this name made by this script first")
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args(argv)
    rnd = random.Random(args.seed)
    settings = get_settings()
    tz = ZoneInfo(settings.timezone)
    weekly = read_cards(args.weekly, dated=True)
    extra = read_cards(args.extra, dated=False) if args.extra else {}
    plans = {}
    for tid, _, _, pest, _, cards in TRAPS:
        if cards == "weekly":
            plans[tid] = weekly_plan(weekly[pest])
        elif extra.get(pest):
            plans[tid] = spread_plan(extra[pest], weekly_plan(weekly[pest]))
    season_end = max(p[-1][1] for p in plans.values())
    cutoff = min(args.until, season_end) if args.until else season_end
    # With --until: "now" is late that afternoon; the cameras and hub have checked in until then.
    end_at = utc(cutoff, 16, tz, 50) if args.until else None
    init_db()
    with session_scope() as db:
        people = replace_farm(db, args.farm, settings.media_dir) if args.replace else []
        db.commit()
        if db.scalar(select(Farm).where(Farm.name == args.farm)):
            raise SystemExit(f"{args.farm!r} is already there (--replace deletes it first)")
        farm = Farm(name=args.farm, public=False)
        db.add(farm)
        db.flush()
        owner = auth.user_by_email(db, args.owner) if args.owner else None
        if args.owner and owner is None:
            raise SystemExit(f"no account {args.owner!r}: make it with add-user first")
        if owner and all(uid != owner.id for uid, _ in people):
            people.append((owner.id, "owner"))
        staff = {role: person(db, email, name) for email, name, role in PEOPLE}
        for uid, role in people + [(u.id, r) for r, u in staff.items() if all(u.id != p for p, _ in people)]:
            db.add(Membership(user_id=uid, farm_id=farm.id, role=role))
        hands = [u for u in (owner, staff["scout"]) if u is not None]  # who changes liners and checks insects

        def who() -> int | None:
            return rnd.choices(hands, weights=[1, 3][:len(hands)])[0].id if hands else None

        blocks = {}
        for name, cultivar, (s, w, n, e) in BLOCKS:
            shape = [[w, s], [e, s], [e, n], [w, n]]
            blocks[name] = Block(farm_id=farm.id, name=name, cultivar=cultivar, shape=shape,
                                 acres=round(mapview.acres(shape), 1))
        db.add_all(blocks.values())
        hub = Trap(id=HUB[0], name=HUB[1], kind="hub", lure="CM", farm_id=farm.id, lat=HUB[2][0], lon=HUB[2][1],
                   api_key_hash=services.hash_key(secrets.token_urlsafe(24)))
        db.add(hub)
        db.flush()
        photos, made = 0, []
        for tid, name, block, pest, (lat, lon), _ in TRAPS:
            if tid not in plans:
                continue
            plan = [p for p in plans[tid] if p[0] < cutoff]
            start = plan[0][0]
            trap = Trap(id=tid, name=name, block_id=blocks[block].id, lure=pest, kind="esp32", hub_id=hub.id,
                        farm_id=farm.id, lat=lat, lon=lon, firmware_version="0.3.4",
                        api_key_hash=services.hash_key(secrets.token_urlsafe(24)), created_at=utc(start, 9, tz))
            db.add(trap)
            db.flush()
            made.append(trap)
            for put_in in range(0, (cutoff - start).days + 1, 56):
                d = start + timedelta(days=put_in)
                out = d + timedelta(days=56)
                db.add(Lure(trap_id=tid, species=pest, kind="L2", put_in_on=d, user_id=who(),
                            taken_out_on=None if args.until and out > cutoff else min(out, cutoff)))
            unsure, caps = {"n": 0}, []
            for put_in, out_on, c in plan:
                still_in = out_on > cutoff
                # The photos first, then the liner's rows, committed together: SQLite holds its write lock from
                # the first row to the commit, and on a live server the cameras' uploads wait on it.
                img = load(args.photos / c["photo"])
                fx = img.shape[1] / c["size"][0]  # boxes were measured on the full-size photo
                ox, oy = 0, 0
                if crop := card_box(img):  # just the card, as the trap's camera sees it
                    ox, oy = crop[0], crop[1]
                    img = img[crop[1]:crop[3], crop[0]:crop[2]]
                s = min(1.0, LONG_SIDE / max(img.shape[:2]))
                img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else img
                h, w = img.shape[:2]
                days = [put_in + timedelta(days=i) for i in range(1, (out_on - put_in).days + 1)]
                insects, all_boxes = [], []
                for x1, y1, x2, y2, label, conf in c["boxes"]:
                    box = tuple(((v * fx) - o) * s for v, o in ((x1, ox), (y1, oy), (x2, ox), (y2, oy)))
                    if not (0 <= (box[0] + box[2]) / 2 < w and 0 <= (box[1] + box[3]) / 2 < h):
                        continue  # off the card
                    all_boxes.append(box)
                    arrives = rnd.choice(days)
                    if arrives <= cutoff:
                        insects.append({"box": box, "species": pest if label in MOTHS else label, "conf": conf,
                                        "arrives": arrives})
                shots = []
                for day in (d for d in days if d <= cutoff):
                    at = utc(day, PHOTO_HOUR, tz) + timedelta(seconds=rnd.randint(20, 200))
                    rel = Path(tid) / f"{at:%Y/%m/%d}" / f"{at:%Y%m%dT%H%M%SZ}_{tid}.jpg"
                    # Paint out every insect on the card that hasn't arrived by this morning (on a liner still in
                    # at --until, those that would arrive later too).
                    shown = {i["box"] for i in insects if i["arrives"] <= day}
                    mask = np.zeros((h, w), np.uint8)
                    for x1, y1, x2, y2 in (b for b in all_boxes if b not in shown):
                        pad = 0.25 * max(x2 - x1, y2 - y1)
                        cv2.rectangle(mask, (int(x1 - pad), int(y1 - pad)), (int(x2 + pad), int(y2 + pad)), 255, -1)
                    frame = cv2.inpaint(img, mask, 7, cv2.INPAINT_TELEA) if mask.any() else img
                    dest = settings.media_dir / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    cv2.imwrite(str(dest), frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
                    age = (day - start).days
                    shots.append((day, dict(trap_id=tid, uid=rel.stem, captured_at=at, received_at=at + timedelta(minutes=1),
                                  image_path=str(rel), width=w, height=h, wake_reason="scheduled",
                                  temp_c=round(rnd.uniform(12, 22), 1), rh=round(rnd.uniform(60, 92)),
                                  battery_v=round(4.12 - 0.0012 * age + rnd.uniform(-0.01, 0.01), 2), status="processed",
                                  processed_at=at + timedelta(minutes=2), model_version=MODEL,
                                  meta={"device": {"last_error": None, "rssi": RSSI[tid] + rnd.randint(-4, 4),
                                                   "sw_version": "0.3.4"}})))
                card = Card(trap_id=tid, installed_at=utc(put_in, 10, tz), lure=pest,
                            removed_at=None if still_in else utc(out_on, 10, tz))
                db.add(card)
                db.flush()
                db.add(Event(trap_id=tid, farm_id=farm.id, kind="new_card", payload={"note": ""}, at=card.installed_at,
                             user_id=who()))
                liner_caps = [(day, Capture(card_id=card.id, **kw)) for day, kw in shots]
                db.add_all(cap for _, cap in liner_caps)
                photos += len(liner_caps)
                db.flush()
                caps += liner_caps
                for i in insects:
                    seen = [cap for day, cap in liner_caps if day >= i["arrives"]]
                    if not seen:
                        continue
                    x1, y1, x2, y2 = i["box"]
                    pending = (i["arrives"] > cutoff - timedelta(days=3) and i["conf"] < 0.6 and unsure["n"] < 3)
                    unsure["n"] += pending
                    track = Track(card_id=card.id, first_seen_at=seen[0].captured_at, last_seen_at=seen[-1].captured_at,
                                  first_capture_id=seen[0].id, n_seen=len(seen), status="confirmed",
                                  confirmed_at=seen[0].captured_at, x1=x1, y1=y1, x2=x2, y2=y2,
                                  prob_sum={i["species"]: i["conf"]}, n_classified=1, species=i["species"],
                                  species_conf=i["conf"], review_status="review" if pending else "confirmed",
                                  reviewed_label=None if pending else i["species"])
                    db.add(track)
                    db.flush()
                    for cap in seen:
                        db.add(Detection(capture_id=cap.id, track_id=track.id, x1=x1, y1=y1, x2=x2, y2=y2,
                                         det_conf=0.9, probs={i["species"]: i["conf"]}, model_version=MODEL))
                    if not pending and hands:
                        checker = who()
                        db.add(Review(track_id=track.id, label=i["species"], user_id=checker,
                                      reviewer=next((u.name for u in hands if u.id == checker), ""),
                                      created_at=min(seen[0].captured_at + timedelta(hours=rnd.randint(10, 36)),
                                                     end_at or datetime.max)))
                db.commit()
            last_at = end_at or caps[-1][1].received_at
            trap.last_seen_at = last_at
            t = last_at - timedelta(days=5)
            while t < last_at:
                t += timedelta(hours=3)
                db.add(Checkin(trap_id=tid, at=t, rssi=RSSI[tid] + rnd.randint(-4, 4),
                               battery_v=round(4.12 - 0.0012 * (t - utc(start, 0, tz)).days, 2)))
            print(f"{tid} ({pest}): {len(plan)} liners, {start} to {min(plan[-1][1], cutoff)}")
        hub.last_seen_at = max(t.last_seen_at for t in made if t.last_seen_at)
        for block, on, product, pest, lasts in SPRAYS:
            if on <= cutoff:
                db.add(Spray(farm_id=farm.id, block_id=blocks[block].id, on=on, product=product, pest=pest,
                             lasts_days=lasts, note="sample", user_id=owner.id if owner else None, at=utc(on, 16, tz)))
        scout = staff["scout"].id
        checks = [(b, "bloom", on, {"stage": st}) for b in blocks for st, on in BLOOM]
        checks += [(b, "ofm_fruit", on, {"fruit": str(n), "damaged": str(k)}) for b, on, n, k in OFM_FRUIT]
        checks += [(b, "harvest", on, {"fruit": str(n), "stings": str(st), "entries": str(en)}) for b, on, n, st, en in HARVEST]
        for b, kind, on, form in sorted(checks, key=lambda x: x[2]):
            if on <= cutoff:
                c = scouting.record(db, blocks[b], kind, on, form, scout)
                c.at = utc(on, 14, tz)
                ev = db.scalar(select(Event).where(Event.farm_id == farm.id, Event.kind == f"scout_{kind}")
                               .order_by(Event.id.desc()))
                if ev is not None:
                    ev.at = c.at
        db.commit()  # no lock held while downloading
        fetch_weather(db, args.until)
        db.commit()
        n_alerts = replay_alerts(db, made, min(p[0][0] for p in plans.values()), cutoff, tz)
        if owner:  # what's older than the last few days has been looked at
            for a in db.scalars(select(Alert).where(Alert.farm_id == farm.id, Alert.at < utc(cutoff, 0, tz) - timedelta(days=3))):
                db.add(AlertSeen(alert_id=a.id, user_id=owner.id, at=a.at + timedelta(hours=14)))
    print(f"{args.farm}: {len(made)} traps, {photos} photos, {n_alerts} alerts, written to {settings.media_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
