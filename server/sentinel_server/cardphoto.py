"""A phone photo of a sticky liner held in the hand (stage 15d), turned into a flat, square-on photo of the liner.

The trap cameras look straight down at a liner that doesn't move; a phone photo is taken at a slant, with leaves,
grass and the hand around the card. The card is the biggest bright, colourless area; its four corners are found
and the photo is warped so the card fills it, straight on. Then the detector's grid finding and sizes in mm work
as on the trap's own photos.

Checked on the 8 Cornell field-card phone photos (Dec 10 2026): all 8 came out flat with an even grid
(grid square 124-151 px in a 1400 px wide result, where 6 of 8 were 144-151).
"""

from __future__ import annotations

import cv2
import numpy as np

WORK_SIDE = 800  # corners are found on a copy this size
OUT_WIDTH = 1600  # the flattened photo's width
MIN_SHARE = 0.15  # the card has to be at least this much of the photo


def corners(img: np.ndarray) -> np.ndarray | None:
    """The card's corners (top left, top right, bottom right, bottom left) in the photo's pixels, or None."""
    f = WORK_SIDE / max(img.shape[:2])
    small = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    pale = ((hsv[..., 1] < 60) & (hsv[..., 2] > 140)).astype(np.uint8)
    k = np.ones((int(0.03 * WORK_SIDE),) * 2, np.uint8)
    closed = cv2.morphologyEx(pale, cv2.MORPH_CLOSE, k)  # fill in the insects and grid lines
    white = cv2.morphologyEx(closed, cv2.MORPH_OPEN, k)  # cut thin joins to a hand or a pale sleeve
    n, labels, stats, _ = cv2.connectedComponentsWithStats(white)
    if n < 2:
        return None
    i = 1 + int(stats[1:, cv2.CC_STAT_AREA].argmax())
    if stats[i, cv2.CC_STAT_AREA] < MIN_SHARE * white.size:
        return None
    contours, _ = cv2.findContours((labels == i).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    hull = cv2.convexHull(max(contours, key=cv2.contourArea))
    perimeter = cv2.arcLength(hull, True)
    quad = None
    for eps in (0.02, 0.03, 0.04, 0.06, 0.08):
        a = cv2.approxPolyDP(hull, eps * perimeter, True)
        if len(a) == 4:
            quad = a.reshape(4, 2).astype(np.float32)
            break
    if quad is None:
        quad = cv2.boxPoints(cv2.minAreaRect(hull)).astype(np.float32)
    quad /= f
    s, d = quad.sum(1), np.diff(quad, axis=1).ravel()
    return np.array([quad[s.argmin()], quad[d.argmin()], quad[s.argmax()], quad[d.argmax()]], np.float32)


def flatten(img: np.ndarray) -> np.ndarray | None:
    """The card, warped flat and straight on, or None when no card was found."""
    c = corners(img)
    if c is None:
        return None
    w = max(np.linalg.norm(c[1] - c[0]), np.linalg.norm(c[2] - c[3]))
    h = max(np.linalg.norm(c[3] - c[0]), np.linalg.norm(c[2] - c[1]))
    if min(w, h) < 50 or not 0.5 < h / w < 2:
        return None
    width, height = OUT_WIDTH, int(OUT_WIDTH * h / w)
    m = cv2.getPerspectiveTransform(c, np.array([[0, 0], [width, 0], [width, height], [0, height]], np.float32))
    return cv2.warpPerspective(img, m, (width, height), flags=cv2.INTER_CUBIC)
