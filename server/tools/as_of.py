"""Run a sentinel-server command, or a script, as if the clock read another time: for demos and screenshots of a
day in the season, on a copy of the data. Never point it at a live server's data folder.

    .venv/bin/python tools/as_of.py 2026-07-22T17:00 serve --no-worker --port 8012
    .venv/bin/python tools/as_of.py 2026-07-22T17:00 tools/sample_season.py BOXES.csv PHOTOS --until 2026-07-22

The time is local (SENTINEL_TZ) and keeps ticking from there. Each sentinel_server module, as it is imported,
gets subclasses of datetime and date whose now(), utcnow() and today() are shifted, in place of the names it
imported (they all do `from datetime import ...`). Nothing else changes: libraries keep the real clock, and
the shifted values are still datetimes and dates to them.
"""

from __future__ import annotations

import datetime as _dt
import importlib.abc
import importlib.machinery
import os
import runpy
import sys
import time
from zoneinfo import ZoneInfo

PACKAGE = "sentinel_server"


def shifted(shift: float) -> tuple[type, type]:
    class ShiftedDateTime(_dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromtimestamp(time.time() + shift, tz)

        @classmethod
        def utcnow(cls):
            return cls.fromtimestamp(time.time() + shift, _dt.UTC).replace(tzinfo=None)

        @classmethod
        def today(cls):
            return cls.fromtimestamp(time.time() + shift)

    class ShiftedDate(_dt.date):
        @classmethod
        def today(cls):
            return cls.fromtimestamp(time.time() + shift)

    return ShiftedDateTime, ShiftedDate


class _Finder(importlib.abc.MetaPathFinder):
    """Finds the package's modules as usual, then swaps the names once each has run."""

    def __init__(self, dt_cls: type, date_cls: type):
        self.swap = {_dt.datetime: dt_cls, _dt.date: date_cls}

    def find_spec(self, name, path, target=None):
        if name != PACKAGE and not name.startswith(PACKAGE + "."):
            return None
        spec = importlib.machinery.PathFinder.find_spec(name, path)
        if spec is None or spec.loader is None:
            return spec
        run, swap = spec.loader.exec_module, self.swap

        def exec_module(module):
            run(module)
            for k, v in list(vars(module).items()):
                if isinstance(v, type) and v in swap:
                    setattr(module, k, swap[v])

        spec.loader.exec_module = exec_module  # type: ignore[method-assign]
        return spec


def install(at_local: str, tz: str) -> float:
    """Shift the clock so that now is `at_local` (ISO, no zone) in `tz`; returns the shift in seconds."""
    if any(m == PACKAGE or m.startswith(PACKAGE + ".") for m in sys.modules):
        raise RuntimeError("install() must run before sentinel_server is imported")
    shift = _dt.datetime.fromisoformat(at_local).replace(tzinfo=ZoneInfo(tz)).timestamp() - time.time()
    sys.meta_path.insert(0, _Finder(*shifted(shift)))
    return shift


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    at, what, rest = sys.argv[1], sys.argv[2], sys.argv[3:]
    install(at, os.environ.get("SENTINEL_TZ", "America/New_York"))
    if what.endswith(".py"):
        sys.argv = [what, *rest]
        runpy.run_path(what, run_name="__main__")
    else:
        sys.argv = ["sentinel-server", what, *rest]
        runpy.run_module(f"{PACKAGE}.cli", run_name="__main__")


if __name__ == "__main__":
    main()
