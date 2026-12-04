"""The history behind a camera's health words: 30 days of battery, signal, and photos received against photos
due, one value a day, drawn on the server as SVG (_fleetchart.html). As with the timing chart, each is drawn
twice, narrow for phones and wide, so the labels stay readable, and every number is also listed as text."""

from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from . import health
from .models import Trap
from .services import BATTERY_LOW_V, local_date

WIDTHS = (340, 680)
HEIGHT = 150
LEFT, RIGHT, TOP, BOTTOM = 44, 10, 26, 24


def days_of(db: Session, trap: Trap, now: datetime) -> tuple[health.Health, list[dict[str, Any]]]:
    """The camera's health and one row a day for HISTORY_DAYS: due, got, battery (the day's lowest reading)
    and signal (the day's middle reading)."""
    h = health.camera(db, trap, now, history=True)
    bat: dict[date, list[float]] = defaultdict(list)
    sig: dict[date, list[int]] = defaultdict(list)
    for r in health.readings(db, trap.id, now - timedelta(days=health.HISTORY_DAYS)):
        d = local_date(r.at)
        if r.battery_v is not None:
            bat[d].append(r.battery_v)
        if r.rssi is not None:
            sig[d].append(r.rssi)
    rows = [{**row, "battery": min(bat[row["day"]]) if bat[row["day"]] else None,
             "rssi": round(statistics.median(sig[row["day"]])) if sig[row["day"]] else None} for row in h.days]
    return h, rows


@dataclass
class Geometry:
    width: int
    kind: str  # line or bars
    title: str
    unit: str
    plot_w: float = 0
    plot_h: float = HEIGHT - TOP - BOTTOM
    path: str = ""
    dots: list[dict] = field(default_factory=list)
    bars: list[dict] = field(default_factory=list)
    yticks: list[dict] = field(default_factory=list)
    lines: list[dict] = field(default_factory=list)  # reference lines: {y, text, kind}
    xlabels: list[dict] = field(default_factory=list)
    empty: bool = False

    @property
    def narrow(self) -> bool:
        return self.width == WIDTHS[0]

    left, top, height, base_y = LEFT, TOP, HEIGHT, HEIGHT - BOTTOM


def _frame(g: Geometry, rows: list[dict], lo: float, hi: float, ticks: list[float], fmt: str):
    g.plot_w = g.width - LEFT - RIGHT
    step = g.plot_w / len(rows)

    def y(v: float) -> float:
        return TOP + g.plot_h * (1 - (min(max(v, lo), hi) - lo) / (hi - lo))

    g.yticks = [{"y": y(t), "text": fmt.format(t)} for t in ticks]
    picks = (0, len(rows) // 2, len(rows) - 1)
    g.xlabels = [{"x": LEFT + (i + 0.5) * step, "text": rows[i]["day"].strftime("%b %-d")} for i in picks]
    return step, y


def line(rows: list[dict], key: str, width: int, title: str, unit: str, lo: float, hi: float, ticks: list[float],
         refs: list[tuple[float, str, str]], fmt: str) -> Geometry:
    """A line through each day's value, broken where a day has none, with reference lines (value, text, kind)."""
    g = Geometry(width, "line", title, unit)
    step, y = _frame(g, rows, lo, hi, ticks, fmt)
    parts, pen = [], False
    for i, r in enumerate(rows):
        v = r[key]
        if v is None:
            pen = False
            continue
        x = LEFT + (i + 0.5) * step
        parts.append(f"{'L' if pen else 'M'}{x:.1f},{y(v):.1f}")
        g.dots.append({"x": x, "y": y(v), "text": f"{r['day'].strftime('%b %-d')}: {fmt.format(v)} {unit}"})
        pen = True
    g.path = " ".join(parts)
    g.lines = [{"y": y(v), "text": t, "kind": k} for v, t, k in refs]
    g.empty = not g.dots
    return g


def photo_bars(rows: list[dict], width: int) -> Geometry:
    """One bar a day as tall as the photos due, filled for the ones received."""
    top = max([r["due"] for r in rows] + [1])
    g = Geometry(width, "bars", "Photos received of those due", "photos")
    step, y = _frame(g, rows, 0, top, sorted({0, top // 2, top}), "{:.0f}")
    w = max(1.0, step * 0.7)
    for i, r in enumerate(rows):
        x = LEFT + i * step + (step - w) / 2
        g.bars.append({"x": x, "w": w, "y_due": y(r["due"]), "y_got": y(r["got"]), "due": r["due"], "got": r["got"],
                       "short": r["got"] < r["due"],
                       "text": f"{r['day'].strftime('%b %-d')}: {r['got']} of {r['due']} photos"})
    g.empty = not any(r["due"] for r in rows)
    return g


def charts(rows: list[dict]) -> list[dict]:
    """The three charts, each at both widths: [{key, title, narrow, wide}]."""
    out = []
    for key, title, make in (
        ("photos", "Photos received of those due", lambda w: photo_bars(rows, w)),
        ("battery", "Battery", lambda w: line(rows, "battery", w, "Battery", "V", 3.3, 4.3, [3.4, 3.8, 4.2],
                                              [(BATTERY_LOW_V, "Low", "warn"), (health.BATTERY_DEAD_V, "Flat", "crit")], "{:.2f}")),
        ("signal", "Signal", lambda w: line(rows, "rssi", w, "Signal", "dBm", -95, -40, [-90, -67, -45],
                                            [(health.SIGNAL_WEAK_DBM, "Weak", "warn")], "{:.0f}")),
    ):
        out.append({"key": key, "title": title, "narrow": make(WIDTHS[0]), "wide": make(WIDTHS[1])})
    return out
