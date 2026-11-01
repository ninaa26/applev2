"""Camera housing for the Alpha Scents delta trap: a closed cap on the trap's apex that makes the trap one taller
triangle (or, with --apex-angle, a smaller cap of its own slope).

    ~/boat-sim/cad/.venv/bin/python -I tools/build_housing.py [--apex-angle 83.1] [--lens 124] [--sheet 3]
        [--fit 57.2,28.2,17.5] [--room 3] [out_dir]

Cut the trap along its apex fold, so the two roof panels come apart but keep their full length. The cap's two bottom
corners are R-clips (an R-clip's straight leg and sprung, bumped leg, here as a channel the full length of the trap)
that the panels' top edges slide up into. By default the cap's walls carry on at the panels' slope, so the panels and
the cap make one triangle; the clips hold the panels' tops apart at the cap's corners, so the panels stand steeper
than before and the trap gets taller. The floor and everything below stay as they were. The cap is closed (two walls,
two end walls, a floor) except for a hole in the middle of its floor; the camera sits on the floor, lens down through
the hole, and the ESP32 lies on the floor beside it.

What sets the shape (all heights from the card, mm):
- The cap is sized for what goes inside (--fit: length, width, height; default the Freenove ESP32-S3 WROOM CAM
  standing on its pins, antenna included) lying on its floor, long side along the trap, beside the hole, with
  --room mm all round. That sets how wide the cap's floor is, so where the panels' tops are; the panels are 147 mm
  (floor edge to the 110 mm peak), so that also sets how high they reach and their slope, which the cap's walls take.
- The camera sits on the floor, so the lens is at the floor's top. The 120° lens (estimated as an equidistant
  fisheye, f = 2.17 mm on the OV5640's 1/4" sensor) has to be at least 119.7 mm up to see the card's 174 mm across;
  --margin (default 20 mm) asks for that much view past the card's long edges, to crop in software, which puts the
  lens at 147 mm. The floor is raised above the clips to get it there; below it the cap is open between the clips
  except for a strip along each side that ties the clip's inner leg into the wall, and the cap widens so the raised
  floor still fits the contents.
  Checked: the sightline to the card's edge past the clips' inner legs, and room above the camera.
- --apex-angle instead gives the first version: a cap of its own slope, with the clips holding the panels' tops just
  far enough apart (--lens) for the camera on its floor.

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
# the clips carry the whole trap (it hangs from the cap), so: long, thick, toothed, and bolted through
LEG = 2.6                      # clip leg and loop thickness
GAP = 0.25                     # clip clearance either side of the sheet
DEPTH = 30.0                   # how far the sheet goes into the clip
TEETH = (0.3, 0.5, 0.7)        # ratchet teeth on the inner leg, as fractions of DEPTH down from the edge
TOOTH = 0.5                    # how far each tooth bites past the sheet's face
FLARE = 2.4                    # the lead-in at the inner leg's end, away from the sheet
BOLT = 3.4                     # M3 clearance holes through both legs (and the sheet, drilled to match)
BOLT_PITCH = 50.0              # along the trap
# the hanger: the trap hangs from it, so a solid eye on the ridge and a solid spine under the ridge to spread the pull
SPINE = 12.0                   # the apex filled solid this far down, the full length
EYE = dict(base=60.0, top=24.0, height=22.0, thick=8.0, hole=10.0)
# drip edges: run-off from the walls would run down over the clips' bolt heads and seep in. A lip along each side,
# just above the clips, angled down so water runs to its tip and drips off; drops fall straight down and meet the
# steep wall again about 1.8x the lip's reach further down the slope, so it has to reach out far enough to land them
# below the bolts (18 mm down the panel, with a washer)
DRIP = dict(up=2.0, root=4.0, length=16.0, droop=15.0, kick=2.0)   # mm above the panel's edge, root width, reach, degrees, tip   # fin along the ridge: base and top length, height above the apex, thickness, hole
CLEAR = 2.0                    # the sightline past the clips' inner legs
LOOP = 1.0                     # the floor's underside above the panels' edges
HOLE_MIN = 14.0                # lens Ø3.6 + the 120° view through the 2 mm floor, with room to spare
MARGIN = 20.0                  # the view past the card's long edges, each side (crop it later in software)
CAM = 4.0                      # the camera module's height, lens to back
ROOM = 3.0                     # wiggle room around what goes inside
ESP32 = (57.2, 28.2, 17.5)     # Freenove ESP32-S3 WROOM CAM: antenna to USB, across, pin tips to the module's top


def solve(lens, apex_angle, sheet, fit=ESP32, room=ROOM, cam_z=0.0, margin=MARGIN):
    """apex_angle None: one triangle (the cap at the panels' slope). Otherwise the cap has its own slope, and the
    clips hold the panels' tops apart just enough to put the lens at `lens`."""
    clip_w = sheet + GAP + LEG                              # the clip's width, across the sheet
    if apex_angle is None:
        # the camera sits on the cap's floor, raised (if need be) above the clips until the lens is high enough for
        # `margin` of view past the card's long edges; the floor has to fit the contents, so the cap widens with it
        lens = (CARD[0] + margin) / math.tan(HALF_ACROSS)
        theta = math.radians(60)
        for _ in range(200):                                # the panels' slope, the cap's corners and the floor settle together
            half_in = (fit[1] + 2 * room) / 2 + (fit[2] + room) / math.tan(theta)   # inside half-width at the floor's top
            corner = half_in + WALL / math.tan(theta / 2)
            for _ in range(100):
                run = W - (corner - clip_w / math.sin(theta) + LOOP / math.tan(theta))   # the wall carries on the leg's outer face
                edge_y = math.sqrt(PANEL ** 2 - run ** 2)
                rise = max(0.0, lens - WALL - (edge_y + LOOP))
                corner = half_in + WALL / math.tan(theta / 2) + rise / math.tan(theta)
            new = math.atan2(edge_y, run)
            if abs(new - theta) < 1e-10:
                break
            theta = (theta + new) / 2
        base = theta
        lens = max(lens, edge_y + LOOP + WALL)
    else:
        edge_y = lens - LOOP - WALL
        run = math.sqrt(PANEL ** 2 - edge_y ** 2)
        theta = math.atan2(edge_y, run)
        base = math.radians(90 - apex_angle / 2)
        half_in = (fit[1] + 2 * room) / 2 + (fit[2] + room) / math.tan(base)
        corner = max(W - run + clip_w / math.sin(theta) - LOOP / math.tan(theta), half_in + WALL / math.tan(base / 2))
    gap = 2 * (W - run)                                    # how far apart the clips hold the edges
    bottom = edge_y + LOOP                                 # the cap's bottom, at the clips
    floor = lens - WALL                                    # the floor the camera and the ESP32 sit on (its underside)
    height = corner * math.tan(base)                        # outside, the cap's bottom to the apex
    apex = bottom + height
    # the sightline past the clip's inner leg: at the edge, and at the leg's flared end down the panel
    sight = min((gap / 2 + run * d / edge_y - off / math.sin(theta)) - CARD[0] * (1 - (edge_y - d) / lens)
                for d, off in ((0, GAP + LEG), (DEPTH * math.sin(theta), GAP + LEG + FLARE)))
    k = 1 - floor / lens                                    # the view's spread at the floor's underside
    hole = (max(HOLE_MIN, 2 * CARD[0] * k + 2), max(HOLE_MIN, 2 * CARD[1] * k + 2))
    fit_from = cam_z + hole[1] / 2 + room                   # the contents start past the hole, toward +z
    spare = (ROOF_LEN / 2 - WALL) - (fit_from + fit[0] + room)
    seen = (lens * math.tan(HALF_ACROSS), lens * math.tan(HALF_ALONG))
    spine_room = (half_in * math.tan(base) - SPINE) - (fit[2] + room)   # inside height under the spine, over the contents
    rise = floor - bottom
    # the drip edge: a drop falls straight from its tip and meets the wall again where the wall has moved out by the
    # tip's reach; measured down the slope from the panel's edge (the bolts are at 18)
    d = DRIP
    reach = d["length"] * math.cos(math.radians(d["droop"]))           # horizontally out from the wall
    root_y = edge_y + d["up"] * math.sin(theta)
    land_y = root_y - reach * math.tan(theta)
    drip_lands = (edge_y - land_y) / math.sin(theta)
    cam_head = (apex - SPINE) - (lens + CAM)              # the camera's back to the solid ridge above it
    checks = {"camera fits under the ridge": cam_head >= 2, "drips land below the bolts": drip_lands >= 18 + 6, "fits beside the hole": spare >= 0, "sightline clears the clips": sight >= CLEAR, "clear of the spine": spine_room >= 0,
              "camera sees the whole card": seen[0] >= CARD[0]}
    return dict(shape="one triangle" if apex_angle is None else "cap", lens=round(lens, 1), cam_z=cam_z,
                edge=round(edge_y, 1), gap=round(gap, 1), panel_angle=round(math.degrees(theta), 1),
                old_panel_angle=round(math.degrees(math.atan2(P0, W)), 1), pitch=round(math.degrees(base), 1),
                apex_angle=round(180 - 2 * math.degrees(base), 1), floor=round(floor, 1), bottom=round(bottom, 1),
                floor_rise=round(rise, 1), apex=round(apex, 1),
                corner=round(corner, 1), height=round(height, 1), sheet=sheet,
                hole_across=round(hole[0], 1), hole_along=round(hole[1], 1), sight_room=round(sight, 1),
                seen_across=round(2 * seen[0], 1), seen_along=round(2 * seen[1], 1), length=ROOF_LEN,
                margin_across=round(seen[0] - CARD[0], 1), margin_along=round(seen[1] - CARD[1] - abs(cam_z), 1),
                taller_by=round(apex - P0, 1), panel=round(PANEL, 1), fit=list(fit), room=room,
                fit_z=[round(fit_from, 1), round(fit_from + fit[0], 1)], fit_spare=round(spare, 1),
                inside_width=round(2 * half_in, 1), inside_height=round(half_in * math.tan(base), 1),
                overall=round(apex + EYE["height"], 1), hanger=dict(EYE, spine=SPINE, top_y=round(apex + EYE["height"], 1)),
                spine_room=round(spine_room, 1), camera_headroom=round(cam_head, 1), margin=margin, drip=dict(DRIP, lands_down_slope=round(drip_lands, 1)), checks=checks)


def clip_profile(sheet, L, up=12.0):
    """The clip's section in its own frame: u along the roof (up toward the apex), v out of the trap. The sheet sits
    at v in [0, sheet], u <= 0, its cut edge at u = 0. A straight outer leg whose outer face the cap's wall carries
    on; an inner leg with ratchet teeth (each ramps up on its lower side so the sheet slides in, and drops square on
    its upper side, so the corrugated sheet's flutes, which run along the trap like the teeth, catch on it if the
    sheet is pulled out) and a flared lead-in. Both legs run up past the edge into the cap's floor and wall (build()
    trims them level with the floor's top), which closes the R over the sheet's edge without a bulge; with the floor
    raised, they run up their own line to it. Then M3 holes
    through both legs every BOLT_PITCH, so a bolt or pin through the drilled sheet holds it whatever the friction
    does."""
    o0, o1 = sheet + GAP, sheet + GAP + LEG
    outer = cq.Workplane("XY").polyline([(-DEPTH, o0), (up, o0), (up, o1), (-DEPTH, o1)]).close()
    i0 = -GAP                            # the inner leg's face toward the sheet
    face = [(up, i0), (0, i0)]
    for f in TEETH:                      # from the edge down: square face on top, ramp below
        u = -f * DEPTH
        face += [(u, i0), (u, i0 + GAP + TOOTH), (u - 3.0, i0)]
    face += [(-0.9 * DEPTH, i0), (-DEPTH, i0 - FLARE)]
    back = [(-DEPTH, i0 - FLARE - LEG), (-0.9 * DEPTH, i0 - LEG), (up, i0 - LEG)]
    inner = cq.Workplane("XY").polyline(face + back).close()
    clip = outer.extrude(L).union(inner.extrude(L))
    n = int((L - 2 * 15) // BOLT_PITCH)
    for k in range(n + 1):               # bolt holes, centred along the clip, between the teeth
        z = L / 2 + (k - n / 2) * BOLT_PITCH
        hole = cq.Workplane("XZ").center(-0.6 * DEPTH, z).circle(BOLT / 2).extrude(20, both=True)
        clip = clip.cut(hole)
    return clip


def build(p):
    L = p["length"]
    sheet = p["sheet"]
    floor, apex, corner, bottom = p["floor"], p["apex"], p["corner"], p["bottom"]
    theta = math.radians(p["panel_angle"])
    base = math.radians(p["pitch"])
    # the shell: outer triangle minus the inner one, closed at both ends; its bottom is at the clips
    tri = [(-corner, bottom), (corner, bottom), (0, apex)]
    outer = cq.Workplane("XY").polyline(tri).close().extrude(L).translate((0, 0, -L / 2))
    wire = cq.Workplane("XY").polyline(tri).close().val()
    inner_wire = cq.Wire.assembleEdges(wire.Edges()).offset2D(-WALL, "intersection")[0]
    inner = cq.Workplane("XY").add(cq.Face.makeFromWires(inner_wire)).wires().toPending().extrude(L - 2 * WALL).translate((0, 0, -(L - 2 * WALL) / 2))
    body = outer.cut(inner)
    # the floor the camera and the ESP32 sit on, raised above the clips when the lens needs the height. The bottom of
    # the cap is then open between the clips: only a strip along each side stays, tying the clip's inner leg (which
    # sits inside the wall's line) into the wall
    if p["floor_rise"] > 0.01:
        x_in = lambda y: corner - WALL / math.sin(base) - (y - bottom) / math.tan(base)   # noqa: E731  the walls' inside
        plate = (cq.Workplane("XY").polyline([(-x_in(floor), floor), (x_in(floor), floor), (x_in(floor + WALL), floor + WALL),
                                               (-x_in(floor + WALL), floor + WALL)]).close()
                 .extrude(L - 2 * WALL).translate((0, 0, -(L - 2 * WALL) / 2)))
        body = body.union(plate)
        leg_in = p["gap"] / 2 - LOOP / math.tan(theta) - (GAP + LEG) / math.sin(theta)   # the inner leg's inside, at the bottom
        open_half = leg_in                               # the strip ends at the inner leg, which runs on up to the floor
        body = body.cut(cq.Workplane("XY").box(2 * open_half, WALL + 2, L - 2 * WALL).translate((0, bottom + WALL / 2, 0)))
        # between the inner leg (running up to the floor) and the wall: solid, not a sealed pocket
        x_leg = lambda y: leg_in - (y - bottom) / math.tan(theta)   # noqa: E731  the inner leg's inside face
        for sx in (-1, 1):
            fill = [(sx * x_leg(bottom), bottom), (sx * x_in(bottom), bottom), (sx * x_in(floor + WALL), floor + WALL),
                    (sx * x_leg(floor + WALL), floor + WALL)]
            body = body.union(cq.Workplane("XY").polyline(fill).close().extrude(L - 2 * WALL).translate((0, 0, -(L - 2 * WALL) / 2)))
    # the hole under the camera
    body = body.cut(cq.Workplane("XY").box(p["hole_across"], 3 * WALL, p["hole_along"]).translate((0, floor + WALL / 2, p["cam_z"])))
    # the hanger: the apex filled solid SPINE mm down the full length (a beam that spreads the pull into both walls),
    # and a fin on the ridge in the middle with an eye across the trap
    half = SPINE * (corner / (apex - bottom))               # the outer triangle's half-width SPINE below the apex
    body = body.union(cq.Workplane("XY").polyline([(-half, apex - SPINE), (half, apex - SPINE), (0, apex)]).close()
                      .extrude(L - 2 * WALL).translate((0, 0, -(L - 2 * WALL) / 2)))
    e = EYE
    r_top = e["top"] / 2
    # the fin's root goes down to where the roof is as wide as the fin, so its sides rise straight out of the walls
    # (rooted any higher, the fin would overhang the walls: a ledge that drips and needs supports to print)
    root = apex - (e["thick"] / 2) * (apex - bottom) / corner - 0.5
    fin = (cq.Workplane("YZ").polyline([(root, -e["base"] / 2), (root, e["base"] / 2),
                                         (apex + e["height"] - r_top, r_top), (apex + e["height"] - r_top, -r_top)]).close()
           .extrude(e["thick"] / 2, both=True)
           .union(cq.Workplane("YZ").center(apex + e["height"] - r_top, 0).circle(r_top).extrude(e["thick"] / 2, both=True)))
    fin = fin.cut(cq.Workplane("YZ").center(apex + e["height"] - r_top, 0).circle(e["hole"] / 2).extrude(e["thick"], both=True))
    body = body.union(fin.intersect(cq.Workplane("XY").box(400, 400, 400).translate((0, root + 200, 0))))
    # the drip edges, on the line of the wall and the clips' outer legs
    d = DRIP
    out_x = p["gap"] / 2 + (sheet + GAP + LEG) / math.sin(theta)    # the outer leg's outer face, at the panel's edge
    for sx in (-1, 1):
        up = np.array([-sx * math.cos(theta), math.sin(theta)])       # up the wall
        r1 = np.array([sx * out_x, p["edge"]]) + d["up"] * up - 0.5 * np.array([sx * math.sin(theta), math.cos(theta)])
        r2 = r1 - d["root"] * up
        tip = r1 + d["length"] * np.array([sx * math.cos(math.radians(d["droop"])), -math.sin(math.radians(d["droop"]))])
        kick = tip + np.array([0, -d["kick"]])
        pts = [tuple(r1 + 0.6 * up), tuple(tip), tuple(kick), tuple(r2)]
        lip = cq.Workplane("XY").polyline(pts).close().extrude(L).translate((0, 0, -L / 2))
        body = body.union(lip)
    # the clips, one per side, the trap's full length, on the panels' top edges. With the floor raised, the legs run on
    # up their own line to it (the inner leg ties the clip into the floor; the outer one is inside the wall anyway)
    raised = p["floor_rise"] > 0.01
    top_y = (floor + WALL) if raised else (bottom + WALL)
    clip0 = clip_profile(sheet, L, up=(top_y - p["edge"]) / math.sin(theta) + 2)
    for sx in (-1, 1):
        # the frame for the left side (u up the panel toward the middle, v out of the trap) is right-handed
        clip = clip0.rotate((0, 0, 0), (0, 0, 1), math.degrees(theta)).translate((-p["gap"] / 2, p["edge"], -L / 2))
        if sx > 0:
            clip = clip.mirror("YZ")
        clip = clip.intersect(cq.Workplane("XY").box(400, top_y, L + 2, centered=(True, False, True)))   # nothing above the floor's top
        body = body.union(clip)
    return body


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lens", type=float, default=124.0, help="with --apex-angle: the lens height")
    ap.add_argument("--margin", type=float, default=MARGIN, help="view past the card's long edges, each side, mm")
    ap.add_argument("--apex-angle", type=float, default=None, help="a cap of its own slope (first version); default: one triangle")
    ap.add_argument("--sheet", type=float, default=3.0)
    ap.add_argument("--fit", default=",".join(map(str, ESP32)), help="what goes inside: length,width,height in mm")
    ap.add_argument("--room", type=float, default=ROOM, help="wiggle room around it, mm")
    ap.add_argument("out", nargs="?", default=str(Path(__file__).resolve().parent.parent))
    a = ap.parse_args()
    out = Path(a.out)
    p = solve(a.lens, a.apex_angle, a.sheet, tuple(float(x) for x in a.fit.split(",")), a.room, margin=a.margin)
    print(json.dumps(p, indent=1))
    bad = [k for k, ok in p["checks"].items() if not ok]
    if bad:
        raise SystemExit("doesn't work: " + ", ".join(bad))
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
