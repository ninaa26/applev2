"""In winter, a farm whose traps all stopped sending photos weeks ago has put them away: the orchard page says the
season is over instead of calling every trap offline."""
from datetime import date, datetime
from types import SimpleNamespace

from sentinel_server.app import orchard_headline, season_over


def _rows(*last: datetime | None) -> list[dict]:
    return [{"health": {"state": "offline", "last": SimpleNamespace(received_at=t) if t else None}, "pheno": None}
            for t in last]


def test_winter_with_every_trap_quiet_for_two_weeks_is_the_end_of_the_season():
    rows = _rows(datetime(2026, 10, 1, 14), datetime(2026, 9, 20, 14), None)
    over = season_over(rows, datetime(2026, 12, 10, 12))
    assert over == date(2026, 10, 1)
    assert orchard_headline(rows, [], over) == "The 2026 season is over: the traps last sent photos on October 1."


def test_a_trap_still_sending_or_summer_is_not():
    assert season_over(_rows(datetime(2026, 12, 1, 14)), datetime(2026, 12, 10, 12)) is None  # 9 days: a fault
    assert season_over(_rows(datetime(2026, 6, 1, 14)), datetime(2026, 7, 10, 12)) is None  # July: offline
    assert season_over(_rows(None), datetime(2026, 12, 10, 12)) is None  # never sent one: not set up yet
    assert "offline" in orchard_headline(_rows(datetime(2026, 6, 1, 14)), [])
