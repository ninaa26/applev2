"""What a spray covers: the days it lasts laid over the pest's stages, for sprays entered and for a what if."""
from datetime import date

from sentinel_server import chart

STAGES = [(date(2026, 6, 1), date(2026, 6, 4), "1st flight"), (date(2026, 6, 5), date(2026, 6, 19), "Egg laying"),
          (date(2026, 6, 20), date(2026, 6, 30), "Egg hatch")]  # the last runs on past the projection


def test_coverage_counts_the_days_in_each_stage():
    cov = chart.coverage(STAGES, date(2026, 6, 3), date(2026, 6, 22))
    assert [(c.name, c.days, c.whole) for c in cov] == [("1st flight", 2, False), ("Egg laying", 15, True),
                                                        ("Egg hatch", 3, False)]
    assert chart.coverage(STAGES, date(2026, 7, 5), date(2026, 7, 9)) == []


def test_coverage_in_words():
    first, last = date(2026, 6, 3), date(2026, 6, 22)
    text = chart.coverage_text(chart.coverage(STAGES, first, last), first, last, STAGES)
    assert text == ("Covers 1st flight (2 of 4 days, Jun 1 to Jun 4), egg laying (all 15 days, Jun 5 to Jun 19) "
                    "and egg hatch (3 days of it so far, from Jun 20).")
    first, last = date(2026, 6, 28), date(2026, 7, 5)
    assert chart.coverage_text(chart.coverage(STAGES, first, last), first, last, STAGES).endswith(
        "Past Jun 30 the degree days aren't known yet.")
    assert "outside the stages" in chart.coverage_text([], date(2026, 5, 1), date(2026, 5, 3), STAGES)
    assert chart.coverage_text([], first, last, []).startswith("No biofix yet")
