import re
from datetime import date, timedelta

from sentinel_server.charts import daily_catch, render

DAYS = [(date(2026, 11, 13) + timedelta(i), {"CM": i % 3, "OFM": 1, "junk": 9}) for i in range(10)]


def test_colours_become_design_tokens():
    svg = daily_catch(DAYS)
    assert not re.search(r"#[0-9a-fA-F]{6}", svg)          # no hard-coded colour left
    assert "var(--cm)" in svg and "var(--ofm)" in svg and "var(--rule)" in svg
    assert "font-family: var(--font-sans)" in svg


def test_svg_is_inline_and_labelled():
    svg = daily_catch(DAYS)
    assert svg.startswith('<div class="ap-mpl"><svg')
    assert 'width="100%"' in svg and 'aria-label="New catches per day, by species"' in svg
    assert "<?xml" not in svg and "<metadata>" not in svg


def test_bars_have_hover_titles_and_unknown_labels_are_left_out():
    svg = daily_catch(DAYS)
    titles = re.findall(r"<title>([^<]*)</title>", svg)
    assert "Nov 14: 1 CM" in titles and "Nov 13: 1 OFM" in titles
    assert len(titles) == sum(1 for i in range(10) if i % 3) + 10
    assert not any("junk" in t for t in titles)


def test_same_data_same_svg():
    assert daily_catch(DAYS) == daily_catch(DAYS)


def test_empty_and_escaped():
    assert daily_catch([]).startswith('<div class="ap-mpl">')
    svg = render(lambda ax, c, tip: tip(ax.bar([0], [1], color=c("cm"))[0], "<b>&"), title='A "quoted" <title>')
    assert "<title>&lt;b&gt;&amp;</title>" in svg
    assert 'aria-label="A &quot;quoted&quot; &lt;title&gt;"' in svg


def test_series_colours():
    svg = render(lambda ax, c, tip: [ax.plot([0, 1], [i, i], color=c(f"data-{i}")) for i in (1, 20)], title="x")
    assert "var(--data-1)" in svg and "var(--data-20)" in svg and not re.search(r"#[0-9a-fA-F]{6}", svg)
