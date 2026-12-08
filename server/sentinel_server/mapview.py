"""The trap map (stage 9): one pin per camera trap with a place, coloured by its threshold state this week
(grey when the camera has gone quiet), sized and numbered by its catch, with the trap's sentence in the popup.

The page draws the pins with MapLibre over OpenFreeMap tiles, both from the internet; the list of traps under
the map is ordinary HTML, so the page still works when either can't load, and for anyone who can't use a map.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from . import catches, thresholds
from .models import SPECIES_LABELS, Trap, utcnow
from .services import local_date, phenology_status, trap_health

SHOWN = (("d7", "Past 7 days"), ("today", "Today"), ("season", "Season"))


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
