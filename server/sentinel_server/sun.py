"""Sunrise and sunset for a place and day: the sunrise equation (as on Wikipedia, from the NOAA and Meeus
formulas), good to a minute or two, which is far finer than the gaps between a camera's photos."""

from __future__ import annotations

import math
from datetime import UTC, date, datetime


def _jd_to_utc(j: float) -> datetime:
    return datetime.fromtimestamp((j - 2440587.5) * 86400, UTC).replace(tzinfo=None)


def times(d: date, lat: float, lon: float) -> tuple[datetime, datetime] | None:
    """(sunrise, sunset) in UTC, naive, for the local day d at lat, lon (east positive); None when the sun doesn't
    rise or set that day."""
    n = math.ceil(d.toordinal() + 1721424.5 - 2451545.0 + 0.0008)
    j_star = n - lon / 360
    m = (357.5291 + 0.98560028 * j_star) % 360
    mr = math.radians(m)
    c = 1.9148 * math.sin(mr) + 0.02 * math.sin(2 * mr) + 0.0003 * math.sin(3 * mr)
    lam = math.radians((m + c + 180 + 102.9372) % 360)
    transit = 2451545.0 + j_star + 0.0053 * math.sin(mr) - 0.0069 * math.sin(2 * lam)
    dec = math.asin(math.sin(lam) * math.sin(math.radians(23.4397)))
    phi = math.radians(lat)
    cos_w = (math.sin(math.radians(-0.833)) - math.sin(phi) * math.sin(dec)) / (math.cos(phi) * math.cos(dec))
    if not -1 <= cos_w <= 1:
        return None
    w = math.degrees(math.acos(cos_w))
    return _jd_to_utc(transit - w / 360), _jd_to_utc(transit + w / 360)
