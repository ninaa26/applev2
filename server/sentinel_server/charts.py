"""Dashboard charts drawn with matplotlib in the Apple Pi design system's style.

Each chart is drawn to SVG and every colour is then swapped for a design-system CSS variable
(``var(--cm)``, ``var(--rule)``...), so one inline SVG follows light and dark mode. Text stays live
``<text>`` in the page's sans font. Bars or points can carry a hover title.

Drawing is slow on a Pi (about 0.1 s a chart, more on first import), so draw when the data changes
and keep the string, rather than drawing on every page view.

    svg = render(lambda ax, c, tip: ax.bar([0, 1], [3, 5], color=c("cm")), title="Catches")
"""

from __future__ import annotations

import io
import re
from collections.abc import Callable, Sequence
from datetime import date
from html import escape
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from matplotlib.artist import Artist
    from matplotlib.axes import Axes

# Design-system colour roles a chart may use. Each gets a placeholder hex that matplotlib draws
# with; after export the placeholder is replaced by var(--<role>).
ROLES = ("ink", "muted", "faint", "rule", "border", "surface", "sunk", "progress", "moss", "sage",
         "rose-ink", "red", "cm", "ofm", "oblr", "other", "unc",
         *(f"data-{n}" for n in range(1, 21)))  # data-1..20: series that aren't species (traps, blocks, years)
_PLACEHOLDER = {role: f"#0a{i:02x}{0xA0 + i:02x}" for i, role in enumerate(ROLES)}

# Species in the order they always stack, with the role that colours them.
SPECIES = (("CM", "cm"), ("OFM", "ofm"), ("OBLR", "oblr"), ("other_moth", "other"), ("unclassified", "unc"))

Color = Callable[[str], str]
Tip = Callable[["Artist", str], None]


def color(role: str) -> str:
    """The colour to draw a design-system role with (a placeholder, swapped on export)."""
    return _PLACEHOLDER[role]


def _style() -> dict[str, Any]:
    from cycler import cycler

    return {
        "svg.fonttype": "none",            # text stays <text>, so the page's fonts apply
        "svg.hashsalt": "apple-pi",        # same input, same SVG ids
        "font.size": 12,
        "axes.facecolor": "none", "figure.facecolor": "none", "savefig.transparent": True,
        "axes.edgecolor": color("border"), "axes.linewidth": 1,
        "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
        "axes.grid": True, "axes.grid.axis": "y", "grid.color": color("rule"), "grid.linewidth": 1,
        "axes.axisbelow": True,
        "xtick.color": color("faint"), "ytick.color": color("faint"),
        "xtick.major.size": 0, "ytick.major.size": 0, "xtick.major.pad": 8, "ytick.major.pad": 8,
        "text.color": color("muted"), "axes.labelcolor": color("muted"),
        "lines.linewidth": 2, "lines.solid_capstyle": "round",
        "legend.frameon": False,
        "axes.prop_cycle": cycler(color=[color(role) for _, role in SPECIES]),
    }


def render(draw: Callable[[Axes, Color, Tip], None], *, title: str,
           width: int = 720, height: int = 220) -> str:
    """Draw a chart and return it as an inline SVG string.

    ``draw(ax, color, tip)`` plots on the axes; ``color(role)`` gives a design-system colour and
    ``tip(artist, text)`` gives one bar or point a hover title. ``title`` is the SVG's aria-label.
    Width and height are CSS pixels; the SVG then scales to its container's width.
    """
    import matplotlib
    from matplotlib.figure import Figure

    tips: list[str] = []

    def tip(artist: Artist, text: str) -> None:
        artist.set_gid(f"ap-tip-{len(tips)}")
        tips.append(text)

    with matplotlib.rc_context(_style()):  # type: ignore[arg-type]  # the keys are rcParams names
        fig = Figure(figsize=(width / 72, height / 72), dpi=72)
        fig.subplots_adjust(left=0.05, right=0.99, top=0.95, bottom=0.14)
        ax = fig.add_subplot()
        draw(ax, color, tip)
        buf = io.StringIO()
        fig.savefig(buf, format="svg", metadata={"Date": None})
    return _finish(buf.getvalue(), title, tips)


def _finish(svg: str, title: str, tips: Sequence[str]) -> str:
    svg = svg[svg.index("<svg"):]                                   # drop the XML prolog and doctype
    svg = re.sub(r"<metadata>.*?</metadata>\s*", "", svg, flags=re.S)
    svg = re.sub(r'<svg([^>]*?) width="[^"]+" height="[^"]+"',
                 lambda m: f'<svg{m.group(1)} width="100%" role="img" aria-label="{escape(title)}"', svg, count=1)
    for role, hexv in _PLACEHOLDER.items():
        svg = re.sub(re.escape(hexv), f"var(--{role})", svg, flags=re.I)
    svg = re.sub(r"font-family: ?[^;\"]+", "font-family: var(--font-sans)", svg)
    svg = re.sub(r"font: ([0-9.]+px) [^;\"]+", r"font: \1 var(--font-sans)", svg)
    for i, text in enumerate(tips):
        svg = svg.replace(f'<g id="ap-tip-{i}">', f'<g id="ap-tip-{i}"><title>{escape(text)}</title>', 1)
    return f'<div class="ap-mpl">{svg}</div>'


def daily_catch(days: Sequence[tuple[date, dict[str, int]]], *, width: int = 720, height: int = 220) -> str:
    """Stacked bars of new catches per day, by species, in the fixed species order.

    ``days`` is one ``(date, {label: count})`` per day, oldest first; labels missing from a day
    count as 0 and labels outside SPECIES are left out.
    """
    def draw(ax: Axes, c: Color, tip: Tip) -> None:
        n = len(days)
        bottom = [0] * n
        for label, role in SPECIES:
            counts = [d[1].get(label, 0) for d in days]
            bars = ax.bar(range(n), counts, 0.62, bottom=bottom, color=c(role), linewidth=0)
            for i, bar in enumerate(bars):
                if counts[i]:
                    tip(bar, f"{days[i][0]:%b} {days[i][0].day}: {counts[i]} {label}")
            bottom = [b + v for b, v in zip(bottom, counts)]
        peak = max(bottom, default=0)
        top = max(4, -(-peak // 4) * 4)                       # round up to a multiple of 4
        ax.set_yticks([0, top // 2, top])
        ax.set_ylim(0, top)
        ticks = sorted({0, n - 1} | set(range(0, n, 7))) if n else []
        ax.set_xticks(ticks, [f"{days[t][0]:%b} {days[t][0].day}" for t in ticks])
        ax.set_xlim(-0.6, max(n, 1) - 0.4)

    return render(draw, title="New catches per day, by species", width=width, height=height)
