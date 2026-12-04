"""Downloads: catches per trap per day, per trap per week in the trap network's layout, and the biofix sheet;
as CSV or Excel. A day or week with no usable photo is written "-", never 0 (see catches.py)."""

from __future__ import annotations

import csv
import io
from datetime import date, timedelta

from sqlalchemy.orm import Session

from . import catches
from .models import PESTS, SPECIES_LABELS, Trap

NOT_WATCHED = "-"
DAILY_LABELS = [*PESTS, "other_moth", "unclassified"]


def _site(trap: Trap) -> tuple[str, str, str]:
    return (trap.block.name if trap.block else "", trap.id, trap.name)


def daily_rows(db: Session, traps: list[Trap], start: date, end: date) -> tuple[list[str], list[list]]:
    head = ["block", "trap", "trap name", "date", "photo that day", *DAILY_LABELS]
    rows = []
    for trap in traps:
        seen = catches.watched_days(db, trap.id, start, end)
        daily = catches.daily_catches(db, trap.id, start, end)
        for i in range((end - start).days + 1):
            d = start + timedelta(days=i)
            if d in seen:
                rows.append([*_site(trap), d.isoformat(), "yes", *(daily[d][k] for k in DAILY_LABELS)])
            else:
                rows.append([*_site(trap), d.isoformat(), "no", *([NOT_WATCHED] * len(DAILY_LABELS))])
    return head, rows


def weekly_rows(db: Session, traps: list[Trap], start: date, end: date, species: list[str],
                per_day: bool = False) -> tuple[list[str], list[list]]:
    """The network's layout: one row per trap, species and week (Monday to Sunday, named by its Sunday)."""
    first, last = catches.week_ending(start), catches.week_ending(end)
    weeks = [first + timedelta(weeks=i) for i in range((last - first).days // 7 + 1)]
    head = ["block", "trap", "trap name", "species", "week ending", "moths a day" if per_day else "moths",
            "days with a photo"]
    rows = []
    for trap in traps:
        for sp in species:
            tw = catches.trap_weeks(db, trap, sp, weeks, per_day)
            for w in weeks:
                n = tw.counts[w]
                rows.append([*_site(trap), sp, w.isoformat(), NOT_WATCHED if n is None else n, tw.days[w]])
    return head, rows


def biofix_rows(db: Session, traps: list[Trap], season: int) -> tuple[list[str], list[list]]:
    head = ["block", "trap", "trap name", "species", "first capture", "sustained capture (biofix)", "biofix set by"]
    rows = []
    for trap in traps:
        c = catches.capture_dates(db, trap, season)
        rows.append([*_site(trap), c["species"], c["first"].isoformat() if c["first"] else "",
                     c["sustained"].isoformat() if c["sustained"] else "",
                     "" if not c["sustained"] else "a person" if c["sustained_set"] else "the catches"])
    return head, rows


def as_csv(head: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(head)
    w.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")  # the BOM makes Excel read it as UTF-8


def as_xlsx(head: list[str], rows: list[list], title: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    ws.append(head)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for r in rows:
        ws.append(r)
    ws.freeze_panes = "A2"
    for i, h in enumerate(head, start=1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = max(10, len(h) + 2)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


SPECIES_NAMES = {k: SPECIES_LABELS[k] for k in PESTS}
