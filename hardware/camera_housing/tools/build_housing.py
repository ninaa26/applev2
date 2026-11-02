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
HATCH = dict(frame=3.0, top_bar=11.0, hood=12.0, plate=3.0, slide=0.4, groove=(2.0, 1.2), sill_drop=3.0,
             boss=4.5, insert=4.0, screw=3.4, boss_len=8.0, handle=(32.0, 8.0, 10.0, 3.0, 0.8), pass_room=1.0, band_room=0.6, rim=1.0,
             block=10.0, skirt=8.0, corner=(26.4, 5.0), gusset=(0.75, 4.2))
# Three screws, all outside the gasket's loop, so their holes can't let water in: one in the frame's top bar (top_bar:
# tall enough for it), and one in each bottom corner of the triangle. Below the floor the end plate carries on down as
# a skirt (`skirt` deep, wall to wall), which fills the end of the space under the drawer, the sill's gaps for the LED
# channels included; each corner screw (`corner`: out from the middle, down from the floor) goes through it into an
# insert in a triangular gusset behind (`block` long) on the rail's inner face: a straight slope from the floor's
# underside, `gusset[0]` clear of the LED channel, down to the clip's inner leg `gusset[1]` below the clip's top. The opening is only as wide as the
# drawer needs: full width (the walls less the frame) from the floor up past the LED strips' upturned ends and their
# clamps (band_room above them), then a column the ESP32 passes through (pass_room either side), then the walls' slope.
# The drawer runs in a channel along each side, from the frame to the far end wall: below, the rail it rests on; at the
# side a face `clear` outside its edge, so it can't shift across; above, a lip `clear` over it reaching `lip` in, so
# it can't lift. The lip's front end is chamfered over `lead` so the drawer finds its way in.
RAIL = dict(clear=0.3, lip=1.5, lip_t=2.0, lead=4.0)
ROOM = 3.0                     # wiggle room around what goes inside
# The mounts on the drawer. The camera (OV5640 module, 8 x 8 x 4, its ribbon leaving one side in the plane of its
# back) sits lens down with its face on the floor's top, so the lens is at the floor's top, looking down through a
# countersunk hole whose sides (62 deg off vertical) stay outside the 120 deg view. Over it goes a cover, after the
# OV5640 FPC module cover (a sleeve round the module, a plate, round lobes at the sides): the sleeve hugs the module
# (crush ribs on three walls bite `rib` into it) and keys into a groove in the floor, the plate presses on the module's
# back (`squeeze` past it), the ribbon leaves through a slot in the +z wall, and the lobes take M2 screws into two
# bosses on the floor. So the camera can't slide, turn or lift.
CAM_MOUNT = dict(module=8.0, height=4.0, fit=0.15, wall=1.6, plate=1.5, squeeze=0.2, rib=0.15, rib_w=1.0,
                 key=0.6, key_gap=0.2, key_room=0.1, slot=(7.6, 0.8), glass=1.8, aperture=0.5, land=0.4, cone=62.0,
                 screw_x=9.6, lobe=3.0, ear=2.0, boss=2.8, pilot=1.6, screw=2.4, skin=0.6)
# The ESP32 (Freenove ESP32-S3 WROOM CAM) lies upside down: components down, its header pins pointing up into the cap,
# so every pin is free for a Dupont plug (the LED strips' wires) and nothing goes through the drawer's floor. It rests
# on two ledges under its long edges (notched for the pins' stubs), with its components in a shallow pocket in the
# floor; side stops along its edges and four posts past its corners keep it from sliding, and a clamp tab on each
# post, M2-screwed, holds a corner down. With a plug on every pin the drawer still slides out (the outer rows clear the
# hatch's frame). The camera socket now faces down, toward the camera: the ribbon runs low, in a groove under the
# board's module. The USB-C ports face the hatch but sit below the floor's top, so update it over the air (or unscrew
# the four tabs and lift it out). Board numbers from Freenove's STEP (hardware/trap_camera, on the trap-camera branch).
BOARD = dict(pcb=(51.26, 1.54, 28.2), pins_down=14.21, spacer=(4.05, 1.51), row=12.7, pin=0.64, last_pin=24.13,
             module=(-31.51, -5.99, 18.04, 3.12), usb=(18.39, 25.71, 3.26), usb_z=(-10.1, -1.16, 1.2, 10.14),
             socket=(-0.75, 5.75, 16.1, 2.25), stub=0.52, lowest=3.26)
ESP_MOUNT = dict(at=64.0, dir=-1, lift=2.3, pocket=(10.6, 0.15), ledge=(10.6, 14.3), notch=(12.2, 13.2), stop=(14.3, 15.4),
                 post=(11.0, 15.4), post_len=5.0, post_gap=0.4, finger=(9.6, 11.3), finger_over=1.0,
                 groove=(3.9, 0.5), keel=(5.2, 1.0), plug=(2.54, 14.0), wire=2.0, tab=2.0, pilot=1.6, screw=2.4, pilot_floor=0.8)
# (dir: which way along the trap from the camera the ESP32 lies: -1, the drawer's far end, by the LED strips' upturned
# ends, so their wires to its pins are short; the camera's ribbon leaves toward it)
# (keel: under the ribbon's groove the floor is thickened downward, half that wide and that deep, so it isn't too thin
# to print; the hatch's sill has a notch for it to slide through)
# The LED strips (hardware/led_strip: WS2812B, 5 V, waterproof, 60/m; its size, from ../led_strip/led_strip.json, is
# measured: 9.5 mm wide, the silicone one dome from edge to edge, 1/8 in at its apex from the strip's back): two
# lines under the drawer's floor, one either side of the camera, their inner edge as close to it as the camera's view
# allows (`inner`), facing down. Light from beside the camera keeps the moths' shadows short and under them (the
# bench test of 2026-10-06), and from both sides they fill each other's. Each lies in a curved channel: a sleeve `wall`
# thick whose inside follows the silicone's dome (`clear` off it), wrapping from the floor down each side to `arm` from
# the strip's back, just behind the LEDs' faces, so it holds the strip without shading it; its arms taper at both ends
# (`lead`) so the strip slides in, and near the camera the inner arm is left out (it would show at the image's
# corners). The strip's own adhesive helps. At the drawer's
# far end each strip goes up through a cutout in the floor, wrapping round a rounded nose (`nose`, the radius of its
# back: the bend falls between two LEDs), and its input end lies on a pedestal on top, its pads facing up to solder
# the wires to. One bar across both ends clamps them, with a single M3 screw (M3 x 6 to 8) in the middle into a heat-set
# insert in the block between the pedestals; the block's top is `preload` below the strips' tops, so tightening the
# screw flexes the bar down onto both. That end's LED faces up into the cap: keep it off. The sill has notches to let
# the channels through when the drawer slides out.
STRIP = json.loads((Path(__file__).resolve().parents[2] / "led_strip" / "led_strip.json").read_text())
LED = dict(width=STRIP["width"], thick=STRIP["apex"], dome=STRIP["dome"], edge=STRIP["edge"], pitch=STRIP["pitch"],
           inner=7.2, clear=0.2, wall=1.0, arm=2.0, lead=5.0, leg_room=0.5, count=16,
           open_cam=20.0, nose=3.4, loop_room=0.6, flat=10.85, curb=(0.8, 0.5), top_len=12.5, clamp=2.5,
           clamp_out=18.6, preload=0.3, insert=4.0, insert_depth=6.0, screw=3.4, head=(12.0, 5.0))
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
        body = rail_channels(p, body, x_in)
    return body


def rail_channels(p, body, x_in):
    """The channels the drawer slides in, one along each side from the hatch's frame back to the far end wall."""
    h, r, L, floor = HATCH, RAIL, p["length"], p["floor"]
    g = hatch_geometry(p, x_in)
    half = x_in(floor + WALL) - h["frame"] - h["slide"]       # the drawer's half-width, as in drawer()
    top = floor + WALL                                        # the drawer's floor's top
    z0, z1 = -L / 2 + WALL - 0.01, g["z_frame"] + 0.01
    wall = lambda y: x_in(y) + 0.5                            # noqa: E731  into the cap's wall, to join it
    for sx in (-1, 1):
        y_lip0, y_lip1 = top + r["clear"], top + r["clear"] + r["lip_t"]
        x_face = half + r["clear"]
        # the side face and the lip, as one section (x, y) running the length: the face from the rail up to the lip,
        # the lip reaching in over the drawer's edge
        sec = [(x_face, floor - 0.01), (wall(floor), floor - 0.01), (wall(y_lip1), y_lip1), (x_face - r["lip"], y_lip1),
               (x_face - r["lip"], y_lip0), (x_face, y_lip0)]
        sec = [(sx * x, y) for x, y in sec]
        chan = cq.Workplane("XY").polyline(sec).close().extrude(z1 - z0).translate((0, 0, z0))
        # the lead-in: the lip's front end cut back at 45 degrees over `lead`
        xa, xb = sorted((sx * (x_face - r["lip"] - 0.01), sx * (x_face + 0.01)))
        wedge = (cq.Workplane("YZ").polyline([(y_lip0 - 0.01, z1 + 1), (y_lip0 - 0.01, z1 - r["lead"]), (y_lip1 + 0.01, z1 + 1)]).close()
                 .extrude(xb - xa).translate((xa, 0, 0)))
        body = body.union(chan.cut(wedge))
    return body


def hatch_geometry(p, x_in):
    """The hatch's shapes in the cross-section (x, y) and where they sit along the trap (z)."""
    h, L, floor = HATCH, p["length"], p["floor"]
    top = p["apex"] - SPINE                                   # the cavity's top: the solid ridge's underside
    trap = lambda inset, y0, y1: [(-(x_in(y0) - inset), y0), (x_in(y0) - inset, y0), (x_in(y1) - inset, y1), (-(x_in(y1) - inset), y1)]   # noqa: E731
    z_out = L / 2 - h["hood"]                                 # the plate's outer face
    z_frame = z_out - h["plate"] - h["frame"]                 # the frame's inner face
    # the opening, right half from the bottom up, then mirrored: full width past the LED ends, the ESP32's column, the
    # walls' slope
    band = led_band_top(p) + h["band_room"]
    col = p["fit"][1] / 2 + h["pass_room"]
    side = lambda y: x_in(y) - h["frame"]                    # noqa: E731
    meet = floor + (x_in(floor) - h["frame"] - col) * math.tan(math.radians(p["pitch"]))   # where the slope reaches the column
    assert band < meet, "the LED ends reach above where the opening narrows to the column"
    y_top = top - h["top_bar"]
    right = [(side(floor), floor), (side(band), band), (col, band), (col, meet), (side(y_top), y_top)]
    opening = right + [(-x, y) for x, y in reversed(right)]
    plate = trap(h["slide"], floor, top - h["slide"])         # the end plate, inside the hood with a slide gap
    top_boss = (0.0, top - h["top_bar"] / 2)                  # the top screw, in the frame's top bar
    cx, cd = h["corner"]                                      # and one in each of the skirt's bottom corners, into the rails
    corners = [(-cx, floor - cd), (cx, floor - cd)]
    y_skirt = floor - h["skirt"]
    skirt = [(-(x_in(floor) - h["slide"]), floor + 0.01), (x_in(floor) - h["slide"], floor + 0.01),
             (x_in(y_skirt) - h["slide"], y_skirt), (-(x_in(y_skirt) - h["slide"]), y_skirt)]
    return dict(top=top, z_out=z_out, z_frame=z_frame, opening=opening, plate=plate, column=col, band=band,
                bosses=[top_boss], boss_r=[h["boss"]], corner_screws=corners, skirt=skirt, y_skirt=y_skirt)


def hatch_frame(p, body, x_in):
    """The cap's side of the hatch: open the +z end above the rails, then a frame for the plate to close on, a boss for
    an M3 heat-set insert in its top bar, a sill under the opening that slopes outward, and behind the sill a block for
    the bottom screw's insert."""
    h, L, floor, bottom = HATCH, p["length"], p["floor"], p["bottom"]
    g = hatch_geometry(p, x_in)
    cavity = [(-x_in(floor), floor), (x_in(floor), floor), (x_in(g["top"]), g["top"]), (-x_in(g["top"]), g["top"])]
    poly = lambda pts: cq.Workplane("XY").polyline(pts).close()   # noqa: E731
    # open the end above the rails, through the end wall
    body = body.cut(poly(cavity).extrude(WALL + h["hood"] + 2).translate((0, 0, L / 2 - WALL - 1)))
    # the frame: the cavity's outline less the opening, 3 mm thick
    frame = poly(cavity).extrude(h["frame"]).cut(poly(g["opening"]).extrude(h["frame"])).translate((0, 0, g["z_frame"]))
    body = body.union(frame)
    for (bx, by), br in zip(g["bosses"], g["boss_r"]):         # a boss behind the frame, with a hole for the insert
        boss = cq.Workplane("XY").center(bx, by).circle(br).extrude(h["boss_len"] + h["frame"]).translate((0, 0, g["z_frame"] - h["boss_len"]))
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
        notch = cq.Workplane("XY").box(x1n - x0n, lg["notch"], L / 2 - z0 + 2).translate((sx * (x0n + x1n) / 2, floor - lg["notch"] / 2 + 0.01, (z0 + L / 2) / 2))
        body = body.cut(notch)
    kw, kd = ESP_MOUNT["keel"]                                # and for the keel under the ribbon's groove
    body = body.cut(cq.Workplane("XY").box(2 * kw + 0.8, kd + 0.4, L / 2 - z0 + 2).translate((0, floor - (kd + 0.4) / 2 + 0.01, (z0 + L / 2) / 2)))
    z_face = g["z_frame"] + h["frame"]                        # where the plate closes
    # the skirt's slot: from the floor down past the skirt, wall to wall, from where the plate closes out to the end
    y_cut = g["y_skirt"] - 0.3
    slot = [(-x_in(floor), floor + 0.01), (x_in(floor), floor + 0.01), (x_in(y_cut), y_cut), (-x_in(y_cut), y_cut)]
    body = body.cut(poly(slot).extrude(L / 2 + 1 - z_face).translate((0, 0, z_face)))
    # behind each corner screw, a triangular gusset on the rail's inner face (with the rail, one triangle in the corner
    # under the floor), kept inside the cap's walls, then the insert's hole
    t = math.radians(p["panel_angle"])
    leg_in = p["gap"] / 2 - LOOP / math.tan(t) - (GAP + LEG) / math.sin(t)
    x_leg = lambda y: leg_in - (y - p["bottom"]) / math.tan(t)   # noqa: E731  the clip's inner leg, inside face
    lg = led_geometry(p)
    x_top = lg["slot"][1] + LED["wall"] + LED["clear"] + h["gusset"][0]   # just clear of the LED channel's outer arm
    y_low = p["bottom"] - h["gusset"][1]
    inside = poly([(-x_in(floor), floor - 0.01), (x_in(floor), floor - 0.01), (x_in(y_low), y_low), (-x_in(y_low), y_low)]).extrude(h["block"]).translate((0, 0, z_face - h["block"]))
    for bx, by in g["corner_screws"]:
        sx = 1 if bx > 0 else -1
        tri = [(sx * x_top, floor - 0.01), (sx * (x_in(floor) + 1), floor - 0.01), (sx * (x_leg(y_low) + 0.01), y_low)]
        gusset = poly(tri).extrude(h["block"]).translate((0, 0, z_face - h["block"]))
        body = body.union(gusset.intersect(inside))
        body = body.cut(cq.Workplane("XY").center(bx, by).circle(h["insert"] / 2).extrude(h["boss_len"]).translate((0, 0, z_face - h["boss_len"])))
    return body


def pull_tab(g, floor, z0):
    """The drawer's pull, on the end plate's outer face (z0), inside the hood: a tab to pinch, stadium-shaped across
    (`handle`: width, thickness, how far it stands out, the round on its outer end) with a shallow dimple (the last
    number deep) in its top for the thumb and in its underside for a finger."""
    h = HATCH
    hw, hh, hd, r, dimple = h["handle"]
    hd = min(hd, h["hood"] - 1.5)
    y_h = floor + (g["top"] - floor) * 0.45
    tab = cq.Workplane("XY").slot2D(hw, hh).extrude(hd).faces(">Z").edges().fillet(r).translate((0, y_h, z0 - 0.01))
    R = 14.0                                                  # each dimple: a shallow cap of a sphere
    for sy in (-1, 1):
        c = cq.Vector(0, y_h + sy * (hh / 2 + R - dimple), z0 + hd * 0.55)
        tab = tab.cut(cq.Workplane("XY").add(cq.Solid.makeSphere(R, c, angleDegrees1=-90, angleDegrees2=90)))
    return tab


def gasket_groove(g, floor):
    """The gasket groove on the end plate's inner face, as a solid `groove[1]` deep from z = 0: a band round the opening
    over the frame, open at the bottom (the drawer passes there). Along the sloped sides the frame is narrower than the
    groove and its rims, so wherever the rim between the groove and the plate's edge would be under `rim` it isn't
    left as a sliver to print: the groove runs out to the edge as a step, and the cap's wall, `slide` off the plate,
    keeps the cord in."""
    from shapely.geometry import Polygon, box as sbox
    h = HATCH
    op, pl = Polygon(g["opening"]), Polygon(g["plate"])
    inner = op.buffer(h["frame"] / 2 - h["groove"][0] / 2)
    rim = pl.difference(op.buffer(h["frame"] / 2 + h["groove"][0] / 2))
    rim = rim.buffer(-h["rim"] / 2).buffer(h["rim"] / 2)       # without the parts thinner than `rim`
    groove = pl.difference(inner).difference(rim).intersection(sbox(-400, floor + WALL + 0.5, 400, 400))
    out = None
    for poly_ in getattr(groove, "geoms", [groove]):
        poly_ = poly_.simplify(0.01)
        if poly_.area < 0.5:
            continue
        solid = cq.Workplane("XY").polyline(list(poly_.exterior.coords)[:-1]).close().extrude(h["groove"][1])
        for hole in poly_.interiors:
            solid = solid.cut(cq.Workplane("XY").polyline(list(hole.coords)[:-1]).close().extrude(h["groove"][1]))
        out = solid if out is None else out.union(solid)
    return out


def drawer(p):
    """The drawer: the floor the camera and the ESP32 sit on (it rides on the rails, through the frame) and the end
    plate that closes the hatch, with a gasket groove on its inner face (around the opening, down to the floor), a tab
    under the floor (the skirt), the three screw holes and a pull."""
    h, L, floor, bottom, corner = HATCH, p["length"], p["floor"], p["bottom"], p["corner"]
    base = math.radians(p["pitch"])
    x_in = lambda y: corner - WALL / math.sin(base) - (y - bottom) / math.tan(base)   # noqa: E731
    g = hatch_geometry(p, x_in)
    poly = lambda pts: cq.Workplane("XY").polyline(pts).close()   # noqa: E731
    half = x_in(floor + WALL) - h["frame"] - h["slide"]       # fits through the opening, rests on the rails
    z0, z1 = -L / 2 + WALL + h["slide"], g["z_frame"] + h["frame"]
    tray = cq.Workplane("XY").box(2 * half, WALL, z1 - z0).translate((0, floor + WALL / 2, (z0 + z1) / 2))
    groove, bosses = camera_mount(p)
    esp_add, esp_cut, esp_pilots = esp32_mount(p)
    led_add, led_cutouts, led_pilots = led_channels(p)
    tray = tray.cut(camera_hole(p)).cut(groove).cut(esp_cut).cut(led_cutouts).union(bosses).union(esp_add).union(led_add).cut(led_pilots).cut(esp_pilots)
    plate = poly(g["plate"]).extrude(h["plate"]).translate((0, 0, z1))
    plate = plate.cut(gasket_groove(g, floor).translate((0, 0, z1)))
    plate = plate.union(poly(g["skirt"]).extrude(h["plate"]).translate((0, 0, z1)))   # under the floor: the skirt
    for bx, by in g["bosses"] + g["corner_screws"]:
        plate = plate.cut(cq.Workplane("XY").center(bx, by).circle(h["screw"] / 2).extrude(h["plate"] + 1).translate((0, 0, z1 - 0.5)))
    plate = plate.union(pull_tab(g, floor, z1 + h["plate"]))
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
    d = ESP_MOUNT["dir"]                                      # the ribbon leaves toward the ESP32
    cover = cover.cut(box(sw, sh + 0.01, c["wall"] + 2, 0, y_plate - sh / 2 + 0.005, z + d * (inner + c["wall"] / 2)))
    y_ear = y1 - c["ear"]
    for sx in (-1, 1):
        lobe = (box(c["screw_x"] - outer + 0.5, c["ear"], 2 * c["lobe"], sx * (outer - 0.5 + c["screw_x"]) / 2, y_ear + c["ear"] / 2, z)
                .union(hole_down(sx * c["screw_x"], y1, z, 2 * c["lobe"], c["ear"])))
        cover = cover.union(lobe).cut(hole_down(sx * c["screw_x"], y1 + 1, z, c["screw"], c["ear"] + 2))
    if ribs:                                                  # crush ribs on the -x, +x and back walls (not the slot's)
        h = y_plate - top - 0.5
        for x, zz, wx, wz in ((-inner + c["rib"], 0, 2 * c["rib"], c["rib_w"]), (inner - c["rib"], 0, 2 * c["rib"], c["rib_w"]),
                              (0, -d * (inner - c["rib"]), c["rib_w"], 2 * c["rib"])):
            cover = cover.union(box(wx, h, wz, x, top + 0.5 + h / 2, z + zz))
    return cover


def camera_hole(p):
    """The hole under the lens: a straight land `land` deep at the floor's top (so its rim isn't a knife edge to print),
    wide enough that the 120 deg view from the glass's edge clears it, then a countersink widening downward."""
    c, top = CAM_MOUNT, p["floor"] + WALL
    r0 = max(c["glass"] + c["aperture"], c["glass"] + c["land"] * math.tan(math.radians(60)) + 0.1)
    r1 = r0 + (WALL + 1 - c["land"]) * math.tan(math.radians(c["cone"]))
    land = cq.Solid.makeCylinder(r0, c["land"] + 0.01, cq.Vector(0, top - c["land"], p["cam_z"]), cq.Vector(0, 1, 0))
    cone = cq.Solid.makeCone(r1, r0, WALL + 1 - c["land"] + 0.01, cq.Vector(0, top - WALL - 1, p["cam_z"]), cq.Vector(0, 1, 0))
    return cq.Workplane("XY").add(land).union(cq.Workplane("XY").add(cone))


def esp32_frame(p):
    """Where the ESP32 lies: y of its own origin (its CAD frame turned over, so a point at board height h is at
    y0 - h) and where along the trap its middle is. Its x runs along the trap, its z across (as x here)."""
    return p["floor"] + WALL + ESP_MOUNT["lift"], ESP_MOUNT["dir"] * ESP_MOUNT["at"]


def esp32_mount(p):
    """The drawer's side of the ESP32 mount: (added: ledges, side stops, posts, the keel; cut: the pocket under the board
    and the ribbon's groove; cut last: the posts' pilot holes)."""
    b, m = BOARD, ESP_MOUNT
    top = p["floor"] + WALL
    y0, zc = esp32_frame(p)
    face = y0 - 0.03                                          # the board's component side, facing down
    back = y0 + b["spacer"][1]                                # its other side, facing up
    box = lambda x0, x1, y_0, y_1, z0, z1: cq.Workplane("XY").box(x1 - x0, y_1 - y_0, z1 - z0).translate(((x0 + x1) / 2, (y_0 + y_1) / 2, (z0 + z1) / 2))   # noqa: E731
    end = b["pcb"][0] / 2
    p0, p1 = end + m["post_gap"], end + m["post_gap"] + m["post_len"]
    add = None
    for sx in (-1, 1):
        X = lambda x0, x1, sx=sx: (min(sx * x0, sx * x1), max(sx * x0, sx * x1))   # noqa: E731
        ledge = box(*X(*m["ledge"]), top, face, zc - end, zc + end)
        ledge = ledge.cut(box(*X(*m["notch"]), face - b["stub"] - 0.1, face + 0.1, zc - end - 1, zc + end + 1))
        part = ledge.union(box(*X(*m["stop"]), top, back + 0.5, zc - end, zc + end))
        for sz in (-1, 1):
            Z = lambda z0, z1, sz=sz: (min(zc + sz * z0, zc + sz * z1), max(zc + sz * z0, zc + sz * z1))   # noqa: E731
            part = part.union(box(*X(*m["post"]), top, back, *Z(p0, p1)))
        add = part if add is None else add.union(part)
    # the pocket for the components (their lowest, the USB-C shells, `lift` below... less the floor's top), and the groove
    # the ribbon runs in under the module, from where it dips below the floor's top to the socket
    pw, pclear = m["pocket"]
    p_bottom = y0 - b["lowest"] - pclear
    d = m["dir"]                                             # board x runs along the trap this way
    span = lambda a, b_: (min(a, b_), max(a, b_))           # noqa: E731
    cut = box(-pw, pw, p_bottom, top + 0.01, *span(zc + d * (b["module"][0] - 0.5), zc + d * (b["usb"][1] + 0.5)))
    gw, gclear = m["groove"]
    g_bottom = ribbon_dip_floor(p)
    cut = cut.union(box(-gw, gw, g_bottom, top + 0.01, *span(ribbon_dip_z(p), zc + d * b["socket"][1])))
    pilots = None                                             # the posts' M2 pilots, drilled after the posts join the floor
    for sx in (-1, 1):
        for sz in (-1, 1):
            h_ = hole_down(sx * sum(m["post"]) / 2, back + 0.01, zc + sz * (p0 + p1) / 2, m["pilot"], back - p["floor"] - m["pilot_floor"])
            pilots = h_ if pilots is None else pilots.union(h_)
    kw, kd = m["keel"]
    add = add.union(box(-kw, kw, p["floor"] - kd, p["floor"] + 0.01, *span(ribbon_dip_z(p) - d, zc + d * (b["socket"][1] + 1))))
    return add, cut, pilots


def ribbon_path(p):
    """The ribbon's centre line (z, y): out of the camera cover's slot, down into its groove, under the board's module
    and up into the socket, which faces the camera."""
    b, c, m = BOARD, CAM_MOUNT, ESP_MOUNT
    top, z = p["floor"] + WALL, p["cam_z"]
    y0, zc = esp32_frame(p)
    yr = top + c["height"] - 0.3                              # leaving the module's back
    y_low = y0 - b["module"][3] - m["groove"][1] - 0.08       # under the module
    y_sock = y0 - b["socket"][3] / 2                          # the socket's mouth
    d = m["dir"]
    z_mod, z_sock = zc + d * b["module"][0], zc + d * b["socket"][0]
    return [(z + d * 4, yr), (z + d * 8, yr), (z_mod - d * 1, y_low), (z_sock - d * 3.5, y_low), (z_sock - d * 0.5, y_sock), (z_sock + d * 2.0, y_sock)]


def ribbon_dip_z(p):
    """Where the ribbon goes below the floor's top, less a little: the groove starts there."""
    (za, ya), (zb, yb) = ribbon_path(p)[1:3]
    top = p["floor"] + WALL
    return za + (zb - za) * (ya - top) / (ya - yb) - 2.0 * ESP_MOUNT["dir"]


def ribbon_dip_floor(p):
    """The groove's bottom, as a height: what's left of the floor under the ribbon is that less the floor's underside."""
    y0, _ = esp32_frame(p)
    return y0 - BOARD["module"][3] - ESP_MOUNT["groove"][1] - 0.15


def dupont_plugs(p):
    """A Dupont plug on every header pin, pushed down to the spacer, pointing up, with a stub of wire: the room they need."""
    b, m = BOARD, ESP_MOUNT
    y0, zc = esp32_frame(p)
    ys = y0 + b["spacer"][0]                                  # the spacer's top
    w, length = m["plug"]
    out = None
    for sx in (-1, 1):
        row = cq.Workplane("XY").box(w, length, 2 * b["last_pin"] + w).translate((sx * b["row"], ys + length / 2, zc))
        # the wires leave the plugs' tops at their middles, ~1.3 mm thick
        row = row.union(cq.Workplane("XY").box(1.3, m["wire"], 2 * b["last_pin"] + 1.3).translate((sx * b["row"], ys + length + m["wire"] / 2, zc)))
        out = row if out is None else out.union(row)
    return out


def esp32_clamps(p):
    """Four tabs, one per corner: on its post, with a finger reaching back over the board's corner, inside the pin
    row's spacer (which runs nearly to the board's end)."""
    b, m = BOARD, ESP_MOUNT
    y0, zc = esp32_frame(p)
    back = y0 + b["spacer"][1]
    end = b["pcb"][0] / 2
    p0, p1 = end + m["post_gap"], end + m["post_gap"] + m["post_len"]
    box = lambda x0, x1, y_0, y_1, z0, z1: cq.Workplane("XY").box(x1 - x0, y_1 - y_0, z1 - z0).translate(((x0 + x1) / 2, (y_0 + y_1) / 2, (z0 + z1) / 2))   # noqa: E731
    tabs = []
    for sx in (-1, 1):
        X = lambda x0, x1, sx=sx: (min(sx * x0, sx * x1), max(sx * x0, sx * x1))   # noqa: E731
        for sz in (-1, 1):
            Z = lambda z0, z1, sz=sz: (min(zc + sz * z0, zc + sz * z1), max(zc + sz * z0, zc + sz * z1))   # noqa: E731
            arm = box(*X(m["finger"][0], m["post"][1]), back, back + m["tab"], *Z(end + 0.1, p1))
            finger = box(*X(*m["finger"]), back, back + m["tab"], *Z(end - m["finger_over"], end + 0.11))
            t = arm.union(finger).cut(hole_down(sx * sum(m["post"]) / 2, back + m["tab"] + 1, zc + sz * (p0 + p1) / 2, m["screw"], m["tab"] + 2))
            tabs.append(t)
    return tabs


def led_geometry(p):
    """Where the strips lie: the slot between the channel's walls (x, the outer side), the strip's middle, the nose at
    the far end (its z) and the strip's run: along it from the input end (s = 0, on top) the flat end on the pedestal,
    the bend round the nose, then under the floor to the strip's other end."""
    t = math.radians(p["panel_angle"])
    leg_in = p["gap"] / 2 - LOOP / math.tan(t) - (GAP + LEG) / math.sin(t)
    x_leg = lambda y: leg_in - (y - p["bottom"]) / math.tan(t)   # noqa: E731  the clip's inner leg, inside face
    e = LED
    slot_in = e["inner"]
    slot_out = slot_in + e["width"] + 2 * e["clear"]
    x_wall = slot_out + e["wall"]                             # the outer wall's outer face
    assert x_wall <= x_leg(p["floor"]) - e["leg_room"], "the strip doesn't fit inside the clips' inner legs"
    tray_end = -p["length"] / 2 + WALL + HATCH["slide"]
    z_nose = tray_end + e["nose"] + e["thick"] + e["loop_room"]   # the loop's outside clears the drawer's end
    bend = math.pi * (e["nose"] + 0.2)                          # along the PCB's middle
    s_under = e["flat"] + bend                                  # where the strip reaches the floor's underside
    z_end = z_nose + e["count"] * e["pitch"] - s_under
    return dict(x_wall=x_wall, slot=(slot_in, slot_out), mid=(slot_in + slot_out) / 2, z=(z_nose, z_end),
                depth=e["arm"], notch=e["thick"] + 0.5,
                z_nose=z_nose, s_under=s_under, tray_end=tray_end,
                y_back_top=p["floor"] + 2 * e["nose"])


def led_band_top(p):
    """The highest the LED ends and their clamps reach above the floor: the hatch's opening is full width up to here."""
    e = LED
    return p["floor"] + 2 * e["nose"] + e["thick"] + e["clamp"]


def led_sleeve(p, sx, z0, z1):
    """One strip's curved channel from z0 to z1: the silicone's outline grown by `clear` and by `clear + wall`, the
    ring between them kept from the floor down to `arm`, its inner arm left out near the camera, and the arms tapering
    back to the floor over `lead` at every end."""
    e, g = LED, led_geometry(p)
    floor, xm = p["floor"], sx * g["mid"]
    outline = cq.Wire.assembleEdges(cq.Workplane("XY").polyline([(xm + u, floor - h) for u, h in led_profile(24)]).close().val().Edges())
    grown = lambda d: cq.Workplane("XY").add(cq.Face.makeFromWires(outline.offset2D(d, "arc")[0])).wires().toPending().extrude(z1 - z0).translate((0, 0, z0))   # noqa: E731
    ring = grown(e["clear"] + e["wall"]).cut(grown(e["clear"]))
    reach = e["width"] / 2 + e["clear"] + e["wall"] + 1
    band = lambda xs, za, zb: cq.Workplane("XY").box(xs[1] - xs[0], e["arm"], zb - za).translate(((xs[0] + xs[1]) / 2, floor - e["arm"] / 2, (za + zb) / 2))   # noqa: E731
    out_x = sorted((xm, xm + sx * reach))                     # the arm away from the camera, all the way
    in_x = sorted((xm, xm - sx * reach))                      # the one toward it, away from the camera only
    keep = band(out_x, z0, z1)
    near0, near1 = p["cam_z"] - e["open_cam"], p["cam_z"] + e["open_cam"]
    keep = keep.union(band(in_x, z0, near0)).union(band(in_x, near1, z1))
    keep = keep.cut(led_lead_in(p, near0, 1, in_x)).cut(led_lead_in(p, near1, -1, in_x))
    both = sorted((xm - reach, xm + reach))
    keep = keep.cut(led_lead_in(p, z0, -1, both)).cut(led_lead_in(p, z1, 1, both))
    return ring.intersect(keep)


def led_lead_in(p, z_end, d, xs):
    """A wedge that trims the arms back to the floor over the last `lead` before an end (d: +1 for an end toward +z)."""
    e, floor = LED, p["floor"]
    y_keep, y_low = floor - 0.4, floor - e["arm"] - 1
    pts = [(y_keep, z_end + d), (y_keep, z_end), (floor - e["arm"] - 0.01, z_end - d * e["lead"]), (y_low, z_end - d * e["lead"]), (y_low, z_end + d)]
    return cq.Workplane("YZ").polyline(pts).close().extrude(xs[1] - xs[0]).translate((xs[0], 0, 0))


def led_channels(p):
    """The two curved channels under the drawer's floor, and at the far end the noses and the pedestals with their curbs and
    the block between them for the clamp's thumbscrew (added); the cutouts in the floor's far end they go up through
    (cut before), and the M3 screw's insert hole (cut after). Returns (added, cutouts, holes)."""
    e, g = LED, led_geometry(p)
    floor, (zn, z1) = p["floor"], g["z"]
    top = floor + WALL
    yb = g["y_back_top"]                                       # the strip's back, on the pedestal
    box = lambda x0, x1, y0, y1, z0, z_1: cq.Workplane("XY").box(x1 - x0, y1 - y0, z_1 - z0).translate(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z_1) / 2))   # noqa: E731
    si, so = g["slot"]
    x0, x1 = si - 0.5, so + 0.5                                # the cutout's and nose's width
    add, cutouts, pilots = None, None, None
    for sx in (-1, 1):
        X = lambda a, b, sx=sx: (min(sx * a, sx * b), max(sx * a, sx * b))   # noqa: E731
        c0 = zn + 2.0                                           # the channel starts just past the nose
        part = led_sleeve(p, sx, c0, z1 + 1)
        # the nose the strip wraps round, and the pedestal its end lies on (curbs either side, a block for the clamp's screws)
        nose = cq.Workplane("YZ").center(floor + e["nose"], zn).circle(e["nose"]).extrude(x1 - x0).translate((X(x0, x1)[0], 0, 0))
        part = part.union(nose.intersect(box(*X(x0, x1), floor, yb, zn - e["nose"] - 1, zn + 1)))
        z_top = zn + e["top_len"]
        part = part.union(box(*X(x0, x1), top - 0.01, yb, zn, z_top))
        part = part.union(box(*X(so + 0.15, so + 0.15 + e["curb"][0]), yb - 0.01, yb + e["curb"][1], zn, z_top))
        add = part if add is None else add.union(part)
        hole = box(*X(x0, x1), floor - 1, top + 0.01, g["tray_end"] - 1, zn)   # the cutout, open to the drawer's end
        cutouts = hole if cutouts is None else cutouts.union(hole)
    # the block between the pedestals, its top a little below the strips', with the M3 screw's insert in the middle
    y_block = yb + e["thick"] - e["preload"]
    add = add.union(box(-(si - 0.2), si - 0.2, top - 0.01, y_block, zn, zn + e["top_len"]))
    pilots = hole_down(0, y_block + 0.01, zn + led_clamp_z(), e["insert"], e["insert_depth"])
    return add, cutouts, pilots


def led_clamp_z():
    """The clamp's middle along the trap, from the nose: between the strips' pads and their LEDs."""
    return (LED["flat"] - 2.6) / 2


def led_clamps(p):
    """The bar across both strips' ends, between their pads and their LEDs (which stay off), with the M3 screw's hole."""
    e, g = LED, led_geometry(p)
    zn, y0 = g["z_nose"], g["y_back_top"] + e["thick"]
    c = cq.Workplane("XY").box(2 * e["clamp_out"], e["clamp"], e["flat"] - 2.6).translate((0, y0 + e["clamp"] / 2, zn + led_clamp_z()))
    return [c.cut(hole_down(0, y0 + e["clamp"] + 1, zn + led_clamp_z(), e["screw"], e["clamp"] + 2))]


def led_thumbscrew(p):
    """The clamp's M3 screw: its head (room for a thumbscrew's) on the bar and its shank down into the insert."""
    e, g = LED, led_geometry(p)
    zn, y0 = g["z_nose"], g["y_back_top"] + e["thick"] + e["clamp"]
    d, hh = e["head"]
    head = hole_down(0, y0 + hh, zn + led_clamp_z(), d, hh)
    return head.union(hole_down(0, y0 + 0.01, zn + led_clamp_z(), 3.0, e["clamp"] + e["insert_depth"] - 0.5))


def led_profile(n=12):
    """The strip's cross-section, from its back (height 0) outward: the silicone's dome (half an ellipse) standing on
    `edge` at its sides, with flat margins beside it if it's narrower than the strip. Points (across, height), across from the strip's middle."""
    e = LED
    hw, dw = e["width"] / 2, e["dome"] / 2
    dome = [(dw * math.cos(math.pi * i / n), e["edge"] + (e["thick"] - e["edge"]) * math.sin(math.pi * i / n)) for i in range(n + 1)]
    if dw >= hw - 1e-6:                                         # the dome runs edge to edge
        return [(-hw, 0.0), (hw, 0.0)] + dome
    return [(-hw, 0.0), (hw, 0.0), (hw, e["edge"])] + dome + [(-hw, e["edge"])]


def led_strip_solid(p, sx, part="all"):
    """One strip as a solid: the flat end on top, the bend round the nose, the run under the floor ("straight": the
    flat end and the run, "bend": the bend, taken at the dome's full height)."""
    e, g = LED, led_geometry(p)
    zn, z1 = g["z"]
    w, t = e["width"], e["thick"]
    xm = sx * g["mid"]
    prof = led_profile()
    under = cq.Workplane("XY").polyline([(xm + a, p["floor"] - h) for a, h in prof]).close().extrude(z1 - zn).translate((0, 0, zn))
    on_top = cq.Workplane("XY").polyline([(xm + a, g["y_back_top"] + h) for a, h in prof]).close().extrude(e["flat"]).translate((0, 0, zn))
    out = under.union(on_top)
    yc = p["floor"] + e["nose"]
    ring = (cq.Workplane("YZ").center(yc, zn).circle(e["nose"] + t).circle(e["nose"]).extrude(w).translate((xm - w / 2, 0, 0)))
    ring = ring.intersect(cq.Workplane("XY").box(w + 1, 40, 40).translate((xm, yc, zn - 20)))
    return out if part == "straight" else ring if part == "bend" else out.union(ring)


def contents(p):
    """Stand-ins for the camera, its ribbon and the ESP32 (boxes from the boards' dimensions), for the page and the
    checks: name -> (solid, colour)."""
    b, c = BOARD, CAM_MOUNT
    top, z = p["floor"] + WALL, p["cam_z"]
    y0, zc = esp32_frame(p)
    box = lambda dx, dy, dz, x, y, zz: cq.Workplane("XY").box(dx, dy, dz).translate((x, y, zz))   # noqa: E731
    out = {}
    out["camera"] = (box(8, 3.2, 8, 0, top + 0.8 + 1.6, z).union(box(8, 0.8, 8, 0, top + 4 - 0.4, z)), (205, 208, 212))
    out["lens"] = (hole_down(0, top + 0.6, z, 2 * c["glass"], 0.6), (58, 42, 106))
    # the board turned over: a point at board height h is at y0 - h
    hb = lambda dx, h0, h1, dz, x, zz: box(dx, abs(h1 - h0), dz, x, y0 - (h0 + h1) / 2, zz)   # noqa: E731
    d = ESP_MOUNT["dir"]                                      # board x runs along the trap, this way
    board = hb(b["pcb"][2], -b["spacer"][1], 0.03, b["pcb"][0], 0, zc)
    m0, m1, mw, mh = b["module"]
    board_parts = dict(
        esp32_pcb=(board, (24, 74, 52)),
        esp32_module=(hb(mw, 0.03, mh, m1 - m0, 0, zc + d * (m0 + m1) / 2), (190, 192, 196)),
        esp32_socket=(hb(b["socket"][2], 0.03, b["socket"][3], b["socket"][1] - b["socket"][0], 0, zc + d * (b["socket"][0] + b["socket"][1]) / 2), (30, 30, 30)),
    )
    u0, u1, uh = b["usb"]
    za, zb2, zc2, zd = b["usb_z"]
    board_parts["esp32_usb"] = (hb(zb2 - za, -1.0, uh, u1 - u0, d * (za + zb2) / 2, zc + d * (u0 + u1) / 2)
                                .union(hb(zd - zc2, -1.0, uh, u1 - u0, d * (zc2 + zd) / 2, zc + d * (u0 + u1) / 2)), (225, 225, 228))
    sp_far, sp_near = b["spacer"]                             # 1.51 to 4.05 mm below the board in its frame: above it here
    spacers, pins = None, None
    for sx in (-1, 1):
        sp = hb(2.54, -sp_near, -sp_far, 2 * b["last_pin"] + 2.54, sx * b["row"], zc)
        spacers = sp if spacers is None else spacers.union(sp)
        for i in range(20):
            pz = zc - b["last_pin"] + i * 2.54
            pin = hb(b["pin"], b["stub"], -b["pins_down"], b["pin"], sx * b["row"], pz)
            pins = pin if pins is None else pins.union(pin)
    board_parts["esp32_headers"] = (spacers, (20, 20, 20))
    board_parts["esp32_pins"] = (pins, (231, 200, 99))
    out.update(board_parts)
    path = ribbon_path(p)
    length = sum(math.dist(a, q) for a, q in zip(path, path[1:]))
    rib = None
    for (za_, ya), (zb_, yb) in zip(path, path[1:]):
        seg_len = math.dist((za_, ya), (zb_, yb))
        ang = math.degrees(math.atan2(yb - ya, zb_ - za_))
        seg = cq.Workplane("XY").box(7.1, 0.15, seg_len + 0.3).rotate((0, 0, 0), (1, 0, 0), -ang).translate((0, (ya + yb) / 2, (za_ + zb_) / 2))
        rib = seg if rib is None else rib.union(seg)
    out["ribbon"] = (rib, (25, 25, 25))
    strips = led_strip_solid(p, -1, "straight").union(led_strip_solid(p, 1, "straight"))   # the LED strips, in their channels
    out["ledbend"] = (led_strip_solid(p, -1, "bend").union(led_strip_solid(p, 1, "bend")), (40, 40, 40))   # and round their noses
    out["thumbscrew"] = (led_thumbscrew(p), (200, 200, 205))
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
    if len(body.solids().vals()) != 1 or body.val().Volume() < 100_000:   # a failed boolean can leave a fragment
        raise SystemExit(f"the cap didn't build: {len(body.solids().vals())} solid(s), {body.val().Volume() / 1000:.1f} cm3")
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
                          screws=[[round(x, 1), round(y, 1)] for x, y in g["bosses"] + g["corner_screws"]], band=round(g["band"], 1))
        p["checks"]["ESP32 passes through the hatch"] = half >= p["fit"][1] / 2 + 0.5
        # the mounts' loose parts, and the camera, ribbon and ESP32 themselves
        parts["drawer_camera_cover"] = camera_cover(p)
        tabs = esp32_clamps(p)
        parts["drawer_esp32_clamps"] = tabs[0].union(tabs[1]).union(tabs[2]).union(tabs[3])
        parts["drawer_led_clamps"] = led_clamps(p)[0]
        inside = contents(p)
        solid = lambda w: w.val() if len(w.vals()) == 1 else cq.Compound.makeCompound(w.vals())   # noqa: E731
        held = [inside[k][0] for k in inside if k != "ribbon"]
        # (the camera's cover without its crush ribs, lifted by the squeeze it's meant to put on the camera)
        mounts = parts["drawer"].union(camera_cover(p, ribs=False).translate((0, CAM_MOUNT["squeeze"], 0))).union(parts["drawer_esp32_clamps"]).union(parts["drawer_led_clamps"])
        clash = sum(solid(mounts).intersect(solid(h)).Volume() for h in held)
        p["checks"]["camera and ESP32 sit in their mounts without overlapping them"] = clash < 0.5
        # the LED strips' Dupont plugs, one on every header pin, pointing up: clear of the drawer, its mounts and the cap
        plugs = dupont_plugs(p)
        plug_clash = sum(solid(plugs).intersect(solid(w)).Volume() for w in (mounts, body))
        p["checks"]["a Dupont plug fits on every pin"] = plug_clash < 0.5
        inside["dupont_plugs"] = (plugs, (60, 60, 66))
        # and the drawer slides out with all of it on, plugs included
        moving = [parts["drawer"].union(parts["drawer_camera_cover"]).union(parts["drawer_esp32_clamps"]).union(parts["drawer_led_clamps"])] + [v[0] for v in inside.values()]
        worst = 0.0
        for dz in (0, 20, 60, 100, 150, 200, 300):
            worst = max(worst, sum(solid(body).intersect(solid(m.translate((0, 0, dz)))).Volume() for m in moving))
        p["checks"]["drawer slides out with everything on it, a plug on every pin"] = worst < 1.0
        y0, zc = esp32_frame(p)
        plug_top = y0 + BOARD["spacer"][0] + ESP_MOUNT["plug"][1]   # the plug's body; its wire leaves from the middle
        plug_x = BOARD["row"] + ESP_MOUNT["plug"][0] / 2
        p["mounts"] = dict(camera=CAM_MOUNT, esp32=ESP_MOUNT, board_y0=round(y0, 2), esp32_middle_z=zc, flipped=True,
                           esp32_z=sorted([round(zc + ESP_MOUNT["dir"] * BOARD["module"][0], 1), round(zc + ESP_MOUNT["dir"] * BOARD["usb"][1], 1)]),
                           leds=dict(LED, x_mid=round(led_geometry(p)["mid"], 2), z=[round(v, 2) for v in led_geometry(p)["z"]], face_y=round(p["floor"] - LED["thick"], 2),
                                     s_under=round(led_geometry(p)["s_under"], 2), y_back_top=round(led_geometry(p)["y_back_top"], 2)),
                           ribbon_path=p.pop("ribbon_path_mm"), ribbon_flex=67.0, clash_mm3=round(clash, 2), slide_overlap_mm3=round(worst, 2),
                           plug_clash_mm3=round(plug_clash, 2), plug_top=round(plug_top, 2),
                           plug_clear_of_frame=round(x_in(plug_top) - HATCH["frame"] - plug_x, 2),
                           floor_left_under_board=round(y0 - BOARD["lowest"] - ESP_MOUNT["pocket"][1] - p["floor"], 2),
                           floor_left_under_ribbon=round(ribbon_dip_floor(p) - p["floor"], 2))
        p["checks"]["ribbon reaches the socket"] = p["mounts"]["ribbon_path"] <= 67.0
    if "drawer_esp32_clamps" in parts:
        one = esp32_clamps(p)[0]
        cq.exporters.export(one, str(out / "esp32_clamp.step"))
        cq.exporters.export(one, str(out / "esp32_clamp.stl"), tolerance=0.05, angularTolerance=0.2)
        one = led_clamps(p)[0]
        cq.exporters.export(one, str(out / "led_clamp.step"))
        cq.exporters.export(one, str(out / "led_clamp.stl"), tolerance=0.05, angularTolerance=0.2)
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
