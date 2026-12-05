"""Draw the presentation icon set: orchard, apples, the three target moths, trap and pipeline.

Writes svg/<style>/<name>.svg and png/<style>/<name>.png (512 px, transparent) for each style,
plus index.html, a contact sheet. Needs rsvg-convert (brew install librsvg) for the PNGs.

    python3 make_icons.py

Styles:
  color       flat colour illustration
  badge       colour icon on a cream circle
  tile-dark   colour icon on a dark green rounded square
  duotone     dark outline over a soft tint (the most "deck-ready" set)
  line        single-colour outline, dark ink
  line-white  the same outline in white, for dark slides
  silhouette  solid shape in one colour (shape icons only)
"""

import math
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent

# palette
RED, RED_D, RED_L = "#B8323F", "#7E1F2B", "#E08A8F"
GRN_APPLE, GRN_APPLE_D = "#93B33A", "#64801F"
LEAF, LEAF_D, LEAF_L = "#3F7D4E", "#2C5A39", "#6FA77A"
BARK, BARK_D = "#7A4E2D", "#56351D"
INK = "#1F2933"
CM_GREY, CM_GREY_D, CM_LINE = "#9A9EA4", "#5E636B", "#71767E"
BRONZE, BRONZE_D, BRONZE_L = "#C77D3A", "#5A3A1E", "#F0C060"
OFM_BROWN, OFM_BROWN_D = "#6A5D52", "#3D342D"
OBLR_TAN, OBLR_BAND, OBLR_HIND = "#CDA36C", "#86562B", "#F1C772"
TRAP, TRAP_D = "#D9822B", "#A85E1C"
LINER = "#FBF7E8"
SKY, SUN = "#DCEBF2", "#E9B949"
BLUE, BLUE_D = "#2F6F9F", "#1F4F75"
PCB, PCB_D = "#2F6B4F", "#1F4A37"
PURPLE = "#5B57A6"
BOX = "#1F9D6B"


def mirror(inner):
    return f'<g transform="translate(128 0) scale(-1 1)">{inner}</g>'


# ---------- shared parts ----------

APPLE_PATH = ("M64 40 C56 31 40 29 30 37 C18 47 18 70 26 85 C34 100 46 112 56 110 "
              "C60 109 62 107 64 107 C66 107 68 109 72 110 C82 112 94 100 102 85 "
              "C110 70 110 47 98 37 C88 29 72 31 64 40Z")


def apple(fill, dark, light, leaf=True):
    s = f'<path d="{APPLE_PATH}" fill="{fill}"/>'
    s += (f'<path d="M92 34 C108 44 110 70 102 85 C94 100 82 112 72 110 '
          f'C88 98 98 80 98 60 C98 50 96 41 92 34Z" fill="{dark}" opacity=".45"/>')
    s += f'<path d="M38 52 C33 60 33 70 36 78" stroke="{light}" stroke-width="5" fill="none" stroke-linecap="round" opacity=".6"/>'
    s += f'<path d="M64 41 C64 31 66 23 71 16" stroke="{BARK}" stroke-width="5" fill="none" stroke-linecap="round"/>'
    if leaf:
        s += f'<path d="M68 27 C76 15 92 12 102 16 C96 28 82 33 68 27Z" fill="{LEAF}"/>'
        s += f'<path d="M70 26 C80 22 90 19 98 17" stroke="{LEAF_D}" stroke-width="2" fill="none" stroke-linecap="round"/>'
    return s


def mini_moth(x, y, s, fill, tip=None):
    """Small dorsal resting moth, centred on (x, y), about 20*s tall."""
    g = (f'<g transform="translate({x} {y}) scale({s})">'
         f'<path d="M0 -9 C-5 -8 -7 -3 -7 2 L-7 7 C-7 10 -4 11 -2 11 L2 11 C4 11 7 10 7 7 '
         f'L7 2 C7 -3 5 -8 0 -9Z" fill="{fill}"/>'
         f'<path d="M0 -6 L0 11" stroke="#000" stroke-opacity=".25" stroke-width="1"/>')
    if tip:
        g += f'<circle cx="-3.5" cy="7" r="2.2" fill="{tip}"/><circle cx="3.5" cy="7" r="2.2" fill="{tip}"/>'
    g += (f'<path d="M-1.5 -8 C-4 -12 -6 -13 -8 -13 M1.5 -8 C4 -12 6 -13 8 -13" '
          f'stroke="{fill}" stroke-width="1.2" fill="none" stroke-linecap="round"/></g>')
    return g


def antennae(y0, spread, color, w=2.5):
    return (f'<path d="M61 {y0} C56 {y0-10} {64-spread} {y0-15} {64-spread-4} {y0-17} '
            f'M67 {y0} C72 {y0-10} {64+spread} {y0-15} {64+spread+4} {y0-17}" '
            f'stroke="{color}" stroke-width="{w}" fill="none" stroke-linecap="round"/>')


# ---------- moths, resting (dorsal, as they sit on the liner) ----------

def moth_resting(name, kind):
    if kind == "CM":
        wing = "M64 26 C54 28 46 36 43 50 L40 96 C40 104 46 108 54 108 C60 108 64 104 64 100Z"
        fill, edge, head = CM_GREY, CM_GREY_D, CM_GREY_D
        pattern = "".join(
            f'<path d="M40 {y} Q46 {y-3} 52 {y} T64 {y}" stroke="{CM_LINE}" stroke-width="1.4" fill="none" opacity=".55"/>'
            for y in range(44, 86, 9))
        pattern += (f'<ellipse cx="53" cy="95" rx="9" ry="8" fill="{BRONZE}" stroke="{BRONZE_D}" stroke-width="2.5"/>'
                    f'<path d="M48 93 L57 91 M48 98 L58 96" stroke="{BRONZE_L}" stroke-width="1.8" stroke-linecap="round"/>')
    elif kind == "OFM":
        wing = "M64 30 C55 32 48 40 46 52 L44 98 C44 104 49 108 55 108 C61 108 64 104 64 100Z"
        fill, edge, head = OFM_BROWN, OFM_BROWN_D, OFM_BROWN_D
        pattern = "".join(
            f'<path d="M45 {y} L52 {y-3}" stroke="#E9E2D6" stroke-width="2" stroke-linecap="round"/>'
            for y in range(46, 96, 8))
        pattern += "".join(
            f'<path d="M50 {y} Q57 {y-3} 64 {y}" stroke="{OFM_BROWN_D}" stroke-width="2" fill="none" opacity=".6"/>'
            for y in (58, 74, 90))
        pattern += f'<circle cx="57" cy="98" r="3" fill="{OFM_BROWN_D}"/>'
    else:  # OBLR, bell shaped
        wing = "M64 26 C56 28 50 34 48 44 C46 58 40 80 30 98 C28 104 34 108 42 108 C54 108 62 106 64 102Z"
        fill, edge, head = OBLR_TAN, OBLR_BAND, "#A87A45"
        pattern = (f'<path d="M44 46 L50 40 L66 70 L66 82Z" fill="{OBLR_BAND}" opacity=".85"/>'
                   f'<path d="M34 86 L40 80 L58 108 L46 110Z" fill="{OBLR_BAND}" opacity=".7"/>'
                   f'<path d="M48 34 L54 30 L60 40 Z" fill="{OBLR_BAND}" opacity=".6"/>')
    half = (f'<defs><clipPath id="{name}-c"><path d="{wing}"/></clipPath></defs>'
            f'<path d="{wing}" fill="{fill}"/><g clip-path="url(#{name}-c)">{pattern}</g>'
            f'<path d="{wing}" fill="none" stroke="{edge}" stroke-width="2.2" stroke-linejoin="round"/>')
    right = half.replace(f'id="{name}-c"', f'id="{name}-r"').replace(f'#{name}-c', f'#{name}-r')
    top = 28 if kind != "OFM" else 32
    return (half + mirror(right) +
            antennae(top - 6, 18, edge) +
            f'<ellipse cx="64" cy="{top-3}" rx="7" ry="6" fill="{head}"/>')


# ---------- moths, wings spread ----------

FORE = "M68 46 C82 35 102 29 116 33 C120 41 118 53 112 59 C98 63 82 65 68 61Z"
HIND = "M68 60 C82 62 100 64 106 74 C106 86 94 96 80 94 C73 90 69 80 68 72Z"


def moth_spread(name, kind):
    if kind == "CM":
        fw, hw, edge, body = CM_GREY, "#8E8174", CM_GREY_D, "#6E7178"
        pat = "".join(
            f'<path d="M{x} 30 Q{x-4} 46 {x-2} 66" stroke="{CM_LINE}" stroke-width="1.8" fill="none" opacity=".8"/>'
            for x in range(76, 100, 6))
        pat += (f'<ellipse cx="106" cy="47" rx="8" ry="9" fill="{BRONZE}" stroke="{BRONZE_D}" stroke-width="2.5"/>'
                f'<path d="M103 42 L104 52 M108 42 L109 52" stroke="{BRONZE_L}" stroke-width="1.8" stroke-linecap="round"/>')
    elif kind == "OFM":
        fw, hw, edge, body = OFM_BROWN, "#857869", OFM_BROWN_D, OFM_BROWN_D
        pat = "".join(
            f'<path d="M{x} {38 - (x-76)*0.17} L{x+3} {45 - (x-76)*0.17}" stroke="#E9E2D6" stroke-width="2" stroke-linecap="round"/>'
            for x in range(76, 114, 7))
        pat += "".join(
            f'<path d="M{x} 36 Q{x-3} 50 {x-1} 66" stroke="{OFM_BROWN_D}" stroke-width="2" fill="none" opacity=".55"/>'
            for x in (84, 98))
        pat += f'<circle cx="110" cy="52" r="3" fill="{OFM_BROWN_D}"/>'
    else:
        fw, hw, edge, body = OBLR_TAN, OBLR_HIND, OBLR_BAND, "#A87A45"
        pat = (f'<path d="M84 30 L94 28 L84 66 L74 64Z" fill="{OBLR_BAND}" opacity=".85"/>'
               f'<path d="M104 30 L112 30 L114 44 L104 40Z" fill="{OBLR_BAND}" opacity=".75"/>'
               f'<path d="M68 46 L76 40 L72 62 L68 61Z" fill="{OBLR_BAND}" opacity=".5"/>')
    half = (f'<defs><clipPath id="{name}-c"><path d="{FORE}"/></clipPath></defs>'
            f'<path d="{HIND}" fill="{hw}" stroke="{edge}" stroke-width="2" stroke-linejoin="round"/>'
            f'<path d="{FORE}" fill="{fw}"/><g clip-path="url(#{name}-c)">{pat}</g>'
            f'<path d="{FORE}" fill="none" stroke="{edge}" stroke-width="2.2" stroke-linejoin="round"/>')
    right = half.replace(f'id="{name}-c"', f'id="{name}-r"').replace(f'#{name}-c', f'#{name}-r')
    return (half + mirror(right) +
            f'<ellipse cx="64" cy="70" rx="5.5" ry="22" fill="{body}"/>'
            f'<ellipse cx="64" cy="52" rx="7.5" ry="10" fill="{body}"/>' +
            antennae(36, 16, body) +
            f'<circle cx="64" cy="40" r="6.5" fill="{body}"/>'
            '')


# ---------- everything else, colour ----------

def tree_color():
    s = f'<ellipse cx="64" cy="116" rx="36" ry="5" fill="{LEAF_L}" opacity=".45"/>'
    s += (f'<path d="M56 116 L60 82 L50 70 L55 67 L64 77 L72 64 L77 67 L68 82 L72 116Z" fill="{BARK}"/>')
    for cx, cy, r in [(38, 58, 22), (90, 58, 22), (64, 42, 30), (50, 72, 18), (78, 72, 18)]:
        s += f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{LEAF}"/>'
    for cx, cy, r in [(56, 32, 12), (32, 52, 8), (84, 50, 7)]:
        s += f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{LEAF_L}" opacity=".7"/>'
    for cx, cy in [(46, 46), (78, 34), (92, 66), (34, 66), (62, 62), (74, 80), (52, 82)]:
        s += f'<circle cx="{cx}" cy="{cy}" r="5.5" fill="{RED}"/>'
    return s


def small_tree(x, y, s):
    return (f'<rect x="{x-2.2*s}" y="{y-12*s}" width="{4.4*s}" height="{12*s}" fill="{BARK}"/>'
            f'<circle cx="{x}" cy="{y-20*s}" r="{12*s}" fill="{LEAF}"/>'
            f'<circle cx="{x-4*s}" cy="{y-24*s}" r="{5*s}" fill="{LEAF_L}" opacity=".7"/>'
            f'<circle cx="{x+5*s}" cy="{y-17*s}" r="{2.4*s}" fill="{RED}"/>'
            f'<circle cx="{x-5*s}" cy="{y-14*s}" r="{2.4*s}" fill="{RED}"/>')


def orchard_scene():
    s = '<defs><clipPath id="sc"><circle cx="64" cy="64" r="60"/></clipPath></defs><g clip-path="url(#sc)">'
    s += f'<rect width="128" height="128" fill="{SKY}"/><circle cx="96" cy="32" r="11" fill="{SUN}"/>'
    s += f'<path d="M0 66 C30 52 60 58 80 60 C100 62 116 54 128 56 L128 128 L0 128Z" fill="#A8D08D"/>'
    s += f'<path d="M0 70 L128 70 L128 128 L0 128Z" fill="#7DBB5E"/>'
    s += f'<path d="M64 66 L44 128 L84 128Z" fill="#B9DB8E"/>'
    for (x, y, sc) in [(56, 70, .3), (52, 76, .42), (45, 86, .62), (32, 104, 1.0), (14, 130, 1.5)]:
        s += small_tree(x, y, sc)
    for (x, y, sc) in [(72, 70, .3), (76, 76, .42), (83, 86, .62), (96, 104, 1.0), (114, 130, 1.5)]:
        s += small_tree(x, y, sc)
    s += '</g>'
    s += f'<circle cx="64" cy="64" r="60" fill="none" stroke="{LEAF_D}" stroke-width="4"/>'
    return s


def orchard_block():
    """Top-down orchard block: tree rows, alleys and one trap."""
    s = f'<rect x="10" y="10" width="108" height="108" rx="14" fill="#B9DB8E"/>'
    for x in (37, 64, 91):
        s += f'<rect x="{x-5}" y="16" width="10" height="96" fill="#D8C79E" opacity=".7"/>'
    for i, x in enumerate((24, 51, 78, 105)):
        for j, y in enumerate((26, 50, 74, 98)):
            s += f'<circle cx="{x}" cy="{y}" r="10" fill="{LEAF}"/><circle cx="{x-3}" cy="{y-3}" r="4.5" fill="{LEAF_L}" opacity=".8"/>'
            if (i + j) % 3 == 0:
                s += f'<circle cx="{x+4}" cy="{y+3}" r="2.4" fill="{RED}"/>'
    s += (f'<path d="M64.5 55 L73 70 L56 70Z" fill="{TRAP}" stroke="#fff" stroke-width="2.5" stroke-linejoin="round"/>'
          f'<circle cx="64.5" cy="64" r="13" fill="none" stroke="{TRAP}" stroke-width="3" stroke-dasharray="4 4"/>')
    return s


def blossom():
    s = ""
    for k in range(5):
        s += (f'<ellipse cx="64" cy="38" rx="17" ry="24" fill="#FFF1F5" stroke="#F29BB8" stroke-width="2.5" '
              f'transform="rotate({k*72} 64 64)"/>'
              f'<path d="M64 46 L64 28" stroke="#F7C1D3" stroke-width="2" transform="rotate({k*72} 64 64)"/>')
    s += f'<circle cx="64" cy="64" r="11" fill="#C7D86A"/>'
    for k in range(10):
        a = math.radians(k * 36)
        x, y = 64 + 15 * math.cos(a), 64 + 15 * math.sin(a)
        s += (f'<line x1="64" y1="64" x2="{x:.1f}" y2="{y:.1f}" stroke="#E9C46A" stroke-width="1.5"/>'
              f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.6" fill="#F4A940"/>')
    return s


def leaf():
    return (f'<path d="M22 108 C20 66 46 26 108 18 C110 70 80 106 22 108Z" fill="{LEAF}"/>'
            f'<path d="M108 18 C104 60 78 98 30 104 C52 86 74 64 108 18Z" fill="{LEAF_D}" opacity=".35"/>'
            f'<path d="M14 116 L30 100 C52 78 76 52 100 28" stroke="{LEAF_D}" stroke-width="4" fill="none" stroke-linecap="round"/>'
            + "".join(f'<path d="M{x} {y} L{x-14} {y-6} M{x} {y} L{x+4} {y+14}" stroke="{LEAF_D}" stroke-width="2.5" '
                      f'fill="none" stroke-linecap="round"/>'
                      for x, y in [(46, 82), (62, 64), (78, 46)]))


def apple_slice():
    s = f'<path d="{APPLE_PATH}" fill="{RED}"/>'
    s += f'<path d="{APPLE_PATH}" fill="#FFF4D8" transform="translate(64 72) scale(.88) translate(-64 -72)"/>'
    s += f'<path d="M64 52 C72 60 80 70 78 82 C76 94 68 98 64 98 C60 98 52 94 50 82 C48 70 56 60 64 52Z" fill="#F3E0A8"/>'
    s += (f'<path d="M58 72 C54 78 55 84 58 86 C61 84 62 78 58 72Z" fill="{BARK_D}"/>'
          f'<path d="M70 72 C74 78 73 84 70 86 C67 84 66 78 70 72Z" fill="{BARK_D}"/>')
    s += f'<path d="M64 41 C64 31 66 23 71 16" stroke="{BARK}" stroke-width="5" fill="none" stroke-linecap="round"/>'
    return s


def apple_damage():
    s = apple(RED, RED_D, RED_L, leaf=True)
    s += (f'<circle cx="74" cy="76" r="8" fill="#4A2511"/><circle cx="74" cy="76" r="11" fill="none" stroke="#7A3B1C" stroke-width="3" opacity=".6"/>'
          + "".join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="#7A4A26"/>' for x, y, r in
                    [(70, 92, 2.6), (77, 95, 2), (73, 100, 2.4), (66, 98, 1.8)]))
    for i, (x, y) in enumerate([(80, 70), (86, 64), (91, 58), (95, 52)]):
        s += f'<circle cx="{x}" cy="{y}" r="5.4" fill="#F4C9BE" stroke="#D99A8C" stroke-width="1.2"/>'
    s += f'<circle cx="99" cy="47" r="4.6" fill="#5A3A1E"/>'
    return s


def larva():
    s = ""
    pts = [(24, 86), (32, 80), (40, 76), (49, 74), (58, 74), (67, 76), (76, 80), (85, 82), (94, 80), (101, 74)]
    for x, y in pts:
        s += f'<line x1="{x}" y1="{y+6}" x2="{x}" y2="{y+12}" stroke="#C98A7E" stroke-width="3" stroke-linecap="round"/>'
    for x, y in pts:
        s += f'<circle cx="{x}" cy="{y}" r="9" fill="#F7D3C9" stroke="#D99A8C" stroke-width="1.5"/>'
    s += (f'<circle cx="108" cy="66" r="9" fill="#5A3A1E"/>'
          f'<path d="M104 72 L106 76" stroke="#5A3A1E" stroke-width="2"/>'
          f'<path d="M20 98 L110 98" stroke="{LEAF}" stroke-width="5" stroke-linecap="round" opacity=".55"/>')
    return s


def delta_trap():
    s = (f'<path d="M68 6 L68 26" stroke="{INK}" stroke-width="2.5"/>'
         f'<path d="M68 8 C68 2 76 2 76 8" stroke="{INK}" stroke-width="2.5" fill="none"/>')
    s += f'<path d="M56 34 L96 100 L118 88 L78 22Z" fill="{TRAP_D}"/>'
    s += f'<path d="M16 100 L56 34 L96 100Z" fill="{TRAP}" stroke="{TRAP_D}" stroke-width="2" stroke-linejoin="round"/>'
    s += f'<path d="M29 94 L56 50 L83 94Z" fill="#3D2314"/>'
    s += f'<path d="M30 94 L82 94 L74 84 L38 84Z" fill="{LINER}"/>'
    s += mini_moth(48, 89, .35, CM_GREY_D) + mini_moth(64, 90, .35, OBLR_BAND) + mini_moth(56, 88, .3, OFM_BROWN)
    s += (f'<path d="M56 52 L56 66" stroke="#999" stroke-width="1.5"/>'
          f'<path d="M51 66 L61 66 L60 74 L52 74Z" fill="#D63A2F"/>')
    s += f'<path d="M96 100 L118 88" stroke="{TRAP_D}" stroke-width="2"/>'
    return s


def sticky_liner():
    s = (f'<g transform="rotate(-6 64 64)">'
         f'<rect x="14" y="22" width="100" height="84" rx="6" fill="{LINER}" stroke="#D9D2B6" stroke-width="2.5"/>')
    for x in range(30, 114, 16):
        s += f'<line x1="{x}" y1="24" x2="{x}" y2="104" stroke="#E6DFC4" stroke-width="1.2"/>'
    for y in range(38, 106, 16):
        s += f'<line x1="16" y1="{y}" x2="112" y2="{y}" stroke="#E6DFC4" stroke-width="1.2"/>'
    s += (f'<rect x="54" y="56" width="20" height="16" rx="3" fill="#E33B3B"/>')
    for x, y, sc, col, tip in [(30, 40, .9, CM_GREY, BRONZE), (90, 44, .75, OFM_BROWN, None),
                               (40, 86, .95, OBLR_TAN, None), (96, 84, .9, CM_GREY, BRONZE),
                               (70, 92, .65, OFM_BROWN, None), (60, 38, .55, "#444", None)]:
        s += f'<g transform="rotate({(x*7) % 40 - 20} {x} {y})">{mini_moth(x, y, sc, col, tip)}</g>'
    for x, y in [(80, 66), (26, 64), (104, 64), (48, 100)]:
        s += f'<circle cx="{x}" cy="{y}" r="1.6" fill="#8B7B5A"/>'
    return s + '</g>'


def lure():
    s = "".join(f'<path d="M{x} 44 C{x-6} 36 {x+6} 28 {x} 20 C{x-6} 12 {x+4} 6 {x} 2" stroke="#9AA3AD" '
                f'stroke-width="2.5" fill="none" stroke-linecap="round" opacity="{o}"/>'
                for x, o in [(50, .6), (64, .9), (78, .6)])
    s += (f'<ellipse cx="64" cy="58" rx="30" ry="9" fill="#B42C24"/>'
          f'<path d="M44 58 L44 102 C44 110 84 110 84 102 L84 58Z" fill="#D63A2F"/>'
          f'<ellipse cx="64" cy="58" rx="30" ry="9" fill="#E8554A"/>'
          f'<ellipse cx="64" cy="58" rx="12" ry="4" fill="#9E241D"/>'
          f'<path d="M50 66 L50 100" stroke="#fff" stroke-width="4" opacity=".35" stroke-linecap="round"/>')
    return s


def pi_camera():
    s = (f'<rect x="24" y="14" width="80" height="80" rx="6" fill="{PCB}"/>'
         f'<rect x="24" y="14" width="80" height="80" rx="6" fill="none" stroke="{PCB_D}" stroke-width="2"/>')
    for x, y in [(32, 22), (96, 22), (32, 86), (96, 86)]:
        s += f'<circle cx="{x}" cy="{y}" r="4" fill="#E8E3D0"/><circle cx="{x}" cy="{y}" r="2" fill="{PCB_D}"/>'
    s += (f'<rect x="44" y="34" width="40" height="40" rx="5" fill="#1D1F24"/>'
          f'<circle cx="64" cy="54" r="15" fill="#2E3440"/><circle cx="64" cy="54" r="10" fill="#14161A"/>'
          f'<circle cx="64" cy="54" r="5" fill="#3A5A8C"/><circle cx="60" cy="50" r="2.5" fill="#fff" opacity=".8"/>')
    s += f'<rect x="40" y="94" width="48" height="10" fill="#E8D9A8"/><rect x="40" y="104" width="48" height="18" fill="#D9C88E"/>'
    s += "".join(f'<line x1="{x}" y1="95" x2="{x}" y2="122" stroke="#B9A56A" stroke-width="1"/>' for x in range(44, 88, 4))
    return s


def camera():
    return (f'<rect x="12" y="34" width="104" height="70" rx="12" fill="#3B4252"/>'
            f'<path d="M42 34 L48 22 L80 22 L86 34Z" fill="#3B4252"/>'
            f'<rect x="20" y="42" width="16" height="9" rx="3" fill="{SUN}"/>'
            f'<circle cx="64" cy="69" r="26" fill="#E5E9F0"/><circle cx="64" cy="69" r="20" fill="#232831"/>'
            f'<circle cx="64" cy="69" r="11" fill="#3A5A8C"/><circle cx="58" cy="63" r="4" fill="#fff" opacity=".75"/>'
            f'<circle cx="100" cy="46" r="4" fill="{RED}"/>')


def board():
    s = (f'<rect x="10" y="26" width="108" height="76" rx="7" fill="{PCB}"/>'
         f'<rect x="10" y="26" width="108" height="76" rx="7" fill="none" stroke="{PCB_D}" stroke-width="2"/>')
    s += "".join(f'<rect x="{x}" y="30" width="5" height="5" fill="{SUN}"/><rect x="{x}" y="37" width="5" height="5" fill="{SUN}"/>'
                 for x in range(22, 96, 7))
    s += (f'<rect x="40" y="52" width="28" height="28" rx="2" fill="#C0C4CC"/><rect x="44" y="56" width="20" height="20" fill="#9EA3AD"/>'
          f'<rect x="76" y="56" width="14" height="18" rx="1" fill="#1D1F24"/>'
          f'<rect x="102" y="52" width="22" height="16" fill="#C0C4CC"/><rect x="102" y="74" width="22" height="16" fill="#C0C4CC"/>'
          f'<rect x="20" y="96" width="14" height="10" fill="#C0C4CC"/><rect x="44" y="96" width="12" height="10" fill="#C0C4CC"/>'
          f'<circle cx="18" cy="34" r="0" fill="none"/>')
    for x, y in [(16, 32), (112, 32), (16, 96), (112, 96)]:
        s += f'<circle cx="{x}" cy="{y}" r="3.2" fill="#E8E3D0"/>'
    return s


def detection():
    s = (f'<rect x="14" y="14" width="100" height="100" rx="10" fill="{LINER}"/>'
         + mini_moth(64, 68, 2.6, CM_GREY, BRONZE))
    c = BOX
    for (x, y, dx, dy) in [(30, 34, 1, 1), (98, 34, -1, 1), (30, 102, 1, -1), (98, 102, -1, -1)]:
        s += f'<path d="M{x} {y+14*dy} L{x} {y} L{x+14*dx} {y}" stroke="{c}" stroke-width="5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
    s += (f'<rect x="28" y="16" width="56" height="16" rx="3" fill="{c}"/>'
          f'<text x="56" y="28.5" font-family="Helvetica, Arial, sans-serif" font-weight="700" font-size="12" '
          f'fill="#fff" text-anchor="middle">CM 0.94</text>')
    return s


def magnifier():
    return (f'<circle cx="54" cy="54" r="36" fill="#EAF4FB"/>'
            + mini_moth(54, 56, 2.2, OBLR_TAN) +
            
            f'<circle cx="54" cy="54" r="36" fill="none" stroke="{INK}" stroke-width="8"/>'
            f'<path d="M80 80 L112 112" stroke="{INK}" stroke-width="14" stroke-linecap="round"/>'
            f'<path d="M30 40 C34 32 40 26 48 24" stroke="#fff" stroke-width="5" fill="none" stroke-linecap="round"/>')


def thermometer():
    s = f'<circle cx="94" cy="32" r="13" fill="{SUN}"/>'
    for k in range(8):
        a = math.radians(k * 45)
        s += (f'<line x1="{94+18*math.cos(a):.1f}" y1="{32+18*math.sin(a):.1f}" x2="{94+25*math.cos(a):.1f}" '
              f'y2="{32+25*math.sin(a):.1f}" stroke="{SUN}" stroke-width="4" stroke-linecap="round"/>')
    s += (f'<rect x="38" y="12" width="24" height="84" rx="12" fill="#fff" stroke="{INK}" stroke-width="4"/>'
          f'<circle cx="50" cy="100" r="18" fill="{RED}" stroke="{INK}" stroke-width="4"/>'
          f'<rect x="44" y="24" width="12" height="40" fill="#fff"/>'
          f'<rect x="44" y="50" width="12" height="52" rx="2" fill="{RED}"/>')
    s += "".join(f'<line x1="62" y1="{y}" x2="70" y2="{y}" stroke="{INK}" stroke-width="3" stroke-linecap="round"/>'
                 for y in (26, 40, 54, 68, 82))
    return s


def calendar():
    s = (f'<rect x="14" y="22" width="100" height="94" rx="10" fill="#fff" stroke="{INK}" stroke-width="4"/>'
         f'<path d="M14 32 C14 26 19 22 24 22 L104 22 C110 22 114 26 114 32 L114 46 L14 46Z" fill="{RED}"/>'
         f'<path d="M14 46 L114 46" stroke="{INK}" stroke-width="4"/>'
         f'<rect x="34" y="12" width="8" height="20" rx="4" fill="{INK}"/><rect x="86" y="12" width="8" height="20" rx="4" fill="{INK}"/>')
    for r, y in enumerate((60, 78, 96)):
        for c, x in enumerate((30, 50, 70, 90)):
            if (r, c) == (1, 2):
                continue
            s += f'<rect x="{x-6}" y="{y-6}" width="12" height="12" rx="2" fill="#E3E6EC"/>'
    s += (f'<circle cx="70" cy="78" r="13" fill="{SUN}" opacity=".9"/>' + mini_moth(70, 78, .9, CM_GREY_D, BRONZE))
    return s


def dd_chart():
    s = (f'<rect x="10" y="10" width="108" height="108" rx="12" fill="#F7F9FC"/>'
         f'<path d="M24 20 L24 104 L112 104" stroke="{INK}" stroke-width="4" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
         f'<path d="M24 58 L110 58" stroke="{RED}" stroke-width="3" stroke-dasharray="6 5"/>'
         f'<path d="M26 102 C46 101 54 98 64 86 C74 72 80 56 90 42 C98 32 104 28 110 26" stroke="{TRAP}" stroke-width="5" '
         f'fill="none" stroke-linecap="round"/>'
         f'<path d="M81 58 L81 104" stroke="{INK}" stroke-width="2" stroke-dasharray="4 4" opacity=".6"/>'
         f'<circle cx="81" cy="58" r="7" fill="#fff" stroke="{RED}" stroke-width="4"/>')
    s += "".join(f'<rect x="{x}" y="{104-h}" width="6" height="{h}" fill="{BLUE}" opacity=".35"/>'
                 for x, h in [(30, 4), (40, 8), (50, 12), (60, 10), (70, 16), (90, 14), (100, 18)])
    return s


def species_bars():
    s = (f'<path d="M18 16 L18 108 L114 108" stroke="{INK}" stroke-width="4" fill="none" stroke-linecap="round" stroke-linejoin="round"/>')
    for x, h, col in [(28, 72, CM_GREY_D), (60, 46, OFM_BROWN), (92, 28, OBLR_TAN)]:
        s += f'<rect x="{x}" y="{106-h}" width="22" height="{h}" rx="3" fill="{col}"/>'
        s += f'<g>{mini_moth(x+11, 106-h-14, .75, col, BRONZE if col == CM_GREY_D else None)}</g>'
    return s


def cloud_upload():
    return (f'<path d="M34 98 C18 98 8 86 10 72 C12 60 22 52 34 54 C38 36 54 24 72 28 C86 31 96 42 98 54 '
            f'C112 54 122 66 120 80 C118 92 108 98 98 98Z" fill="{BLUE}"/>'
            f'<path d="M34 98 C18 98 8 86 10 72 C12 64 16 58 24 56 C20 70 26 86 44 92 L98 92 C108 92 116 88 120 80 '
            f'C118 92 108 98 98 98Z" fill="{BLUE_D}" opacity=".5"/>'
            f'<path d="M64 88 L64 52 M50 66 L64 52 L78 66" stroke="#fff" stroke-width="9" fill="none" stroke-linecap="round" stroke-linejoin="round"/>')


def dashboard():
    s = (f'<rect x="18" y="20" width="92" height="64" rx="6" fill="#1F2A36"/>'
         f'<rect x="24" y="26" width="80" height="52" rx="2" fill="#F7F9FC"/>'
         f'<path d="M8 90 L120 90 L112 100 L16 100Z" fill="#9AA3AF"/><rect x="52" y="90" width="24" height="3" fill="#6B7380"/>'
         f'<path d="M18 84 L110 84 L120 90 L8 90Z" fill="#C3C9D1"/>')
    for x, h, col in [(30, 30, CM_GREY_D), (40, 20, OFM_BROWN), (50, 12, OBLR_TAN)]:
        s += f'<rect x="{x}" y="{72-h}" width="8" height="{h}" fill="{col}"/>'
    s += (f'<path d="M64 70 C72 68 76 50 84 46 C90 42 94 36 100 32" stroke="{TRAP}" stroke-width="3" fill="none" stroke-linecap="round"/>'
          f'<path d="M64 52 L100 52" stroke="{RED}" stroke-width="1.5" stroke-dasharray="3 3"/>')
    return s


def neural():
    layers = [[34, 64, 94], [24, 50, 78, 104], [44, 84]]
    xs = [24, 64, 104]
    s = ""
    for li in range(2):
        for y1 in layers[li]:
            for y2 in layers[li + 1]:
                s += f'<line x1="{xs[li]}" y1="{y1}" x2="{xs[li+1]}" y2="{y2}" stroke="{PURPLE}" stroke-width="2" opacity=".45"/>'
    cols = ["#B9A8F0", PURPLE, "#4B3699"]
    for li, ys in enumerate(layers):
        for y in ys:
            s += f'<circle cx="{xs[li]}" cy="{y}" r="9" fill="{cols[li]}" stroke="#fff" stroke-width="2.5"/>'
    return s


def sprayer():
    s = (f'<path d="M8 104 L36 76" stroke="{INK}" stroke-width="10" stroke-linecap="round"/>'
         f'<rect x="30" y="58" width="24" height="18" rx="4" fill="#5C6B7A" transform="rotate(-45 42 67)"/>'
         f'<path d="M48 66 L60 54" stroke="{INK}" stroke-width="8" stroke-linecap="round"/>')
    for a in range(-32, 33, 16):
        r = math.radians(-45 + a)
        for d, rr in [(16, 3.2), (30, 4), (46, 4.8)]:
            s += (f'<circle cx="{62 + d*math.cos(r):.1f}" cy="{52 + d*math.sin(r):.1f}" r="{rr}" fill="{BLUE}" '
                  f'opacity="{1 - d/90:.2f}"/>')
    return s


def solar():
    s = f'<circle cx="100" cy="26" r="12" fill="{SUN}"/>'
    s += f'<path d="M14 64 L84 44 L104 92 L34 112Z" fill="#244B7A" stroke="#C9D3DE" stroke-width="3" stroke-linejoin="round"/>'
    for t in (1/3, 2/3):
        x1, y1 = 14 + 70*t, 64 - 20*t
        x2, y2 = 34 + 70*t, 112 - 20*t
        s += f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#C9D3DE" stroke-width="2"/>'
        x1, y1 = 14 + 20*t, 64 + 48*t
        x2, y2 = 84 + 20*t, 44 + 48*t
        s += f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#C9D3DE" stroke-width="2"/>'
    s += f'<path d="M30 70 L60 62 L64 72 L34 80Z" fill="#fff" opacity=".18"/>'
    return s


def signal():
    s = (f'<path d="M64 52 L48 116 M64 52 L80 116 M54 90 L74 90 M51 102 L77 102" stroke="{INK}" stroke-width="5" '
         f'fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
         f'<circle cx="64" cy="48" r="8" fill="{TRAP}"/>')
    for r, o in [(20, 1), (34, .7), (48, .45)]:
        for side in (1, -1):
            a0, a1 = math.radians(-50 if side > 0 else 230), math.radians(50 if side > 0 else 130)
            x0, y0 = 64 + r*math.cos(a0), 48 + r*math.sin(a0)
            x1, y1 = 64 + r*math.cos(a1), 48 + r*math.sin(a1)
            sweep = 1 if side > 0 else 0
            s += (f'<path d="M{x0:.1f} {y0:.1f} A{r} {r} 0 0 {sweep} {x1:.1f} {y1:.1f}" stroke="{TRAP}" stroke-width="5" '
                  f'fill="none" stroke-linecap="round" opacity="{o}"/>')
    return s


def crate():
    s = ""
    for x, y, col in [(34, 52, RED), (58, 48, GRN_APPLE), (82, 50, RED), (96, 56, RED), (46, 58, RED), (70, 56, RED)]:
        s += (f'<circle cx="{x}" cy="{y}" r="14" fill="{col}"/>'
              f'<path d="M{x} {y-12} L{x+2} {y-18}" stroke="{BARK}" stroke-width="2.5" stroke-linecap="round"/>')
    s += (f'<rect x="14" y="62" width="100" height="50" rx="4" fill="#C08A55"/>'
          f'<rect x="14" y="62" width="100" height="12" fill="#D9A56C"/>'
          f'<rect x="14" y="80" width="100" height="12" fill="#D9A56C"/><rect x="14" y="98" width="100" height="12" fill="#D9A56C"/>'
          f'<rect x="14" y="62" width="10" height="50" fill="#9C6B3C"/><rect x="104" y="62" width="10" height="50" fill="#9C6B3C"/>'
          f'<rect x="52" y="82" width="24" height="8" rx="4" fill="#7A4E2D"/>')
    return s


def apple_pair():
    return (f'<g transform="translate(-16 10) scale(.82) translate(14 0)">{apple(GRN_APPLE, GRN_APPLE_D, "#D7EE8E", leaf=False)}</g>'
            f'<g transform="translate(26 4) scale(.82)">{apple(RED, RED_D, RED_L)}</g>')



def other_moth():
    w = "M64 34 C50 48 30 74 14 94 C32 100 52 96 64 88Z"
    half = (f'<path d="{w}" fill="#C9C3B6" stroke="#6E675B" stroke-width="2.2" stroke-linejoin="round"/>'
            f'<path d="M30 80 C40 74 52 76 62 80 M40 62 C48 60 56 62 62 66" stroke="#8C8476" stroke-width="2" fill="none"/>'
            f'<circle cx="48" cy="72" r="3" fill="#6E675B"/>')
    return (half + mirror(half) + f'<ellipse cx="64" cy="64" rx="5" ry="28" fill="#6E675B"/>'
            + antennae(36, 18, "#6E675B") + '<circle cx="64" cy="38" r="6" fill="#6E675B"/>')


def other_insect():
    return ('<ellipse cx="40" cy="56" rx="24" ry="11" fill="#DDE6EE" fill-opacity=".85" stroke="#8796A5" stroke-width="2" transform="rotate(-30 40 56)"/>'
            '<ellipse cx="88" cy="56" rx="24" ry="11" fill="#DDE6EE" fill-opacity=".85" stroke="#8796A5" stroke-width="2" transform="rotate(30 88 56)"/>'
            '<path d="M52 70 L36 78 L30 92 M52 84 L38 96 L34 110 M76 70 L92 78 L98 92 M76 84 L90 96 L94 110" '
            'stroke="#2F3740" stroke-width="3" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
            '<ellipse cx="64" cy="78" rx="12" ry="26" fill="#3A434D"/>'
            '<path d="M53 76 L75 76 M53 88 L75 88" stroke="#6B7680" stroke-width="2.5"/>'
            '<ellipse cx="64" cy="54" rx="11" ry="9" fill="#2F3740"/>'
            '<circle cx="64" cy="40" r="9" fill="#2F3740"/><circle cx="57" cy="38" r="4.5" fill="#8E2F2F"/>'
            '<circle cx="71" cy="38" r="4.5" fill="#8E2F2F"/>')


def debris():
    return ('<path d="M30 50 C22 60 26 76 40 78 C52 80 58 68 54 58 C50 48 38 42 30 50Z" fill="#9C8466"/>'
            '<path d="M78 30 L96 38 L92 54 L76 52Z" fill="#B5A589"/>'
            '<path d="M72 82 C70 92 80 100 92 96 C102 92 102 80 94 76 C86 72 74 74 72 82Z" fill="#7D6A52"/>'
            '<path d="M24 100 C40 92 52 94 60 100" stroke="#6B5A44" stroke-width="2.5" fill="none" stroke-linecap="round"/>'
            '<circle cx="20" cy="30" r="3.5" fill="#8C7A60"/><circle cx="104" cy="108" r="3" fill="#8C7A60"/>'
            '<circle cx="58" cy="108" r="2.5" fill="#8C7A60"/><circle cx="108" cy="70" r="2.8" fill="#8C7A60"/>'
            '<circle cx="48" cy="24" r="2.4" fill="#8C7A60"/>')


def weather_station():
    s = (f'<path d="M64 30 L64 118" stroke="#6B7680" stroke-width="5"/><path d="M42 118 L86 118" stroke="#6B7680" stroke-width="5" stroke-linecap="round"/>'
         f'<path d="M64 30 L38 22 M64 30 L90 22 M64 30 L64 12" stroke="#4A5560" stroke-width="3.5" stroke-linecap="round"/>')
    for x, y in [(34, 22), (94, 22), (64, 10)]:
        s += f'<circle cx="{x}" cy="{y}" r="6.5" fill="{BLUE}"/>'
    s += '<rect x="38" y="54" width="52" height="40" rx="3" fill="#F2F4F6" stroke="#6B7680" stroke-width="3"/>'
    s += "".join(f'<path d="M42 {y} L86 {y}" stroke="#B4BCC4" stroke-width="3"/>' for y in (62, 70, 78, 86))
    s += '<path d="M34 54 L64 44 L94 54Z" fill="#6B7680"/>'
    return s


COLOR = {
    "apple-red": ("Apple", apple(RED, RED_D, RED_L)),
    "apple-green": ("Green apple", apple(GRN_APPLE, GRN_APPLE_D, "#D7EE8E")),
    "apples-pair": ("Apples", apple_pair()),
    "apple-slice": ("Apple cross-section", apple_slice()),
    "apple-damage": ("Codling moth damage", apple_damage()),
    "apple-crate": ("Harvest crate", crate()),
    "apple-tree": ("Apple tree", tree_color()),
    "orchard-scene": ("Orchard rows", orchard_scene()),
    "orchard-block": ("Orchard block with trap", orchard_block()),
    "blossom": ("Apple blossom", blossom()),
    "leaf": ("Leaf", leaf()),
    "cm-resting": ("Codling moth (CM), resting", moth_resting("cmr", "CM")),
    "cm-spread": ("Codling moth (CM), wings spread", moth_spread("cms", "CM")),
    "ofm-resting": ("Oriental fruit moth (OFM), resting", moth_resting("ofr", "OFM")),
    "ofm-spread": ("Oriental fruit moth (OFM), wings spread", moth_spread("ofs", "OFM")),
    "oblr-resting": ("Obliquebanded leafroller (OBLR), resting", moth_resting("obr", "OBLR")),
    "oblr-spread": ("Obliquebanded leafroller (OBLR), wings spread", moth_spread("obs", "OBLR")),
    "other-moth": ("Other moth (other_moth)", other_moth()),
    "other-insect": ("Other insect (other_insect)", other_insect()),
    "debris": ("Debris", debris()),
    "larva": ("Larva", larva()),
    "delta-trap": ("Delta trap", delta_trap()),
    "sticky-liner": ("Sticky liner with catch", sticky_liner()),
    "pheromone-lure": ("Pheromone lure", lure()),
    "pi-camera": ("Camera module", pi_camera()),
    "camera": ("Camera", camera()),
    "computer-board": ("Single-board computer", board()),
    "detection": ("Detection box", detection()),
    "magnifier": ("Inspect a moth", magnifier()),
    "species-counts": ("Counts by species", species_bars()),
    "degree-days": ("Degree days", thermometer()),
    "biofix-calendar": ("Biofix date", calendar()),
    "dd-curve": ("Degree-day curve and threshold", dd_chart()),
    "cloud-upload": ("Upload", cloud_upload()),
    "dashboard": ("Dashboard", dashboard()),
    "model": ("Model", neural()),
    "spray": ("Spray timing", sprayer()),
    "solar": ("Solar panel", solar()),
    "weather-station": ("Weather station", weather_station()),
    "signal": ("Wireless link", signal()),
}

SILHOUETTE = ["apple-red", "apples-pair", "apple-tree", "blossom", "leaf", "cm-resting", "cm-spread",
              "ofm-resting", "ofm-spread", "oblr-resting", "oblr-spread", "larva", "delta-trap",
              "pheromone-lure", "camera", "cloud-upload", "spray",
              "other-moth", "other-insect", "weather-station"]


# ---------- line and duotone sets ----------
# Shapes marked tint=True get a soft fill in the duotone style and stay unfilled in the line style.

TINT = ' class="t"'


def L(d, w=6, tint=False):
    return f'<path d="{d}" stroke-width="{w}"{TINT if tint else ""}/>'


def C(cx, cy, r, w=6, tint=False):
    return f'<circle cx="{cx}" cy="{cy}" r="{r}" stroke-width="{w}"{TINT if tint else ""}/>'


def R(x, y, w, h, rx=4, sw=6, tint=False):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" stroke-width="{sw}"{TINT if tint else ""}/>'


def DOT(cx, cy, r):
    return f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="currentColor" stroke="none"/>'


MINI = "M0 -9 C-5 -8 -7 -3 -7 2 L-7 7 C-7 10 -4 11 -2 11 L2 11 C4 11 7 10 7 7 L7 2 C7 -3 5 -8 0 -9Z"


def MM(x, y, s, w=5, tint=True, solid=False):
    if solid:
        return f'<g transform="translate({x} {y}) scale({s})"><path d="{MINI}" fill="currentColor" stroke="none"/></g>'
    return (f'<g transform="translate({x} {y}) scale({s})">{L(MINI, w / s, tint)}'
            f'{L("M0 -6 L0 11", w * .6 / s)}</g>')


LINE_MOTH_CM = "M64 26 C54 28 46 36 43 50 L40 96 C40 104 46 108 54 108 C60 108 64 104 64 100"
LINE_MOTH_OFM = "M64 30 C55 32 48 40 46 52 L44 98 C44 104 49 108 55 108 C61 108 64 104 64 100"
LINE_MOTH_OBLR = "M64 26 C56 28 50 34 48 44 C46 58 40 80 30 98 C28 104 34 108 42 108 C54 108 62 106 64 102"


def line_moth(wing, extra, top=28):
    half = L(wing, 6, True) + extra
    return (f'<g transform="translate(128 0) scale(-1 1)">{half}</g>' + half +
            L(f"M60 {top-2} C56 {top-12} 48 {top-16} 42 {top-18} M68 {top-2} C72 {top-12} 80 {top-16} 86 {top-18}", 4))


def sun_rays(cx, cy, r0, r1, w=4):
    return "".join(L(f"M{cx + r0*math.cos(math.radians(a)):.1f} {cy + r0*math.sin(math.radians(a)):.1f} "
                     f"L{cx + r1*math.cos(math.radians(a)):.1f} {cy + r1*math.sin(math.radians(a)):.1f}", w)
                   for a in range(0, 360, 45))


TREE_CANOPY = ("M64 14 C80 14 92 24 94 38 C106 42 112 54 108 66 C104 78 92 84 80 82 L48 82 C36 84 24 78 20 66 "
               "C16 54 22 42 34 38 C36 24 48 14 64 14Z")
CLOUD = ("M34 98 C18 98 8 86 10 72 C12 60 22 52 34 54 C38 36 54 24 72 28 C86 31 96 42 98 54 C112 54 122 66 "
         "120 80 C118 92 108 98 98 98Z")
STEM = L("M64 41 C64 31 66 23 71 16")

LINE = {
    # orchard and fruit
    "apple": L(APPLE_PATH, 6, True) + STEM + L("M68 27 C76 15 92 12 102 16 C96 28 82 33 68 27Z", 5, True),
    "apple-slice": L(APPLE_PATH, 6, True) + STEM
                   + L("M64 52 C72 60 80 70 78 82 C76 94 68 98 64 98 C60 98 52 94 50 82 C48 70 56 60 64 52Z", 4)
                   + L("M58 74 L58 84 M70 74 L70 84", 6),
    "apple-damage": L(APPLE_PATH, 6, True) + STEM + C(74, 74, 8, 5) + DOT(74, 74, 3)
                    + DOT(70, 92, 2.6) + DOT(78, 96, 2.2) + DOT(72, 101, 2.4),
    "apple-tree": L(TREE_CANOPY, 6, True) + L("M56 114 L60 82 M72 114 L68 82 M64 82 L64 70")
                  + L("M28 114 L100 114") + DOT(46, 50, 5) + DOT(78, 44, 5) + DOT(66, 62, 5),
    "orchard-rows": "".join(
        L(f"M{x} {y} L{x} {y-14*s}", 5) + C(x, y - 26*s, 13*s, 5, True)
        for x, y, s in [(44, 70, .7), (84, 70, .7), (26, 106, 1.1), (64, 106, 1.1), (102, 106, 1.1)])
        + L("M10 108 L118 108", 5) + L("M24 72 L104 72", 4),
    "orchard-block": R(12, 12, 104, 104, 14, 6) + "".join(C(x, y, 10, 5, True) for x in (34, 64, 94) for y in (34, 64, 94))
                     + L("M79 71 L86 84 L72 84Z", 3).replace("/>", ' fill="currentColor"/>'),
    "leaf": L("M22 108 C20 66 46 26 108 18 C110 70 80 106 22 108Z", 6, True) + L("M14 116 L100 28", 5)
            + L("M46 82 L32 76 M62 64 L48 58 M46 82 L50 96 M62 64 L66 78", 4),
    "blossom": "".join(f'<ellipse cx="64" cy="38" rx="16" ry="23" stroke-width="5" transform="rotate({k*72} 64 64)"{TINT}/>'
                       for k in range(5)) + C(64, 64, 10, 5) + DOT(64, 64, 4),
    # the six classes
    "cm-resting": line_moth(LINE_MOTH_CM, '<ellipse cx="53" cy="95" rx="7" ry="6" stroke-width="4"/>'
                            '<path d="M44 54 Q54 50 64 54 M43 68 Q54 64 64 68" stroke-width="3"/>'),
    "ofm-resting": line_moth(LINE_MOTH_OFM, "".join(f'<path d="M45 {y} L52 {y-3}" stroke-width="4"/>'
                                                     for y in range(50, 96, 10)), top=32),
    "oblr-resting": line_moth(LINE_MOTH_OBLR, '<path d="M47 44 L64 74 M38 84 L52 106" stroke-width="5"/>'),
    "moth-spread": (L(HIND, 5, True) + L(FORE, 5, True)
                    + f'<g transform="translate(128 0) scale(-1 1)">{L(HIND, 5, True)}{L(FORE, 5, True)}</g>'
                    + '<ellipse cx="64" cy="66" rx="6" ry="26" fill="currentColor" stroke="none"/>'
                    + L("M61 40 C56 30 50 24 44 20 M67 40 C72 30 78 24 84 20", 4)),
    "other-moth": L("M64 36 C50 50 30 76 16 94 C34 100 52 96 64 88 C76 96 94 100 112 94 C98 76 78 50 64 36Z", 6, True)
                  + L("M64 40 L64 96", 5) + L("M40 78 C48 74 56 76 62 80 M88 78 C80 74 72 76 66 80", 3)
                  + L("M61 38 C56 28 50 22 44 18 M67 38 C72 28 78 22 84 18", 4),
    "other-insect": '<ellipse cx="64" cy="76" rx="12" ry="26" stroke-width="6" class="t"/>' + C(64, 42, 10, 6)
                    + '<ellipse cx="40" cy="58" rx="22" ry="11" stroke-width="5" transform="rotate(-30 40 58)" class="t"/>'
                    + '<ellipse cx="88" cy="58" rx="22" ry="11" stroke-width="5" transform="rotate(30 88 58)" class="t"/>'
                    + L("M52 70 L36 78 L30 92 M52 84 L38 96 L34 110 M76 70 L92 78 L98 92 M76 84 L90 96 L94 110", 4)
                    + L("M64 60 L64 98 M54 74 L74 74 M54 86 L74 86", 3),
    "debris": L("M30 50 C22 60 26 76 40 78 C52 80 58 68 54 58 C50 48 38 42 30 50Z", 6, True)
              + L("M78 30 L96 38 L92 54 L76 52Z", 6, True) + L("M72 82 C70 92 80 100 92 96 C102 92 102 80 94 76 C86 72 74 74 72 82Z", 6, True)
              + DOT(20, 98, 4) + DOT(104, 108, 3.5) + DOT(58, 104, 3) + DOT(108, 70, 3) + DOT(48, 26, 3),
    "larva": "".join(C(x, y, 10, 5, True) for x, y in [(20, 86), (34, 78), (48, 72), (62, 70), (76, 72), (90, 72)])
             + DOT(104, 64, 10) + L("M10 104 L118 104", 4),
    # trap and device
    "delta-trap": L("M56 34 L78 22 L118 88 L96 100Z", 6, True) + L("M16 100 L56 34 L96 100Z", 6) + L("M29 94 L56 50 L83 94", 4)
                  + L("M68 28 L68 8", 4) + L("M56 52 L56 66", 3) + R(51, 66, 10, 8, 1, 3).replace('/>', ' fill="currentColor"/>'),
    "sticky-liner": R(14, 22, 100, 84, 8, 6, True) + L("M14 46 L114 46 M14 70 L114 70 M47 22 L47 106 M81 22 L81 106", 2)
                    + MM(30, 34, 1, solid=True) + MM(98, 58, .9, solid=True) + MM(62, 84, 1.1, solid=True) + MM(30, 92, .8, solid=True),
    "pheromone-lure": L("M44 58 L44 102 C44 110 84 110 84 102 L84 58", 6, True) + '<ellipse cx="64" cy="58" rx="20" ry="7" stroke-width="6"/>'
                      + "".join(L(f"M{x} 40 C{x-5} 32 {x+5} 24 {x} 16", 4) for x in (52, 64, 76)),
    "camera": L("M24 36 L42 36 L48 24 L80 24 L86 36 L104 36 C110 36 116 42 116 48 L116 94 C116 100 110 106 104 106 "
                "L24 106 C18 106 12 100 12 94 L12 48 C12 42 18 36 24 36Z", 6, True) + C(64, 70, 22, 6) + C(64, 70, 9, 5),
    "pi-camera": R(22, 14, 84, 80, 6, 6, True) + R(44, 34, 40, 40, 6, 5) + C(64, 54, 11, 5) + DOT(64, 54, 4)
                 + "".join(C(x, y, 3, 3) for x, y in [(32, 24), (96, 24), (32, 84), (96, 84)])
                 + L("M44 94 L44 120 L84 120 L84 94", 5) + L("M54 100 L54 114 M64 100 L64 114 M74 100 L74 114", 2.5),
    "computer-board": R(10, 26, 108, 76, 8, 6, True) + "".join(DOT(x, 38, 3) for x in range(26, 104, 9))
                      + R(36, 56, 30, 30, 3, 5) + R(76, 58, 16, 24, 2, 4) + L("M118 56 L124 56 M118 70 L124 70 M118 84 L124 84", 5),
    "light-ring": C(64, 64, 50, 6, True) + C(64, 64, 30, 6) + C(64, 64, 12, 5)
                  + "".join(DOT(round(64 + 40*math.cos(math.radians(a)), 1), round(64 + 40*math.sin(math.radians(a)), 1), 4)
                            for a in range(0, 360, 30)),
    "calibration-card": R(18, 18, 92, 92, 6, 6, True) + "".join(
        L(f"M{x} {y+14*dy} L{x} {y} L{x+14*dx} {y}", 5) for x, y, dx, dy in
        [(30, 30, 1, 1), (98, 30, -1, 1), (30, 98, 1, -1), (98, 98, -1, -1)]) + L("M56 64 L72 64 M64 56 L64 72", 4),
    "wake-clock": C(64, 70, 40, 6, True) + L("M64 46 L64 70 L82 80") + L("M24 34 C24 22 34 14 44 18 M104 34 C104 22 94 14 84 18")
                  + L("M38 106 L30 116 M90 106 L98 116"),
    "battery": R(12, 36, 96, 56, 10, 6, True) + R(108, 52, 10, 24, 3, 6).replace('/>', ' fill="currentColor"/>')
               + "".join(R(x, 48, 16, 32, 2, 0).replace('/>', ' fill="currentColor"/>') for x in (24, 46, 68)),
    "solar": L("M14 64 L84 44 L104 92 L34 112Z", 6, True)
             + L("M37.3 57.3 L57.3 105.3 M60.7 50.7 L80.7 98.7 M20.7 80 L90.7 60 M27.3 96 L97.3 76", 3)
             + C(102, 24, 10, 5) + sun_rays(102, 24, 15, 21, 4).replace("M", "M", 1),
    "sd-card": L("M36 12 L92 12 C98 12 102 16 102 22 L102 106 C102 112 98 116 92 116 L36 116 C30 116 26 112 26 106 "
                 "L26 40 L36 30Z", 6, True) + L("M46 14 L46 34 M60 14 L60 34 M74 14 L74 34 M88 14 L88 34", 5),
    # data and pipeline
    "cloud-upload": L(CLOUD, 6, True) + L("M64 86 L64 54 M52 66 L64 54 L76 66"),
    "signal": L("M64 60 L48 116 M64 60 L80 116 M54 92 L74 92", 5) + DOT(64, 56, 7)
              + "".join(L(f"M{64 - r*0.64:.1f} {56 - r*0.77:.1f} A{r} {r} 0 0 1 {64 + r*0.64:.1f} {56 - r*0.77:.1f}", 5)
                        for r in (20, 36, 52)),
    "database": L("M24 30 L24 98 C24 108 104 108 104 98 L104 30", 6, True) + '<ellipse cx="64" cy="30" rx="40" ry="12" stroke-width="6"/>'
                + L("M24 53 C24 63 104 63 104 53 M24 76 C24 86 104 86 104 76", 5),
    "server": R(16, 18, 96, 40, 8, 6, True) + R(16, 70, 96, 40, 8, 6, True) + DOT(34, 38, 5) + DOT(34, 90, 5)
              + L("M56 38 L94 38 M56 90 L94 90", 5),
    "model": "".join(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke-width="3"/>'
                     for x1, y1s, x2, y2s in [(24, [34, 64, 94], 64, [24, 50, 78, 104]), (64, [24, 50, 78, 104], 104, [44, 84])]
                     for y1 in y1s for y2 in y2s)
             + "".join(f'<circle cx="{x}" cy="{y}" r="8" fill="currentColor" stroke="none"/>'
                       for x, ys in [(24, [34, 64, 94]), (64, [24, 50, 78, 104]), (104, [44, 84])] for y in ys),
    "detection": "".join(L(f"M{x} {y+16*dy} L{x} {y} L{x+16*dx} {y}") for x, y, dx, dy in
                         [(20, 20, 1, 1), (108, 20, -1, 1), (20, 108, 1, -1), (108, 108, -1, -1)]) + MM(64, 66, 2.6),
    "magnifier": C(54, 54, 36, 7, True) + L("M80 80 L112 112", 12) + MM(54, 56, 2),
    "label-tag": L("M16 24 L16 60 L68 112 L112 68 L60 16 L24 16 C20 16 16 20 16 24Z", 6, True) + C(38, 38, 7, 5)
                 + L("M56 70 L76 50 M66 80 L86 60", 5),
    "species-counts": L("M18 16 L18 108 L114 108") + R(30, 36, 20, 72, 3, 5, True) + R(60, 60, 20, 48, 3, 5, True)
                      + R(90, 80, 20, 28, 3, 5, True),
    "accuracy-target": C(58, 70, 44, 6, True) + C(58, 70, 28, 5) + C(58, 70, 12, 5) + L("M58 70 L108 20", 5)
                       + L("M96 14 L108 20 L114 32 M108 20 L94 22", 5),
    "dashboard": R(12, 18, 104, 70, 8, 6, True) + L("M48 110 L80 110 M64 88 L64 110")
                 + R(26, 50, 12, 26, 2, 0).replace('/>', ' fill="currentColor"/>')
                 + R(44, 40, 12, 36, 2, 0).replace('/>', ' fill="currentColor"/>')
                 + L("M64 70 C74 66 80 44 102 34", 5),
    "phone-alert": R(30, 10, 60, 108, 12, 6, True) + L("M52 104 L68 104", 5) + C(92, 26, 16, 0).replace('stroke-width="0"', 'fill="currentColor" stroke="none"')
                   + L("M92 18 L92 28", 4).replace('/>', ' stroke="#fff"/>') + DOT(92, 34, 2.2).replace("currentColor", "#fff"),
    "alert-bell": L("M64 16 C44 16 32 32 32 52 L32 78 L20 94 L108 94 L96 78 L96 52 C96 32 84 16 64 16Z", 6, True)
                  + L("M52 104 C54 114 74 114 76 104") + L("M64 8 L64 16"),
    "map-pin": L("M64 118 C64 118 24 76 24 50 C24 26 42 10 64 10 C86 10 104 26 104 50 C104 76 64 118 64 118Z", 6, True) + C(64, 50, 14, 6),
    # timing
    "degree-days": L("M38 22 C38 15 44 10 50 10 C56 10 62 15 62 22 L62 84 C68 88 70 94 70 100 C70 111 61 120 50 120 "
                     "C39 120 30 111 30 100 C30 94 32 88 38 84Z", 6, True) + L("M50 40 L50 100", 8)
                   + C(96, 36, 11, 5) + sun_rays(96, 36, 17, 24),
    "weather-station": L("M64 30 L64 118 M44 118 L84 118", 6) + R(40, 56, 48, 34, 4, 6, True) + L("M48 66 L80 66 M48 76 L80 76", 3)
                       + L("M64 30 L40 22 M64 30 L88 22 M64 30 L64 12", 4) + C(36, 22, 6, 4) + C(92, 22, 6, 4) + C(64, 10, 6, 4),
    "biofix-calendar": L("M24 22 L104 22 C110 22 114 26 114 32 L114 106 C114 112 110 116 104 116 L24 116 C18 116 14 112 14 106 "
                         "L14 32 C14 26 18 22 24 22Z", 6, True) + L("M14 46 L114 46") + L("M38 12 L38 30 M90 12 L90 30")
                       + L("M52 82 L62 92 L80 68", 7),
    "dd-curve": L("M20 16 L20 108 L114 108") + L("M20 58 L112 58", 3).replace('/>', ' stroke-dasharray="7 6"/>')
                + L("M22 106 C44 105 52 100 62 88 C72 74 80 56 90 42 C98 32 104 26 112 22")
                + DOT(81, 58, 7),
    "spray": L("M10 104 L56 58", 8) + "".join(
        f'<circle cx="{62 + d*math.cos(math.radians(-45+a)):.1f}" cy="{52 + d*math.sin(math.radians(-45+a)):.1f}" r="{rr}" '
        f'fill="currentColor" stroke="none"/>' for a in range(-30, 31, 15) for d, rr in [(16, 3), (30, 4), (44, 4.5)]),
}

# duotone tint per icon; anything not listed uses the tech blue
TINTS = {
    "#F2CDD0": ["apple", "apple-slice", "apple-damage"],
    "#CFE3C8": ["apple-tree", "orchard-rows", "orchard-block", "leaf", "larva"],
    "#F6D9E3": ["blossom"],
    "#D8DBDF": ["cm-resting", "moth-spread"],
    "#D6CDC4": ["ofm-resting"],
    "#EED8B8": ["oblr-resting"],
    "#E4E4E4": ["other-moth", "other-insect", "debris"],
    "#F6D7B8": ["delta-trap", "pheromone-lure", "sticky-liner", "calibration-card", "light-ring"],
    "#F3E3AE": ["degree-days", "weather-station", "biofix-calendar", "wake-clock", "solar", "battery", "alert-bell"],
}
TINT_OF = {n: c for c, ns in TINTS.items() for n in ns}


# ---------- writing ----------

def svg(inner, extra_attrs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128"{extra_attrs}>'
            f'{inner}</svg>\n')


def styles():
    out = {}
    out["color"] = {n: svg(b) for n, (_, b) in COLOR.items()}
    out["badge"] = {n: svg(f'<circle cx="64" cy="64" r="62" fill="#FFF6E9" stroke="#EADBC3" stroke-width="2"/>'
                           f'<g transform="translate(64 64) scale(.7) translate(-64 -64)">{b}</g>')
                    for n, (_, b) in COLOR.items()}
    out["tile-dark"] = {n: svg(f'<rect x="2" y="2" width="124" height="124" rx="26" fill="#1E3A2B"/>'
                               f'<g transform="translate(64 64) scale(.72) translate(-64 -64)">{b.replace(INK, "#E6ECEA")}</g>')
                        for n, (_, b) in COLOR.items()}
    flt = ('<defs><filter id="sil"><feFlood flood-color="{c}"/><feComposite in2="SourceAlpha" operator="in"/></filter></defs>')
    out["silhouette"] = {n: svg(flt.format(c=INK) + f'<g filter="url(#sil)">{COLOR[n][1]}</g>') for n in SILHOUETTE}
    attrs = ' fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"'
    plain = {n: b.replace(TINT, "") for n, b in LINE.items()}
    out["duotone"] = {n: svg(f'<g{attrs}>{b.replace(TINT, " fill=" + chr(34) + TINT_OF.get(n, "#C9DDEE") + chr(34))}</g>',
                             f' color="{INK}"') for n, b in LINE.items()}
    out["line"] = {n: svg(f'<g{attrs}>{b}</g>', f' color="{INK}"') for n, b in plain.items()}
    out["line-white"] = {n: svg(f'<g{attrs}>{b}</g>', ' color="#FFFFFF"') for n, b in plain.items()}
    return out


def main():
    rsvg = shutil.which("rsvg-convert")
    sets = styles()
    for style, icons in sets.items():
        sdir, pdir = HERE / "svg" / style, HERE / "png" / style
        sdir.mkdir(parents=True, exist_ok=True)
        pdir.mkdir(parents=True, exist_ok=True)
        for name, text in icons.items():
            (sdir / f"{name}.svg").write_text(text)
            if rsvg:
                subprocess.run([rsvg, "-w", "512", "-h", "512", "-o", str(pdir / f"{name}.png"), str(sdir / f"{name}.svg")],
                               check=True)
    write_sheet(sets)
    print(f"{sum(len(v) for v in sets.values())} icons in {len(sets)} styles" + ("" if rsvg else " (no PNGs: rsvg-convert missing)"))


def write_sheet(sets):
    titles = {n: t for n, (t, _) in COLOR.items()}
    sections = []
    for style, icons in sets.items():
        dark = style in ("line-white",)
        tiles = "".join(
            f'<figure><div class="ic{" dk" if dark else ""}"><img src="svg/{style}/{n}.svg" alt="{titles.get(n, n)}"></div>'
            f'<figcaption>{n}</figcaption></figure>' for n in icons)
        sections.append(f'<h2>{style} <span>{len(icons)}</span></h2><div class="grid">{tiles}</div>')
    (HERE / "index.html").write_text(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Orchard Sentinel Icons</title>
<style>
:root{{--bg:#FBFAF6;--fg:#2B2D42;--muted:#6B6F7A;--card:#fff;--line:#E7E3D8}}
body{{margin:0;padding:24px 16px;background:var(--bg);color:var(--fg);font:14px/1.4 -apple-system,Helvetica,Arial,sans-serif}}
main{{max-width:1100px;margin:0 auto}} h1{{margin:0 0 4px}} p{{color:var(--muted);margin:0 0 20px}}
h2{{font-size:15px;margin:28px 0 10px;text-transform:uppercase;letter-spacing:.06em}} h2 span{{color:var(--muted);font-weight:400}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(116px,1fr));gap:10px}}
figure{{margin:0;text-align:center}} .ic{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px}}
.ic.dk{{background:#1E3A2B}} img{{width:100%;height:auto;display:block}}
figcaption{{font-size:11px;color:var(--muted);margin-top:4px;word-break:break-word}}
</style></head><body><main>
<h1>Orchard Sentinel icons</h1>
<p>SVG in <code>svg/&lt;style&gt;/</code>, 512&nbsp;px transparent PNG in <code>png/&lt;style&gt;/</code>. Regenerate with <code>python3 make_icons.py</code>.</p>
{''.join(sections)}
</main></body></html>
""")


if __name__ == "__main__":
    main()
