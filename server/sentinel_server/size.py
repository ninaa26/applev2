"""How long an insect is on the liner, in millimetres (stage 14b), shown to the reviewer as a help in telling
species apart: the photo's own scale (the 1 in grid, Capture.meta["px_per_mm"], else the trap's measured scale)
and the dark shape in the box, measured along its longest side.

Moths stuck on a liner measure much longer than their forewing (wings splay, legs and antennae stick out), so the
comparison is with moths measured the same way on real liners, not with forewing lengths: this measurer run on
the Cornell field cards (ml/data/real_liners/cornell_field_cards: phone photos of New York sticky liners, boxes
from labels.csv, species from species.csv) on Dec 10 2026. Middle 80% (10th to 90th percentile):
- oriental fruit moth: 8.1 to 11.8 mm, median 8.8 (12 moths);
- codling moth: 12.5 to 17.8 mm, median 13.2 (6 moths);
- obliquebanded leafroller: 13.4 to 22.6 mm, median 15.8 (21 moths).
Few moths, and codling moth and leafroller overlap, so size is a hint, never a label. For comparison, forewing
lengths (Tortricids of Agricultural Importance, Gilligan and Epstein, USDA 2014): codling moth 6.5-11.0 mm,
oriental fruit moth 5.0-6.5, lesser appleworm 4.0-5.5 ("one of the smallest North American tortricids"),
obliquebanded leafroller 7.5-14. No lesser appleworm has been measured on a liner yet; it is smaller than OFM.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from .models import Detection, Trap

ON_LINER = (  # name, 10th and 90th percentile, median (mm), moths measured: see the module note
    ("oriental fruit moth", 8.1, 11.8, 8.8, 12),
    ("codling moth", 12.5, 17.8, 13.2, 6),
    ("obliquebanded leafroller", 13.4, 22.6, 15.8, 21),
)
SOURCE = "https://idtools.org/id/leps/tortai/"
MIN_CONTRAST = 40  # grey levels between the shape and the liner around it


def length_px(img: np.ndarray, box: tuple[float, float, float, float]) -> float | None:
    """The longest side of the biggest dark shape in the box (BGR or grey image)."""
    h, w = img.shape[:2]
    x1, y1, x2, y2 = (int(round(v)) for v in box)
    x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
    if x2 - x1 < 4 or y2 - y1 < 4:
        return None
    piece = img[y1:y2, x1:x2]
    v = piece.max(axis=2) if piece.ndim == 3 else piece  # brightest channel, as the detector: tinted liners
    v = cv2.GaussianBlur(v, (3, 3), 0)
    _, dark = cv2.threshold(v, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    cs, _ = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cs:
        return None
    c = max(cs, key=cv2.contourArea)
    bx, by, bw, bh = cv2.boundingRect(c)
    ph, pw = v.shape
    if (bx <= 0 and bx + bw >= pw) or (by <= 0 and by + bh >= ph):
        return None  # runs right across the box: a grid line or the liner's edge, not an insect
    inside = np.zeros_like(dark)
    cv2.drawContours(inside, [c], -1, 255, -1)
    if float(v[inside == 0].mean()) - float(v[inside > 0].mean()) < MIN_CONTRAST:
        return None  # nothing clearly darker than the liner
    (_, _), (rw, rh), _ = cv2.minAreaRect(c)
    return float(max(rw, rh))


@lru_cache(maxsize=512)
def _measured(path: str, box: tuple[float, float, float, float], mtime: float) -> float | None:
    img = cv2.imread(path)
    return None if img is None else length_px(img, box)


def length_mm(media_dir: Path, det: Detection, trap: Trap | None) -> float | None:
    ppm = (det.capture.meta or {}).get("px_per_mm") or (trap.px_per_mm if trap else None)
    path = media_dir / det.capture.image_path
    if not ppm or not path.is_file():
        return None
    px = _measured(str(path), (det.x1, det.y1, det.x2, det.y2), path.stat().st_mtime)
    return None if px is None else px / float(ppm)


def fits(mm: float) -> list[str]:
    """The pests whose middle 80% on real liners takes in the length."""
    return [name for name, lo, hi, _, _ in ON_LINER if lo <= mm <= hi]
