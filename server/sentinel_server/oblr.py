"""Obliquebanded leafroller sequential sampling (stage 10b): look at 10 sites a tree, tree after tree, and
stop as soon as the running count says treat or don't treat, at 100 sites at most.

The stop lines are Cornell's published charts, read off the figures in Cornell Info Bulletin 231
(Appendices 5 and 10, mirrored at https://eap.mcgill.ca/CPAP_7.htm), whose numbers agree with the 1993
Cornell Recommendations as quoted at https://www.virginiafruit.ento.vt.edu/oblr.html. Neither gives a
formula, only the stepped lines, so they are kept here as tables by sites sampled. Read Dec 8 2026; check
them against the current Cornell Tree Fruit Guidelines chart when it can be had.

- The count is of sites infested (a cluster or terminal with a larva), not of larvae.
- Treat when the infested count reaches the treat line; stop without treating when it is at or under the
  don't-treat line. At 100 sites, anything short of the treat line is don't treat (the bulletin: reaching
  "the intersection of the two lines by the 100th sample" counts as don't treat).
- Bloom: bud clusters or expanding terminals, 3%. Summer: expanding terminals, 3% for fresh fruit and 10%
  for processing fruit, from about 600 degree days (base 43 °F) after the first catch; after a don't
  treat, sample again 3 to 5 days (about 100 degree days) later, and a second don't treat means no spray
  for that generation.
"""

from __future__ import annotations

from dataclasses import dataclass

PER_TREE = 10
MAX_SITES = 100


@dataclass(frozen=True)
class Plan:
    key: str
    label: str
    sites: str  # what is looked at, plural
    percent: int
    treat: dict[int, int]  # sites sampled -> treat at this many infested or more
    dont: dict[int, int]  # sites sampled -> don't treat at this many or fewer (no entry: keep going)
    when: str


_TREAT_3 = {10: 2, 20: 2} | {n: 3 for n in range(30, 101, 10)}
_DONT_3 = {60: 1, 70: 1, 80: 1, 90: 2, 100: 2}
PLANS = {
    "bloom": Plan("bloom", "Bloom", "bud clusters or expanding terminals", 3, _TREAT_3, _DONT_3,
                  "From pink to bloom, for larvae that wintered over."),
    "summer": Plan("summer", "Summer, fresh fruit", "expanding terminals", 3, _TREAT_3, _DONT_3,
                   "At about 600 degree days (base 43 °F) after the first leafroller catch."),
    "processing": Plan("processing", "Summer, processing fruit", "expanding terminals", 10,
                       {10: 5, 20: 6, 30: 7, 40: 8, 50: 9} | {n: 10 for n in range(60, 101, 10)},
                       {40: 1, 50: 2, 60: 3, 70: 4, 80: 5, 90: 6, 100: 6},
                       "At about 600 degree days (base 43 °F) after the first leafroller catch."),
}
RESULTS = {"treat": "Treat", "dont": "Don't treat", "continue": "Keep sampling"}


def decide(plan: Plan, trees: list[int]) -> tuple[str, int, int]:
    """(result, sites sampled, sites infested) after these trees, each the count of its 10 sites infested.
    The result is 'treat', 'dont' or 'continue'."""
    sampled, infested = PER_TREE * len(trees), sum(trees)
    if not trees:
        return "continue", 0, 0
    if infested >= plan.treat[min(sampled, MAX_SITES)]:
        return "treat", sampled, infested
    if sampled >= MAX_SITES or (sampled in plan.dont and infested <= plan.dont[sampled]):
        return "dont", sampled, infested
    return "continue", sampled, infested


def parse_trees(text: str) -> list[int]:
    """'0,1,0' from the sampling page, checked: whole numbers 0 to 10, at most 10 trees."""
    try:
        trees = [int(x) for x in text.split(",") if x.strip()]
    except ValueError:
        raise ValueError("The tree counts didn't come through. Start the sample again.") from None
    if not trees or len(trees) > MAX_SITES // PER_TREE or not all(0 <= n <= PER_TREE for n in trees):
        raise ValueError("Each tree is 0 to 10 sites infested, for 1 to 10 trees.")
    return trees


def tables() -> dict:
    """The stop lines for the page's script, which shows the result as each tree is entered."""
    return {k: {"treat": p.treat, "dont": p.dont} for k, p in PLANS.items()}
