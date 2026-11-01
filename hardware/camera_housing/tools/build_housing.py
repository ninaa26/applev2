"""Camera housing for the Alpha Scents delta trap: a closed cap on the trap's roof, making one gambrel roof (or one
triangle) out of the two.

    ~/boat-sim/cad/.venv/bin/python -I tools/build_housing.py [--pitch 45 | --one-triangle] [--cut 65.6] [--lens 124]
        [--cam-z -25] [--sheet 3] [--battery 119.9,73.4,31.5] [out_dir]

Cut the trap along its apex fold so the two roof panels come apart, and trim --cut mm off each panel's top. The cap's
two bottom corners are R-clips (an R-clip's straight leg and sprung, bumped leg, here as channels the full length of
the trap) that the panels' top edges slide up into, so the panels and the cap make one outline: steep panels below,
the cap's shallower slopes above (a gambrel), or both at the same slope (one triangle, --one-triangle). The cap is
closed (two slopes, two end walls, a floor) except for a hole in its floor; the camera hangs inside, lens down over
the hole, and the battery lies flat on the floor beside the hole.

What sets the shape (all heights from the card, mm):
- h, the lens: the 120° lens (estimated as an equidistant fisheye, f = 2.17 mm on the OV5640's 1/4" sensor) has to
  see the card's 174 mm across, so atan(87 / h) <= 36°: h >= 119.7. --lens sets it (124: ~3 mm to spare per side).
- The cap holds the battery (--battery: length, width, thickness; default 4.72 x 2.89 x 1.24 in) lying flat on its
  floor, long side along the trap, with 2 mm all round: with the cap's --pitch, that sets the cap's width, which is
  where the panels' tops have to be.
- The panels (147 mm, floor edge to the 110 mm peak, less --cut) reach from the floor's edge to there, which sets how
  high the floor is. The hole is the camera's view where it crosses the floor (+1 mm), so a low floor needs a long
  hole; the battery has to fit between the hole and the end wall (--cam-z moves the camera toward the other end).
  Cutting more lowers everything, until the battery no longer fits beside the hole.
- The sightline to the card's edge has to clear the clips' inner legs by 2 mm, and the camera needs 8 mm under the
  apex: both are checked.

Writes housing.step (mm), housing.stl (to print), housing.glb (for the page) and housing.json with the numbers.
Frame: x across the trap, y up from the card, z along the trap; centred on the trap.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import cadquery as cq
import numpy as np
import trimesh

# the trap and card (TRAP.md)
W, P0 = 97.5, 110.0            # floor half-width, inside peak as it comes
PANEL = math.hypot(W, P0)      # each roof panel, floor edge to the peak: 147 mm
ROOF_LEN = 278.0               # the roof runs the sheet's full length
CARD = (87.0, 99.0)            # card half-sizes: across, along
# the camera (OV5640, 2592 x 1944 at 1.4 µm, 120° diagonal as an equidistant fisheye: an estimate)
SENSOR = (2592 * 0.0014, 1944 * 0.0014)
F = math.hypot(*SENSOR) / 2 / math.radians(60)
HALF_ACROSS = SENSOR[1] / 2 / F    # the short side across the trap
HALF_ALONG = SENSOR[0] / 2 / F
# the cap
WALL = 2.0                     # walls, floor, end walls
LEG = 1.8                      # clip leg thickness
GAP = 0.25                     # clip clearance either side of the sheet
BUMP = 0.45                    # the inner leg's bump: pinches the sheet by this much
DEPTH = 14.0                   # how far the sheet goes into the clip
CLEAR = 2.0                    # the sightline past the clips' inner legs
CAM_ROOM = 4.0                 # floor top to the lens, at least
LOOP = 1.0                     # the floor's underside above the panels' edges
HOLE_MIN = 14.0                # lens Ø3.6 + the 120° view through the 2 mm floor, with room to spare
ROOM = 2.0                     # around the battery
BATTERY = (119.9, 73.4, 31.5)  # 4.72 x 2.89 x 1.24 in: length, width, thickness


def solve(lens, pitch, sheet, battery=BATTERY, cut=65.6, cam_z=-25.0, one_triangle=False):
    panel = PANEL - cut
    clip_w = sheet + GAP + LEG                              # the clip's width, across the sheet
    theta = math.radians(60)
    for _ in range(60):                                     # the panels' angle and the cap's corners settle together
        base = theta if one_triangle else math.radians(pitch)   # the cap's slopes from horizontal
        half_in = (battery[1] + 2 * ROOM) / 2 + (battery[2] + ROOM) / math.tan(base)
        corner = half_in + WALL / math.tan(base / 2)        # outside corner, at the floor's underside
        top = corner - clip_w / math.sin(theta)             # the panels' top edges (inner surface), across
        run = W - top
        if run <= 0 or run >= panel:
            raise SystemExit(f"no fit: the panels ({panel:.0f} mm) can't reach a cap {2 * corner:.0f} mm wide")
        theta = math.atan2(math.sqrt(panel ** 2 - run ** 2), run)
    edge_y = math.sqrt(panel ** 2 - run ** 2)
    gap = 2 * top
    floor = edge_y + LOOP                                   # the floor's underside
    height = corner * math.tan(base)
    apex = floor + height
    headroom = (floor + WALL + half_in * math.tan(base)) - lens   # lens to the inside of the apex
    leg_in = (GAP + LEG) / math.sin(theta)
    sight = min((top + run * d / edge_y - leg_in) - CARD[0] * (1 - (edge_y - d) / lens) for d in (0, DEPTH * math.sin(theta)))
    k = 1 - floor / lens                                    # the view's spread at the floor's underside
    hole = (max(HOLE_MIN, 2 * CARD[0] * k + 2), max(HOLE_MIN, 2 * CARD[1] * k + 2))
    batt_from = cam_z + hole[1] / 2 + ROOM                  # the battery starts past the hole, toward +z
    batt_spare = (ROOF_LEN / 2 - WALL) - (batt_from + battery[0] + ROOM)
    seen = (lens * math.tan(HALF_ACROSS), lens * math.tan(HALF_ALONG))
    checks = {"battery fits beside the hole": batt_spare >= 0, "sightline clears the clips": sight >= CLEAR,
              "camera fits under the apex": headroom >= 8, "lens above the floor": lens > floor + WALL + 4}
    return dict(shape="one triangle" if one_triangle else "gambrel", lens=lens, cut=cut, cam_z=cam_z,
                edge=round(edge_y, 1), gap=round(gap, 1), panel_angle=round(math.degrees(theta), 1),
                old_panel_angle=round(math.degrees(math.atan2(P0, W)), 1), pitch=round(math.degrees(base), 1),
                apex_angle=round(180 - 2 * math.degrees(base), 1), floor=round(floor, 1), apex=round(apex, 1),
                corner=round(corner, 1), height=round(height, 1), sheet=sheet,
                hole_across=round(hole[0], 1), hole_along=round(hole[1], 1), sight_room=round(sight, 1),
                headroom=round(headroom, 1), seen_across=round(2 * seen[0], 1), seen_along=round(2 * seen[1], 1),
                length=ROOF_LEN, margin_across=round(seen[0] - CARD[0], 1),
                margin_along=round(seen[1] - CARD[1] - abs(cam_z), 1), panel=round(panel, 1), battery=list(battery),
                battery_z=[round(batt_from, 1), round(batt_from + battery[0], 1)], battery_spare=round(batt_spare, 1),
                inside_width=round(2 * half_in, 1), inside_height=round(half_in * math.tan(base), 1),
                overall=round(apex, 1), checks=checks)


def clip_profile(sheet, L):
    """The R-clip's section in its own frame: u along the roof (up toward the apex), v out of the trap. The sheet
    sits at v in [0, sheet], u <= 0, its cut edge at u = 0. Straight outer leg, inner leg with a pinch bump and a
    flared lead-in, and the R's loop over the edge."""
    o0, o1 = sheet + GAP, sheet + GAP + LEG
    outer = cq.Workplane("XY").polyline([(-DEPTH, o0), (0, o0), (0, o1), (-DEPTH, o1)]).close()
    i0 = -GAP                            # the inner leg's face toward the sheet
    face = [(0, i0), (-0.45 * DEPTH, i0), (-0.6 * DEPTH, i0 + BUMP + GAP), (-0.75 * DEPTH, i0), (-0.85 * DEPTH, i0),
            (-DEPTH - 1.5, i0 - 2.2)]    # bump, then the lead-in flaring away from the sheet
    back = [(u, v - LEG) for u, v in reversed(face)]
    inner = cq.Workplane("XY").polyline(face + back).close()
    r_out, r_in, mid = o1 - (i0 - LEG), o0 - i0, (o1 + i0 - LEG) / 2
    loop = (cq.Workplane("XY").center(0, mid).circle(r_out / 2).circle(r_in / 2).extrude(L)
            .cut(cq.Workplane("XY").center(-r_out, mid).rect(2 * r_out, 2 * r_out).extrude(L)))   # the half over the edge
    return outer.extrude(L).union(inner.extrude(L)).union(loop)


def build(p):
    L = p["length"]
    sheet = p["sheet"]
    floor, apex, corner = p["floor"], p["apex"], p["corner"]
    theta = math.radians(p["panel_angle"])
    # the shell: outer triangle minus the inner one, closed at both ends
    tri = [(-corner, floor), (corner, floor), (0, apex)]
    outer = cq.Workplane("XY").polyline(tri).close().extrude(L).translate((0, 0, -L / 2))
    wire = cq.Workplane("XY").polyline(tri).close().val()
    inner_wire = cq.Wire.assembleEdges(wire.Edges()).offset2D(-WALL, "intersection")[0]
    inner = cq.Workplane("XY").add(cq.Face.makeFromWires(inner_wire)).wires().toPending().extrude(L - 2 * WALL).translate((0, 0, -(L - 2 * WALL) / 2))
    body = outer.cut(inner)
    # the hole in the floor, under the camera
    body = body.cut(cq.Workplane("XY").box(p["hole_across"], 3 * WALL, p["hole_along"]).translate((0, floor + WALL / 2, p["cam_z"])))
    # the clips, one per side, the trap's full length, on the panels' top edges
    clip0 = clip_profile(sheet, L)
    for sx in (-1, 1):
        # the frame for the left side (u up the panel toward the middle, v out of the trap) is right-handed
        clip = clip0.rotate((0, 0, 0), (0, 0, 1), math.degrees(theta)).translate((-p["gap"] / 2, p["edge"], -L / 2))
        if sx > 0:
            clip = clip.mirror("YZ")
        body = body.union(clip)
    return body


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lens", type=float, default=124.0)
    ap.add_argument("--cut", type=float, default=60.0, help="mm trimmed off each panel's top")
    ap.add_argument("--cam-z", type=float, default=-25.0, help="camera along the trap from the middle, mm")
    ap.add_argument("--pitch", type=float, default=45.0, help="the cap's slopes from horizontal (gambrel)")
    ap.add_argument("--one-triangle", action="store_true", help="the cap at the panels' own slope")
    ap.add_argument("--sheet", type=float, default=3.0)
    ap.add_argument("--battery", default=",".join(map(str, BATTERY)), help="length,width,thickness in mm")
    ap.add_argument("out", nargs="?", default=str(Path(__file__).resolve().parent.parent))
    a = ap.parse_args()
    out = Path(a.out)
    p = solve(a.lens, a.pitch, a.sheet, tuple(float(x) for x in a.battery.split(",")), a.cut, a.cam_z, a.one_triangle)
    bad = [k for k, ok in p["checks"].items() if not ok]
    if bad:
        print(json.dumps(p, indent=1))
        raise SystemExit("doesn't work: " + ", ".join(bad))
    print(json.dumps(p, indent=1))
    body = build(p)
    cq.exporters.export(body, str(out / "housing.step"))
    cq.exporters.export(body, str(out / "housing.stl"), tolerance=0.05, angularTolerance=0.2)
    v, f = body.val().tessellate(0.05, 0.2)
    m = trimesh.Trimesh(np.array([(q.x, q.y, q.z) for q in v]), np.array(f), process=True)
    m.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(baseColorFactor=[235, 235, 230, 255]))
    trimesh.Scene({"housing": m}).export(out / "housing.glb", include_normals=False)
    (out / "housing.json").write_text(json.dumps(p, indent=1) + "\n")
    print("volume", round(body.val().Volume() / 1000, 1), "cm3;", len(m.faces), "triangles; bounds", m.bounds.round(1).tolist())


if __name__ == "__main__":
    main()
