"""Comparing traps (stage 9): one chart per pest with a line per trap, or per block (the average per trap over
the block's traps with a photo that week), weekly counts across the season, as the Cornell trap network's
dashboard draws them. A week with no usable photo is a gap in the line, not a zero.

Drawn here as SVG (no chart library); each chart has its numbers in a table under it too.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import catches, thresholds
from .models import SPECIES_LABELS, Capture, Trap

SPANS = {"season": "May to September", "year": "Whole year"}
# Eight colours that stay apart for most colour vision (Okabe-Ito order, then two of Tol's), checked on the cream
# and the espresso backgrounds; past eight the lines repeat dashed.
COLOURS = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#882255", "#999933")


@dataclass
class Series:
    name: str
    href: str
    values: list[float | None]
    colour: str
    dashed: bool = False
    n_traps: int = 1


@dataclass
class Compare:
    pest: str
    label: str
    weeks: list[date]
    series: list[Series]
    act: float | None = None
    watch: float | None = None
    ymax: float = 1
    paths: list[dict] = field(default_factory=list)

    @property
    def has_data(self) -> bool:
        return any(v is not None for s in self.series for v in s.values)


def weeks_for(year: int, span: str, today: date) -> list[date]:
    start, end = (date(year, 5, 1), date(year, 9, 30)) if span == "season" else (date(year, 1, 1), date(year, 12, 31))
    first, last = catches.week_ending(start), min(catches.week_ending(end), catches.week_ending(today))
    return [first + timedelta(weeks=i) for i in range((last - first).days // 7 + 1)] if last >= first else []


def years(db: Session, traps: list[Trap], today: date) -> list[int]:
    """Years with photos from these traps, newest first; this year always."""
    first = db.scalar(select(func.min(Capture.captured_at)).where(Capture.trap_id.in_([t.id for t in traps])))
    return list(range(today.year, (first.year if first else today.year) - 1, -1))


def build(db: Session, traps: list[Trap], pest: str, weeks: list[date], by: str = "trap") -> Compare:
    mine = sorted((t for t in traps if t.lure == pest), key=lambda t: ((t.block.name if t.block else "~"), t.name or t.id))
    rows = [catches.trap_weeks(db, t, pest, weeks) for t in mine] if weeks else []
    series: list[Series] = []
    if by == "block":
        groups: dict[str, list] = {}
        for r in rows:
            groups.setdefault(r.trap.block.name if r.trap.block else "No block", []).append(r)
        for name, rs in groups.items():
            series.append(Series(name, f"/weeks?species={pest}", [catches.average(rs, w).value for w in weeks], "",
                                 n_traps=len(rs)))
    else:
        series = [Series(r.trap.name or r.trap.id, f"/traps/{r.trap.id}", [r.counts.get(w) for w in weeks], "")
                  for r in rows]
    for i, s in enumerate(series):
        s.colour, s.dashed = COLOURS[i % len(COLOURS)], i >= len(COLOURS)
    fig = thresholds.for_block(None, pest) or {}
    top = max([v for s in series for v in s.values if v is not None] + [fig.get("act") or 0, 1])
    return Compare(pest=pest, label=SPECIES_LABELS.get(pest, pest), weeks=weeks, series=series,
                   act=fig.get("act"), watch=fig.get("watch"), ymax=_nice(top))


def _nice(v: float) -> float:
    for step in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500, 1000):
        if v <= step * 5:
            return float(step * (int(v // step) + (1 if v % step else 0)) or step)
    return float(v)


def geometry(c: Compare, width: int, height: int = 260) -> dict:
    """Where everything goes in an SVG of this width. A missing week breaks a line into pieces; a week on its
    own between gaps is a dot."""
    left, right, top, bottom = 34, 12, 12, 28
    w, h = width - left - right, height - top - bottom
    n = max(len(c.weeks) - 1, 1)

    def x(i: int) -> float:
        return round(left + w * i / n, 1)

    def y(v: float) -> float:
        return round(top + h * (1 - v / c.ymax), 1)

    lines = []
    for s in c.series:
        pieces: list[list[tuple[float, float]]] = [[]]
        for i, v in enumerate(s.values):
            if v is None:
                if pieces[-1]:
                    pieces.append([])
            else:
                pieces[-1].append((x(i), y(v)))
        lines.append({"s": s, "paths": [" ".join(f"{'M' if j == 0 else 'L'}{px},{py}" for j, (px, py) in enumerate(p))
                                        for p in pieces if len(p) > 1],
                      "dots": [p[0] for p in pieces if len(p) == 1]})
    parts = next((k for k in (4, 5, 2, 3) if (c.ymax / k).is_integer()), 4)  # whole-number ticks where it can
    ticks = [c.ymax * k / parts for k in range(parts + 1)]
    every = max(1, round(len(c.weeks) / (width / 64)))  # a date label about every 64 px
    return {"width": width, "height": height, "left": left, "right": width - right, "top": top, "base": top + h,
            "lines": lines, "yticks": [(y(t), f"{t:g}") for t in ticks],
            "xticks": [(x(i), wk.strftime("%b %-d")) for i, wk in enumerate(c.weeks) if i % every == 0],
            "act": y(c.act) if c.act is not None and c.act <= c.ymax else None,
            "watch": y(c.watch) if c.watch is not None and c.watch <= c.ymax else None}
