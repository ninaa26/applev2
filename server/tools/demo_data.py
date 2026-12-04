"""Fill an empty data folder with a made-up orchard, to look at the dashboard without real traps.

    SENTINEL_DATA_DIR=data/demo .venv/bin/python tools/demo_data.py [photo.jpg]
    SENTINEL_DATA_DIR=data/demo SENTINEL_CLASSIFIER=none .venv/bin/sentinel-server serve --port 8010

One hub and six ESP32 cameras with five weeks of catches, warm made-up weather (so the degree-day
clocks run whatever the real date is), one camera offline, one with a failed photo, one old liner
and a few insects waiting for review. Every number is invented. It refuses to run on a folder that
already has traps in it.

It also makes three made-up accounts on the farm "Demo orchard", one per role, all with the password
DEMO_PASSWORD: owner@demo.test, scout@demo.test and consultant@demo.test.
"""

from __future__ import annotations

import random
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from sentinel_server import auth, services
from sentinel_server.db import init_db, session_scope
from sentinel_server.models import Block, Capture, Card, Detection, Event, Lure, Track, Trap, WeatherDay, utcnow
from sentinel_server.settings import get_settings

W, H = 640, 480
MODEL = "demo"
DEMO_PASSWORD = "apple-pi-demo"  # noqa: S105  # a made-up orchard on a laptop, not a secret

# id, name, block, lure, lat, lon, days since first catch (None: too few to set a biofix), catches a week
TRAPS = [
    ("T1", "North gate", "Block A", "CM", 42.4452, -76.4611, 20, 6),
    ("T2", "Pond row", "Block A", "CM", 42.4447, -76.4598, 8, 3),
    ("T3", "Peach edge", "Block B", "OFM", 42.4439, -76.4620, 11, 9),
    ("T4", "Hedgerow", "Block B", "OBLR", 42.4431, -76.4606, None, 1),
    ("T5", "Packing shed", "Block C", "OFM", 42.4424, -76.4589, 26, 4),
    ("T6", "Top of the hill", "Block C", "CM", 42.4418, -76.4575, 15, 5),
]

# the lure in each trap: type, days since it went in (T1's is overdue, T2's due soon, T4 has none entered)
LURES = {"T1": ("1X", 63), "T2": ("10X", 16), "T3": ("1X", 20), "T5": ("L2", 10), "T6": ("CM-DA", 30)}
# name, cultivar, acres, mating disruption product ("" for none)
BLOCKS = [("Block A", "Honeycrisp", 6.5, ""), ("Block B", "Gala", 12.0, "Isomate CM/OFM TT"), ("Block C", "McIntosh", 4.0, "")]


def blank_photo(path: Path) -> None:
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(1)
    img = np.full((H, W, 3), 236, np.uint8) + rng.integers(-6, 6, (H, W, 3), dtype=np.int16).astype(np.uint8)
    img[::40, :] = 205
    img[:, ::40] = 205
    Image.fromarray(img).save(path, quality=85)


def main() -> None:
    rnd = random.Random(7)
    settings = get_settings()
    init_db()
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    now = utcnow()
    with session_scope() as db:
        if db.scalar(select(Trap)):
            sys.exit(f"{settings.data_dir} already has traps in it; point SENTINEL_DATA_DIR at an empty folder.")
        for i in range(70):  # warm days: about 12 DD a day at base 50
            day = services.local_date(now) - timedelta(days=i)
            db.add(WeatherDay(source="newa:Demo", day=day, tmax_f=72 + rnd.uniform(-6, 6), tmin_f=52 + rnd.uniform(-4, 4)))
        db.add(Trap(id="H1", name="Barn hub", kind="hub", lure="CM", api_key_hash=services.hash_key("demo-H1"),
                    last_seen_at=now - timedelta(minutes=2), lat=42.4440, lon=-76.4600))
        blocks = {name: Block(name=name, cultivar=cultivar, acres=acres, disrupted=product != "", disruption_product=product,
                              disrupted_on=services.local_date(now) - timedelta(days=50) if product else None)
                  for name, cultivar, acres, product in BLOCKS}
        db.add_all(blocks.values())
        db.flush()
        for tid, name, block, lure, lat, lon, first, per_week in TRAPS:
            offline, failed, old_liner = tid == "T5", tid == "T6", tid == "T4"
            trap = Trap(id=tid, name=name, block_id=blocks[block].id, lure=lure, kind="esp32", hub_id="H1", lat=lat, lon=lon,
                        api_key_hash=services.hash_key(f"demo-{tid}"), firmware_version="1.4.0",
                        created_at=now - timedelta(days=45))
            db.add(trap)
            liner_days = 41 if old_liner else 12
            cards = [Card(trap_id=tid, installed_at=now - timedelta(days=45), removed_at=now - timedelta(days=liner_days),
                          lure=lure, note="first photo"),
                     Card(trap_id=tid, installed_at=now - timedelta(days=liner_days), lure=lure)]
            if old_liner:
                cards = [Card(trap_id=tid, installed_at=now - timedelta(days=liner_days), lure=lure, note="first photo")]
            db.add_all(cards)
            db.flush()
            last_at = now - (timedelta(days=3, hours=5) if offline else timedelta(hours=rnd.uniform(0.5, 3)))
            captures = []
            for d in range(44, -1, -1):  # one photo a day
                at = last_at - timedelta(days=d)
                if at < cards[0].installed_at:
                    continue
                card = next(c for c in reversed(cards) if c.installed_at <= at)
                rel = Path(tid) / f"{at:%Y/%m/%d}" / f"{at:%Y%m%dT%H%M%SZ}_{tid}.jpg"
                newest = d == 0
                cap = Capture(trap_id=tid, card_id=card.id, uid=rel.stem, captured_at=at, received_at=at + timedelta(minutes=1),
                              image_path=str(rel), width=W, height=H, wake_reason="timer", temp_c=rnd.uniform(14, 24),
                              rh=rnd.uniform(50, 85), battery_v=round(4.1 - d * 0.002 - (0.5 if offline else 0), 2),
                              meta={"device": {"last_error": None}, "rssi": rnd.randint(-78, -52)},
                              status="failed" if failed and newest else "processed",
                              error="photo not used: no liner grid found" if failed and newest else None,
                              processed_at=at + timedelta(minutes=2), model_version=MODEL)
                db.add(cap)
                captures.append(cap)
                dest = settings.media_dir / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(source, dest) if source else blank_photo(dest)
            db.flush()

            def catch(cap: Capture, species: str, review: str = "auto", conf: float = 0.93, status: str = "confirmed",
                      captures: list[Capture] = captures, last_at: datetime = last_at) -> None:
                x, y = rnd.uniform(60, W - 110), rnd.uniform(60, H - 110)
                w, h = rnd.uniform(34, 52), rnd.uniform(34, 52)
                track = Track(card_id=cap.card_id, first_seen_at=cap.captured_at, last_seen_at=last_at,
                              first_capture_id=cap.id, n_seen=3, status=status,
                              confirmed_at=cap.captured_at if status == "confirmed" else None,
                              x1=x, y1=y, x2=x + w, y2=y + h, prob_sum={species: conf}, n_classified=1,
                              species=species, species_conf=conf, review_status=review)
                db.add(track)
                db.flush()
                for later in (c for c in captures if c.card_id == cap.card_id and c.captured_at >= cap.captured_at):
                    db.add(Detection(capture_id=later.id, track_id=track.id, x1=x, y1=y, x2=x + w, y2=y + h,
                                     det_conf=0.9, probs={species: conf}, model_version=MODEL))

            for cap in captures:
                age = (now - cap.captured_at).days
                if first is not None and age <= first:
                    for _ in range(sum(rnd.random() < per_week / 14 for _ in range(2))):
                        catch(cap, lure)
                elif first is None and age in (9, 2):
                    catch(cap, lure)
                if rnd.random() < 0.06:
                    catch(cap, rnd.choice(["other_moth", "other_insect", "debris"]))
            if tid in ("T1", "T3"):  # a few the model wasn't sure about
                for _ in range(2):
                    catch(captures[-1], lure, review="review", conf=0.58)
            db.add(Event(trap_id=tid, kind="new_card", payload={"note": ""}, at=cards[-1].installed_at))
            if tid in LURES:
                kind, days = LURES[tid]
                db.add(Lure(trap_id=tid, species=lure, kind=kind, put_in_on=services.local_date(now) - timedelta(days=days)))
        db.add(Event(trap_id="T5", kind="offline", payload={"note": "no photo for 3 days"}, at=now - timedelta(days=2)))
        for role in ("owner", "scout", "consultant"):
            auth.add_user(db, f"{role}@demo.test", DEMO_PASSWORD, name=f"Demo {role}", role=role, farm_name="Demo orchard")
    print(f"Demo orchard written to {settings.data_dir}; log in as owner@demo.test (password: DEMO_PASSWORD in this file)")


if __name__ == "__main__":
    main()
