"""The trap map (stage 9): one pin per camera trap with a place, coloured by its threshold state this week
(grey when the camera has gone quiet), sized and numbered by its catch, with the trap's sentence in the popup.

The page draws the pins with MapLibre over OpenFreeMap tiles, both from the internet; the list of traps under
the map is ordinary HTML, so the page still works when either can't load, and for anyone who can't use a map.
"""

from __future__ import annotations

import json
import math
from datetime import datetime

from sqlalchemy.orm import Session

from . import catches, thresholds
from .models import SPECIES_LABELS, Block, Trap, utcnow
from .services import local_date, phenology_status, trap_health

SHOWN = (("d7", "Past 7 days"), ("today", "Today"), ("season", "Season"))
SPACING_FT = 160  # Cornell: about 160 ft between traps for one pest (60 ft between traps for different pests)
FT = 0.3048


def pins(db: Session, traps: list[Trap], now: datetime | None = None) -> list[dict]:
    """Everything the map and the list need for each trap, as plain values (they go into the page as JSON)."""
    now = now or utcnow()
    today = local_date(now)
    out = []
    for t in traps:
        counts = catches.trap_counts(db, t, today).counts
        health = trap_health(db, t)
        silent = health["state"] in ("offline", "never")
        level = thresholds.Level("") if silent else thresholds.rule(db, t).level(counts.get("d7"))
        pheno = phenology_status(db, t)
        last = health.get("last")
        out.append({
            "id": t.id, "name": t.name or t.id, "lat": t.lat, "lon": t.lon,
            "block": t.block.name if t.block else "", "pest": t.lure, "pest_label": SPECIES_LABELS.get(t.lure, t.lure),
            "counts": {k: counts.get(k) for k, _ in SHOWN},
            "state": "silent" if silent else (level.state or "none"),
            "state_text": "Camera quiet" if silent else {
                "act": "Over the act figure", "disrupted": "Disruption may be failing", "watch": "At the watch figure",
                "ok": "Under the threshold"}.get(level.state, "No threshold"),
            "outlook": pheno["outlook"]["headline"] if pheno and pheno.get("outlook") else "",
            "last": last.received_at.isoformat() + "Z" if last else None,
        })
    return out


def centre(placed: list[dict]) -> tuple[float, float] | None:
    if not placed:
        return None
    return (sum(p["lat"] for p in placed) / len(placed), sum(p["lon"] for p in placed) / len(placed))


MAX_POINTS = 200
ACRE_M2 = 4046.8564224


def parse_shape(text: str) -> list[list[float]] | None:
    """A block outline sent by the map: JSON [[lon, lat], ...], 3 to MAX_POINTS corners. Empty clears it.
    Raises ValueError on anything else. A closing corner repeating the first is dropped."""
    if not text.strip():
        return None
    try:
        pts = json.loads(text)
        ring = [[round(float(lon), 6), round(float(lat), 6)] for lon, lat in pts]
    except (ValueError, TypeError):
        raise ValueError("The outline didn't come through as corners. Draw it again.") from None
    if len(ring) > 1 and ring[0] == ring[-1]:
        ring.pop()
    if not 3 <= len(ring) <= MAX_POINTS:
        raise ValueError(f"A block needs 3 to {MAX_POINTS} corners.")
    if not all(-180 <= lon <= 180 and -90 <= lat <= 90 and math.isfinite(lon) and math.isfinite(lat) for lon, lat in ring):
        raise ValueError("A corner is off the map.")
    return ring


def acres(ring: list[list[float]]) -> float:
    """The outline's area: flat-earth shoelace around its middle (fine at orchard size)."""
    lat0 = math.radians(sum(p[1] for p in ring) / len(ring))
    xy = [(math.radians(lon) * 6371008.8 * math.cos(lat0), math.radians(lat) * 6371008.8) for lon, lat in ring]
    twice = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(xy, xy[1:] + xy[:1], strict=True))
    return abs(twice) / 2 / ACRE_M2


def shapes(blocks: list[Block]) -> dict:
    """The drawn blocks as GeoJSON for the map."""
    feats = []
    for b in blocks:
        if b.shape:
            feats.append({"type": "Feature", "id": b.id,
                          "properties": {"id": b.id, "name": b.name, "acres": round(acres(b.shape), 1)},
                          "geometry": {"type": "Polygon", "coordinates": [b.shape + [b.shape[0]]]}})
    return {"type": "FeatureCollection", "features": feats}


def cover_radius_m() -> float:
    """The circle each trap covers at Cornell's one trap per ACRES_PER_TRAP_DISRUPTED acres (about 80 m for 5)."""
    from .services import ACRES_PER_TRAP_DISRUPTED
    return math.sqrt(ACRES_PER_TRAP_DISRUPTED * ACRE_M2 / math.pi)


def metres(a: dict, b: dict) -> float:
    lat0 = math.radians((a["lat"] + b["lat"]) / 2)
    dx = math.radians(b["lon"] - a["lon"]) * 6371008.8 * math.cos(lat0)
    dy = math.radians(b["lat"] - a["lat"]) * 6371008.8
    return math.hypot(dx, dy)


def too_close(placed: list[dict]) -> list[dict]:
    """Pairs of traps for the same pest closer than Cornell's spacing: they'll draw from the same moths."""
    out = []
    for i, a in enumerate(placed):
        for b in placed[i + 1:]:
            if a["pest"] == b["pest"] and (d := metres(a, b)) < SPACING_FT * FT:
                out.append({"a": a, "b": b, "m": round(d), "ft": round(d / FT)})
    return out
