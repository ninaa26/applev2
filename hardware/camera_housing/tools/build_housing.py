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
SENSOR_HALF = (SENSOR[0] / 2, SENSOR[1] / 2)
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
HATCH = dict(frame=3.0, top_bar=11.0, hood=12.0, plate=3.0, slide=0.4, groove=(2.0, 1.2),
             boss=4.5, insert=4.0, screw=3.4, boss_len=8.0, handle=(32.0, 8.0, 10.0, 3.0, 0.8), pass_room=1.0, band_room=0.6, rim=1.0,
             block=10.0, skirt=8.0, corner=(26.4, 5.0), gusset=(0.75, 4.2), top_screw=3.6, top_insert=7.0, step=0.4,
             peg=(2.5, 1.4, 0.2, 10.0))
# Three screws, all outside the gasket's loop, so their holes can't let water in: one in the frame's top bar (top_bar:
# tall enough for it; `top_screw` below the cavity's top, its insert `top_insert` deep), and one in each bottom corner
# of the triangle. The cap prints standing on its closed end, so behind the frame the hatch's end would be a ceiling
# 260 mm up: the frame is backed by steps `step` high and `step` in from the opening, each layer 45 deg over the one
# below, out to the walls; the top screw's insert sits in them. Under the floor the hatch's end is left open between
# the rails. The pull tab is printed on its own and glued on with two pegs
# (`peg`: diameter, length, the holes' clearance on the diameter, either side of the middle), so the drawer stands flat
# on its end plate to print. Below the floor the end plate carries on down as
# a skirt (`skirt` deep, wall to wall), which closes the end of the space under the drawer; each corner screw (`corner`: out from the middle, down from the floor) goes through it into an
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
# to print)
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
# screw flexes the bar down onto both. That end's LED faces up into the cap: keep it off.
STRIP = json.loads((Path(__file__).resolve().parents[2] / "led_strip" / "led_strip.json").read_text())
LED = dict(width=STRIP["width"], thick=STRIP["apex"], dome=STRIP["dome"], edge=STRIP["edge"], pitch=STRIP["pitch"],
           inner=7.2, clear=0.2, wall=1.0, arm=2.0, lead=5.0, leg_room=0.5, count=16,
           open_cam=20.0, nose=3.4, loop_room=0.6, flat=10.85, curb=(0.8, 0.5), top_len=12.5, clamp=2.5,
           clamp_out=18.6, preload=0.3, insert=4.0, insert_depth=6.0, screw=3.4, head=(12.0, 5.0))
ESP32 = (57.2, 28.2, 17.5)     # Freenove ESP32-S3 WROOM CAM: antenna to USB, across, pin tips to the module's top
# The 900 MHz radio (docs/radio-range.md): a Waveshare Core1262-HF (SX1262), its numbers from Waveshare's STEP
# (vendor/SX1262LoRaNode.STEP, not in git: a 22 x 19 x 1.6 mm blue board, a shield can 13 x 20.6 to 3.27 mm and its
# printing 0.1 proud, which the bar rests on, an IPEX
# socket in one corner, 2 x 8 holes at 2.54 mm in rows 15.24 apart, with castellations outside them). It lies flat on
# the drawer's floor on the hatch's side of the camera (the ESP32 is on the far side), long side along the trap, IPEX
# toward the hatch, with a 2 x 8 header soldered in from the top (2.5 mm plastic on the board, 6 mm pins up, 1.4 mm
# stubs below) so the jumpers to the ESP32 plug on from above, like the ESP32's. It stands on a pedestal between the
# stubs, located by side and end stops, and a bar along the middle of its shield, M2-screwed to a boss past each end,
# holds it down. Module frame (mx along, my across, mz up) -> here (z, x, y).
RADIO = dict(at=80.0, pcb=(22.0, 19.0, 1.6), rows=7.62, first=2.11, n=8, ipex=(19.25, -3.5), shield_top=3.37,
             header=dict(body=2.5, above=6.0, below=3.0), pedestal=(5.5, 2.5, 1.0), stop=(0.2, 1.5, 3.0), end=2.0,
             bar=(0.5, 4.5, 2.0, 0.1), boss=2.8, screws=(-4.5, 26.5), pilot=1.6, screw=2.4, pilot_floor=0.8,
             plug=(2.54, 14.0), ufl=(2.6, 2.4))
# (pedestal: half-width across, height, inset from the board's ends; stop: gap, wall, inset; end: the end stops'
# half-width; bar: across from-to on the shield, thickness, preload; ufl: the mated plug's diameter and its top above
# the board)
RADIO_STEP = Path(__file__).resolve().parents[1] / "vendor" / "SX1262LoRaNode.STEP"
# The antenna: a 915 MHz soft whip (Slinkdsco, "17 cm", SMA male, a 13 mm knurled base) upright on the ridge, on an SMA
# female bulkhead (the 10 cm u.FL pigtail that comes with it) through a boss on the ridge: a flat top `plate` thick over
# a bore for the connector's body, and a 45 deg countersink at the top of the hole for an O-ring round the thread,
# squeezed by the washer and nut against both the thread and the boss (an O-ring in a face groove outside the washer
# left the thread open: the rain run of 2026-11-02 sent water down it into the cap). The whip's profile is traced off the
# listing's dimension photo (17 cm overall, 1.3 cm base), so within a few tenths of a mm; the SMA parts are standard
# (1/4-36 thread, 8 mm hex nut) with lengths traced from the same photo. It stands `at` along the trap: past the eye
# by more than a quarter wavelength (82 mm) and over the radio's IPEX, so the pigtail is short.
ANTENNA = dict(at=93.0, boss=16.0, rise=3.0, plate=2.0, hole=6.6, bore=10.5, csk=9.2, oring=(6.0, 1.5), seat=0.6)
# (csk: the countersink's diameter at the top; oring: inside diameter, cross-section (6 x 1.5 mm, stretched onto the
# 6.35 mm thread); seat: the washer's underside above the boss's top, so the washer squeezes the O-ring 0.25 mm and
# the countersink about 0.2)
SMA = dict(thread=(6.35, 8.7), nut=(8.0, 2.0), washer=(9.5, 0.5), hex=(8.0, 3.3), body=(6.4, 3.0), crimp=(4.6, 6.0),
           shrink=(3.6, 11.0), cable=1.13, cable_len=81.0, engage=0.3)
# (each: diameter (or across flats), length; cable_len: the bare cable between the bulkhead's heat-shrink and the u.FL)
WHIP = [(0.0, 13.0), (11.0, 13.0), (11.0, 10.35), (19.6, 10.35), (19.6, 9.87), (34.4, 9.4), (50.3, 5.5), (51.4, 4.0),
        (154.0, 4.0), (154.0, 5.2), (166.8, 5.2), (170.0, 0.0)]   # (height from its base, diameter): knurl, boot, whip, tip
# The air sensors: an MCP9808 (temperature, ±0.25 C, I2C) and a DHT11 module (humidity, 3 wires), back to back on a fin
# (`sensor_fin.stl`) that hangs from the drawer's skirt. The sealed space above the floor reads the cap's own heat and
# none of the outside air's humidity, so they hang in the trap's air below the floor, at the hatch end: as far as the
# drawer goes from the ESP32 (the hot part), past the card's end (so out of the LEDs' path to it and out of the
# camera's frame), and low, away from the sun-warmed cap. The fin stands edge-on to the air running through the trap's open
# ends, so it sweeps both boards. A shield plate on the end's side keeps sun and driven rain off them. Nothing on it
# reaches past the rails' gussets, so it rides out with the drawer. The fin is one section along y (the trap's up), so it
# prints standing on its bottom end with nothing to support. Two M2 x 6 self-tapping screws from the skirt's outer face
# hold it. Five wires go up through one hole in the floor, sealed with silicone, then flat on the floor to the ESP32.
# (fin: half thickness, its top; shield: half width, thickness; wide: its half width below the gussets, up to this y; rib: x from-to, thickness, for the screws' pilots;
# gap: the air behind each board; screws: (x, y) through the skirt; hole: the floor's wire hole's (x, z), diameter)
AIR = dict(bottom=101.0, fin=(1.2, 127.0), shield=(14.0, 2.0), wide=(20.0, 136.0), rib=(10.5, 13.5, 2.0), gap=1.5, top_gap=0.5,
              screws=(12.0, 141.0), screw=2.4, pilot=1.6, pilot_depth=3.2, hole=(0.0, 118.5, 5.0),
              z_mid=113.1, y_mcp=112.5, wire=3.2, wire_x=19.5, wire_y=148.9)
# The DHT11 module's board, from the download's model (Sketchfab, a hobby model: check it on the real board): its frame is
# (u across, v along, cage end +v, w up). It slides down into two rails from above, its cage away from the fin, onto a
# stop, and its own weight and a dab of silicone hold it: the holes in the model are 1.8 mm, too small for M2. The rails
# stop short of the header end, where a resistor sits at the edge.
DHT = dict(pcb=(14.6, 23.3, 1.0), v=(-13.49, 9.82), w0=-0.52, cage=(6.36, -6.94, 9.26, 6.12), pin_w=5.4, pin_u=2.9, pin_v=(-11.5, -19.3),
           body=(4.36, -13.19, -10.27, 0.64, 3.64), plug=(2.54, 14.0), fit=0.2, slot=1.8, lip=(1.0, 0.9), wall=1.4, ledge=1.1,
           rail_len=16.7, stop=1.5)
# The MCP9808 board, from its STEP (vendor/MCP9808.stp, not in git): (X along, Y across, Z up). Pads along +Y, X = 8.89 (VCC),
# 6.35 (GND), 3.81 (SCL), 1.27 (SDA), then A0, A1, A2, ALERT; two holes along -Y.
MCP = dict(pcb=(21.09, 12.9, 1.6), z0=-0.025, holes=(7.94, -3.54), pads_y=4.98, pads=(8.89, 6.35, 3.81, 1.27), rib_a=2.5, rib_b=(1.5, 3.5))
MCP_STEP = Path(__file__).resolve().parents[1] / "vendor" / "MCP9808.stp"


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
    # standing on the far end to print (-z down): the eye's round top comes to a 45 deg point toward -z, and its hole
    # toward +z (the hook bears on the hole's top, +y, which stays round)
    y_e = apex + e["height"] - r_top
    point = lambda r_, d: cq.Workplane("YZ").polyline([(y_e - r_ / math.sqrt(2), d * r_ / math.sqrt(2)), (y_e + r_ / math.sqrt(2), d * r_ / math.sqrt(2)), (y_e, d * r_ * math.sqrt(2))]).close()   # noqa: E731
    fin = fin.union(point(r_top, -1).extrude(e["thick"] / 2, both=True))
    fin = fin.cut(cq.Workplane("YZ").center(y_e, 0).circle(e["hole"] / 2).extrude(e["thick"], both=True))
    fin = fin.cut(point(e["hole"] / 2, 1).extrude(e["thick"], both=True))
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
    boss, bore = antenna_boss(p)                              # the antenna's bulkhead, on the ridge
    return body.union(boss).cut(bore)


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


def shapely_solid(shape, h, z0):
    """A shapely (multi)polygon, holes and all, extruded h from z = z0."""
    out = None
    for g in getattr(shape, "geoms", [shape]):
        g = g.simplify(0.005)
        if g.is_empty or g.area < 0.05:
            continue
        s = cq.Workplane("XY").polyline(list(g.exterior.coords)[:-1]).close().extrude(h)
        for hole in g.interiors:
            s = s.cut(cq.Workplane("XY").polyline(list(hole.coords)[:-1]).close().extrude(h))
        out = s if out is None else out.union(s)
    return out.translate((0, 0, z0)) if out is not None else None


def steps_behind(region, free, z0, step, depth):
    """Backing for a face at z = z0 that faces -z (down, as the cap prints): `region` less what's within d of `free`, d
    deeper each `step`, so every layer sits at most 45 deg out from the one below and the steps grow from the walls."""
    out, k = None, 1
    while k * step <= depth:
        d = k * step
        slab = region.difference(free.buffer(d, join_style=2, mitre_limit=10.0))
        if slab.is_empty or slab.area < 0.05:
            break
        s = shapely_solid(slab, step + 0.01, z0 - d)
        if s is None:
            break
        out = s if out is None else out.union(s)
        k += 1
    return out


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
    top_boss = (0.0, top - h["top_screw"])                    # the top screw, in the frame's top bar
    cx, cd = h["corner"]                                      # and one in each of the skirt's bottom corners, into the rails
    corners = [(-cx, floor - cd), (cx, floor - cd)]
    y_skirt = floor - h["skirt"]
    skirt = [(-(x_in(floor) - h["slide"]), floor + 0.01), (x_in(floor) - h["slide"], floor + 0.01),
             (x_in(y_skirt) - h["slide"], y_skirt), (-(x_in(y_skirt) - h["slide"]), y_skirt)]
    return dict(top=top, z_out=z_out, z_frame=z_frame, opening=opening, plate=plate, column=col, band=band,
                bosses=[top_boss], boss_r=[h["boss"]], corner_screws=corners, skirt=skirt, y_skirt=y_skirt)


def hatch_frame(p, body, x_in):
    """The cap's side of the hatch: open the +z end above the rails, then a frame for the plate to close on, stepped out
    behind to the walls, with an M3 heat-set insert in its top bar, and a gusset on each rail for a corner screw's
    insert."""
    h, L, floor, bottom = HATCH, p["length"], p["floor"], p["bottom"]
    g = hatch_geometry(p, x_in)
    cavity = [(-x_in(floor), floor), (x_in(floor), floor), (x_in(g["top"]), g["top"]), (-x_in(g["top"]), g["top"])]
    poly = lambda pts: cq.Workplane("XY").polyline(pts).close()   # noqa: E731
    # open the end above the rails, through the end wall
    body = body.cut(poly(cavity).extrude(WALL + h["hood"] + 2).translate((0, 0, L / 2 - WALL - 1)))
    # the frame: the cavity's outline less the opening, 3 mm thick
    frame = poly(cavity).extrude(h["frame"]).cut(poly(g["opening"]).extrude(h["frame"])).translate((0, 0, g["z_frame"]))
    body = body.union(frame)
    # behind it, steps out to the walls (overlapping them and the spine, so the two join), the top screw's insert in them
    from shapely.geometry import Polygon, box as sbox
    region = Polygon(cavity).buffer(0.5, join_style=2).intersection(sbox(-400, floor, 400, 400))
    body = body.union(steps_behind(region, Polygon(g["opening"]), g["z_frame"], h["step"], 20.0))
    for bx, by in g["bosses"]:
        body = body.cut(cq.Workplane("XY").center(bx, by).circle(h["insert"] / 2).extrude(h["top_insert"]).translate((0, 0, g["z_frame"] + h["frame"] - h["top_insert"])))
    # under the floor the hatch's end stays open between the rails (a sill across it would print as a 40 mm bridge
    # 260 mm up): the plate's skirt closes it, and its corner screws tie the plate to both rails
    z_face = g["z_frame"] + h["frame"]                        # where the plate closes
    # the skirt's slot through the rails: from the floor down past the skirt, wall to wall, from where the plate closes
    # out to the end
    y_cut = g["y_skirt"] - 0.3
    slot = [(-x_in(floor), floor + 0.01), (x_in(floor), floor + 0.01), (x_in(y_cut), y_cut), (-x_in(y_cut), y_cut)]
    body = body.cut(poly(slot).extrude(L / 2 + 1 - z_face).translate((0, 0, z_face)))
    # and below it the end wall's strip between the clips' inner legs (the skirt closes the end; the rails stay)
    t_ = math.radians(p["panel_angle"])
    leg_x = p["gap"] / 2 - LOOP / math.tan(t_) - (GAP + LEG) / math.sin(t_)
    strip = [(-leg_x, bottom - 2), (leg_x, bottom - 2), (leg_x - (y_cut + 0.01 - bottom) / math.tan(t_), y_cut + 0.01), (-(leg_x - (y_cut + 0.01 - bottom) / math.tan(t_)), y_cut + 0.01)]
    body = body.cut(poly(strip).extrude(WALL + 1).translate((0, 0, L / 2 - WALL - 0.01)))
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
    pd, pl, pc, px = h["peg"]                                 # glued on: two pegs into blind holes in the plate
    holes = None
    for sx in (-1, 1):
        tab = tab.union(cq.Workplane("XY").add(cq.Solid.makeCylinder(pd / 2, pl + 0.01, cq.Vector(sx * px, y_h, z0 - pl), cq.Vector(0, 0, 1))))
        hole = cq.Workplane("XY").add(cq.Solid.makeCylinder((pd + pc) / 2, pl + 0.2 + 0.01, cq.Vector(sx * px, y_h, z0 - pl - 0.2), cq.Vector(0, 0, 1)))
        holes = hole if holes is None else holes.union(hole)
    return tab, holes


def print_ramps(features, top, step):
    """Under each part of `features` that stands up from the drawer's floor (top), a ramp down to the floor on its +z
    side: the drawer prints standing on its end plate (+z down), so a post's or a boss's +z face would hang off the
    floor. The features moved down and along by the same amount, a step at a time, so each layer sits 45 deg over the
    one below."""
    bb = features.val().BoundingBox()
    out = features
    for k in range(1, int(math.ceil((bb.ymax - top) / step)) + 1):
        out = out.union(features.translate((0, -k * step, k * step)))
    return out.intersect(cq.Workplane("XY").box(400, bb.ymax - top + 0.01, 600).translate((0, (top - 0.01 + bb.ymax) / 2, 0)))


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


def drawer(p, clear=()):
    """The drawer: the floor the camera and the ESP32 sit on (it rides on the rails, through the frame) and the end
    plate that closes the hatch, with a gasket groove on its inner face (around the opening, down to the floor), a tab
    under the floor (the skirt), the three screw holes and the pull's two peg holes. Under the mounts' +z faces, ramps
    to print them standing up, kept off whatever is in `clear` (what sits in or on the mounts)."""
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
    radio_add, radio_pilots = radio_mount(p)
    tray = tray.cut(camera_hole(p)).cut(groove).cut(esp_cut).cut(led_cutouts).union(bosses).union(esp_add).union(led_add).union(radio_add)
    top, zn = floor + WALL, led_geometry(p)["z_nose"]
    led_top = led_add.intersect(cq.Workplane("XY").box(400, 50, 300).translate((0, top + 25 - 0.01, zn + 1.01 + 150)))   # not the noses
    ramps = print_ramps(bosses.union(esp_add).union(led_top).union(radio_add), top, h["step"])
    for c in clear:
        ramps = ramps.cut(c)
    tray = tray.union(ramps).cut(esp_cut).cut(groove).cut(led_pilots).cut(esp_pilots).cut(radio_pilots)
    plate = poly(g["plate"]).extrude(h["plate"]).translate((0, 0, z1))
    plate = plate.cut(gasket_groove(g, floor).translate((0, 0, z1)))
    plate = plate.union(poly(g["skirt"]).extrude(h["plate"]).translate((0, 0, z1)))   # under the floor: the skirt
    for bx, by in g["bosses"] + g["corner_screws"]:
        plate = plate.cut(cq.Workplane("XY").center(bx, by).circle(h["screw"] / 2).extrude(h["plate"] + 1).translate((0, 0, z1 - 0.5)))
    plate = plate.cut(pull_tab(g, floor, z1 + h["plate"])[1])
    tray = tray.cut(sensor_wire_hole(p))                      # the air sensors: their wires up, and the fin's screws
    plate = plate.cut(sensor_screws(z1, h["plate"]))
    return tray.union(plate)


def drawer_pull_tab(p):
    """The pull tab, printed on its own, in place on the end plate (its pegs in their holes)."""
    base = math.radians(p["pitch"])
    x_in = lambda y: p["corner"] - WALL / math.sin(base) - (y - p["bottom"]) / math.tan(base)   # noqa: E731
    g = hatch_geometry(p, x_in)
    return pull_tab(g, p["floor"], g["z_frame"] + HATCH["frame"] + HATCH["plate"])[0]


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


def radio_frame(p):
    """Where the radio lies: the board's underside (y) and where its x = 0 end is along the trap (z). A point (mx, my, mz)
    of Waveshare's CAD is at (my, y + mz, z + mx) here."""
    r = RADIO
    return p["floor"] + WALL + r["pedestal"][1], r["at"] - r["pcb"][0] / 2


def radio_bar_y(p):
    """The bar's underside: on the shield, less the preload."""
    y, _ = radio_frame(p)
    return y + RADIO["shield_top"] - RADIO["bar"][3]


def zbox(x0, x1, y0, y1, z0, z1):
    """A box from its corners' coordinates (any order)."""
    x0, x1, y0, y1, z0, z1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1), min(z0, z1), max(z0, z1)
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0).translate(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))


def radio_mount(p):
    """The drawer's side of the radio's mount: the pedestal it stands on (between the header's stubs), stops along its
    sides and at its ends, and the bar's two bosses. Returns (added, the bosses' M2 pilots)."""
    r = RADIO
    top = p["floor"] + WALL
    y, z0 = radio_frame(p)
    L, half = r["pcb"][0], r["pcb"][1] / 2
    ph, _, pin = r["pedestal"]
    gap, wall, sin_ = r["stop"]
    y_edge = y + r["pcb"][2]                                  # the stops reach the board's top
    add = zbox(-ph, ph, top - 0.01, y, z0 + pin, z0 + L - pin)
    for sx in (-1, 1):
        add = add.union(zbox(sx * (half + gap), sx * (half + gap + wall), top - 0.01, y_edge, z0 + sin_, z0 + L - sin_))
    for z_a, z_b in ((z0 - gap - wall, z0 - gap), (z0 + L + gap, z0 + L + gap + wall)):
        add = add.union(zbox(-r["end"], r["end"], top - 0.01, y_edge, z_a, z_b))
    y_bar = radio_bar_y(p)
    xb = (r["bar"][0] + r["bar"][1]) / 2
    pilots = None
    for mx in r["screws"]:
        add = add.union(hole_down(xb, y_bar, z0 + mx, 2 * r["boss"], y_bar - top + 0.01))
        h_ = hole_down(xb, y_bar + 0.01, z0 + mx, r["pilot"], y_bar - p["floor"] - r["pilot_floor"])
        pilots = h_ if pilots is None else pilots.union(h_)
    return add, pilots


def radio_clamp(p):
    """The bar along the middle of the radio's shield (clear of the IPEX and the headers), M2-screwed to the bosses."""
    r = RADIO
    _, z0 = radio_frame(p)
    y_bar = radio_bar_y(p)
    x0, x1, t, _ = r["bar"]
    s0, s1 = r["screws"]
    bar = zbox(x0 - 0.8, x1 + 0.8, y_bar, y_bar + t, z0 + s0 - r["boss"], z0 + s1 + r["boss"])
    for mx in r["screws"]:
        bar = bar.cut(hole_down((x0 + x1) / 2, y_bar + t + 1, z0 + mx, r["screw"], t + 2))
    return bar


def to_radio(shape, p):
    """Waveshare's frame (x along, y across, z up) to here (z, x, y), at the radio's place."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Trsf
    y, z0 = radio_frame(p)
    t = gp_Trsf()
    t.SetValues(0, 1, 0, 0, 0, 0, 1, y, 1, 0, 0, z0)
    return cq.Shape.cast(BRepBuilderAPI_Transform(shape.wrapped, t, True).Shape())


def radio_contents(p):
    """The radio itself (Waveshare's CAD if it's in vendor/, else boxes), its header, the u.FL plug and the Dupont plugs
    on its pins: name -> (solid, colour); the plugs separately."""
    r = RADIO
    y, z0 = radio_frame(p)
    L, W, T = r["pcb"]
    out = {}
    if RADIO_STEP.exists():
        s = cq.importers.importStep(str(RADIO_STEP)).val()
        cut = lambda *b: s.intersect(zbox(*b).val())   # noqa: E731  in Waveshare's frame
        ix, iy = r["ipex"]
        ipex = (ix - 1.6, ix + 1.6, iy - 1.6, iy + 1.6, T, 3.0)
        out["radio_pcb"] = cut(-1, L + 1, -W, W, -0.5, T + 0.01)
        out["radio_ipex"] = cut(*ipex)
        out["radio_shield"] = cut(-1, L + 1, -W, W, T + 0.01, 3.27 + 0.005).cut(zbox(*ipex).val())
        out["radio_print"] = cut(-1, L + 1, -W, W, 3.27 + 0.005, 5)   # the printing on the can, 0.1 proud
    else:
        out["radio_pcb"] = zbox(0, L, -W / 2, W / 2, 0, T).val()
        out["radio_shield"] = zbox(0.7, 21.3, -6.5, 6.5, T, r["shield_top"]).val()
        out["radio_ipex"] = zbox(r["ipex"][0] - 1.3, r["ipex"][0] + 1.3, r["ipex"][1] - 1.3, r["ipex"][1] + 1.3, T, 2.6).val()
    colours = dict(radio_pcb=(38, 92, 170), radio_shield=(201, 204, 208), radio_print=(70, 72, 78), radio_ipex=(214, 178, 72))
    res = {k: (cq.Workplane("XY").add(to_radio(v, p)), colours[k]) for k, v in out.items()}
    hd = r["header"]
    x_pins = [r["first"] + i * 2.54 for i in range(r["n"])]
    spacers = pins = plugs = None
    for sy in (-1, 1):
        sp = zbox(sy * r["rows"] - 1.27, sy * r["rows"] + 1.27, y + T, y + T + hd["body"], z0 + x_pins[0] - 1.27, z0 + x_pins[-1] + 1.27)
        spacers = sp if spacers is None else spacers.union(sp)
        w, length = r["plug"]
        y_sp = y + T + hd["body"]
        pl = zbox(sy * r["rows"] - w / 2, sy * r["rows"] + w / 2, y_sp, y_sp + length, z0 + x_pins[0] - w / 2, z0 + x_pins[-1] + w / 2)
        pl = pl.union(zbox(sy * r["rows"] - 0.65, sy * r["rows"] + 0.65, y_sp + length, y_sp + length + ESP_MOUNT["wire"], z0 + x_pins[0] - 0.65, z0 + x_pins[-1] + 0.65))
        plugs = pl if plugs is None else plugs.union(pl)
        for mx in x_pins:
            pin = zbox(sy * r["rows"] - 0.32, sy * r["rows"] + 0.32, y + T - hd["below"], y + T + hd["body"] + hd["above"], z0 + mx - 0.32, z0 + mx + 0.32)
            pins = pin if pins is None else pins.union(pin)
    res["radio_headers"] = (spacers, (22, 22, 24))
    res["radio_pins"] = (pins, (231, 200, 99))
    d, top = r["ufl"]
    ux, uz = r["ipex"][1], z0 + r["ipex"][0]
    ufl = hole_down(ux, y + T + top, uz, d, top - 0.5).union(zbox(ux - 0.8, ux + 0.8, y + T + top - 1.4, y + T + top, uz, uz + d / 2 + 2.2))
    res["radio_ufl"] = (ufl, (214, 178, 72))
    return res, plugs


def teardrop_y(r, z, y0, y1, d, flat=None):
    """The point that makes a round of radius r (axis along y, at x = 0 and z) print standing on its end: 45 deg sides
    from the round out to a point toward d (+1 or -1 in z), or up to a flat `flat` from the axis."""
    c, tip = r / math.sqrt(2), r * math.sqrt(2)
    pts = [(-c, d * c), (c, d * c), (0.0, d * tip)] if flat is None else [(-c, d * c), (c, d * c), (tip - flat, d * flat), (flat - tip, d * flat)]
    return cq.Workplane("XZ").polyline(pts).close().extrude(-(y1 - y0)).translate((0, y0, z))


def antenna_frame(p):
    """The bulkhead's axis (x = 0, z = ANTENNA['at']), the boss's flat top and the connector's shoulder (the plate's
    underside), and the whip's base."""
    a, s = ANTENNA, SMA
    y_top = p["apex"] + a["rise"]
    y_s = y_top - a["plate"]
    y_base = y_top + a["seat"] + s["washer"][1] + s["nut"][1] + s["engage"]   # the washer rides on the O-ring
    return y_top, y_s, y_base


def antenna_boss(p):
    """The boss on the ridge the bulkhead goes through: (added, cut). Its sides rise straight out of the roof; inside,
    a bore for the connector's body up to the plate, the hole for its thread, and the O-ring's countersink."""
    a = ANTENNA
    z = a["at"]
    y_top, y_s, _ = antenna_frame(p)
    root = p["apex"] - (a["boss"] / 2) * (p["apex"] - p["bottom"]) / p["corner"] - 0.5
    up = lambda r_, y0, y1: cq.Workplane("XY").add(cq.Solid.makeCylinder(r_, y1 - y0, cq.Vector(0, y0, z), cq.Vector(0, 1, 0)))   # noqa: E731
    # the cap prints standing on its far end (-z down): the boss's side toward -z comes to a 45 deg point, and the
    # bore's toward +z has 45 deg sides up to a flat 2 mm short of the boss's outside
    add = up(a["boss"] / 2, root, y_top).union(teardrop_y(a["boss"] / 2, z, root, y_top, -1))
    cut = (up(a["bore"] / 2, p["apex"] - SPINE - 8, y_s).union(teardrop_y(a["bore"] / 2, z, p["apex"] - SPINE - 8, y_s, 1, flat=a["boss"] / 2 - 2.0))
           .union(up(a["hole"] / 2, y_s - 1, y_top + 1)))
    dep = (a["csk"] - a["hole"]) / 2                          # 45 deg: as deep as it is wide, each side
    cone = cq.Solid.makeCone(a["hole"] / 2, a["csk"] / 2, dep + 0.01, cq.Vector(0, y_top - dep, z), cq.Vector(0, 1, 0))
    cut = cut.union(cq.Workplane("XY").add(cone)).union(up(a["csk"] / 2, y_top, y_top + 1))
    return add, cut


def hexagon(af, y0, y1, z, hole=0.0):
    """A hex prism `af` across flats, standing from y0 to y1 on the bulkhead's axis, with an optional hole."""
    h = cq.Workplane("XZ").polygon(6, af / math.cos(math.radians(30))).extrude(-(y1 - y0)).translate((0, y0, z))
    return h.cut(cq.Workplane("XZ").circle(hole / 2).extrude(-(y1 - y0)).translate((0, y0, z))) if hole else h


def whip(p):
    """The whip, turned from its traced profile, its base knurled (24 ridges) like the photo's."""
    _, _, y_base = antenna_frame(p)
    z = ANTENNA["at"]
    pts = [(0, 0)] + [(d / 2, h) for h, d in WHIP]          # ends on the axis, at the tip
    body = cq.Workplane("XY").polyline(pts).close().revolve(360, (0, 0, 0), (0, 1, 0)).translate((0, y_base, z))
    n, r0 = 24, WHIP[0][1] / 2
    star = [(r0 * (1 if i % 2 == 0 else 0.95) * math.cos(math.pi * i / n), r0 * (1 if i % 2 == 0 else 0.95) * math.sin(math.pi * i / n)) for i in range(2 * n)]
    knurl = cq.Workplane("XZ").polyline(star).close().extrude(-WHIP[1][0]).translate((0, y_base, z))
    return body.cut(cq.Workplane("XY").add(cq.Solid.makeCylinder(r0 + 0.5, WHIP[1][0], cq.Vector(0, y_base, z), cq.Vector(0, 1, 0)))).union(knurl)


def cable_path(p):
    """The pigtail's centre line, from the u.FL plug's tail to the bulkhead's heat-shrink: out along the trap, then a
    curve whose bow (back over the radio, between its header rows) takes up the cable's length. Returns (points, the
    bow, the straight distance)."""
    r, s = RADIO, SMA
    y, z0 = radio_frame(p)
    _, y_s, _ = antenna_frame(p)
    a = np.array([r["ipex"][1], y + r["pcb"][2] + r["ufl"][1] - 0.8, z0 + r["ipex"][0] + r["ufl"][0] / 2 + 2.2])
    end = np.array([0.0, y_s - s["hex"][1] - s["body"][1] - s["crimp"][1] - s["shrink"][1], ANTENNA["at"]])
    a1, e1 = a + [0, 0, 3.0], end - [0, 4.0, 0]
    bow_dir = np.array([0.15, 0.25, -1.0])
    bow_dir /= np.linalg.norm(bow_dir)

    def pts(bow):
        t = np.linspace(0, 1, 20)[:, None]
        mid = a1 + (e1 - a1) * t + bow * np.sin(np.pi * t) * bow_dir
        return np.vstack([a, mid, end])

    length = lambda q: float(np.sum(np.linalg.norm(np.diff(q, axis=0), axis=1)))   # noqa: E731
    lo, hi = 0.0, 80.0
    for _ in range(40):
        mid_b = (lo + hi) / 2
        lo, hi = (mid_b, hi) if length(pts(mid_b)) < s["cable_len"] else (lo, mid_b)
    return pts(lo), lo, float(np.linalg.norm(end - a))


def pigtail_slide(p, spare=10.0):
    """How far the drawer can slide out with the pigtail still on the radio (its ends no further apart than its length
    less `spare` for the bends), so the u.FL can be reached past the hood and unplugged."""
    pts, _, _ = cable_path(p)
    a, end = pts[0], pts[-1]
    reach = SMA["cable_len"] - spare
    dy, dx = end[1] - a[1], end[0] - a[0]
    return float(a[2] - end[2] + 0) * -1 + math.sqrt(max(reach ** 2 - dy ** 2 - dx ** 2, 0))


def antenna_parts(p):
    """What's fixed to the cap: the bulkhead (thread, O-ring, washer, nut; its body, crimp and heat-shrink inside), the
    whip on it, and the pigtail down to the radio: name -> (solid, colour)."""
    s, z = SMA, ANTENNA["at"]
    y_top, y_s, y_base = antenna_frame(p)
    up = lambda d, y0, y1: cq.Workplane("XY").add(cq.Solid.makeCylinder(d / 2, y1 - y0, cq.Vector(0, y0, z), cq.Vector(0, 1, 0)))   # noqa: E731
    gold, black = (214, 178, 72), (28, 28, 30)
    out = {}
    thread = up(s["thread"][0], y_s, y_s + s["thread"][1])
    _, cs = ANTENNA["oring"]
    seat = y_top + ANTENNA["seat"]
    # the O-ring stretched onto the thread (its inside on the thread), sitting in the countersink, the washer on it
    ring = cq.Solid.makeTorus(s["thread"][0] / 2 + cs / 2 - 0.05, cs / 2, cq.Vector(0, seat + 0.25 - cs / 2, z), cq.Vector(0, 1, 0))
    out["oring"] = (cq.Workplane("XY").add(ring), (24, 24, 26))
    washer = up(s["washer"][0], seat, seat + s["washer"][1]).cut(up(6.4, seat - 1, seat + 2))
    nut0 = seat + s["washer"][1]
    nut = hexagon(s["nut"][0], nut0, nut0 + s["nut"][1], z, hole=s["thread"][0])
    y = y_s
    inside = hexagon(s["hex"][0], y - s["hex"][1], y, z)
    y -= s["hex"][1]
    inside = inside.union(up(s["body"][0], y - s["body"][1], y))
    y -= s["body"][1]
    inside = inside.union(up(s["crimp"][0], y - s["crimp"][1], y))
    y -= s["crimp"][1]
    out["bulkhead"] = (thread.union(washer).union(nut).union(inside), gold)
    out["shrink"] = (up(s["shrink"][0], y - s["shrink"][1], y), black)
    out["whip"] = (whip(p), black)
    pts, _, _ = cable_path(p)
    cable = None
    for q0, q1 in zip(pts, pts[1:]):
        v = q1 - q0
        n = float(np.linalg.norm(v))
        if n < 1e-6:
            continue
        seg = cq.Solid.makeCylinder(s["cable"] / 2, n + 0.2, cq.Vector(*(q0 - v / n * 0.1)), cq.Vector(*v))
        cable = cq.Workplane("XY").add(seg) if cable is None else cable.add(seg)
    out["cable"] = (cable, (40, 40, 44))
    return out


def sensor_z_face(p):
    """Where the drawer's floor ends and its skirt starts, along the trap."""
    return p["length"] / 2 - HATCH["hood"] - HATCH["plate"]


def sensor_wire_hole(p):
    """The hole the sensors' wires come up through (sealed with silicone): between the LED channels' ends and the skirt."""
    x, z, d = AIR["hole"]
    return cq.Workplane("XY").add(cq.Solid.makeCylinder(d / 2, WALL + 2, cq.Vector(x, p["floor"] - 1, z), cq.Vector(0, 1, 0)))


def sensor_screws(z1, depth):
    """The fin's two screws, along the trap at (x, y): from z1 toward +z for `depth` (the skirt's clearance holes)."""
    x, y = AIR["screws"]
    out = None
    for sx in (-1, 1):
        c = cq.Workplane("XY").add(cq.Solid.makeCylinder(AIR["screw"] / 2, depth + 1, cq.Vector(sx * x, y, z1 - 0.5), cq.Vector(0, 0, 1)))
        out = c if out is None else out.union(c)
    return out


def dht_to_world(p):
    """The DHT11's frame (u, v, w) to here, as a function: w out from the fin (+x), its cage down, u along the trap."""
    s, d = AIR, DHT
    x0 = s["fin"][0] + s["gap"] - d["w0"]                     # the board's back on the rails' ledges
    y0 = s["bottom"] + d["stop"] + d["v"][1]                  # v = its cage end on the stop
    return lambda u, v, w: (x0 + w, y0 - v, s["z_mid"] + u)


def mcp_to_world(p):
    """The MCP9808's frame (X, Y, Z) to here: Z out from the fin (-x), VCC up, its pads toward -z."""
    s, m = AIR, MCP
    x0 = -(s["fin"][0] + s["gap"]) + m["z0"]
    return lambda X, Y, Z: (x0 - Z, s["y_mcp"] + X, s["z_mid"] - Y)


def sensor_fin(p):
    """The printed fin, in place: one section along y, standing on its bottom end to print."""
    s, d, m = AIR, DHT, MCP
    z1 = sensor_z_face(p)
    y0, y_top = s["bottom"], p["floor"] - s["top_gap"]
    t, y_fin = s["fin"]
    zm, ym = s["z_mid"], s["y_mcp"]
    half = d["pcb"][0] / 2 + d["fit"]
    z_sh = z1 - s["shield"][1]
    assert zm + half + d["wall"] <= z_sh + 0.01, "the DHT's rails run into the shield"
    x_board = t + s["gap"]                                    # the DHT's back; the rails' ledges
    x_lip = x_board + d["slot"]
    x_out = x_lip + d["lip"][0]
    y_rail = y0 + d["stop"] + d["rail_len"]
    z_back = zm - half - d["wall"]
    fin = zbox(-t, t, y0, y_fin, z_back, z_sh + 0.01).union(zbox(-s["shield"][0], s["shield"][0], y0, y_top, z_sh, z1))
    fin = fin.union(zbox(-s["wide"][0], s["wide"][0], y0, s["wide"][1], z_sh, z1))   # wider below the rails' gussets
    for sx in (-1, 1):
        fin = fin.union(zbox(sx * s["rib"][0], sx * s["rib"][1], y0, y_top, z_sh - s["rib"][2], z_sh + 0.01))
    for sz in (-1, 1):                                        # the DHT's rails: a wall, the ledge behind the board, the lip over its edge
        Z = lambda a, b, sz=sz: (zm + sz * a, zm + sz * b)    # noqa: E731
        fin = fin.union(zbox(t - 0.01, x_out, y0, y_rail, *Z(half, half + d["wall"])))
        fin = fin.union(zbox(t - 0.01, x_board, y0, y_rail, *Z(half - d["ledge"], half)))
        fin = fin.union(zbox(x_lip, x_out, y0, y_rail, *Z(half - d["lip"][1], half)))
    fin = fin.union(zbox(t - 0.01, x_out, y0, y0 + d["stop"], zm - half, zm + half))   # the stop it slides down onto
    to = mcp_to_world(p)                                      # the MCP's two ribs: one under its holes, one past its chip
    zh = to(0, m["holes"][1], 0)[2]
    y_m0, y_m1 = ym - m["pcb"][0] / 2, ym + m["pcb"][0] / 2
    fin = fin.union(zbox(-x_board, -t + 0.01, y_m0, y_m1, zh - m["rib_a"], zh + m["rib_a"]))
    fin = fin.union(zbox(-x_board, -t + 0.01, y_m0, y_m1, zm + m["rib_b"][0], zm + m["rib_b"][1]))
    for sy in (-1, 1):                                        # its screws' pilots, through the fin
        fin = fin.cut(cq.Workplane("XY").add(cq.Solid.makeCylinder(s["pilot"] / 2, 2 * x_board + 2, cq.Vector(-x_board - 1, ym + sy * m["holes"][0], zh), cq.Vector(1, 0, 0))))
    x, y = s["screws"]
    for sx in (-1, 1):                                        # the pilots for the screws from the skirt
        fin = fin.cut(cq.Workplane("XY").add(cq.Solid.makeCylinder(s["pilot"] / 2, s["pilot_depth"] + 0.01, cq.Vector(sx * x, y, z1 - s["pilot_depth"]), cq.Vector(0, 0, 1))))
    return fin


def tube(pts, d):
    """A round wire bundle through the points (x, y, z), a straight piece for each leg."""
    out = None
    for a, b in zip(pts, pts[1:]):
        va, vb = cq.Vector(*a), cq.Vector(*b)
        c = cq.Solid.makeCylinder(d / 2, (vb - va).Length, va, vb - va)
        ball = cq.Solid.makeSphere(d / 2, vb, cq.Vector(0, 1, 0))
        w = cq.Workplane("XY").add(c).union(cq.Workplane("XY").add(ball))
        out = w if out is None else out.union(w)
    return out


def sensor_wire_paths(p):
    """The routes, from the floor's hole: name -> points. Above the floor the bundle lies on the floor at x = +-wire_x,
    outside everything on it, climbs past the ESP32's end posts and runs between the header rows, over the board. Beside
    the rows there's 0.18 mm to the hatch's frame and over them the opening narrows, so that's the one way that still
    slides out; each wire then comes up over the row to its plug. The signals and GND take +x (J2's side), 3.3 V -x
    (J1's). Under the floor one leg goes to each board."""
    s = AIR
    hx, hz, _ = s["hole"]
    y, x = s["wire_y"], s["wire_x"]
    y0, zc = esp32_frame(p)
    y_top = y0 + BOARD["spacer"][0] + ESP_MOUNT["plug"][1] + 0.6
    row, lane, y_lane = BOARD["row"], 8.0, 160.0
    z_end = zc + 34.0                                         # just past the ESP32's end posts, toward the camera
    climb = lambda sx: [(sx * x, y, z_end + 14), (sx * 14.0, 153.5, z_end + 6), (sx * lane, y_lane, z_end)]   # noqa: E731
    z_sig, z_gnd, z_3v3 = zc + 8.89, zc - BOARD["last_pin"], zc + BOARD["last_pin"]   # GPIO40, GND, 3V3
    over = lambda sx, z: [(sx * lane, y_lane, z), (sx * 10.2, 165.5, z), (sx * row, y_top, z)]   # noqa: E731
    start = [(hx, p["floor"] - 1.0, hz), (hx, y, hz)]
    to_d = dht_to_world(p)
    plug_top = to_d(0, DHT["body"][1] - DHT["plug"][1], DHT["pin_w"])
    to_m = mcp_to_world(p)
    pad = to_m(MCP["pads"][0], MCP["pads_y"], 2.0)
    return dict(
        signals=start + [(x, y, hz - 8)] + climb(1) + [(lane, y_lane, z_sig)],
        gnd=[(lane, y_lane, z_sig), (lane, y_lane, z_gnd)],
        power=start + [(-x, y, hz - 8)] + climb(-1) + [(-lane, y_lane, z_3v3)],
        to_signals=over(1, z_sig),
        to_gnd=over(1, z_gnd),
        to_power=over(-1, z_3v3),
        dht=[(hx, p["floor"] - 1.0, hz), (3.0, 143.5, hz), (plug_top[0], 141.0, 116.8), (plug_top[0], plug_top[1] + 1.3, s["z_mid"])],
        mcp=[(hx, p["floor"] - 1.0, hz), (-2.5, 143.8, hz), (-3.8, 142.5, 110.0), (pad[0], pad[1] + 2, pad[2])],
    )


def sensor_wire_d(name):
    """The bundle's diameter on each route: 4 wires, 1, or the 3 or 4 going to a board."""
    return AIR["wire"] if name == "signals" else 1.6 if name in ("gnd", "power", "to_signals", "to_gnd", "to_power") else 2.2


def sensor_contents(p):
    """The two boards and their wires: name -> (solid, colour); the DHT's Dupont plugs apart."""
    s, d, m = AIR, DHT, MCP
    to_d, to_m = dht_to_world(p), mcp_to_world(p)
    def dbox(u0, u1, v0, v1, w0, w1):
        a, b = to_d(u0, v0, w0), to_d(u1, v1, w1)
        return zbox(a[0], b[0], a[1], b[1], a[2], b[2])
    def mbox(X0, X1, Y0, Y1, Z0, Z1):
        a, b = to_m(X0, Y0, Z0), to_m(X1, Y1, Z1)
        return zbox(a[0], b[0], a[1], b[1], a[2], b[2])
    hw = d["pcb"][0] / 2
    c = d["cage"]
    out = dict(sensor_dht_pcb=(dbox(-hw, hw, d["v"][0], d["v"][1], d["w0"], d["w0"] + d["pcb"][2]), (20, 20, 20)),
               sensor_dht_cage=(dbox(-c[0], c[0], c[1], c[2], d["w0"] + d["pcb"][2], c[3]), (1, 128, 229)))
    b = d["body"]
    out["sensor_dht_header"] = (dbox(-b[0], b[0], b[1], b[2], b[3], b[4]), (20, 20, 20))
    plugs, pins = None, None
    for i in (-1, 0, 1):
        u = i * d["pin_u"]
        w_ = d["pin_w"]
        pin = dbox(u - 0.32, u + 0.32, d["pin_v"][1], d["pin_v"][0], w_ - 0.32, w_ + 0.32)
        pl = dbox(u - d["plug"][0] / 2 + 0.1, u + d["plug"][0] / 2 - 0.1, b[1] - d["plug"][1], b[1], w_ - d["plug"][0] / 2, w_ + d["plug"][0] / 2)
        pins = pin if pins is None else pins.union(pin)
        plugs = pl if plugs is None else plugs.union(pl)
    out["sensor_dht_pins"] = (pins, (200, 200, 205))
    if MCP_STEP.exists():
        from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
        from OCP.gp import gp_Trsf
        a0, a = to_m(0, 0, 0), None
        t = gp_Trsf()
        t.SetValues(0, 0, -1, a0[0], 1, 0, 0, a0[1], 0, -1, 0, a0[2])
        shape = cq.importers.importStep(str(MCP_STEP))
        ss = sorted(shape.solids().vals(), key=lambda v: -v.Volume())
        bake = lambda v: cq.Workplane("XY").add(cq.Shape.cast(BRepBuilderAPI_Transform(v.wrapped, t, True).Shape()))   # noqa: E731
        out["sensor_mcp_pcb"] = (bake(ss[0]), (10, 70, 200))
        rest = None
        for v in ss[1:]:
            w = bake(v)
            rest = w if rest is None else rest.union(w)
        out["sensor_mcp_parts"] = (rest, (40, 40, 44))
    else:
        out["sensor_mcp_pcb"] = (mbox(-m["pcb"][0] / 2, m["pcb"][0] / 2, -m["pcb"][1] / 2, m["pcb"][1] / 2, 0, m["pcb"][2]), (10, 70, 200))
    paths = sensor_wire_paths(p)
    wires = None
    for name, pts in paths.items():
        w = tube(pts, sensor_wire_d(name))
        wires = w if wires is None else wires.union(w)
    return out, plugs, wires


def in_frame(pts, p):
    """Which points (x, y, z) the camera's frame sees (the equidistant fisheye the build assumes)."""
    q = np.asarray(pts, float) - np.array([0.0, p["lens"], p["cam_z"]])
    down = -q[:, 1]
    r = np.hypot(q[:, 0], q[:, 2])
    th = np.arctan2(r, down)
    k = F * th / np.maximum(r, 1e-9)
    return (down > 0) & (np.abs(q[:, 0] * k) <= SENSOR_HALF[1]) & (np.abs(q[:, 2] * k) <= SENSOR_HALF[0])


def led_rays_blocked(p, lo, hi):
    """Of the rays from every LED that faces the card to a grid on the card, how many pass through the box lo..hi."""
    e = LED
    g = led_geometry(p)
    y = p["floor"] - e["thick"]
    leds = [(sx * g["mid"], y, g["z"][1] - 0.7 * e["pitch"] - i * e["pitch"]) for sx in (-1, 1) for i in range(15)]
    xs, zs = np.meshgrid(np.linspace(-CARD[0], CARD[0], 25), np.linspace(-CARD[1], CARD[1], 35))
    card = np.stack([xs.ravel(), np.zeros(xs.size), zs.ravel()], 1)
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    bad = total = 0
    for a in np.array(leds):
        d = card - a
        with np.errstate(divide="ignore", invalid="ignore"):
            t0, t1 = (lo - a) / d, (hi - a) / d
        tmin = np.nanmax(np.minimum(t0, t1), axis=1)
        tmax = np.nanmin(np.maximum(t0, t1), axis=1)
        bad += int(((tmax >= np.maximum(tmin, 0)) & (tmin <= 1)).sum())
        total += len(card)
    return bad, total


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
        # what sits in or on the drawer's mounts, for its print ramps to keep off
        tabs = esp32_clamps(p)
        keep = [v[0] for v in contents(p).values()] + [v[0] for v in radio_contents(p)[0].values()]
        keep += [radio_contents(p)[1], dupont_plugs(p), camera_cover(p, ribs=False).translate((0, CAM_MOUNT["squeeze"], 0)),
                 tabs[0].union(tabs[1]).union(tabs[2]).union(tabs[3]), led_clamps(p)[0], radio_clamp(p).translate((0, RADIO["bar"][3], 0))]
        parts["drawer"] = drawer(p, keep)
        parts["drawer_pull_tab"] = drawer_pull_tab(p)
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
        parts["drawer_radio_clamp"] = radio_clamp(p)
        inside = contents(p)
        radio, radio_plugs = radio_contents(p)
        inside.update(radio)
        parts["drawer_sensor_fin"] = sensor_fin(p)
        air, air_plugs, air_wires = sensor_contents(p)
        boards = dict(air)
        inside.update(air)
        fixed = antenna_parts(p)
        solid = lambda w: w.val() if len(w.vals()) == 1 else cq.Compound.makeCompound(w.vals())   # noqa: E731
        held = [inside[k][0] for k in inside if k != "ribbon"]
        # (the camera's cover without its crush ribs, lifted by the squeeze it's meant to put on the camera)
        mounts = (parts["drawer"].union(camera_cover(p, ribs=False).translate((0, CAM_MOUNT["squeeze"], 0))).union(parts["drawer_esp32_clamps"])
                  .union(parts["drawer_led_clamps"]).union(parts["drawer_radio_clamp"].translate((0, RADIO["bar"][3], 0))).union(parts["drawer_sensor_fin"]))
        clash = sum(solid(mounts).intersect(solid(h)).Volume() for h in held)
        p["checks"]["camera and ESP32 sit in their mounts without overlapping them"] = clash < 0.5
        # the LED strips' Dupont plugs, one on every header pin, pointing up: clear of the drawer, its mounts and the cap
        plugs = dupont_plugs(p).union(radio_plugs).union(air_plugs)
        plug_clash = sum(solid(plugs).intersect(solid(w)).Volume() for w in (mounts, body))
        p["checks"]["a Dupont plug fits on every pin"] = plug_clash < 0.5
        inside["dupont_plugs"] = (plugs, (60, 60, 66))
        inside["sensor_wires"] = (air_wires, (70, 110, 70))
        # the antenna and its bulkhead are the cap's: clear of the cap (but where they're meant to sit), of the drawer
        # and of everything on it; the pigtail runs from the bulkhead to the radio, clear of the rest
        held_fixed = [fixed[k][0] for k in fixed if k != "cable"]
        ant_clash = sum(solid(body).intersect(solid(fixed[k][0])).Volume() for k in fixed if k not in ("cable", "oring"))   # the O-ring is squeezed
        p["checks"]["the bulkhead and the whip sit in the boss"] = ant_clash < 0.5
        cable_clash = sum(solid(fixed["cable"][0]).intersect(solid(w)).Volume() for w in (body, mounts, plugs))
        cable_clash += sum(solid(fixed["cable"][0]).intersect(solid(inside[k][0])).Volume() for k in inside if not k.startswith(("radio_ufl", "led")))
        p["checks"]["the pigtail clears everything"] = cable_clash < 0.5
        # and the drawer slides out with all of it on, plugs included
        moving = [parts["drawer"].union(parts["drawer_camera_cover"]).union(parts["drawer_esp32_clamps"]).union(parts["drawer_led_clamps"])
                  .union(parts["drawer_radio_clamp"]).union(parts["drawer_pull_tab"]).union(parts["drawer_sensor_fin"])] + [v[0] for v in inside.values()] + [air_wires]
        worst = 0.0
        still = [body] + held_fixed                               # the pigtail is unplugged from the radio first
        for dz in (0, 20, 60, 100, 150, 200, 300):
            worst = max(worst, sum(solid(f).intersect(solid(m.translate((0, 0, dz)))).Volume() for m in moving for f in still))
        p["checks"]["drawer slides out with everything on it, a plug on every pin"] = worst < 1.0
        # the air sensors: nothing they hang from or wear touches the cap or the LEDs' work
        fin = parts["drawer_sensor_fin"]
        hung = [fin] + [v[0] for v in boards.values()] + [air_plugs]
        strip = inside["ledstrip"][0].union(inside["ledbend"][0])
        run = None                                                # the wires, less the last leg of each into its plug
        for k_, pts_ in sensor_wire_paths(p).items():
            if not k_.startswith("to_"):
                w_ = tube(pts_, sensor_wire_d(k_))
                run = w_ if run is None else run.union(w_)
        p["checks"]["the sensors' wires clear the mounts, the LED strips and the cap"] = (sum(solid(air_wires).intersect(solid(w)).Volume() for w in (mounts, body, strip))
                                                                                          + solid(run).intersect(solid(plugs)).Volume()) < 2.0
        verts = np.array([(q.x, q.y, q.z) for h in hung for q in (h.val() if len(h.vals()) == 1 else cq.Compound.makeCompound(h.vals())).tessellate(0.2, 0.5)[0]])
        p["checks"]["the sensors stay out of the camera's frame"] = not in_frame(verts, p).any()
        led_bad, led_rays = led_rays_blocked(p, verts.min(0), verts.max(0))
        p["checks"]["the sensors stay out of the LEDs' way to the card"] = led_bad / led_rays < 0.001
        p["checks"]["the sensors are past the card's end"] = bool(verts[:, 2].min() >= CARD[1])
        p["sensors"] = dict(AIR, dht=DHT, mcp=MCP, y_range=[round(float(verts[:, 1].min()), 2), round(float(verts[:, 1].max()), 2)],
                            z_range=[round(float(verts[:, 2].min()), 2), round(float(verts[:, 2].max()), 2)],
                            x_range=[round(float(verts[:, 0].min()), 2), round(float(verts[:, 0].max()), 2)],
                            from_esp32_middle=round(AIR["z_mid"] - esp32_frame(p)[1], 1), led_rays_blocked=[led_bad, led_rays],
                            wire_lengths={k: round(sum(math.dist(a, b) for a, b in zip(v, v[1:])), 1) for k, v in sensor_wire_paths(p).items()})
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
        y_r, z_r = radio_frame(p)
        y_top, y_s, y_base = antenna_frame(p)
        _, bow, straight = cable_path(p)
        p["radio"] = dict(RADIO, pcb_y=round(y_r, 2), z=[round(z_r, 2), round(z_r + RADIO["pcb"][0], 2)], bar_y=round(radio_bar_y(p), 2),
                          plug_top=round(y_r + RADIO["pcb"][2] + RADIO["header"]["body"] + RADIO["plug"][1], 2),
                          model="vendor/SX1262LoRaNode.STEP" if RADIO_STEP.exists() else "boxes (vendor/SX1262LoRaNode.STEP missing)")
        p["antenna"] = dict(ANTENNA, sma=SMA, boss_top=round(y_top, 2), shoulder=round(y_s, 2), whip_base=round(y_base, 2),
                            whip_top=round(y_base + WHIP[-1][0], 2), to_eye=round(ANTENNA["at"], 1),
                            thread_left_for_whip=round(y_s + SMA["thread"][1] - (y_top + ANTENNA["seat"] + SMA["washer"][1] + SMA["nut"][1]), 2),
                            pigtail=dict(length=SMA["cable_len"], straight=round(straight, 1), bow=round(bow, 1),
                                         slide_with_it_on=round(pigtail_slide(p), 1),
                                         ufl_past_the_hood_at=round(p["length"] / 2 - (radio_frame(p)[1] + RADIO["ipex"][0]), 1)))
        p["checks"]["the whip is a quarter wavelength from the eye"] = ANTENNA["at"] - EYE["base"] / 2 >= 0 and ANTENNA["at"] >= 82.0
        p["checks"]["the pigtail reaches"] = straight + 8 <= SMA["cable_len"]
        pig = p["antenna"]["pigtail"]
        p["checks"]["the drawer slides out far enough to unplug the pigtail"] = pig["slide_with_it_on"] >= pig["ufl_past_the_hood_at"] + 5
    if "drawer_esp32_clamps" in parts:
        one = esp32_clamps(p)[0]
        cq.exporters.export(one, str(out / "esp32_clamp.step"))
        cq.exporters.export(one, str(out / "esp32_clamp.stl"), tolerance=0.05, angularTolerance=0.2)
        one = led_clamps(p)[0]
        cq.exporters.export(one, str(out / "led_clamp.step"))
        cq.exporters.export(one, str(out / "led_clamp.stl"), tolerance=0.05, angularTolerance=0.2)
        one = radio_clamp(p)
        cq.exporters.export(one, str(out / "radio_clamp.step"))
        cq.exporters.export(one, str(out / "radio_clamp.stl"), tolerance=0.05, angularTolerance=0.2)
        one = parts["drawer_sensor_fin"]
        cq.exporters.export(one, str(out / "sensor_fin.step"))
        cq.exporters.export(one, str(out / "sensor_fin.stl"), tolerance=0.05, angularTolerance=0.2)
        one = parts["drawer_pull_tab"]
        cq.exporters.export(one, str(out / "pull_tab.step"))
        cq.exporters.export(one, str(out / "pull_tab.stl"), tolerance=0.05, angularTolerance=0.2)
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
        if len(m.faces) > 20_000:                             # the radio's printing: glyphs of tiny facets
            m = m.simplify_quadric_decimation(face_count=12_000)
        m.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(baseColorFactor=[*rgb, 255]))
        node = f"content_{name}|{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
        scene.add_geometry(m, node_name=node, geom_name=node)
    for name, (shape, rgb) in (fixed.items() if p["floor_rise"] > 0.01 else ()):   # the cap's: antenna, bulkhead, pigtail
        v, f = shape.val().tessellate(0.05, 0.2) if len(shape.vals()) == 1 else cq.Compound.makeCompound(shape.vals()).tessellate(0.05, 0.2)
        m = trimesh.Trimesh(np.array([(q.x, q.y, q.z) for q in v]), np.array(f), process=True)
        m.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(baseColorFactor=[*rgb, 255]))
        node = f"fixed_{name}|{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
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
