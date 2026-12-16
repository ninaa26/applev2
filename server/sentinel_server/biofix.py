"""The farm's biofix dates on one page: a row per block, a column per pest, so a block with no biofix stands
out, and several blocks can be given the same date at once (Semios).

A biofix is still kept on each trap (Trap.biofix_date; empty means "from the catches"); a block's cell is
what its traps of that lure say. Setting a cell sets every trap of that lure in the block.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.orm import Session

from . import phenology
from .models import Block, Event, Trap
from .services import Farms, blocks, camera_traps, local_date, phenology_status, utcnow

PESTS = list(phenology.MODELS)  # CM, OFM, OBLR


@dataclass
class Cell:
    block: Block | None
    pest: str
    traps: list[tuple[Trap, dict]] = field(default_factory=list)  # each trap with its phenology_status

    @property
    def dates(self) -> list[date]:
        return sorted({s["biofix"] for _, s in self.traps if s.get("biofix")})

    @property
    def biofix(self) -> date | None:
        return self.dates[0] if self.dates else None

    @property
    def varies(self) -> bool:
        return len(self.dates) > 1

    @property
    def how(self) -> str:
        """set (by a person), catches, block (a late trap took the block's), mixed, or none."""
        kinds = {"set" if s.get("biofix_set") else "block" if s.get("biofix_from") else "catches"
                 for _, s in self.traps if s.get("biofix")}
        if not kinds:
            return "none"
        return kinds.pop() if len(kinds) == 1 else "mixed"

    @property
    def dd(self) -> float | None:
        got = [s["dd"] for _, s in self.traps if s.get("dd") is not None and s.get("biofix") == self.biofix]
        return max(got) if got else None

    @property
    def key(self) -> str:
        return f"{self.block.id if self.block else 0}:{self.pest}"


def table(db: Session, farms: Farms = None) -> dict:
    """Rows of cells for the page, and which pests have a biofix somewhere on the farm (so a missing one
    in another block stands out)."""
    by_block: dict[int | None, dict[str, Cell]] = {}
    names: dict[int | None, Block | None] = {b.id: b for b in blocks(db, farms)}
    for t in camera_traps(db, farms):
        if t.lure not in phenology.MODELS:
            continue
        names.setdefault(t.block_id, t.block)
        cells = by_block.setdefault(t.block_id, {})
        cells.setdefault(t.lure, Cell(t.block, t.lure)).traps.append((t, phenology_status(db, t) or {}))
    # Only the pests the farm traps for: a column of "No trap" for a lure nobody uses is noise.
    pests = [p for p in PESTS if any(p in cells for cells in by_block.values())] or PESTS[:1]
    rows: list[dict] = []
    for bid, block in sorted(names.items(), key=lambda kv: (kv[0] is None, kv[1].name if kv[1] else "")):
        cells = by_block.get(bid, {})
        rows.append({"block": block, "cells": [cells.get(p) or Cell(block, p) for p in pests]})
    started = {c.pest for cells in by_block.values() for c in cells.values() if c.biofix}
    return {"rows": rows, "pests": pests, "started": started, "today": local_date(utcnow()), "MODELS": phenology.MODELS}


def apply(db: Session, cells: list[Cell], when: date | None) -> int:
    """Give every trap in these cells the date (None: back to the date from its own catches). Returns how
    many traps changed; each change is recorded against its trap, as on the trap page."""
    n = 0
    for c in cells:
        for t, _ in c.traps:
            if t.biofix_date == when:
                continue
            t.biofix_date = when
            note = when.strftime("%b %-d, %Y") if when else "back to the date from the catches"
            db.add(Event(trap_id=t.id, farm_id=t.farm_id, kind="biofix_set",
                         payload={"note": f"{note} (farm biofix page)"}))
            n += 1
    return n
