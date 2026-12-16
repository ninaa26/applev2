"""Backups: one dead SD card shouldn't lose the season.

A dated snapshot of the database, made with SQLite's backup API (consistent while the server keeps
writing, WAL included), and the photos copied next to it. Photos never change once saved, so only new
ones are copied. With `push`, the backup folder is then rsynced to another machine (the team Mac over
Tailscale), since a copy on the same SD card dies with it. Or the far machine pulls the folder
(server/tools/pull-backup.sh), which needs no way into that machine.

`try_restore` checks a backup the way it would be used: the newest snapshot is copied into a scratch data
folder with the backup's photos, the server is started on it in a separate process (running any
migrations, as a restore would), and its pages and counts are read back.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from sqlalchemy.engine import make_url

from .settings import get_settings

log = logging.getLogger(__name__)


def database_path() -> Path:
    url = make_url(get_settings().database_url)
    if not url.drivername.startswith("sqlite") or not url.database:
        raise ValueError(f"only a SQLite database file can be backed up this way, not {url.drivername}")
    return Path(url.database).resolve()


def snapshot(dest: Path, keep: int = 14) -> Path:
    """Write dest/sentinel-<time>.db and drop all but the newest `keep` snapshots."""
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / f"sentinel-{datetime.now():%Y%m%d-%H%M%S}.db"
    tmp = out.with_suffix(".part")
    src = sqlite3.connect(database_path())
    try:
        dst = sqlite3.connect(tmp)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    tmp.replace(out)  # a snapshot is either whole or absent
    for old in sorted(dest.glob("sentinel-*.db"))[:-keep]:
        old.unlink()
    return out


def copy_media(dest: Path) -> int:
    """Copy photos the backup doesn't have yet (or has at a different size). Returns how many."""
    src = get_settings().media_dir
    n = 0
    for f in src.rglob("*"):
        if not f.is_file():
            continue
        to = dest / "media" / f.relative_to(src)
        if to.exists() and to.stat().st_size == f.stat().st_size:
            continue
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, to)
        n += 1
    return n


def push(dest: Path, target: str) -> None:
    """rsync the backup folder to `target` (a path, or user@host:path). Nothing is deleted there, so an
    accident on the server can't empty the far copy."""
    subprocess.run(["rsync", "-a", f"{dest}/", f"{target.rstrip('/')}/"], check=True)


def run(dest: Path, keep: int = 14, target: str | None = None) -> dict:
    dest = dest.resolve()
    if dest.is_relative_to(get_settings().data_dir):
        raise ValueError(f"{dest} is inside the data folder: back up somewhere else")
    db = snapshot(dest, keep)
    photos = copy_media(dest)
    if target:
        push(dest, target)
    log.info("backup: %s, %d new photos%s", db.name, photos, f", pushed to {target}" if target else "")
    return {"database": db, "photos": photos}


PROBE = """
import json
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sentinel_server.app import create_app
from sentinel_server.db import session_scope
from sentinel_server.models import Capture, Track, Trap, User
from sentinel_server.settings import get_settings
with TestClient(create_app()) as c:
    health = c.get("/healthz").json()
with session_scope() as db:
    caps = list(db.scalars(select(Capture).order_by(Capture.captured_at.desc()).limit(50)))
    media = get_settings().media_dir
    out = {"healthz": health, "traps": db.scalar(select(func.count(Trap.id))),
           "users": db.scalar(select(func.count(User.id))), "photos": db.scalar(select(func.count(Capture.id))),
           "insects": db.scalar(select(func.count(Track.id))),
           "newest_photo": caps[0].captured_at.isoformat() if caps else None,
           "recent_photo_files": [sum((media / c.image_path).is_file() for c in caps), len(caps)]}
print(json.dumps(out))
"""


def try_restore(folder: Path) -> dict:
    """Start the server on the newest snapshot in `folder` (with its photos) in a scratch folder, and read back
    what it holds. Raises RuntimeError when the backup can't be used."""
    snaps = sorted(Path(folder).glob("sentinel-*.db"))
    if not snaps:
        raise RuntimeError(f"no sentinel-*.db snapshot in {folder}")
    snap = snaps[-1]
    con = sqlite3.connect(f"file:{snap}?mode=ro", uri=True)
    try:
        ok = con.execute("PRAGMA integrity_check").fetchone()[0]
    except sqlite3.DatabaseError as e:
        ok = str(e)
    finally:
        con.close()
    if ok != "ok":
        raise RuntimeError(f"{snap.name} is damaged: {ok}")
    with tempfile.TemporaryDirectory(prefix="sentinel-restore-") as tmp:
        data = Path(tmp)
        shutil.copy2(snap, data / "sentinel.db")
        if (Path(folder) / "media").is_dir():
            (data / "media").symlink_to((Path(folder) / "media").resolve(), target_is_directory=True)
        env = {**os.environ, "SENTINEL_DATA_DIR": str(data), "SENTINEL_CLASSIFIER": "none"}
        env.pop("SENTINEL_DATABASE_URL", None)  # the copy, never the live database
        r = subprocess.run([sys.executable, "-c", PROBE], env=env, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError(f"the server didn't start on {snap.name}: {r.stderr.strip().splitlines()[-1:]}")
    got = json.loads(r.stdout.strip().splitlines()[-1])
    if not got["healthz"].get("ok"):
        raise RuntimeError(f"the server started on {snap.name} but /healthz said {got['healthz']}")
    found, of = got["recent_photo_files"]
    if found < of:
        raise RuntimeError(f"{of - found} of the newest {of} photos are missing from the backup's media folder")
    return {"snapshot": snap.name, **got}
