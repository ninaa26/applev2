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
# the hatch: the raised floor is a drawer that slides out of the cap's +z end, through a frame 14 mm in from the end
# (the walls and ridge carry on past it as a hood), its end plate pressing a gasket cord against the frame
HATCH = dict(frame=3.0, top_bar=11.0, hood=8.0, plate=3.0, slide=0.4, groove=(2.0, 1.2), sill_drop=3.0,
             boss=4.5, boss_low=3.5, insert=4.0, screw=3.4, boss_len=8.0, handle=(30.0, 6.0, 8.0), pass_room=1.4, seal_gap=5.2)
# All three thumbscrews sit outside the gasket's loop, so their holes can't let water in. top_bar: the frame's top,
# tall enough for the top screw. The opening is only as wide as the drawer needs: the floor's full width at floor
# level, then a column the ESP32 passes through (pass_room either side), then the walls' slope; that leaves solid
# frame in the two bottom corners for the lower screws, seal_gap clear of the opening (hole, wall, groove, wall)
ROOM = 3.0                     # wiggle room around what goes inside
# The mounts on the drawer. The camera (OV5640 module, 8 x 8 x 4, its ribbon leaving one side in the plane of its
# back) sits lens down with its face on the floor's top, so the lens is at the floor's top, looking down through a
# countersunk hole whose sides (62 deg off vertical) stay outside the 120 deg view. Over it goes a cover, after the
# OV5640 FPC module cover (a sleeve round the module, a plate, round lobes at the sides): the sleeve hugs the module
# (crush ribs on three walls bite `rib` into it) and keys into a groove in the floor, the plate presses on the module's
# back (`squeeze` past it), the ribbon leaves through a slot in the +z wall, and the lobes take M2 screws into two
# bosses on the floor. So the camera can't slide, turn or lift.
CAM_MOUNT = dict(module=8.0, height=4.0, fit=0.15, wall=1.6, plate=1.5, squeeze=0.2, rib=0.15, rib_w=1.0,
                 key=0.6, key_gap=0.2, key_room=0.1, slot=(7.6, 0.8), glass=1.8, aperture=0.5, cone=62.0,
                 screw_x=9.6, lobe=3.0, ear=2.0, boss=2.8, pilot=1.6, screw=2.4, skin=0.6)
# The ESP32 (Freenove ESP32-S3 WROOM CAM, its pin headers down) is held by its corners only, so every header pin
# stays free for Dupont jumper plugs (the LED strips' wires): under each corner, past the last pin, a tongue it rests
# on; beside it a post and a side stop, so it can't slide either way; on top a clamp tab with an M2 screw into the
# post, so it can't lift. Under each pin row a slot through the drawer's floor lets the plugs (14 mm long) and their
# wires drop through into the trap; unplug them before sliding the drawer out. USB-C toward the hatch, so it can be
# plugged in with the drawer out; the camera socket faces the camera. Board numbers from Freenove's STEP
# (hardware/trap_camera, on the trap-camera branch).
BOARD = dict(pcb=(51.26, 1.54, 28.2), pins_down=14.21, spacer=(4.05, 1.51), row=12.7, pin=0.64, last_pin=24.13,
             module=(-31.51, -5.99, 18.04, 3.12), usb=(18.39, 25.71, 3.26), usb_z=(-10.1, -1.16, 1.2, 10.14),
             socket=(-0.75, 5.75, 16.1, 2.25))
ESP_MOUNT = dict(at=56.0, tip_gap=0.4, post=(11.0, 14.4), post_len=5.0, post_gap=0.4, usb_room=2.6,
                 tongue=(9.6, 11.2), tongue_under=1.2, stop=(14.3, 15.2), stop_gap=0.2,
                 plug=(2.54, 14.0), wire=6.0, plug_slot=(11.25, 14.3), plug_room=0.5,
                 tab_over=0.83, tab=2.0, pilot=1.6, screw=2.4, pilot_depth=6.0)
# The LED strips (hardware/led_strip: WS2812B, 5 V, waterproof, 60/m, 11.96 mm wide, 2.7 mm with its silicone): two
# lines under the drawer's floor, one either side of the camera, as close in as the clips' inner legs allow, facing
# down. Light from beside the camera keeps the moths' shadows short and under them (the bench test of 2026-10-06), and
# from both sides they fill each other's. Each lies in a channel: an outer wall and, away from the camera, an inner
# one, each with a lip under the strip's edge (clear of the LEDs), as well as the strip's own adhesive. They slide out
# with the drawer; the sill has notches to let them through, and their wires go up through a hole near the hatch.
LED = dict(width=11.96, thick=2.7, clear=0.15, wall=1.0, lip=0.8, lip_t=0.8, leg_room=0.5, count=14, pitch=16.67,
           start=120.0, open_cam=20.0, wire_hole=4.0, wire_z=122.5)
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
    # with the floor raised, the floor itself is the hatch's drawer (built in drawer()): the cap is open between the
    # clips below it, and the solid between each clip's inner leg (which runs up its own line) and the wall stops at
    # the floor's underside, as the rail the drawer slides on
    x_in = lambda y: corner - WALL / math.sin(base) - (y - bottom) / math.tan(base)   # noqa: E731  the walls' inside
    raised = p["floor_rise"] > 0.01
    if raised:
        leg_in = p["gap"] / 2 - LOOP / math.tan(theta) - (GAP + LEG) / math.sin(theta)   # the inner leg's inside, at the bottom
        body = body.cut(cq.Workplane("XY").box(2 * leg_in, WALL + 2, L - 2 * WALL).translate((0, bottom + WALL / 2, 0)))
        x_leg = lambda y: leg_in - (y - bottom) / math.tan(theta)   # noqa: E731  the inner leg's inside face
        for sx in (-1, 1):
            rail = [(sx * x_leg(bottom), bottom), (sx * x_in(bottom), bottom), (sx * x_in(floor), floor), (sx * x_leg(floor), floor)]
            body = body.union(cq.Workplane("XY").polyline(rail).close().extrude(L - 2 * WALL).translate((0, 0, -(L - 2 * WALL) / 2)))
    else:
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
    top_y = floor if raised else (bottom + WALL)
    clip0 = clip_profile(sheet, L, up=(top_y - p["edge"]) / math.sin(theta) + 2)
    for sx in (-1, 1):
        # the frame for the left side (u up the panel toward the middle, v out of the trap) is right-handed
        clip = clip0.rotate((0, 0, 0), (0, 0, 1), math.degrees(theta)).translate((-p["gap"] / 2, p["edge"], -L / 2))
        if sx > 0:
            clip = clip.mirror("YZ")
        clip = clip.intersect(cq.Workplane("XY").box(400, top_y, L + 2, centered=(True, False, True)))   # nothing above the rails
        body = body.union(clip)
    if raised:
        body = hatch_frame(p, body, x_in)
    return body


def hatch_geometry(p, x_in):
    """The hatch's shapes in the cross-section (x, y) and where they sit along the trap (z)."""
    h, L, floor = HATCH, p["length"], p["floor"]
    top = p["apex"] - SPINE                                   # the cavity's top: the solid ridge's underside
    trap = lambda inset, y0, y1: [(-(x_in(y0) - inset), y0), (x_in(y0) - inset, y0), (x_in(y1) - inset, y1), (-(x_in(y1) - inset), y1)]   # noqa: E731
    z_out = L / 2 - h["hood"]                                 # the plate's outer face
    z_frame = z_out - h["plate"] - h["frame"]                 # the frame's inner face
    # the opening, right half from the bottom up, then mirrored: the floor's slot, the ESP32's column, the walls' slope
    slot = floor + WALL + 0.6
    col = p["fit"][1] / 2 + h["pass_room"]
    side = lambda y: x_in(y) - h["frame"]                    # noqa: E731
    meet = floor + (x_in(floor) - h["frame"] - col) * math.tan(math.radians(p["pitch"]))   # where the slope reaches the column
    y_top = top - h["top_bar"]
    right = [(side(floor), floor), (side(floor), slot), (col, slot), (col, meet), (side(y_top), y_top)]
    opening = right + [(-x, y) for x, y in reversed(right)]
    plate = trap(h["slide"], floor, top - h["slide"])         # the end plate, inside the hood with a slide gap
    # the lower screws: in the frame's bottom corners, seal_gap clear of the opening (above the slot, outside the column)
    y_low = slot + h["seal_gap"]
    x_low = (col + h["seal_gap"] + x_in(y_low) - (h["insert"] / 2 + 0.8)) / 2
    top_boss = (0.0, top - h["top_bar"] / 2)                  # the third screw, in the frame's top bar
    return dict(top=top, z_out=z_out, z_frame=z_frame, opening=opening, plate=plate, column=col,
                bosses=[(-x_low, y_low), (x_low, y_low), top_boss], boss_r=[h["boss_low"], h["boss_low"], h["boss"]])


def hatch_frame(p, body, x_in):
    """The cap's side of the hatch: open the +z end above the rails, then a frame for the plate to close on, three bosses
    for M3 heat-set inserts (the lower two running the full length), and a sill under the opening that slopes outward."""
    h, L, floor, bottom = HATCH, p["length"], p["floor"], p["bottom"]
    g = hatch_geometry(p, x_in)
    cavity = [(-x_in(floor), floor), (x_in(floor), floor), (x_in(g["top"]), g["top"]), (-x_in(g["top"]), g["top"])]
    poly = lambda pts: cq.Workplane("XY").polyline(pts).close()   # noqa: E731
    # open the end above the rails, through the end wall
    body = body.cut(poly(cavity).extrude(WALL + h["hood"] + 2).translate((0, 0, L / 2 - WALL - 1)))
    # the frame: the cavity's outline less the opening, 3 mm thick
    frame = poly(cavity).extrude(h["frame"]).cut(poly(g["opening"]).extrude(h["frame"])).translate((0, 0, g["z_frame"]))
    body = body.union(frame)
    for i, ((bx, by), br) in enumerate(zip(g["bosses"], g["boss_r"])):   # bosses behind the frame, with holes for the inserts
        # the lower two run the cap's whole length, a rib along each wall from the frame to the far end
        z_start = -L / 2 if i < 2 else g["z_frame"] - h["boss_len"]
        run = g["z_frame"] + h["frame"] - z_start
        boss = cq.Workplane("XY").center(bx, by).circle(br).extrude(run).translate((0, 0, z_start))
        if i < 2:                                             # webbed into the wall along its whole length
            sx = 1 if bx > 0 else -1
            web = [(bx, by - br), (sx * (x_in(by - br) + 1), by - br), (sx * (x_in(by + br) + 1), by + br), (bx, by + br)]
            boss = boss.union(poly(web).extrude(run).translate((0, 0, z_start)))
        body = body.union(boss.intersect(poly(cavity).extrude(L).translate((0, 0, -L / 2))))
        body = body.cut(cq.Workplane("XY").center(bx, by).circle(h["insert"] / 2).extrude(h["boss_len"]).translate((0, 0, g["z_frame"] + h["frame"] - h["boss_len"])))
    # the sill: the end of the open space under the floor, closed from the frame out, its top under the plate and then
    # sloping down and out so water can't stand against the plate's bottom edge
    z0 = g["z_frame"]
    inner_bottom = [(-x_in(bottom), bottom - 1), (x_in(bottom), bottom - 1), (x_in(floor), floor), (-x_in(floor), floor)]
    sill = poly(inner_bottom).extrude(L / 2 - z0).translate((0, 0, z0))
    slope = (cq.Workplane("YZ").polyline([(floor + 0.01, g["z_out"]), (floor + 0.01, L / 2 + 1), (floor - h["sill_drop"], L / 2 + 1)]).close()
             .extrude(200, both=True))
    body = body.union(sill.cut(slope))
    lg = led_geometry(p)                                      # notches for the LED strips' channels to slide through
    for sx in (-1, 1):
        x0n, x1n = lg["slot"][0] - LED["wall"] - 0.5, lg["x_wall"] + 0.4
        notch = cq.Workplane("XY").box(x1n - x0n, lg["depth"] + 0.5, L / 2 - z0 + 2).translate((sx * (x0n + x1n) / 2, floor - (lg["depth"] + 0.5) / 2 + 0.01, (z0 + L / 2) / 2))
        body = body.cut(notch)
    return body


def drawer(p):
    """The drawer: the floor the camera and the ESP32 sit on (it rides on the rails, through the frame) and the end
    plate that closes the hatch, with a gasket groove on its inner face (around the opening, down to the floor), three
    screw holes and a pull."""
    h, L, floor, bottom, corner = HATCH, p["length"], p["floor"], p["bottom"], p["corner"]
    base = math.radians(p["pitch"])
    x_in = lambda y: corner - WALL / math.sin(base) - (y - bottom) / math.tan(base)   # noqa: E731
    g = hatch_geometry(p, x_in)
    poly = lambda pts: cq.Workplane("XY").polyline(pts).close()   # noqa: E731
    half = x_in(floor + WALL) - h["frame"] - h["slide"]       # fits through the opening, rests on the rails
    z0, z1 = -L / 2 + WALL + h["slide"], g["z_frame"] + h["frame"]
    tray = cq.Workplane("XY").box(2 * half, WALL, z1 - z0).translate((0, floor + WALL / 2, (z0 + z1) / 2))
    groove, bosses = camera_mount(p)
    corners, plug_slots = esp32_mount(p)
    channels, wire_holes = led_channels(p)
    tray = tray.cut(camera_hole(p)).cut(groove).cut(plug_slots).union(bosses).union(corners).union(channels).cut(wire_holes)
    plate = poly(g["plate"]).extrude(h["plate"]).translate((0, 0, z1))
    # the gasket groove: a band around the opening, on the plate's inner face, where it presses on the frame
    ow = cq.Wire.assembleEdges(poly(g["opening"]).val().Edges())
    band = (cq.Workplane("XY").add(cq.Face.makeFromWires(ow.offset2D(h["frame"] / 2 + h["groove"][0] / 2)[0])).wires().toPending().extrude(h["groove"][1])
            .cut(cq.Workplane("XY").add(cq.Face.makeFromWires(ow.offset2D(h["frame"] / 2 - h["groove"][0] / 2)[0])).wires().toPending().extrude(h["groove"][1])))
    band = band.intersect(cq.Workplane("XY").box(400, 400, 400).translate((0, floor + WALL + 0.5 + 200, 0)))
    plate = plate.cut(band.translate((0, 0, z1)))
    for bx, by in g["bosses"]:
        plate = plate.cut(cq.Workplane("XY").center(bx, by).circle(h["screw"] / 2).extrude(h["plate"] + 1).translate((0, 0, z1 - 0.5)))
    hw, hh, hd = h["handle"]                                  # a pull on the outer face, inside the hood's depth
    y_h = floor + (g["top"] - floor) * 0.45
    hd = min(hd, h["hood"] - 1)
    plate = plate.union(cq.Workplane("XY").box(hw, hh, hd).translate((0, y_h, z1 + h["plate"] + hd / 2)))
    return tray.union(plate)


def hole_down(x, y, z, d, depth):
    """A cylinder of diameter d going down from (x, y, z), depth deep: a hole to cut, or a pin."""
    return cq.Workplane("XY").add(cq.Solid.makeCylinder(d / 2, depth, cq.Vector(x, y - depth, z), cq.Vector(0, 1, 0)))


def camera_mount(p):
    """The drawer's side of the camera's mount: the groove the cover's sleeve keys into (cut) and the two screw bosses
    (added). Returns (groove, bosses)."""
    c, top, z = CAM_MOUNT, p["floor"] + WALL, p["cam_z"]
    inner = c["module"] / 2 + c["fit"]                        # the sleeve's inside, half
    outer = inner + c["wall"]
    lo, hi = inner - c["key_room"], outer + c["key_room"]
    groove = (cq.Workplane("XY").box(2 * hi, c["key"] + 0.01, 2 * hi).cut(cq.Workplane("XY").box(2 * lo, 1, 2 * lo))
              .translate((0, top - c["key"] / 2 + 0.005, z)))
    y_ear = top + c["height"] - c["squeeze"] + c["plate"] - c["ear"]   # the lobes' underside: the bosses' top
    bosses = None
    for sx in (-1, 1):
        b = hole_down(sx * c["screw_x"], y_ear, z, 2 * c["boss"], y_ear - top + 0.01)
        b = b.cut(hole_down(sx * c["screw_x"], y_ear, z, c["pilot"], y_ear - top + WALL - c["skin"]))
        bosses = b if bosses is None else bosses.union(b)
    return groove, bosses


def camera_cover(p, ribs=True):
    """The cover over the camera: sleeve, plate, ribbon slot, crush ribs and two screw lobes."""
    c, top, z = CAM_MOUNT, p["floor"] + WALL, p["cam_z"]
    inner = c["module"] / 2 + c["fit"]
    outer = inner + c["wall"]
    y_plate = top + c["height"] - c["squeeze"]              # the plate's underside, squeeze into the module's back
    y0 = top - c["key"] + c["key_gap"]                       # the sleeve's bottom, in the floor's groove
    y1 = y_plate + c["plate"]
    box = lambda dx, dy, dz, x, y, zz: cq.Workplane("XY").box(dx, dy, dz).translate((x, y, zz))   # noqa: E731
    cover = box(2 * outer, y1 - y0, 2 * outer, 0, (y0 + y1) / 2, z).cut(box(2 * inner, y_plate - y0 + 0.01, 2 * inner, 0, (y0 + y_plate) / 2 - 0.005, z))
    sw, sh = c["slot"]                                        # the ribbon's way out, under the plate
    cover = cover.cut(box(sw, sh + 0.01, c["wall"] + 2, 0, y_plate - sh / 2 + 0.005, z + inner + c["wall"] / 2))
    y_ear = y1 - c["ear"]
    for sx in (-1, 1):
        lobe = (box(c["screw_x"] - outer + 0.5, c["ear"], 2 * c["lobe"], sx * (outer - 0.5 + c["screw_x"]) / 2, y_ear + c["ear"] / 2, z)
                .union(hole_down(sx * c["screw_x"], y1, z, 2 * c["lobe"], c["ear"])))
        cover = cover.union(lobe).cut(hole_down(sx * c["screw_x"], y1 + 1, z, c["screw"], c["ear"] + 2))
    if ribs:                                                  # crush ribs on the -x, +x and -z walls (not the slot's)
        h = y_plate - top - 0.5
        for x, zz, wx, wz in ((-inner + c["rib"], 0, 2 * c["rib"], c["rib_w"]), (inner - c["rib"], 0, 2 * c["rib"], c["rib_w"]),
                              (0, -inner + c["rib"], c["rib_w"], 2 * c["rib"])):
            cover = cover.union(box(wx, h, wz, x, top + 0.5 + h / 2, z + zz))
    return cover


def camera_hole(p):
    """The countersink under the lens: the glass's radius plus a little at the floor's top, widening downward."""
    c, top = CAM_MOUNT, p["floor"] + WALL
    r0 = c["glass"] + c["aperture"]
    r1 = r0 + (WALL + 1) * math.tan(math.radians(c["cone"]))
    return cq.Workplane("XY").add(cq.Solid.makeCone(r1, r0, WALL + 1.01, cq.Vector(0, top - WALL - 1, p["cam_z"]), cq.Vector(0, 1, 0)))


def esp32_frame(p):
    """Where the ESP32 sits: the PCB's top, and where along the trap its middle is."""
    b, m = BOARD, ESP_MOUNT
    return p["floor"] + WALL + m["tip_gap"] + b["pins_down"], m["at"]


def esp32_mount(p):
    """The ESP32's four corner mounts on the drawer's floor (each a post, a tongue under the board and a side stop) and
    the slots under its pin rows (returned to cut). Returns (mounts, slots)."""
    b, m = BOARD, ESP_MOUNT
    top = p["floor"] + WALL
    y_pcb, zc = esp32_frame(p)
    y_under = y_pcb - b["pcb"][1]                             # the board's underside
    box = lambda x0, x1, y0, y1, z0, z1: cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0).translate(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))   # noqa: E731
    end = b["pcb"][0] / 2                                     # the board's ends, from its middle
    p0, p1 = end + m["post_gap"], end + m["post_gap"] + m["post_len"]
    out, slots = None, None
    for sx in (-1, 1):
        X = lambda x0, x1: (min(sx * x0, sx * x1), max(sx * x0, sx * x1))   # noqa: E731
        for sz in (-1, 1):
            Z = lambda z0, z1: (min(zc + sz * z0, zc + sz * z1), max(zc + sz * z0, zc + sz * z1))   # noqa: E731
            # the post past the corner, full height to the board's top; inside it, kept below a USB-C plug's body
            part = box(*X(*m["post"]), top, y_pcb, *Z(p0, p1))
            part = part.union(box(*X(m["tongue"][0], m["post"][0] + 0.01), top, y_pcb - m["usb_room"], *Z(p0, p1)))
            # the tongue under the board's corner, past the last pin's plug
            part = part.union(box(*X(*m["tongue"]), top, y_under, *Z(end - m["tongue_under"], p0 + 0.01)))
            # the side stop beside the board's long edge
            part = part.union(box(*X(*m["stop"]), top, y_pcb, *Z(end - m["tongue_under"], p1)))
            part = part.cut(hole_down(sx * sum(m["post"]) / 2, y_pcb, zc + sz * (p0 + p1) / 2, m["pilot"], m["pilot_depth"]))
            out = part if out is None else out.union(part)
        half = b["last_pin"] + m["plug"][0] / 2 + m["plug_room"]
        slot = box(*X(*m["plug_slot"]), top - WALL - 1, top + 0.01, zc - half, zc + half)
        slots = slot if slots is None else slots.union(slot)
    return out, slots


def dupont_plugs(p):
    """A Dupont plug on every header pin, pushed up to the spacer, with a stub of wire below: the room they need."""
    b, m = BOARD, ESP_MOUNT
    y_pcb, zc = esp32_frame(p)
    y0 = y_pcb - b["spacer"][0]
    w, length = m["plug"]
    out = None
    for sx in (-1, 1):
        row = cq.Workplane("XY").box(w, length + m["wire"], 2 * b["last_pin"] + w).translate((sx * b["row"], y0 - (length + m["wire"]) / 2, zc))
        out = row if out is None else out.union(row)
    return out


def esp32_clamps(p):
    """Four tabs, one per corner: on its post, reaching tab_over onto the board's corner, past the last header pin."""
    b, m = BOARD, ESP_MOUNT
    y_pcb, zc = esp32_frame(p)
    x0, x1 = m["post"]
    post_z0 = b["pcb"][0] / 2 + m["post_gap"]
    tabs = []
    for sx in (-1, 1):
        for sz in (-1, 1):
            za, zb = zc + sz * (b["pcb"][0] / 2 - m["tab_over"]), zc + sz * (post_z0 + m["post_len"])
            pz = zc + sz * (post_z0 + m["post_len"] / 2)
            t = cq.Workplane("XY").box(x1 - x0, m["tab"], abs(zb - za)).translate((sx * (x0 + x1) / 2, y_pcb + 0.05 + m["tab"] / 2, (za + zb) / 2))
            t = t.cut(hole_down(sx * (x0 + x1) / 2, y_pcb + m["tab"] + 1, pz, m["screw"], m["tab"] + 2))
            tabs.append(t)
    return tabs


def led_geometry(p):
    """Where the strips lie: the slot between the channel's walls (x, the outer side), the strip's middle, its z range."""
    t = math.radians(p["panel_angle"])
    leg_in = p["gap"] / 2 - LOOP / math.tan(t) - (GAP + LEG) / math.sin(t)
    x_leg = lambda y: leg_in - (y - p["bottom"]) / math.tan(t)   # noqa: E731  the clip's inner leg, inside face
    e = LED
    x_wall = x_leg(p["floor"]) - e["leg_room"]               # the outer wall's outer face, at the floor (the legs lean in)
    slot_out = x_wall - e["wall"]
    slot_in = slot_out - e["width"] - 2 * e["clear"]
    z1 = e["start"]
    z0 = z1 - e["count"] * e["pitch"]
    return dict(x_wall=x_wall, slot=(slot_in, slot_out), mid=(slot_in + slot_out) / 2, z=(z0, z1),
                depth=e["thick"] + e["lip_t"])


def led_channels(p):
    """The two channels under the drawer's floor (added), and the wire holes up through it (returned to cut)."""
    e, g = LED, led_geometry(p)
    floor, (z0, z1), depth = p["floor"], g["z"], g["depth"]
    box = lambda dx, dy, dz, x, y, zz: cq.Workplane("XY").box(dx, dy, dz).translate((x, y, zz))   # noqa: E731
    out, holes = None, None
    zc, zl = (z0 + z1) / 2, z1 - z0 + 2
    for sx in (-1, 1):
        si, so = g["slot"]
        wall = box(e["wall"], depth, zl, sx * (so + e["wall"] / 2), floor - depth / 2, zc)
        wall = wall.union(box(e["lip"], e["lip_t"], zl, sx * (so - e["lip"] / 2), floor - depth + e["lip_t"] / 2, zc))
        # the inner wall stops short of the camera, where it would show at the image's corners
        for a, b in ((z0 - 1, p["cam_z"] - e["open_cam"]), (p["cam_z"] + e["open_cam"], z1 + 1)):
            m, n = (a + b) / 2, b - a
            wall = wall.union(box(e["wall"], depth, n, sx * (si - e["wall"] / 2), floor - depth / 2, m))
            wall = wall.union(box(e["lip"], e["lip_t"], n, sx * (si + e["lip"] / 2), floor - depth + e["lip_t"] / 2, m))
        out = wall if out is None else out.union(wall)
        h = hole_down(sx * g["mid"], floor + WALL + 1, e["wire_z"], e["wire_hole"], WALL + 2)
        holes = h if holes is None else holes.union(h)
    return out, holes


def contents(p):
    """Stand-ins for the camera, its ribbon and the ESP32 (boxes from the boards' dimensions), for the page and the
    checks: name -> (solid, colour)."""
    b, c = BOARD, CAM_MOUNT
    top, z = p["floor"] + WALL, p["cam_z"]
    y_pcb, zc = esp32_frame(p)
    box = lambda dx, dy, dz, x, y, zz: cq.Workplane("XY").box(dx, dy, dz).translate((x, y, zz))   # noqa: E731
    out = {}
    out["camera"] = (box(8, 3.2, 8, 0, top + 0.8 + 1.6, z).union(box(8, 0.8, 8, 0, top + 4 - 0.4, z)), (205, 208, 212))
    out["lens"] = (hole_down(0, top + 0.6, z, 2 * c["glass"], 0.6), (58, 42, 106))
    board = box(b["pcb"][2], b["pcb"][1], b["pcb"][0], 0, y_pcb - b["pcb"][1] / 2, zc)   # board x runs along the trap
    m0, m1, mw, mh = b["module"]
    board_parts = dict(
        esp32_pcb=(board, (24, 74, 52)),
        esp32_module=(box(mw, mh, m1 - m0, 0, y_pcb + mh / 2, zc + (m0 + m1) / 2), (190, 192, 196)),
        esp32_socket=(box(b["socket"][2], b["socket"][3], b["socket"][1] - b["socket"][0], 0, y_pcb + b["socket"][3] / 2, zc + (b["socket"][0] + b["socket"][1]) / 2), (30, 30, 30)),
    )
    u0, u1, uh = b["usb"]
    za, zb2, zc2, zd = b["usb_z"]
    board_parts["esp32_usb"] = (box(zb2 - za, uh + 1, u1 - u0, (za + zb2) / 2, y_pcb + uh / 2 - 0.5, zc + (u0 + u1) / 2)
                                .union(box(zd - zc2, uh + 1, u1 - u0, (zc2 + zd) / 2, y_pcb + uh / 2 - 0.5, zc + (u0 + u1) / 2)), (225, 225, 228))
    sp_lo, sp_hi = b["spacer"]
    spacers = None
    pins = None
    for sx in (-1, 1):
        sp = box(2.54, sp_lo - sp_hi, 2 * b["last_pin"] + 2.54, sx * b["row"], y_pcb - (sp_lo + sp_hi) / 2, zc)
        spacers = sp if spacers is None else spacers.union(sp)
        for i in range(20):
            pz = zc - b["last_pin"] + i * 2.54
            pin = box(b["pin"], b["pins_down"] + 0.5, b["pin"], sx * b["row"], y_pcb - b["pins_down"] / 2 + 0.25, pz)
            pins = pin if pins is None else pins.union(pin)
    board_parts["esp32_headers"] = (spacers, (20, 20, 20))
    board_parts["esp32_pins"] = (pins, (231, 200, 99))
    out.update(board_parts)
    # the ribbon: out of the camera's back toward +z, up and over the board's antenna end, down into the socket
    yr = top + c["height"] - 0.3
    y_over = y_pcb + b["module"][3] + 1.2
    z_sock = zc + b["socket"][0] + 2.0
    path = [(z + 4, yr), (z + 9, yr), (z + 15, y_over), (z_sock - 6, y_over), (z_sock - 1.5, y_pcb + b["socket"][3] - 0.6), (z_sock + 1.5, y_pcb + b["socket"][3] - 0.6)]
    length = sum(math.dist(a, q) for a, q in zip(path, path[1:]))
    rib = None
    for (za_, ya), (zb_, yb) in zip(path, path[1:]):
        seg_len = math.dist((za_, ya), (zb_, yb))
        ang = math.degrees(math.atan2(yb - ya, zb_ - za_))
        seg = cq.Workplane("XY").box(7.1, 0.15, seg_len + 0.3).rotate((0, 0, 0), (1, 0, 0), -ang).translate((0, (ya + yb) / 2, (za_ + zb_) / 2))
        rib = seg if rib is None else rib.union(seg)
    out["ribbon"] = (rib, (25, 25, 25))
    lg = led_geometry(p)                                      # the LED strips, in their channels
    (z0, z1), strips = lg["z"], None
    for sx in (-1, 1):
        st = box(LED["width"], LED["thick"], z1 - z0, sx * lg["mid"], p["floor"] - LED["thick"] / 2, (z0 + z1) / 2)
        strips = st if strips is None else strips.union(st)
    out["ledstrip"] = (strips, (40, 40, 40))
    p["ribbon_path_mm"] = round(length, 1)
    return out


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
    parts = {"housing": body}
    if p["floor_rise"] > 0.01:
        parts["drawer"] = drawer(p)
        overlap = body.intersect(parts["drawer"]).val().Volume()
        p["checks"]["drawer clear of the cap"] = overlap < 1.0
        p["drawer_overlap_mm3"] = round(overlap, 2)
        # the ESP32 rides out on the drawer: through the frame's opening at its own top
        base = math.radians(p["pitch"])
        x_in = lambda y: p["corner"] - WALL / math.sin(base) - (y - p["bottom"]) / math.tan(base)   # noqa: E731
        y_top = p["floor"] + WALL + p["fit"][2]
        g = hatch_geometry(p, x_in)
        half = min(g["column"], x_in(y_top) - HATCH["frame"])      # the opening at the ESP32's top
        p["hatch"] = dict(HATCH, opening_half_at_esp32_top=round(half, 1), esp32_half=p["fit"][1] / 2,
                          screws=[[round(x, 1), round(y, 1)] for x, y in g["bosses"]])
        p["checks"]["ESP32 passes through the hatch"] = half >= p["fit"][1] / 2 + 0.5
        # the mounts' loose parts, and the camera, ribbon and ESP32 themselves
        parts["drawer_camera_cover"] = camera_cover(p)
        tabs = esp32_clamps(p)
        parts["drawer_esp32_clamps"] = tabs[0].union(tabs[1]).union(tabs[2]).union(tabs[3])
        inside = contents(p)
        solid = lambda w: w.val() if len(w.vals()) == 1 else cq.Compound.makeCompound(w.vals())   # noqa: E731
        held = [inside[k][0] for k in inside if k != "ribbon"]
        # (the camera's cover without its crush ribs, lifted by the squeeze it's meant to put on the camera)
        mounts = parts["drawer"].union(camera_cover(p, ribs=False).translate((0, CAM_MOUNT["squeeze"], 0))).union(parts["drawer_esp32_clamps"])
        clash = sum(solid(mounts).intersect(solid(h)).Volume() for h in held)
        p["checks"]["camera and ESP32 sit in their mounts without overlapping them"] = clash < 0.5
        moving = [parts["drawer"].union(parts["drawer_camera_cover"]).union(parts["drawer_esp32_clamps"])] + [v[0] for v in inside.values()]
        worst = 0.0
        for dz in (0, 20, 60, 100, 150, 200, 300):
            worst = max(worst, sum(solid(body).intersect(solid(m.translate((0, 0, dz)))).Volume() for m in moving))
        p["checks"]["drawer slides out with everything on it"] = worst < 1.0
        # the LED strips' Dupont plugs, one on every header pin: clear of the drawer, its mounts and the cap
        plugs = dupont_plugs(p)
        plug_clash = sum(solid(plugs).intersect(solid(w)).Volume() for w in (mounts, body))
        p["checks"]["a Dupont plug fits on every pin"] = plug_clash < 0.5
        inside["dupont_plugs"] = (plugs, (60, 60, 66))
        y_pcb, zc = esp32_frame(p)
        p["mounts"] = dict(camera=CAM_MOUNT, esp32=ESP_MOUNT, pcb_top=round(y_pcb, 2), esp32_middle_z=zc,
                           esp32_z=[round(zc + BOARD["module"][0], 1), round(zc + BOARD["usb"][1], 1)],
                           leds=dict(LED, x_mid=round(led_geometry(p)["mid"], 2), z=[round(v, 1) for v in led_geometry(p)["z"]], face_y=round(p["floor"] - LED["thick"], 2)),
                           ribbon_path=p.pop("ribbon_path_mm"), ribbon_flex=67.0, clash_mm3=round(clash, 2), slide_overlap_mm3=round(worst, 2),
                           plug_clash_mm3=round(plug_clash, 2), plugs_below_floor=round(p["floor"] - (y_pcb - BOARD["spacer"][0] - ESP_MOUNT["plug"][1]), 1))
        p["checks"]["ribbon reaches the socket"] = p["mounts"]["ribbon_path"] <= 67.0
    if "drawer_esp32_clamps" in parts:
        one = esp32_clamps(p)[0]
        cq.exporters.export(one, str(out / "esp32_clamp.step"))
        cq.exporters.export(one, str(out / "esp32_clamp.stl"), tolerance=0.05, angularTolerance=0.2)
    cq.exporters.export(body, str(out / "housing.step"))
    cq.exporters.export(body, str(out / "housing.stl"), tolerance=0.05, angularTolerance=0.2)
    scene = trimesh.Scene()
    for name, shape in parts.items():
        if name in ("drawer", "drawer_camera_cover"):
            stem = name.replace("drawer_", "")
            cq.exporters.export(shape, str(out / f"{stem}.step"))
            cq.exporters.export(shape, str(out / f"{stem}.stl"), tolerance=0.05, angularTolerance=0.2)
        v, f = shape.val().tessellate(0.05, 0.2)
        m = trimesh.Trimesh(np.array([(q.x, q.y, q.z) for q in v]), np.array(f), process=True)
        m.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(baseColorFactor=[235, 235, 230, 255]))
        scene.add_geometry(m, node_name=name, geom_name=name)
    for name, (shape, rgb) in (inside.items() if p["floor_rise"] > 0.01 else ()):   # shown on the page, not printed
        v, f = shape.val().tessellate(0.05, 0.2) if len(shape.vals()) == 1 else cq.Compound.makeCompound(shape.vals()).tessellate(0.05, 0.2)
        m = trimesh.Trimesh(np.array([(q.x, q.y, q.z) for q in v]), np.array(f), process=True)
        m.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(baseColorFactor=[*rgb, 255]))
        node = f"content_{name}|{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
        scene.add_geometry(m, node_name=node, geom_name=node)
    scene.export(out / "housing.glb", include_normals=False)
    (out / "housing.json").write_text(json.dumps(p, indent=1) + "\n")
    for name, shape in parts.items():
        print(name, round(shape.val().Volume() / 1000, 1), "cm3,", round(shape.val().Volume() * 1.27e-3), "g in PETG")
    bad = [k for k, ok in p["checks"].items() if not ok]
    if bad:
        raise SystemExit("doesn't work: " + ", ".join(bad))


if __name__ == "__main__":
    main()
