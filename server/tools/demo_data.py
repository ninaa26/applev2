"""Fill an empty data folder with a made-up orchard, to look at the dashboard without real traps.

    SENTINEL_DATA_DIR=data/demo .venv/bin/python tools/demo_data.py [photo.jpg]
    SENTINEL_DATA_DIR=data/demo SENTINEL_CLASSIFIER=none .venv/bin/sentinel-server serve --port 8010

One hub and six ESP32 cameras with five weeks of catches, warm made-up weather (so the degree-day
clocks run whatever the real date is), one camera offline, one with a failed photo, one old liner
and a few insects waiting for review. For the fleet page: six photos a day with battery and signal
on each, hourly check-ins, one battery running down, one camera far from the hub, and one that is
awake but missed its last two photos. Every number is invented. It refuses to run on a folder that
already has traps in it.

It also makes three made-up accounts on the farm "Demo orchard", one per role, all with the password
DEMO_PASSWORD: owner@demo.test, scout@demo.test and consultant@demo.test.
"""

from __future__ import annotations

import random
import shutil
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import select

from sentinel_server import auth, health, services
from sentinel_server.db import init_db, session_scope
from sentinel_server.models import (
    Block,
    Capture,
    Card,
    Checkin,
    Detection,
    Event,
    Lure,
    Track,
    Trap,
    WeatherDay,
    utcnow,
)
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
SLOTS = (7 * 60, 10 * 60, 13 * 60, 16 * 60, 19 * 60 + 30, 22 * 60)  # the hub's photo times (device/hub.example.toml)
# Battery volts by days ago: T2 running down fast, T5 flat before it went quiet, T6 reading low but steady.
BATTERY = {"T1": lambda d: 4.12 - 0.001 * (45 - d), "T2": lambda d: 3.52 + 0.035 * d, "T3": lambda d: 3.95 + 0.004 * d,
           "T4": lambda d: 3.88 + 0.002 * d, "T5": lambda d: 3.42 + 0.02 * d, "T6": lambda d: 3.56}
RSSI = {"T1": -58, "T2": -64, "T3": -84, "T4": -66, "T5": -77, "T6": -61}  # Wi-Fi signal, dBm; T3 is far from the hub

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
            # Six photos a day at the hub's times. T5 stopped 3 days ago;
            # T4 still checks in but missed its last two photos; T3 is far from the hub and misses one in ten.
            stop = now - timedelta(days=3, hours=5) if offline else now - timedelta(hours=1)
            tz = ZoneInfo(settings.timezone)
            today = services.local_date(now)
            due = sorted(t for d in range(45, -1, -1) for m in SLOTS
                         for day in [today - timedelta(days=d)]
                         for t in [datetime(day.year, day.month, day.day, m // 60, m % 60, tzinfo=tz).astimezone(UTC).replace(tzinfo=None)]
                         if cards[0].installed_at <= t <= stop)
            if tid == "T4":
                due = due[:-2]
            if tid == "T3":
                due = [t for t in due[:-1] if rnd.random() > 0.1] + due[-1:]
            last_at = due[-1]
            captures, nightly = [], []
            for at in due:
                at += timedelta(seconds=rnd.randint(20, 200))  # each camera wakes a little after the hub
                card = next(c for c in reversed(cards) if c.installed_at <= at)
                rel = Path(tid) / f"{at:%Y/%m/%d}" / f"{at:%Y%m%dT%H%M%SZ}_{tid}.jpg"
                newest = at >= last_at
                days_ago = (now - at).total_seconds() / 86400
                cap = Capture(trap_id=tid, card_id=card.id, uid=rel.stem, captured_at=at, received_at=at + timedelta(minutes=1),
                              image_path=str(rel), width=W, height=H, wake_reason="scheduled", temp_c=rnd.uniform(14, 24),
                              rh=rnd.uniform(50, 85), battery_v=round(min(4.15, BATTERY[tid](days_ago)) + rnd.uniform(-0.01, 0.01), 2),
                              meta={"device": {"last_error": None, "rssi": round(RSSI[tid] + rnd.uniform(-4, 4)), "sw_version": "1.4.0"}},
                              status="failed" if failed and newest else "processed",
                              error="photo not used: no liner grid found" if failed and newest else None,
                              processed_at=at + timedelta(minutes=2), model_version=MODEL)
                db.add(cap)
                captures.append(cap)
                if health.to_local(at).hour == 22:  # one roll of the dice for catches per day
                    nightly.append(cap)
                dest = settings.media_dir / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(source, dest) if source else blank_photo(dest)
            if not offline:  # check-ins between photos, passed on by the hub, up to a few minutes ago
                t = now - timedelta(days=3)
                while t < now - timedelta(minutes=4):
                    t += timedelta(minutes=rnd.randint(55, 65))
                    db.add(Checkin(trap_id=tid, at=t, rssi=round(RSSI[tid] + rnd.uniform(-4, 4)),
                                   battery_v=round(min(4.15, BATTERY[tid]((now - t).total_seconds() / 86400)), 2),
                                   error="camera init failed (0x105)" if tid == "T4" and t > last_at else None))
                trap.last_seen_at = t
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

            for cap in nightly:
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
