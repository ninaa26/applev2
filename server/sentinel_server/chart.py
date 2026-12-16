"""A trap's timing chart: catches as bars, degree days since biofix as a line on a second axis (dotted past
today, projected at this week's rate), markers for first capture, biofix, new liners, lures and sprays,
shaded Modified PETE spray windows, and the threshold lines.

The data (`build`) is kept apart from the drawing (`geometry`), and the page also lists every number as text
under the chart, so nothing on it can only be read off a picture. The drawing is made twice, for a narrow
and a wide screen, so the labels stay readable on a phone instead of shrinking with the whole picture.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import catches, daily_weather, newa, phenology, sprays, thresholds
from .models import Card, Event, Lure, Trap
from .services import counted_tracks, local_date, phenology_status, utcnow, weather_days

PERIODS = {"7": "7 days", "30": "30 days", "season": "Season"}
MODES = {"daily": "Per day", "total": "Running total", "avg": "7-day average"}
PROJECT_DAYS = 7  # how far past today the degree-day line is projected

# The strip above the chart names the stage the pest is in, from degree days since biofix. Each stage starts at
# one of the model's cited points (phenology.MODELS); it is named for what begins there, and earlier stages
# can carry on under it (moths still fly while eggs hatch).
STAGES = {
    "CM": ((0, "1st flight"), (50, "Egg laying"), (220, "Egg hatch"), (1260, "2nd generation")),
    "OFM": ((0, "1st flight"), (50, "Egg laying"), (200, "Egg hatch"), (965, "Next flight")),
    "OBLR": ((0, "Flight"), (350, "Egg hatch"), (600, "Larvae in terminals")),
}


def stage_at(lure: str, dd: float) -> str:
    name = ""
    for start, label in STAGES.get(lure, ()):
        if dd >= start:
            name = label
    return name


@dataclass
class Bar:
    start: date
    end: date
    n: float | None  # None: no usable photo in it
    sure: int = 0
    unsure: int = 0  # still the model's unsure guess, waiting for a person
    today: bool = False  # the day (or week) isn't over
    level: str = ""  # threshold level, weekly bars only

    @property
    def label(self) -> str:
        if self.start == self.end:
            return self.start.strftime("%b %-d")
        return f"{self.start.strftime('%b %-d')} to {self.end.strftime('%b %-d')}"


@dataclass
class Marker:
    on: date
    kind: str  # first, biofix, liner, lure, spray
    text: str


@dataclass
class Chart:
    trap: Trap
    start: date
    end: date  # the last day with data (today at most)
    unit: str  # day or week
    mode: str
    bars: list[Bar]
    dd: dict[date, float] = field(default_factory=dict)  # cumulative DD since biofix, measured days
    dd_projected: dict[date, float] = field(default_factory=dict)
    markers: list[Marker] = field(default_factory=list)
    bands: list[tuple[date, date, str]] = field(default_factory=list)
    covers: list[tuple[date, date, str]] = field(default_factory=list)  # the days each spray lasts
    lines: list[tuple[float, str]] = field(default_factory=list)  # (moths, watch|act)
    biofix: date | None = None
    model: phenology.PestModel | None = None
    rate: float | None = None  # DD a day this week, used for the projection when there is no forecast
    forecast: bool = False  # the projection follows Open-Meteo's forecast
    temps: dict[date, tuple[float, float]] = field(default_factory=dict)  # each day's high and low, °F
    temps_forecast: set[date] = field(default_factory=set)  # which of those are forecast
    stages: list[tuple[date, date, str]] = field(default_factory=list)  # from, to, name
    dd_station: dict[date, float] = field(default_factory=dict)  # the nearest NEWA station's DD since biofix
    station: dict | None = None  # that station (id, name, km, affiliation)
    title: str = ""  # set for the orchard's chart: what it is, in place of the trap's name
    n_traps: int = 1  # how many traps the bars average over

    @property
    def last_day(self) -> date:
        return max([self.end, *self.dd_projected]) if self.dd_projected else self.end

    @property
    def watched(self) -> list[Bar]:
        return [b for b in self.bars if b.n is not None]

    @property
    def stats(self) -> dict:
        new = sum(b.sure + b.unsure for b in self.bars)
        vals: list[float] = [b.n for b in self.watched if not b.today and b.n is not None] or \
            [b.n for b in self.watched if b.n is not None]
        return {"new": new, "least": min(vals) if vals else None, "most": max(vals) if vals else None,
                "average": round(sum(vals) / len(vals), 1) if vals else None,
                "unsure": sum(b.unsure for b in self.bars), "missing": sum(b.n is None for b in self.bars)}


def period_dates(period: str, today: date, start: date | None = None, end: date | None = None) -> tuple[date, date]:
    if start and end:
        start, end = min(start, end), min(max(start, end), today)
        return start, end
    if period == "season":
        return date(today.year, 1, 1), today
    return today - timedelta(days=(7 if period == "7" else 30) - 1), today


def build(db: Session, trap: Trap, start: date, end: date, mode: str = "daily", unit: str = "") -> Chart:
    today = local_date(utcnow())
    mode = mode if mode in MODES else "daily"
    unit = unit if unit in ("day", "week") else "week" if (end - start).days > 62 else "day"
    if unit == "week":
        mode = "daily" if mode == "avg" else mode
    seen = catches.watched_days(db, trap.id, start - timedelta(days=6), end)
    sure: dict[date, int] = {}
    unsure: dict[date, int] = {}
    since = datetime.combine(start - timedelta(days=7), datetime.min.time())
    for t in counted_tracks(db, trap.id, since):
        if t.label != trap.lure:
            continue
        d = local_date(t.first_seen_at)
        bucket = sure if (t.reviewed or t.review_status == "auto") else unsure
        bucket[d] = bucket.get(d, 0) + t.n_insects

    rule = thresholds.rule(db, trap)
    bars: list[Bar] = []
    if unit == "day":
        days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
        for d in days:
            s, u = sure.get(d, 0), unsure.get(d, 0)
            bars.append(Bar(d, d, (s + u) if d in seen else None, s, u, today=d == today))
        if mode == "avg":
            for b in bars:
                window = [b.start - timedelta(days=i) for i in range(7)]
                n_seen = sum(d in seen for d in window)
                b.n = round(sum(sure.get(d, 0) + unsure.get(d, 0) for d in window) / n_seen, 1) if n_seen else None
    else:
        first = catches.week_ending(start)
        for i in range((catches.week_ending(end) - first).days // 7 + 1):
            w = first + timedelta(weeks=i)
            in_week = [w - timedelta(days=k) for k in range(7)]
            s = sum(sure.get(d, 0) for d in in_week)
            u = sum(unsure.get(d, 0) for d in in_week)
            watched = any(d in seen for d in in_week)
            bar = Bar(w - timedelta(days=6), w, (s + u) if watched else None, s, u, today=w >= today)
            if mode == "daily":
                bar.level = rule.level(bar.n, w).state
            bars.append(bar)
    if mode == "total":
        run = 0.0
        for b in bars:
            run += b.sure + b.unsure
            b.n = run if b.n is not None or run else b.n

    chart = Chart(trap, start, end, unit, mode, bars)
    fig = thresholds.for_block(trap.block, trap.lure)
    if unit == "week" and mode == "daily" and fig and not rule.masked:
        later = rule.later_from is not None
        chart.lines = [(fig["watch_later" if later and "watch_later" in fig else "watch"], "watch"),
                       (fig["act_later" if later and "act_later" in fig else "act"], "act")]

    # Degree days since biofix, and the projection past today at this week's rate.
    status = phenology_status(db, trap)
    weather, _ = weather_days(db, trap.id)
    ahead = daily_weather.forecast(db, daily_weather.trap_place(db, trap))
    if status and status.get("biofix"):
        model, biofix = status["model"], status["biofix"]
        chart.model, chart.biofix = model, biofix
        total, d = 0.0, biofix
        while d <= end:
            if d in weather:
                total += phenology.be_degree_days(*weather[d], model.base_f)
            if d >= start:
                chart.dd[d] = round(total, 1)
            d += timedelta(days=1)
        chart.rate = phenology.recent_dd_per_day(weather, today, model.base_f)
        # The nearest NEWA station's degree days from the same biofix, to check ours against a real place.
        station = newa.for_trap(db, trap)
        sdays = newa.days(db, station["id"]) if station else {}
        if sdays:
            chart.station, s_total, d = station, 0.0, biofix
            while d <= end:
                if d in sdays:
                    s_total += phenology.be_degree_days(*sdays[d], model.base_f)
                    if d >= start:
                        chart.dd_station[d] = round(s_total, 1)
                d += timedelta(days=1)
        if end == today and chart.dd and ahead:  # the forecast, where there is one
            chart.forecast = True
            run = total
            for i in range(1, PROJECT_DAYS + 1):
                d = today + timedelta(days=i)
                if d not in ahead:
                    break
                run += phenology.be_degree_days(*ahead[d], model.base_f)
                chart.dd_projected[d] = round(run, 1)
        elif end == today and chart.rate is not None and chart.dd:  # else this week's rate carried on
            for i in range(1, PROJECT_DAYS + 1):
                chart.dd_projected[today + timedelta(days=i)] = round(total + chart.rate * i, 1)
        if trap.lure == "CM" and fig and not rule.masked:
            weekly = catches.trap_weeks(db, trap, "CM", catches.season_weeks(today)).counts
            for win in thresholds.pete_windows(weekly, fig["act"], weather, today):
                if win["opened"]:
                    chart.bands.append((win["opened"], win["closed"] or today, "Spray window (Modified PETE)"))

    # Each day's high and low, measured to today and forecast after, across the whole drawing.
    d = bars[0].start if bars else start
    while d <= chart.last_day:
        if d < today or (d == today and d in weather):
            got = weather.get(d)
        else:
            got = ahead.get(d) or weather.get(d)
            if got and d not in weather:
                chart.temps_forecast.add(d)
        if got:
            chart.temps[d] = got
        d += timedelta(days=1)

    # The stage strip: consecutive days in the same stage, measured and projected alike.
    for day, v in sorted({**chart.dd, **chart.dd_projected}.items()):
        name = stage_at(trap.lure, v)
        if chart.stages and chart.stages[-1][2] == name and chart.stages[-1][1] == day - timedelta(days=1):
            chart.stages[-1] = (chart.stages[-1][0], day, name)
        elif name:
            chart.stages.append((day, day, name))

    dates = catches.capture_dates(db, trap, start.year)
    if dates["first"]:
        chart.markers.append(Marker(dates["first"], "first", "First catch"))
    if chart.biofix:
        chart.markers.append(Marker(chart.biofix, "biofix", "Biofix" + (" (set by a person)" if status and status.get("biofix_set") else "")))
    for card in db.scalars(select(Card).where(Card.trap_id == trap.id)):
        chart.markers.append(Marker(local_date(card.installed_at), "liner", "New liner"))
    for lure in db.scalars(select(Lure).where(Lure.trap_id == trap.id)):
        chart.markers.append(Marker(lure.put_in_on, "lure", f"New lure ({lure.kind})"))
    for e in db.scalars(select(Event).where(Event.trap_id == trap.id, Event.kind == "note_spray")):
        on = (e.payload or {}).get("on")
        try:
            chart.markers.append(Marker(date.fromisoformat(on) if on else local_date(e.at), "spray",
                                        "Spray: " + str((e.payload or {}).get("note", ""))[:60]))
        except ValueError:
            continue
    for sp in sprays.for_trap(db, trap):
        chart.markers.append(Marker(sp.on, "spray", f"Spray: {sp.product}"))
        if (last := sprays.until(sp)) is not None:
            chart.covers.append((sp.on, last, f"{sp.product} lasts to {last:%b %-d}"))
    chart.markers = sorted((m for m in chart.markers if start <= m.on <= chart.last_day), key=lambda m: m.on)
    chart.bands = [(max(a, start), min(b, chart.last_day), text) for a, b, text in chart.bands
                   if b >= start and a <= chart.last_day]
    chart.covers = [(max(a, start), min(b, chart.last_day), text) for a, b, text in chart.covers
                    if b >= start and a <= chart.last_day]
    return chart


def build_orchard(db: Session, traps: list[Trap], pest: str, start: date, end: date) -> Chart | None:
    """One chart for a pest across the orchard: each week's bar is the average per trap over the traps with a
    photo that week (traps are never added together), drawn against Cornell's thresholds. Degree days, stage,
    temperatures and biofix are those of the trap whose biofix came first (the farm's earliest), and the first
    catch is the earliest of any trap."""
    traps = [t for t in traps if t.lure == pest]
    if not traps:
        return None
    charts = [build(db, t, start, end, "daily", unit="week") for t in traps]
    base = min(charts, key=lambda c: (c.biofix is None, c.biofix or date.max, c.trap.id))
    later_from = thresholds.rule(db, base.trap).later_from
    fig = thresholds.for_block(None, pest)
    bars = []
    for i, b in enumerate(base.bars):
        week = [c.bars[i] for c in charts]
        seen = [w.n for w in week if w.n is not None]
        n = round(sum(seen) / len(seen), 1) if seen else None
        later = later_from is not None and b.end > later_from
        bars.append(Bar(b.start, b.end, n, sum(w.sure for w in week), sum(w.unsure for w in week), today=b.today,
                        level=thresholds.level(n, pest, None, later_flight=later).state))
    firsts = [m for c in charts for m in c.markers if m.kind == "first"]
    markers = ([min(firsts, key=lambda m: m.on)] if firsts else []) + [m for m in base.markers if m.kind == "biofix"]
    lines = []
    if fig:
        later = later_from is not None and "act_later" in fig
        lines = [(fig["watch_later" if later else "watch"], "watch"), (fig["act_later" if later else "act"], "act")]
    return replace(base, bars=bars, markers=sorted(markers, key=lambda m: m.on), bands=[], lines=lines,
                   dd_station={}, station=None,
                   title=f"{phenology.MODELS[pest].name if pest in phenology.MODELS else pest}, average per trap "
                         f"over {len(traps)} trap{'s' if len(traps) != 1 else ''}", n_traps=len(traps))


def span_temps(temps: dict[date, tuple[float, float]], a: date, b: date) -> tuple[float, float] | None:
    """The highest high and lowest low from a to b, for the table under the chart."""
    got = [v for d, v in temps.items() if a <= d <= b]
    return (max(h for h, _ in got), min(lo for _, lo in got)) if got else None


def nice_max(v: float) -> float:
    """A round top for an axis: 1, 2 or 5 times a power of ten, at least v."""
    if v <= 0:
        return 1
    p = 10 ** math.floor(math.log10(v))
    for m in (1, 2, 5, 10):
        if m * p >= v:
            return m * p
    return 10 * p


def flags(markers: list[Marker], x, day_w: float) -> list[dict]:
    """Labels for first catch and biofix at the top of the plot: one label when they fall on the same day,
    and the second dropped a line when they are close."""
    out: list[dict] = []
    for m in markers:
        if m.kind not in ("first", "biofix"):
            continue
        text = "Biofix" if m.kind == "biofix" else "First catch"
        if out and out[-1]["on"] == m.on:
            out[-1]["text"] = "First catch, biofix"
            continue
        row = 1 if out and abs(x(m.on) - out[-1]["x"]) < 60 and out[-1]["row"] == 0 else 0
        out.append({"x": x(m.on) + day_w / 2, "on": m.on, "text": text, "row": row})
    return out


def geometry(chart: Chart, width: int) -> dict:
    """Coordinates for one drawing of the chart, `width` units wide (the page draws a narrow and a wide one)."""
    narrow = width < 500
    left, right, top, bottom = (30, 34, 22, 40) if narrow else (40, 48, 26, 44)
    plot_h = (250 if narrow else 300) - top - bottom
    strip_h = 16 if chart.stages else 0  # the stage strip sits above the plot
    temp_h = (34 if narrow else 42) if chart.temps else 0  # the temperature band below it
    top += strip_h + (4 if strip_h else 0)
    height = top + plot_h + bottom + (temp_h + 8 if temp_h else 0)
    plot_w = width - left - right
    first, last = chart.start if chart.unit == "day" else chart.bars[0].start, chart.last_day
    if chart.unit == "week":
        last = max(last, chart.bars[-1].end)
    n_days = (last - first).days + 1

    def x(d: date) -> float:
        return left + plot_w * (d - first).days / n_days

    day_w = plot_w / n_days
    top_n = nice_max(max([b.n or 0 for b in chart.bars] + [v for v, _ in chart.lines] + [1]))

    def y(v: float) -> float:
        return top + plot_h * (1 - v / top_n)

    bars = []
    for b in chart.bars:
        x0 = x(b.start)
        w = day_w * ((b.end - b.start).days + 1)
        gap = min(2.0, w * 0.2)
        if b.n is None:
            bars.append({"bar": b, "x": x0 + gap / 2, "w": w - gap, "missing": True})
            continue
        h_total = plot_h * b.n / top_n
        share = (b.unsure / (b.sure + b.unsure)) if (b.sure + b.unsure) and chart.mode == "daily" else 0
        bars.append({"bar": b, "x": x0 + gap / 2, "w": w - gap, "y": top + plot_h - h_total, "h": h_total,
                     "h_unsure": h_total * share, "label_y": top + plot_h - h_total - 3,
                     "show_n": w >= (9 if narrow else 7) and b.n > 0})
    dd_all = {**chart.dd, **chart.dd_projected}
    dd_top = nice_max(max(list(dd_all.values()) + list(chart.dd_station.values()) + [1]))

    def ydd(v: float) -> float:
        return top + plot_h * (1 - v / dd_top)

    def path(points: dict[date, float]) -> str:
        return " ".join(f"{'M' if i == 0 else 'L'}{x(d) + day_w / 2:.1f},{ydd(v):.1f}"
                        for i, (d, v) in enumerate(sorted(points.items())))

    measured = path(chart.dd)
    proj_pts = dict(chart.dd_projected)
    if chart.dd and proj_pts:
        last_measured = max(chart.dd)
        proj_pts[last_measured] = chart.dd[last_measured]
    milestones: list[dict[str, Any]] = []
    if chart.model and dd_all:
        for m in chart.model.milestones:
            hit = next((d for d, v in sorted(dd_all.items()) if v >= m.dd), None)
            crossed_here = hit is not None and (hit == chart.biofix or dd_all.get(hit - timedelta(days=1), m.dd) < m.dd)
            if hit and crossed_here and m.dd <= dd_top:
                milestones.append({"x": x(hit) + day_w / 2, "y": ydd(m.dd), "text": m.short or m.label,
                                   "on": hit, "projected": hit in chart.dd_projected})
    for i, ms in enumerate(milestones):  # labels sit up and to the left; drop one that would touch the last
        ms["ty"] = ms["y"] - 8
        if i and abs(ms["x"] - milestones[i - 1]["x"]) < 110 and abs(ms["ty"] - milestones[i - 1]["ty"]) < 13:
            ms["ty"] = milestones[i - 1]["ty"] - 13
    # x labels: about 4 on a phone, 8 on a wide screen
    n_labels = 4 if narrow else 8
    step = max(1, math.ceil(n_days / n_labels))
    xlabels = [{"x": x(first + timedelta(days=i)) + day_w / 2, "text": (first + timedelta(days=i)).strftime("%b %-d")}
               for i in range(0, n_days, step)]
    stages = []
    for s_from, s_to, name in chart.stages:
        sx = x(s_from)
        sw = x(s_to) + day_w - sx
        stages.append({"x": sx, "w": sw, "text": name, "on": s_from, "to": s_to,
                       "show": sw >= len(name) * (5.6 if narrow else 6.0) + 8})
    base_y = top + plot_h
    temp = _temp_band(chart, x, day_w, base_y + 8, temp_h) if temp_h else {}
    today = local_date(utcnow())
    return {
        "width": width, "height": height, "left": left, "top": top, "plot_w": plot_w, "plot_h": plot_h,
        "narrow": narrow, "bars": bars, "top_n": top_n, "dd_top": dd_top,
        "yticks": [{"y": y(v), "text": f"{v:g}"} for v in (0, top_n / 2, top_n) if v == int(v)],
        "ddticks": [{"y": ydd(v), "text": f"{v:g}"} for v in (0, dd_top / 2, dd_top)] if dd_all else [],
        "dd_path": measured, "proj_path": path(proj_pts) if proj_pts else "",
        "station_path": path(chart.dd_station) if chart.dd_station else "",
        "milestones": milestones,
        "lines": [{"y": y(v), "v": v, "kind": k} for v, k in chart.lines],
        "markers": [{"x": x(m.on) + day_w / 2, "m": m} for m in chart.markers],
        "flags": flags(chart.markers, x, day_w),
        "bands": [{"x": x(a), "w": x(b) + day_w - x(a), "text": t} for a, b, t in chart.bands],
        "covers": [{"x": x(a), "w": x(b) + day_w - x(a), "text": t} for a, b, t in chart.covers],
        "today_x": x(today) + day_w / 2 if first <= today <= last else None,
        "xlabels": xlabels, "base_y": base_y, "xlabel_y": base_y + 16 + (temp_h + 8 if temp_h else 0),
        "stages": stages, "strip_y": top - strip_h - 4, "strip_h": strip_h, "temp": temp,
    }


def _temp_band(chart: Chart, x, day_w: float, y0: float, h: float) -> dict:
    """The day's low-to-high band in its own strip under the plot, on its own °F scale; forecast days lighter.
    A day with no temperatures breaks the band rather than being drawn across."""
    lows = [lo for _, lo in chart.temps.values()]
    highs = [hi for hi, _ in chart.temps.values()]
    lo_t, hi_t = math.floor(min(lows) / 10) * 10, math.ceil(max(highs) / 10) * 10
    hi_t = hi_t if hi_t > lo_t else lo_t + 10

    def ty(v: float) -> float:
        return y0 + h * (1 - (v - lo_t) / (hi_t - lo_t))

    runs: list[tuple[bool, list[date]]] = []
    for d in sorted(chart.temps):
        fc = d in chart.temps_forecast
        if runs and runs[-1][0] == fc and runs[-1][1][-1] == d - timedelta(days=1):
            runs[-1][1].append(d)
        else:
            if runs and fc and runs[-1][1][-1] == d - timedelta(days=1):  # join the forecast to the last day
                runs.append((fc, [runs[-1][1][-1], d]))
                continue
            runs.append((fc, [d]))
    shapes = []
    for fc, days in runs:
        if len(days) == 1:  # a lone day: a short bar so it still shows
            d = days[0]
            hi, lo = chart.temps[d]
            cx = x(d) + day_w / 2
            shapes.append({"forecast": fc, "d": f"M{cx - 1.5:.1f},{ty(hi):.1f}H{cx + 1.5:.1f}V{ty(lo):.1f}H{cx - 1.5:.1f}Z"})
            continue
        top = [f"{x(d) + day_w / 2:.1f},{ty(chart.temps[d][0]):.1f}" for d in days]
        foot = [f"{x(d) + day_w / 2:.1f},{ty(chart.temps[d][1]):.1f}" for d in reversed(days)]
        shapes.append({"forecast": fc, "d": "M" + " L".join(top + foot) + " Z"})
    return {"y": y0, "h": h, "shapes": shapes, "hi": hi_t, "lo": lo_t, "hi_y": ty(hi_t), "lo_y": ty(lo_t),
            "range": (min(lows), max(highs))}


# What a spray covered (stage 13c): the days a product lasts laid over the stage strip, for each spray on a block
# and for a spray only being thought about ("what if").

@dataclass
class Covered:
    name: str
    start: date  # the stage's first and last day (the last may be projected or still running)
    end: date
    days: int  # how many of its days the spray covers
    whole: bool


def season_stages(db: Session, trap: Trap, today: date | None = None) -> list[tuple[date, date, str]]:
    """The trap's stages from its biofix to the end of the degree-day projection."""
    today = today or local_date(utcnow())
    status = phenology_status(db, trap) or {}
    biofix = status.get("biofix")
    if not biofix:
        return []
    return build(db, trap, biofix, today).stages


def coverage(stages: list[tuple[date, date, str]], first: date, last: date) -> list[Covered]:
    """The stages the days first..last overlap, and by how many days."""
    out = []
    for a, b, name in stages:
        lo, hi = max(a, first), min(b, last)
        if lo <= hi:
            out.append(Covered(name, a, b, (hi - lo).days + 1, first <= a and b <= last))
    return out


def coverage_text(cov: list[Covered], first: date, last: date, stages: list[tuple[date, date, str]]) -> str:
    if not stages:
        return "No biofix yet, so no stages to lay it over."
    if not cov:
        return (f"{first:%b %-d} to {last:%b %-d} falls outside the stages worked out so far "
                f"({stages[0][0]:%b %-d} to {stages[-1][1]:%b %-d}).")
    def part(c: Covered) -> str:
        name = c.name if c.name[0].isdigit() else c.name.lower()
        if c.end == stages[-1][1]:  # the stage still running: its end is only where the projection stops
            return f"{name} ({c.days} day{'s' if c.days != 1 else ''} of it so far, from {c.start:%b %-d})"
        return (f"{name} ({'all' if c.whole else f'{c.days} of'} {(c.end - c.start).days + 1} days, "
                f"{c.start:%b %-d} to {c.end:%b %-d})")
    parts = [part(c) for c in cov]
    text = "Covers " + (", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]) + "."
    if last > stages[-1][1]:
        text += f" Past {stages[-1][1]:%b %-d} the degree days aren't known yet."
    return text
