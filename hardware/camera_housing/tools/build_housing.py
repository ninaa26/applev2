"""Camera housing for the Alpha Scents delta trap: a closed cap on the trap's apex that makes the trap one taller
triangle (or, with --apex-angle, a smaller cap of its own slope).

    ~/boat-sim/cad/.venv/bin/python -I tools/build_housing.py [--apex-angle 83.1] [--lens 124] [--sheet 2]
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
TOOTH = 0.35                   # how far each tooth bites past the sheet's face (the F370 in ABS: stiff, and its slots come small)
FLARE = 2.4                    # the lead-in at the inner leg's end, away from the sheet
BOLT = 3.6                     # (sized for the F370 in ABS) M3 clearance holes through both legs (and the sheet, drilled to match)
BOLT_PITCH = 50.0              # along the trap
# the hanger: the trap hangs from it, so a solid eye on the ridge and a solid spine under the ridge to spread the pull
SPINE = 12.0                   # the apex filled solid this far down, the full length
EYE = dict(base=71.0, top=24.0, height=22.0, thick=8.0, hole=10.0)
# drip edges: run-off from the walls would run down over the clips' bolt heads and seep in. A lip along each side,
# just above the clips, angled down so water runs to its tip and drips off; drops fall straight down and meet the
# steep wall again about 1.8x the lip's reach further down the slope, so it has to reach out far enough to land them
# below the bolts (18 mm down the panel, with a washer)
DRIP = dict(up=2.0, root=4.0, length=16.0, droop=15.0, kick=2.0)   # mm above the panel's edge, root width, reach, degrees, tip   # fin along the ridge: base and top length, height above the apex, thickness, hole
CLEAR = 2.0                    # the sightline past the clips' inner legs
LOOP = 1.0                     # the floor's underside above the panels' edges
HOLE_MIN = 14.0                # lens Ø3.6 + the 120° view through the 2 mm floor, with room to spare
MARGIN = 20.0                  # the view past the card's long edges, each side (crop it later in software)
CAM = 4.1                      # the camera module's base, floor to back
# the hatch: the raised floor is a drawer that slides out of the cap's +z end, through a frame 14 mm in from the end
# (the walls and ridge carry on past it as a hood), its end plate pressing a gasket cord against the frame
HATCH = dict(frame=3.0, top_bar=11.0, hood=11.0, plate=4.0, slide=0.4, groove=(2.0, 1.2),
             boss=4.5, insert=4.1, screw=3.4, boss_len=8.0, handle=(32.0, 8.0, 10.0, 3.0, 0.8), pass_room=1.0, band_room=0.6, rim=1.0,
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
# The mounts on the drawer. The camera (OV5640 module, measured: base 8.7 x 8.7 x 4.1, a Ø4.5 lens centred on it standing
# `lens_out` proud, 4.7 overall, its ribbon leaving one side in the plane of its back) sits lens down with its base on the
# floor's top. Since 2026-12-09 the mount alone holds and places it: a sleeve with four walls that the module pops
# into from above (crush ribs on all four bite `rib` into it), a `lip` round its bottom that the base sits on, with a
# `lip_open` square opening for the lens, and a wing each side that takes an M2 screw into a boss on the floor. The
# walls and wings stop `back_gap` short of the module's back, so a heatsink of any size sits flat on it; the wall on
# the ribbon's side is `ribbon_drop` lower, for the ribbon. The floor has a rectangular hole the mount's bottom hangs in.
CAM_MOUNT = dict(module=8.7, height=4.1, lens_d=4.5, lens_out=0.6, fit=0.20, wall=1.2, back_gap=0.2, rib=0.15, rib_w=1.0,
                 lip=0.8, lip_open=6.0, ribbon_drop=0.8, hole_room=0.3, hole_ribbon=1.0, glass=1.8, cone=62.0,
                 screw_x=9.6, lobe=3.0, ear=2.0, boss=2.8, pilot=1.6, screw=2.4, skin=0.6)
# The ESP32 (Freenove ESP32-S3 WROOM CAM) lies upside down: components down, its header pins pointing up into the cap,
# so every pin is free for a Dupont plug (the LED strips' wires) and nothing goes through the drawer's floor. It rests
# on two ledges under its long edges (notched for the pins' stubs), with its components in a shallow pocket in the
# floor; side stops along its edges and four posts past its corners keep it from sliding, and a clamp tab on each
# post, M2-screwed, holds a corner down. With a plug on every pin the drawer still slides out (the outer rows clear the
# hatch's frame). The camera socket now faces down, toward the camera: the ribbon runs low, in a groove under the
# board's module. The USB-C ports face the drawer's far end (the radio) and sit below the floor's top, so in the trap it
# is powered on its 5V and GND header pins (from the power bank, below) and updated over the air; on the bench, unscrew
# the four tabs and lift it out. Board numbers from Freenove's STEP (hardware/trap_camera, on the trap-camera branch).
BOARD = dict(pcb=(51.26, 1.54, 28.2), pins_down=14.21, spacer=(4.05, 1.51), row=12.7, pin=0.64, last_pin=24.13,
             module=(-31.51, -5.99, 18.04, 3.12), usb=(18.39, 25.71, 3.26), usb_z=(-10.1, -1.16, 1.2, 10.14),
             socket=(-0.75, 5.75, 16.1, 2.25), stub=0.52, lowest=3.26)
ESP_MOUNT = dict(at=48.0, dir=-1, lift=2.3, pocket=(10.6, 0.15), ledge=(10.6, 14.3), notch=(12.2, 13.2), stop=(14.3, 15.4),
                 post=(11.0, 15.4), post_len=5.0, post_gap=0.4, finger=(9.6, 11.3), finger_over=1.0,
                 groove=(3.9, 0.5), keel=(5.2, 1.0), plug=(2.54, 14.0), wire=2.0, tab=2.0, pilot=1.6, screw=2.4, pilot_floor=0.8)
# (dir: which way along the trap from the camera the ESP32 lies: -1, the drawer's far end, by the LED strips' upturned
# ends, so their wires to its pins are short; the camera's ribbon leaves toward it. at: its middle, 48 mm from the
# camera, close enough that the radio fits between it and the LED strips' ends)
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
# Since 2026-12-09 the strips are 12 mm wide (`width` below overrides led_strip.json's 9.5; the thickness is still that
# strip's, so measure the new one) and they are laid in, not slid in: each lies in an open channel, a plain wall either
# side `arm` deep, and its own adhesive holds it to the floor's underside. Under the power bank's well (WELL below) the
# floor steps down, so the channels and the strips step down with it, at 45 deg, just before the well. Only the inner
# wall is kept: the printed cap's corner gussets leave room under the floor out to 19.2 mm from the middle, so the strip's
# outer edge is free, and its inner edge is 6.4 mm out (from 7.2), still 0.8 mm outside the camera's view at its face.
LED = dict(width=12.0, thick=STRIP["apex"], dome=12.0, edge=STRIP["edge"], pitch=STRIP["pitch"],
           inner=6.4, clear=0.2, wall=1.0, arm=2.0, lead=5.0, leg_room=0.5, count=16,
           open_cam=20.0, nose=3.4, loop_room=0.6, flat=10.85, curb=(0.8, 0.5), top_len=12.5, clamp=2.5,
           clamp_out=18.6, preload=0.3, insert=4.0, insert_depth=6.0, screw=3.4, head=(12.0, 5.0))
ESP32 = (57.2, 28.2, 17.5)     # Freenove ESP32-S3 WROOM CAM: antenna to USB, across, pin tips to the module's top
# The power bank (hardware: Studio part miady-5000-mah-power-bank; 5000 mAh, USB-A out, micro USB in; the listings give
# 4 x 1.1 x 1.1 in, so measure yours): it lies on the drawer's floor at the hatch end, long side along the trap, its
# ports (both on one end) toward the camera and the ESP32, and feeds the ESP32's 5V and GND pins through a short USB-A
# to Dupont lead. To swap it, unplug the pigtail and pull the drawer out (the bank has to clear the hood). It sits in a
# cradle: a rail along each side (`rail`: height, thickness, the gap to the bank), lead-in chamfers on the rails' ends
# and tops, and two low corner stops at its port end (`stop`: inset from the middle so the USB-A plug fits between them,
# length) and the end plate at the other; a hook-and-loop strap (`strap`: width, thickness) over its middle holds it
# down. The strap loops round a bridge (a staple) on each side, where the rail is left out: from inside, down the
# bank's side, out under the bridge, up and over it and back down inside, and on up the bank's side, closing on itself
# (so two layers lie between the bank and the bridge). Under the floor are the LED strips and the cap's rails, so
# nothing can go through it. Its size sets the cap (`fit` below): the cap is as tall and wide as it needs, with ROOM all round, so the bank
# and its strap pass the hatch.
BANK = dict(size=(102.0, 28.0, 28.0), chamfer=3.0, rail=(8.0, 2.0, 0.6), lead=1.5, stop=(8.5, 2.0, 2.5), end_gap=0.6,
            strap=(12.0, 1.5), strap_at=0.5, staple=(2.5, 2.0, 4.0, 0.4), port_y=(10.0, 20.0), plug=(16.0, 8.0, 12.0))
# (chamfer: the bank's top long edges, as the model has them; stop: inset from the middle, length along the trap, and
# height: no more than 2.5 mm, since the drawer prints standing on its end plate and the stop's face against the bank
# hangs over the floor; end_gap: to the stops and to the end plate; strap_at: where along the bank the strap goes,
# as a fraction from its port end; staple: on each side a bridge the strap loops round (beam thickness across, legs
# along the trap, the window under the beam, its clearance); port_y: the ports' heights above the floor, USB-A then
# micro USB; plug: the USB-A plug's body, across, high, long)
# What the cap is sized for. From 2026-12-08 to 12-09 it was sized for the bank (13 mm taller, 6 mm wider: commit 358301a);
# it is back to the ESP32 alone because that cap is the one printed, and the bank drops into a well in the drawer's floor
# instead (WELL), low enough that it and its strap pass the hatch's frame.
FIT = ESP32
# The well: the floor under the bank `depth` lower than the rest, `wall` thick.
# Its underside slopes up to the floor at 45 deg toward the camera, keeping it out of the camera's view. At 6 mm the
# bank's USB-A plug, whose middle is 10 mm up the bank, sits on the floor in front of the well.
WELL = dict(depth=6.0, wall=1.6, front_room=1.0)
# (Its inside is the bank's rails, so it is 18.2 mm from the middle outside: under the floor the printed cap leaves
# 19.2. The strap's bridges stand on the floor beside it.)
# The radio's mount came off the drawer on 2026-12-09 to make room for the bank (RADIO_ON); its numbers stay below.
RADIO_ON = False
# What powers it: "bank" (the power bank above) or, with --power holder, two 18650 cells in a 2 x 18650 holder
# (75 x 40 x 20 mm, Nina's measured on 2026-12-09; its STEP says 76 x 41 x 19) through an HW-155 LM2596 buck set to 5 V. Same cap, same rails; only the
# drawer changes. The holder can't lie flat (41 wide: its top corners would hit the hatch's frame), so it stands on
# its side, open face to one side, in the bank's cradle (rails, corner stops, the strap round its middle, which also
# keeps the cells in) in a well `depth` deep, low enough that the strap over its top passes the frame. Its wires leave
# from the terminals on the end toward the camera (`terminal_y`: their heights up the holder, as it stands). The
# buck has no room at the far end (33 mm between the LED strips' ends and the ESP32), so it rides on four standoffs
# between the camera and the well, over the camera's cover, its input end toward the holder and its output toward
# the ESP32.
# The holder stands on its side (open face toward -x; the cells change by lifting it out), which keeps the well small:
# at 19 wide it passes the hatch standing up to 29 mm over the floor, so it sits in a well only `depth` deep, as wide
# as the LED strips that run under it (`half_min`). Tall side walls (`walls`: up to that height over the floor's top,
# `gap` to the holder) hold it and keep the cells in; no strap. Two low corner stops in front (`stop`), the end plate
# behind. `gap`, `end_gap`: room each side and at each end (holders sold as 76 x 41 x 19 are often 20 thick or 77
# long, and printed walls come out a little fat), `lead`: the walls' inner top edges chamfered so it drops in. Its wires leave the eyelets on the camera end (`terminal`: their heights up the holder as it stands, and
# how far out from its middle) into the gap in front of it. (From 2026-12-09 it lay flat, in a 24.4 mm well whose
# walls had to lean in to pass the gussets.) `hatch_slope`: the hatch's half-width at the floor's underside and how
# fast it widens downward, measured from the cap, less `margin`: nothing under the floor goes past it.
POWER = "bank"
RAMPS = True                   # print ramps under the mounts (off for the holder's drawer: its pegs go straight down)
HOLDER = dict(size=(75.0, 20.0, 40.0), chamfer=1.0, depth=14.0, gap=1.0, end_gap=1.5, lead=1.5, terminal=(20.5, 20.0), eyelets=(10.0, 30.0), wires=(6.0, 6.0, 3.0),
              stop=(7.0, 2.0, 4.0), walls=22.0, half_min=16.6, hatch_slope=(19.2, 0.645), margin=0.6)
# The perfboard (the LED and sensor wiring; 31 x 41, cut down to `board`): flat at the far end, where the radio
# was, between the LED clamp's thumbscrew and the ESP32's clamps, long side along the trap, in a seat: a rectangular
# ring under its edges (`post`: the ring's width, its height; open in the middle for the solder joints), foam tape
# (`tape`) on it, and a rim round the outside (`seat`: thickness, height past the board's underside, room). What's on it has to pass the hatch with the drawer: parts up to
# `low` above the floor across its whole width, and up to `high` within the middle `mid` (a header with plugs on).
PERF = dict(board=(34.0, 31.0, 1.6), z=(-115.0, -81.0), post=(2.5, 2.5), tape=0.8, low=10.3, high=21.0, mid=27.0,
            seat=(1.2, 1.0, 0.2))
# The buck, from its STEP (vendor/LM2596 CC CV Regulator.step): a 48.5 x 23 mm board 1.2 thick (its underside 0.6
# below the model's origin), parts to 11.77 above the origin, the trimpots' pins and solder 1.63 below it. Its four
# corner holes are the IN+, IN-, OUT+ and OUT- pads, so nothing screws through them: it sits on a solid rectangular
# riser (from the camera cover's far side to the board's far end; its camera end overhangs the cover), stuck down with
# foam tape (`tape` thick), in a seat: a rim `seat` (thickness, height past the board's underside) round its far end and
# sides. `envelope`: the room kept for it across (the trimpots overhang the board's edge on some boards);
# `screw_room`: over the camera cover's screw heads; `room`: to the well's front and round the board in its seat.
# (`posts`: the four posts it stood on before the riser, unused.)
BUCK = dict(pcb=(48.5, 23.0, 1.2), under=1.03, top=12.37, envelope=26.0, tape=0.8, screw_room=2.0, room=0.2, seat=(1.2, 1.0),
            posts=((6.5, 11.3, 19.0, 20.6), (-11.3, -6.5, 19.0, 20.6), (6.4, 11.3, -16.0, -13.0), (-7.5, -6.4, -16.0, -13.0)),
            pins=((-10.6, -7.6), (-10.0, 18.3)))
# (pins: the trimpots' pins and solder under the board, across from the middle and along from it, with 0.5 mm to spare;
# the board's input end, IN+ and IN-, is toward the holder, so its output end faces the ESP32. Solder the wires onto
# the pads from above.)
HOLDER_STEP = Path(__file__).resolve().parents[1] / "vendor" / "BATTERY HOLDER x2 18650.stp"
BUCK_STEP = Path(__file__).resolve().parents[1] / "vendor" / "LM2596 CC CV Regulator.step"


def use_holder():
    """Switch the drawer to the 18650 holder and the buck (the cradle and well code is the bank's, re-sized)."""
    global POWER
    POWER = "holder"
    global RAMPS
    RAMPS = False
    LED["slot_extra"] = 1.0                                   # the LED rails 1 mm wider than the strips (2026-12-09)
    CAM_MOUNT["boss_h"] = 1.6                                 # 1.6 + the floor's 1.4 under the pilot: 3 mm of M2 thread
    h = HOLDER
    BANK.update(size=h["size"], chamfer=h["chamfer"], port_y=(h["terminal"][0],) * 2, plug=h["wires"], stop=h["stop"],
                rail=(0.0, 0.0, h["gap"]), end_gap=h["end_gap"])
    WELL["depth"] = h["depth"]
    WELL["half_min"] = h["half_min"]


def hatch_room(p):
    """In holder mode, a prism (along z) of the room the hatch leaves under the floor, less HOLDER's margin: the well
    is cut down to it."""
    x0, k = HOLDER["hatch_slope"]
    m, top = HOLDER["margin"], p["floor"]
    ys = [top - d for d in (0, 5, 10, 20, 30, 45)]
    pts = [((x0 - m) + k * (top - 0.2 - y), y) for y in ys]
    right = list(reversed(pts))                               # from the bottom up to the floor's underside
    prof = [(-right[0][0], right[0][1])] + right + [(60, top + 0.01), (60, top + 40), (-60, top + 40), (-60, top + 0.01)]
    prof += [(-x, y) for x, y in reversed(right)][:-1]
    return cq.Workplane("XY").polyline(prof).close().extrude(600).translate((0, 0, -300))
# The 900 MHz radio (docs/radio-range.md): a Waveshare Core1262-HF (SX1262), its numbers from Waveshare's STEP
# (vendor/SX1262LoRaNode.STEP, not in git: a 22 x 19 x 1.6 mm blue board, a shield can 13 x 20.6 to 3.27 mm and its
# printing 0.1 proud, which the bar rests on, an IPEX
# socket in one corner, 2 x 8 holes at 2.54 mm in rows 15.24 apart, with castellations outside them). It lies flat on
# the drawer's floor at the far end, between the LED strips' upturned ends and the ESP32 (the power bank has the hatch
# end), long side along the trap, IPEX toward the hatch, with a 2 x 8 header soldered in from the top (2.5 mm plastic on the board, 6 mm pins up, 1.4 mm
# stubs below) so the jumpers to the ESP32 plug on from above, like the ESP32's. It stands on a pedestal between the
# stubs, located by side and end stops, and a bar along the middle of its shield, M2-screwed to a boss past each end,
# holds it down. Module frame (mx along, my across, mz up) -> here (z, x, y).
RADIO = dict(at=-97.8, pcb=(22.0, 19.0, 1.6), rows=7.62, first=2.11, n=8, ipex=(19.25, -3.5), shield_top=3.37,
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
# by more than a quarter wavelength (82 mm). The radio is at the far end now, so the whip's own 10 cm pigtail is
# swapped for a 30 cm one (u.FL to SMA female bulkhead, 1.13 mm cable): it runs up from the radio to under the ridge,
# back over the far end in a flat hairpin (the slack), along it, and up into the bulkhead. Pulling the drawer
# brings the radio toward the hatch, so the cable only slackens, and the u.FL comes out past the hood long before the
# cable is taut: unplug it there, then take the drawer out.
ANTENNA = dict(at=93.0, boss=16.0, rise=3.0, plate=2.0, hole=6.8, bore=10.5, csk=9.2, oring=(6.0, 1.5), seat=0.6)
# (csk: the countersink's diameter at the top; oring: inside diameter, cross-section (6 x 1.5 mm, stretched onto the
# 6.35 mm thread); seat: the washer's underside above the boss's top, so the washer squeezes the O-ring 0.25 mm and
# the countersink about 0.2)
SMA = dict(thread=(6.35, 8.7), nut=(8.0, 2.0), washer=(9.5, 0.5), hex=(8.0, 3.3), body=(6.4, 3.0), crimp=(4.6, 6.0),
           shrink=(3.6, 11.0), cable=1.13, cable_len=281.0, engage=0.3, run_y=190.0, hairpin=(4.0, 8.0))
# (each: diameter (or across flats), length; cable_len: the bare cable between the bulkhead's heat-shrink and the u.FL,
# 300 mm overall less the heat-shrink and the u.FL; run_y: the run under the ridge; hairpin: its two legs either side
# of the middle, and how far beyond the u.FL toward the far end the slack goes before it turns back, at least)
WHIP = [(0.0, 13.0), (11.0, 13.0), (11.0, 10.35), (19.6, 10.35), (19.6, 9.87), (34.4, 9.4), (50.3, 5.5), (51.4, 4.0),
        (154.0, 4.0), (154.0, 5.2), (166.8, 5.2), (170.0, 0.0)]   # (height from its base, diameter): knurl, boot, whip, tip


def solve(lens, apex_angle, sheet, fit=FIT, room=ROOM, cam_z=0.0, margin=MARGIN):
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
    # the eye is symmetrical: a round top and a round hole on one centre, the fin's sides leaving the round at 45 deg, so
    # standing on the far end to print nothing overhangs past 45 deg. The hole's top bridges (7 mm)
    y_e = apex + e["height"] - r_top
    off = r_top / math.sqrt(2)                              # where the sides meet the round
    half_base = off + (y_e + off - root)                    # 45 deg down to the root
    p["hanger"]["base"] = round(2 * half_base, 1)
    fin = (cq.Workplane("YZ").moveTo(root, -half_base).lineTo(y_e + off, -off).threePointArc((y_e + r_top, 0), (y_e + off, off))
           .lineTo(root, half_base).close().extrude(e["thick"] / 2, both=True))
    fin = fin.cut(cq.Workplane("YZ").center(y_e, 0).circle(e["hole"] / 2).extrude(e["thick"], both=True))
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
    x_top = 19.05   # just clear of the old 9.5 mm LED channel's outer arm: frozen, since that cap is printed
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
    if not RAMPS:
        return features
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
    groove, bosses, cam_pilots = camera_mount(p)
    esp_add, esp_cut, esp_pilots = esp32_mount(p)
    led_add, led_cutouts, led_pilots = led_channels(p)
    radio_add, radio_pilots = radio_mount(p) if RADIO_ON else (None, None)
    bank_add = bank_cradle(p)
    well, well_cut = bank_well(p, z1)
    tray = tray.cut(well_cut).union(well)
    tray = (tray.cut(camera_hole(p)).cut(groove).cut(esp_cut).cut(led_cutouts).union(bosses).union(esp_add).union(led_add)
            .union(bank_add))
    if RADIO_ON:
        tray = tray.union(radio_add)
    buck_add, buck_pilots = buck_mount(p) if POWER == "holder" else (None, None)
    if buck_add is not None:
        tray = tray.union(buck_add)
    top, zn = floor + WALL, led_geometry(p)["z_nose"]
    led_top = led_add.intersect(cq.Workplane("XY").box(400, 50, 300).translate((0, top + 25 - 0.01, zn + 1.01 + 150)))   # not the noses
    standing = bosses.union(esp_add).union(led_top)
    if buck_add is not None:
        standing = standing.union(buck_add)
    ramps = print_ramps(standing.union(radio_add) if RADIO_ON else standing, top, h["step"])
    # the bank's: down to the well's floor inside the well, and to the floor beside it
    wh = well_frame(p)[0]
    bank_ramps = print_ramps(bank_add, bank_frame(p)[0], h["step"])
    ramps = ramps.union(bank_ramps.intersect(zbox(-wh, wh, 0, 400, -300, 300).union(zbox(-200, 200, top - 0.01, 400, -300, 300))))
    for c in clear:
        ramps = ramps.cut(c)
    ramps = ramps.intersect(zbox(-200, 200, top - 50, top + 100, z0 - 1, z1))   # the bank's rails run into the end plate
    tray = tray.union(ramps).cut(esp_cut).cut(groove).cut(led_pilots).cut(esp_pilots).cut(cam_pilots)
    if RADIO_ON:
        tray = tray.cut(radio_pilots)
    if buck_pilots is not None:
        tray = tray.cut(buck_pilots)
    plate = poly(g["plate"]).extrude(h["plate"]).translate((0, 0, z1))
    plate = plate.cut(gasket_groove(g, floor).translate((0, 0, z1)))
    plate = plate.union(poly(g["skirt"]).extrude(h["plate"]).translate((0, 0, z1)))   # under the floor: the skirt
    if floor - WELL["depth"] < g["y_skirt"]:                 # a well deeper than the skirt: close its end below it
        xo = well_frame(p)[0] + WELL["wall"]
        plate = plate.union(zbox(-xo, xo, floor - WELL["depth"], g["y_skirt"] + 0.5, z1 - 0.01, z1 + h["plate"]))
    for bx, by in g["bosses"] + g["corner_screws"]:
        plate = plate.cut(cq.Workplane("XY").center(bx, by).circle(h["screw"] / 2).extrude(h["plate"] + 1).translate((0, 0, z1 - 0.5)))
    plate = plate.cut(pull_tab(g, floor, z1 + h["plate"])[1])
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


def cam_ear_y(p):
    """The camera mount's wings' underside, the bosses' top: flush with the mount's top, or (`boss_h`, the 18650
    drawer) as low as an M2 screw still gets 3 mm of thread, in the boss and the floor under it."""
    c, top = CAM_MOUNT, p["floor"] + WALL
    return top + c["boss_h"] if c.get("boss_h") else top + c["height"] - c["back_gap"] - c["ear"]


def camera_mount(p):
    """The drawer's side of the camera's mount: the hole the mount's bottom hangs in (cut) and the two screw bosses
    its wings sit on (added), and their M2 pilots, to cut after the print ramps. Returns (hole, bosses, pilots)."""
    c, top, z = CAM_MOUNT, p["floor"] + WALL, p["cam_z"]
    y_ear = cam_ear_y(p)                                      # the wings' underside: the bosses' top
    bosses, pilots = None, None
    for sx in (-1, 1):
        b = hole_down(sx * c["screw_x"], y_ear, z, 2 * c["boss"], y_ear - top + 0.01)
        h = hole_down(sx * c["screw_x"], y_ear + 0.01, z, c["pilot"], y_ear - top + WALL - c["skin"])
        bosses = b if bosses is None else bosses.union(b)
        pilots = h if pilots is None else pilots.union(h)
    return camera_hole(p), bosses, pilots


def camera_cover(p, ribs=True):
    """The camera's mount (since 2026-12-09): a sleeve with four walls that the module pops into from above, a lip
    round its bottom that the module's base sits on (the lens through it), and a wing each side with an M2 screw hole
    onto a boss on the floor. The wings and walls stop `back_gap` short of the module's back, so a heatsink of any size
    sits flat on the back. The wall on the ribbon's side is `ribbon_drop` lower, so the ribbon leaves over it."""
    c, top, z = CAM_MOUNT, p["floor"] + WALL, p["cam_z"]
    inner = c["module"] / 2 + c["fit"]
    outer = inner + c["wall"]
    y0 = top - c["lip"]                                       # the lip's bottom, down in the floor's hole
    y1 = top + c["height"] - c["back_gap"]                   # the top, just short of the module's back
    box = lambda dx, dy, dz, x, y, zz: cq.Workplane("XY").box(dx, dy, dz).translate((x, y, zz))   # noqa: E731
    cover = box(2 * outer, y1 - y0, 2 * outer, 0, (y0 + y1) / 2, z).cut(box(2 * inner, y1 - top + 0.01, 2 * inner, 0, (top + y1) / 2 + 0.005, z))
    li = c["lip_open"] / 2
    cover = cover.cut(box(2 * li, c["lip"] + 1, 2 * li, 0, y0 + c["lip"] / 2, z))
    d = ESP_MOUNT["dir"]                                      # the ribbon leaves toward the ESP32, over a lower wall
    drop = c["ribbon_drop"]
    cover = cover.cut(box(2 * inner, drop + 0.01, c["wall"] + 1, 0, y1 - drop / 2 + 0.005, z + d * (inner + (c["wall"] + 1) / 2 - 0.01)))
    y_ear = cam_ear_y(p)
    for sx in (-1, 1):
        et = y1 - y_ear                                      # up to the walls' top, so the mount prints flat upside down
        lobe = (box(c["screw_x"] - outer + 0.5, et, 2 * c["lobe"], sx * (outer - 0.5 + c["screw_x"]) / 2, y_ear + et / 2, z)
                .union(hole_down(sx * c["screw_x"], y_ear + et, z, 2 * c["lobe"], et)))
        cover = cover.union(lobe).cut(hole_down(sx * c["screw_x"], y1 + 1, z, c["screw"], y1 + 2 - y_ear))
    if ribs:                                                  # crush ribs on all four walls
        h = y1 - top - 0.5
        hr = y1 - drop - top - 0.5
        for x, zz, wx, wz, hh in ((-inner + c["rib"], 0, 2 * c["rib"], c["rib_w"], h), (inner - c["rib"], 0, 2 * c["rib"], c["rib_w"], h),
                                  (0, -d * (inner - c["rib"]), c["rib_w"], 2 * c["rib"], h),
                                  (0, d * (inner - c["rib"]), c["rib_w"], 2 * c["rib"], hr)):
            cover = cover.union(box(wx, hh, wz, x, top + 0.5 + hh / 2, z + zz))
    return cover


def camera_hole(p):
    """The hole in the floor under the camera (since 2026-12-09): a rectangle `hole_room` clear of the mount's walls
    all round and `hole_ribbon` longer on the ribbon's side, so the mount alone places the camera. Only the mount's lip
    and the walls' bottom hang down in it; the lip's opening keeps the lens's 120 deg view clear."""
    c, top, z = CAM_MOUNT, p["floor"] + WALL, p["cam_z"]
    half = c["module"] / 2 + c["fit"] + c["wall"] + c["hole_room"]
    d = ESP_MOUNT["dir"]
    za, zb = sorted((z - d * half, z + d * (half + c["hole_ribbon"])))
    return cq.Workplane("XY").box(2 * half, WALL + 2, zb - za).translate((0, top - WALL / 2, (za + zb) / 2))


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
            if RAMPS:
                part = part.union(box(*X(*m["post"]), top, back, *Z(p0, p1)))
            else:                                             # a round peg, straight down, as wide as the square one
                part = part.union(hole_down(sx * sum(m["post"]) / 2, back, zc + sz * (p0 + p1) / 2,
                                            min(m["post"][1] - m["post"][0], m["post_len"]), back - top + 0.01))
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
    """The ribbon's centre line (z, y): out of the camera cover's open side, down into its groove, under the board's module
    and up into the socket, which faces the camera."""
    b, c, m = BOARD, CAM_MOUNT, ESP_MOUNT
    top, z = p["floor"] + WALL, p["cam_z"]
    y0, zc = esp32_frame(p)
    yr = top + c["height"] - 0.3                              # leaving the module's back
    y_low = y0 - b["module"][3] - m["groove"][1] - 0.08       # under the module
    y_sock = y0 - b["socket"][3] / 2                          # the socket's mouth
    d = m["dir"]
    z_mod, z_sock = zc + d * b["module"][0], zc + d * b["socket"][0]
    return [(z + d * 4.3, yr), (z + d * 8, yr), (z_mod - d * 1, y_low), (z_sock - d * 3.5, y_low), (z_sock - d * 0.5, y_sock), (z_sock + d * 2.0, y_sock)]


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
    slot_out = slot_in + e["width"] + 2 * e["clear"] + e.get("slot_extra", 0.0)   # (`slot_extra`: room past the strip)
    x_wall = slot_out + e["wall"]                             # the outer wall's outer face
    assert x_wall <= x_leg(p["floor"]) - e["leg_room"], "the strip doesn't fit inside the clips' inner legs"
    tray_end = -p["length"] / 2 + WALL + HATCH["slide"]
    z_nose = tray_end + e["nose"] + e["thick"] + e["loop_room"]   # the loop's outside clears the drawer's end
    bend = math.pi * (e["nose"] + 0.2)                          # along the PCB's middle
    s_under = e["flat"] + bend                                  # where the strip reaches the floor's underside
    z_end = z_nose + e["count"] * e["pitch"] - s_under
    return dict(x_wall=x_wall, slot=(slot_in, slot_out), mid=slot_in + e["clear"] + e["width"] / 2, z=(z_nose, z_end),
                depth=e["arm"], notch=e["thick"] + 0.5,
                z_nose=z_nose, s_under=s_under, tray_end=tray_end,
                y_back_top=p["floor"] + 2 * e["nose"])


def led_band_top(p):
    """The highest the LED ends and their clamps reach above the floor: the hatch's opening is full width up to here."""
    e = LED
    return p["floor"] + 2 * e["nose"] + e["thick"] + e["clamp"]


def led_walls(p, sx, z0, z1):
    """One strip's open channel from z0 to z1: a plain wall on the slot's inner side, `arm` deep under the floor's
    underside (stepping down with it before the well), left out near the camera."""
    e, g = LED, led_geometry(p)
    si, so = g["slot"]
    band = under_band(p, z0, z1, e["arm"], 0.01)
    X = lambda a, b: (min(sx * a, sx * b), max(sx * a, sx * b))   # noqa: E731
    inner = yz_solid(band, *X(si - e["wall"], si))
    near0, near1 = p["cam_z"] - e["open_cam"], p["cam_z"] + e["open_cam"]
    return inner.cut(zbox(-100, 100, 0, 300, near0, near1))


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
        part = led_walls(p, sx, c0, z1 + 1)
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
    under = yz_solid(under_band(p, zn, z1, t), xm - w / 2, xm + w / 2)   # stepping down before the well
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
    # the boss is symmetrical: a round top, and below it a 45 deg flare toward both ends of the trap, so standing on the
    # far end to print (-z down) its round doesn't overhang past 45 deg. The sides stay flat, straight out of the roof,
    # and the flare stops at the walls' inside, so it adds nothing to the cap's inside. The bore is round; its side
    # toward +z bridges as it prints
    r_b = a["boss"] / 2
    flare = cq.Workplane("XY").add(cq.Solid.makeCone(r_b + y_top - root, r_b, y_top - root, cq.Vector(0, root, z), cq.Vector(0, 1, 0)))
    flare = flare.intersect(cq.Workplane("XY").box(a["boss"], 400, 400).translate((0, root + 200, z)))
    half_w = lambda y: p["corner"] * (p["apex"] - y) / (p["apex"] - p["bottom"]) - WALL / math.sin(math.radians(p["panel_angle"]))   # noqa: E731
    y_in = p["apex"] - SPINE
    inside = cq.Workplane("XY").polyline([(-half_w(y_in), y_in), (half_w(y_in), y_in), (half_w(root - 40), root - 40), (-half_w(root - 40), root - 40)]).close()
    flare = flare.cut(inside.extrude(120).translate((0, 0, z - 60)))
    add = up(r_b, root, y_top).union(flare)
    cut = (up(a["bore"] / 2, p["apex"] - SPINE - 8, y_s)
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
    """The pigtail's centre line, from the u.FL plug's tail to the bulkhead's heat-shrink: out of the plug toward the
    hatch, up and back toward the far end to `run_y` under the ridge, on one side of the middle, round a flat hairpin
    over the far end, then along the other side the whole way to the bulkhead and up into its heat-shrink. How far
    toward the far end the hairpin turns takes up the cable's length. Returns (points, how far beyond the u.FL the
    hairpin turns, the straight distance)."""
    r, s = RADIO, SMA
    y, z0 = radio_frame(p)
    _, y_s, _ = antenna_frame(p)
    a = np.array([r["ipex"][1], y + r["pcb"][2] + r["ufl"][1] - 0.8, z0 + r["ipex"][0] + r["ufl"][0] / 2 + 2.2])
    end = np.array([0.0, y_s - s["hex"][1] - s["body"][1] - s["crimp"][1] - s["shrink"][1], ANTENNA["at"]])
    hx, back_min = s["hairpin"]
    ry, za, ze = s["run_y"], a[2], end[2]

    def pts(back):
        zt = za - back                                       # where the hairpin turns
        turn = [np.array([hx * math.cos(t), ry, zt - hx * math.sin(t)]) for t in np.linspace(math.pi, 2 * math.pi, 9)]
        q = [a, a + [0, 0, 3.0], np.array([a[0], ry - 8.0, za + 6.0]), np.array([-hx, ry, za - 2.0])]
        q += [np.array([-hx, ry, z]) for z in np.linspace(za - 6.0, zt, 6)] + turn
        q += [np.array([hx, ry, z]) for z in np.linspace(zt + 6.0, ze - 6.0, 16)]
        q += [np.array([0.0, ry, ze]), end - [0, 1.5, 0], end]
        return np.vstack(q)

    length = lambda q: float(np.sum(np.linalg.norm(np.diff(q, axis=0), axis=1)))   # noqa: E731
    lo, hi = back_min, 200.0
    assert length(pts(lo)) <= s["cable_len"], "the pigtail is too short for its run"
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


def bank_frame(p):
    """The bank's place: the floor's top (its underside), its port end and its other end along the trap (z), and where
    the strap crosses it."""
    b = BANK
    g_z1 = p["length"] / 2 - HATCH["hood"] - HATCH["plate"]    # the end plate's inner face
    z_back = g_z1 - b["end_gap"]
    z_port = z_back - b["size"][0]
    return p["floor"] + WALL - WELL["depth"], z_port, z_back, z_port + b["strap_at"] * b["size"][0]


def bank_solid(p):
    """The power bank: a box with its top long edges chamfered."""
    b = BANK
    top, z0, z1, _ = bank_frame(p)
    hw, h, c = b["size"][1] / 2, b["size"][2], b["chamfer"]
    prof = [(-hw, top), (hw, top), (hw, top + h - c), (hw - c, top + h), (-(hw - c), top + h), (-hw, top + h - c)]
    return cq.Workplane("XY").polyline(prof).close().extrude(z1 - z0).translate((0, 0, z0))


def bank_staples(p):
    """Where each side's strap bridge is: (x inside, x outside, window top, beam top, z from, z to of the window)."""
    b = BANK
    _, _, _, zs = bank_frame(p)
    top = p["floor"] + WALL                                   # on the floor beside the well
    beam, leg, win, room = b["staple"]
    sw, st = b["strap"]
    x0 = max(b["size"][1] / 2 + 2 * st + room, well_frame(p)[0] + 0.8)
    return x0, x0 + beam, top + win, top + win + beam, zs - sw / 2 - room, zs + sw / 2 + room


def bank_cradle(p):
    """The drawer's side of the bank's mount: the two rails (left out at the strap), the two corner stops at its port
    end and the strap's two bridges. Returns the solid to add."""
    b = BANK
    top, z0, z1, zs = bank_frame(p)
    rh, rt, rg = b["rail"]
    hw = b["size"][1] / 2
    xi, xo = hw + rg, hw + rg + rt
    if POWER == "holder":                                     # two tall side walls from the well's floor, and the corner stops
        add = None
        z_end = p["length"] / 2 - HATCH["hood"] - HATCH["plate"]
        wt = WELL["wall"]
        for sx in (-1, 1):
            q = zbox(*sorted((sx * b["stop"][0], sx * (xi + 0.01))), top - 0.01, top + b["stop"][2], z0 - b["end_gap"] - b["stop"][1], z0 - b["end_gap"])
            q = q.union(zbox(*sorted((sx * xi, sx * (xi + wt))), top - 0.01, p["floor"] + WALL + HOLDER["walls"], z0 - b["end_gap"] - b["stop"][1], z_end + 0.01))
            yt, L = p["floor"] + WALL + HOLDER["walls"], HOLDER["lead"]
            wedge = (cq.Workplane("XY").polyline([(sx * xi, yt - L), (sx * xi, yt + 0.01), (sx * (xi + L), yt + 0.01)]).close()
                     .extrude(400).translate((0, 0, -200)))
            q = q.cut(wedge)
            add = q if add is None else add.union(q)
        return add
    sx0, sx1, y_win, y_beam, zw0, zw1 = bank_staples(p)
    leg = b["staple"][1]
    z_end = p["length"] / 2 - HATCH["hood"] - HATCH["plate"]   # the rails run on into the end plate
    add = None
    for sx in (-1, 1):
        X = lambda a, c, sx=sx: (sx * a, sx * c)   # noqa: E731
        parts = [zbox(*X(xi, xo), top - 0.01, top + rh, z0 - b["stop"][1], zw0 - leg),
                 zbox(*X(xi, xo), top - 0.01, top + rh, zw1 + leg, z_end + 0.01),
                 # the corner stop at the port end, a low lip (it prints as a short ledge), the plug between the two
                 zbox(*X(b["stop"][0], xo), top - 0.01, top + b["stop"][2], z0 - b["end_gap"] - b["stop"][1], z0 - b["end_gap"]),
                 # the bridge, on the floor beside the well: two legs and the beam over the window; the rails reach it
                 zbox(*X(xi, sx1), p["floor"] + WALL - 0.01, y_beam, zw0 - leg, zw0),
                 zbox(*X(xi, sx1), p["floor"] + WALL - 0.01, y_beam, zw1, zw1 + leg),
                 zbox(*X(sx0, sx1), y_win, y_beam, zw0 - 0.01, zw1 + 0.01)]
        for q in parts:
            add = q if add is None else add.union(q)
    # lead-ins: the rails' inner top edges chamfered, so the bank drops in between them
    L = b["lead"]
    for sx in (-1, 1):
        wedge = (cq.Workplane("XY").polyline([(sx * xi, top + rh - L), (sx * xi, top + rh + 0.01), (sx * (xi + L), top + rh + 0.01)])
                 .close().extrude(z_end - z0 + 10).translate((0, 0, z0 - 5)))
        add = add.cut(wedge)
    return add


def well_frame(p):
    """The well's inside half-width (the rails' outsides), its inside front (z, before the bank's corner stops), and
    where the floor's underside starts down (zr) and reaches the well's underside (zf), 45 deg apart."""
    b, w = BANK, WELL
    _, z0, _, _ = bank_frame(p)
    half = max(b["size"][1] / 2 + b["rail"][2] + b["rail"][1], w.get("half_min", 0.0))   # the rails' outsides, or wider
    z_in = z0 - b["end_gap"] - b["stop"][1] - w["front_room"]
    zf = z_in - w["wall"]
    return half, z_in, zf - w["depth"], zf


def under_floor(p, z):
    """The floor's underside at z: the floor, stepping down to the well's underside between zr and zf."""
    _, _, zr, zf = well_frame(p)
    d = WELL["depth"]
    return p["floor"] - (0.0 if z <= zr else d if z >= zf else d * (z - zr) / (zf - zr))


def under_band(p, z0, z1, below, above=0.0):
    """A solid (in YZ, across all x, extruded later) following the floor's underside from z0 to z1: from `above` over
    it down to `below` under it. Returns the polygon's points (y, z)."""
    _, _, zr, zf = well_frame(p)
    zs = [z0] + [z for z in (zr, zf) if z0 < z < z1] + [z1]
    top = [(under_floor(p, z) + above, z) for z in zs]
    bot = [(under_floor(p, z) - below, z) for z in reversed(zs)]
    return top + bot


def yz_solid(pts, x0, x1):
    """A YZ polygon extruded across x from x0 to x1."""
    return cq.Workplane("YZ").polyline(pts).close().extrude(x1 - x0).translate((x0, 0, 0))


def bank_well(p, z1):
    """The well under the bank: (the solid to add, the floor to cut away first). It runs from in front of the bank to
    the end plate (z1)."""
    w = WELL
    half, z_in, zr, zf = well_frame(p)
    xo = half + w["wall"]
    top = p["floor"] + WALL
    # the whole block, from the floor's top down to the stepped underside, then hollowed above the well's floor
    block = yz_solid(under_band(p, zr - 0.01, z1, 0.0, WALL), -xo, xo)
    hollow = zbox(-half, half, p["floor"] - w["depth"] + WALL, top + 1, z_in, z1 + 0.01)
    cut_floor = zbox(-half, half, p["floor"] - 0.01, top + 1, z_in, z1 + 0.01)
    well = block.cut(hollow)
    if POWER == "holder":
        # the holder's own side walls (the bank's rails are its walls), cut back to the room the hatch leaves
        for sx in (-1, 1):
            well = well.union(zbox(*sorted((sx * half, sx * xo)), p["floor"] - w["depth"] + 0.01, top, z_in - 0.01, z1 + 0.01))
        well = well.intersect(hatch_room(p))
        # the triangles under the floor in front of the well (between the floor and the sloping underside) closed at
        # each side by a wall set in to where the hatch's gussets leave room all the way up to the floor
        x1 = min(HOLDER["hatch_slope"][0] - HOLDER["margin"], xo)
        for sx in (-1, 1):
            tri = yz_solid(under_band(p, zr - 0.01, z_in + 0.01, -0.01, w["depth"] + WALL), *sorted((sx * x1, sx * (x1 - w["wall"]))))
            well = well.union(tri.intersect(zbox(-60, 60, 0, p["floor"] + 0.01, -300, 300)))
    return well, cut_floor


def buck_frame(p):
    """The buck's place: its board's underside (y) and its middle along the trap (z), the holes' standoffs just in
    front of the well, high enough that the pins under it clear the camera cover's screw heads."""
    b, c = BUCK, CAM_MOUNT
    _, z_in, _, _ = well_frame(p)
    zm = z_in - b["pcb"][0] / 2 - 2 * b["room"] - b["seat"][0]   # its seat's far rim on the floor, in front of the well
    cover_top = p["floor"] + WALL + c["height"] - c["back_gap"]
    return cover_top + b["screw_room"] + b["under"], zm


def buck_mount(p):
    """The buck's seat (to add): a solid rectangular riser under the board, from the camera cover's far side to the
    board's far end, its top a tape's thickness under the board, with a pocket for the trimpots' pins and a rim
    (`seat`: its thickness, and how high it stands round the board's edge) round the far end and both sides, so the
    board drops into it. The board's camera end overhangs the cover. Nothing to cut."""
    b = BUCK
    y, zm = buck_frame(p)
    top = p["floor"] + WALL
    L, w, t = b["pcb"]
    rt, rh = b["seat"]
    zc = camera_cover(p, ribs=False).val().BoundingBox().zmax + b["room"] + 0.3
    z1 = zm + L / 2
    xr = w / 2 + b["room"]
    riser = zbox(-xr, xr, top - 0.01, y - b["tape"], zc, z1)
    (x0, x1), (pz0, pz1) = b["pins"]
    riser = riser.cut(zbox(x0, x1, y - b["tape"] - b["under"] - 0.5, y, zm - pz1, zm - pz0))
    rim = zbox(-xr - rt, xr + rt, top - 0.01, y + rh, zc, z1 + b["room"] + rt).cut(zbox(-xr, xr, top - 1, y + rh + 1, zc - 1, z1 + b["room"]))
    add = riser.union(rim)
    # and the perfboard's seat: a ring under its edges, a rim round it
    q = PERF
    (pz0, pz1), w, (rw, rh) = q["z"], q["board"][1] / 2, q["post"]
    st, sh, sr = q["seat"]
    yb = top + rh + q["tape"]                                 # the board's underside
    ring = zbox(-w, w, top - 0.01, top + rh, pz0, pz1).cut(zbox(-w + rw, w - rw, top - 1, top + rh + 1, pz0 + rw, pz1 - rw))
    rim = zbox(-w - sr - st, w + sr + st, top - 0.01, yb + sh, pz0 - sr - st, pz1 + sr + st)
    rim = rim.cut(zbox(-w - sr, w + sr, top - 1, yb + sh + 1, pz0 - sr, pz1 + sr))
    add = add.union(ring).union(rim)
    return add, None


def perf_solid(p):
    """The perfboard and the room its parts may take: the full width up to `low`, the middle `mid` up to `high`."""
    q = PERF
    top = p["floor"] + WALL
    (z0, z1), w = q["z"], q["board"][1] / 2
    y = top + q["post"][1] + q["tape"]
    board = zbox(-w, w, y, y + q["board"][2], z0, z1)
    low = zbox(-w, w, y + q["board"][2] - 0.01, top + q["low"], z0, z1)
    high = zbox(-q["mid"] / 2, q["mid"] / 2, top + q["low"] - 0.01, top + q["high"], z0, z1)
    return board.union(low).union(high)


def buck_solid(p):
    """The room the buck takes: its board, the parts on top (as wide as `envelope`), the pins under it."""
    b = BUCK
    y, zm = buck_frame(p)
    L, w, t = b["pcb"]
    board = zbox(-w / 2, w / 2, y, y + t, zm - L / 2, zm + L / 2)
    parts = zbox(-b["envelope"] / 2, b["envelope"] / 2, y + t - 0.01, y + b["top"], zm - L / 2, zm + L / 2)
    (x0, x1), (z0, z1) = b["pins"]                           # the trimpots' pins, the only thing under it
    pins = zbox(x0, x1, y - b["under"], y + 0.01, zm - z1, zm - z0)
    return board.union(parts).union(pins)


def bank_extras(p):
    """The strap (round the bank's middle and the two bridges) and the USB-A plug in its port: the room they need."""
    from shapely.geometry import Polygon, box as shapely_box
    b = BANK
    top, z0, z1, zs = bank_frame(p)
    sw, st = b["strap"]
    hw, h = b["size"][1] / 2, b["size"][2]
    sx0, sx1, y_win, y_beam, _, _ = bank_staples(p)
    za, zb = zs - sw / 2, zs + sw / 2
    y_rim = p["floor"] + WALL                                 # the floor beside the well, under the bridges
    if POWER == "holder":                                     # no strap: the wires off its two eyelets, into the gap in front
        pw, ph, pl = b["plug"]
        w = None
        for e in HOLDER["eyelets"]:
            q = zbox(-pw / 2, pw / 2, top + e - ph / 2, top + e + ph / 2, z0 - pl, z0 - 0.05)
            w = q if w is None else w.union(q)
        return None, w
    # round the bank's sides and over its top, following the chamfered edges (two layers' thickness all round, to be safe)
    c = b["chamfer"]
    prof = Polygon([(-hw, top), (hw, top), (hw, top + h - c), (hw - c, top + h), (-(hw - c), top + h), (-hw, top + h - c)])
    ring = prof.buffer(0.05 + 2 * st, join_style=2).difference(prof.buffer(0.05, join_style=2))
    ring = ring.intersection(shapely_box(-50, y_rim + 0.3, 50, 400))
    strap = cq.Workplane("XY").polyline(list(ring.exterior.coords)[:-1]).close().extrude(zb - za).translate((0, 0, za))
    for sx in (-1, 1):
        X = lambda a, c, sx=sx: (sx * a, sx * c)   # noqa: E731
        strap = strap.union(zbox(*X(hw + 0.05, sx1 + 0.1 + st), y_rim + 0.3, y_rim + 0.3 + st, za, zb))           # under the beam
        y_out = y_rim if POWER == "holder" else top           # (the bank's 6 mm well: drawn from its floor, as before)
        strap = strap.union(zbox(*X(sx1 + 0.1, sx1 + 0.1 + st), y_out + 0.3, y_beam + 0.1 + st, za, zb))       # up its outside
        strap = strap.union(zbox(*X(sx0 - 0.1, sx1 + 0.1 + st), y_beam + 0.1, y_beam + 0.1 + st, za, zb))     # over it
    pw, ph, pl = b["plug"]
    yp = top + b["port_y"][0]
    plug = zbox(-pw / 2, pw / 2, yp - ph / 2, yp + ph / 2, z0 - pl, z0 - 0.05)
    return strap, plug


def contents(p):
    """Stand-ins for the camera, its ribbon and the ESP32 (boxes from the boards' dimensions), for the page and the
    checks: name -> (solid, colour)."""
    b, c = BOARD, CAM_MOUNT
    top, z = p["floor"] + WALL, p["cam_z"]
    y0, zc = esp32_frame(p)
    box = lambda dx, dy, dz, x, y, zz: cq.Workplane("XY").box(dx, dy, dz).translate((x, y, zz))   # noqa: E731
    out = {}
    out["camera"] = (box(c["module"], c["height"], c["module"], 0, top + c["height"] / 2, z), (205, 208, 212))
    out["lens"] = (cq.Workplane("XY").add(cq.Solid.makeCylinder(c["lens_d"] / 2, c["lens_out"] + 0.01, cq.Vector(0, top - c["lens_out"], z), cq.Vector(0, 1, 0))), (58, 42, 106))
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
    out["bank"] = (bank_solid(p), (40, 72, 190))
    strap, plug = bank_extras(p)
    out["bank_strap"] = (strap, (30, 30, 32))
    out["bank_usb_plug"] = (plug, (36, 36, 38))
    if POWER == "holder":                                     # the holder's wires off its terminals, and the buck
        out.pop("bank_strap")
        out["holder"], out["holder_wires"] = out.pop("bank"), out.pop("bank_usb_plug")
        out["holder"] = (out["holder"][0], (30, 30, 30))
        out["buck"] = (buck_solid(p), (30, 90, 200))
        out["perfboard"] = (perf_solid(p), (40, 130, 60))
    p["ribbon_path_mm"] = round(length, 1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lens", type=float, default=124.0, help="with --apex-angle: the lens height")
    ap.add_argument("--margin", type=float, default=MARGIN, help="view past the card's long edges, each side, mm")
    ap.add_argument("--apex-angle", type=float, default=None, help="a cap of its own slope (first version); default: one triangle")
    ap.add_argument("--sheet", type=float, default=2.0)
    ap.add_argument("--fit", default=",".join(map(str, FIT)), help="what goes inside: length,width,height in mm")
    ap.add_argument("--room", type=float, default=ROOM, help="wiggle room around it, mm")
    ap.add_argument("--power", choices=("bank", "holder"), default="bank", help="the power bank, or the 2 x 18650 holder and buck")
    ap.add_argument("out", nargs="?", default=None, help="default: hardware/camera_housing (bank) or its holder/ folder")
    a = ap.parse_args()
    if a.power == "holder":
        use_holder()
    out = Path(a.out or Path(__file__).resolve().parent.parent / ("holder" if a.power == "holder" else ""))
    out.mkdir(parents=True, exist_ok=True)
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
        keep = [v[0] for v in contents(p).values()]
        keep += [dupont_plugs(p), camera_cover(p, ribs=False), tabs[0].union(tabs[1]).union(tabs[2]).union(tabs[3]), led_clamps(p)[0],
                 bank_solid(p), *[e for e in bank_extras(p) if e is not None]] + ([buck_solid(p), perf_solid(p)] if POWER == "holder" else [])
        if RADIO_ON:
            keep += [v[0] for v in radio_contents(p)[0].values()] + [radio_contents(p)[1], radio_clamp(p).translate((0, RADIO["bar"][3], 0))]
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
        inside = contents(p)
        fixed = antenna_parts(p)
        radio_plugs = None
        if RADIO_ON:
            parts["drawer_radio_clamp"] = radio_clamp(p)
            radio, radio_plugs = radio_contents(p)
            inside.update(radio)
        else:
            fixed.pop("cable")                                   # no radio, so no pigtail
        solid = lambda w: w.val() if len(w.vals()) == 1 else cq.Compound.makeCompound(w.vals())   # noqa: E731
        held = [inside[k][0] for k in inside if k not in ("ribbon", "bank_strap", "holder_strap")]
        # (the camera's cover without its crush ribs)
        mounts = parts["drawer"].union(camera_cover(p, ribs=False)).union(parts["drawer_esp32_clamps"]).union(parts["drawer_led_clamps"])
        if RADIO_ON:
            mounts = mounts.union(parts["drawer_radio_clamp"].translate((0, RADIO["bar"][3], 0)))
        clash = sum(solid(mounts).intersect(solid(h)).Volume() for h in held)
        p["checks"]["camera and ESP32 sit in their mounts without overlapping them"] = clash < 0.5
        # the LED strips' Dupont plugs, one on every header pin, pointing up: clear of the drawer, its mounts and the cap
        plugs = dupont_plugs(p).union(radio_plugs) if RADIO_ON else dupont_plugs(p)
        plug_clash = sum(solid(plugs).intersect(solid(w)).Volume() for w in (mounts, body))
        p["checks"]["a Dupont plug fits on every pin"] = plug_clash < 0.5
        if POWER == "holder":                                 # the buck over the camera: clear of it, its ribbon, the ESP32, the plugs
            others = [inside[k][0] for k in inside if k not in ("buck", "holder", "holder_wires", "perfboard")] + [plugs, camera_cover(p)]
            buck_clash = sum(solid(inside["buck"][0]).intersect(solid(o)).Volume() for o in others)
            p["checks"]["the buck clears the camera, its cover, the ribbon and the ESP32"] = buck_clash < 0.5
            post_clash = solid(buck_mount(p)[0]).intersect(solid(camera_cover(p).union(camera_mount(p)[1]))).Volume()
            p["checks"]["the buck's riser clears the camera's cover and its bosses"] = post_clash < 0.05
            perf_others = [inside[k][0] for k in inside if k != "perfboard"] + [plugs, parts["drawer_esp32_clamps"], parts["drawer_led_clamps"]]
            perf_clash = sum(solid(inside["perfboard"][0]).intersect(solid(o)).Volume() for o in perf_others)
            p["checks"]["the perfboard clears the ESP32, its clamps and the LED clamp"] = perf_clash < 0.05
        inside["dupont_plugs"] = (plugs, (60, 60, 66))
        # the antenna and its bulkhead are the cap's: clear of the cap (but where they're meant to sit), of the drawer
        # and of everything on it; the pigtail runs from the bulkhead to the radio, clear of the rest
        held_fixed = [fixed[k][0] for k in fixed if k != "cable"]
        ant_clash = sum(solid(body).intersect(solid(fixed[k][0])).Volume() for k in fixed if k not in ("cable", "oring"))   # the O-ring is squeezed
        p["checks"]["the bulkhead and the whip sit in the boss"] = ant_clash < 0.5
        if RADIO_ON:
            cable_clash = sum(solid(fixed["cable"][0]).intersect(solid(w)).Volume() for w in (body, mounts, plugs))
            cable_clash += sum(solid(fixed["cable"][0]).intersect(solid(inside[k][0])).Volume() for k in inside if not k.startswith(("radio_ufl", "led")))
            p["checks"]["the pigtail clears everything"] = cable_clash < 0.5
        # and the drawer slides out with all of it on, plugs included
        loose = [k for k in ("drawer", "drawer_camera_cover", "drawer_esp32_clamps", "drawer_led_clamps", "drawer_radio_clamp", "drawer_pull_tab") if k in parts]
        tray = parts[loose[0]]
        for k in loose[1:]:
            tray = tray.union(parts[k])
        moving = [tray] + [v[0] for v in inside.values()]
        worst = 0.0
        still = [body] + held_fixed                               # the pigtail is unplugged from the radio first
        for dz in (0, 20, 60, 100, 150, 200, 300):
            worst = max(worst, sum(solid(f).intersect(solid(m.translate((0, 0, dz)))).Volume() for m in moving for f in still))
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
        top_b, zb0, zb1, zbs = bank_frame(p)
        sx0, sx1, y_win, y_beam, _, _ = bank_staples(p)
        y_bank = top_b + BANK["size"][2] + BANK["strap"][1]
        p["bank"] = dict(BANK, z=[round(zb0, 1), round(zb1, 1)], strap_z=round(zbs, 1), staple_x=[round(sx0, 2), round(sx1, 2)],
                         port_to_camera_cover=round(zb0 - (p["cam_z"] + CAM_MOUNT["module"] / 2 + CAM_MOUNT["wall"] + CAM_MOUNT["fit"]), 1),
                         wall_room_at_shoulder=round(x_in(top_b + BANK["size"][2] - BANK["chamfer"]) - BANK["size"][1] / 2, 2),
                         roof_room_over_strap=round(x_in(y_bank) - (BANK["size"][1] / 2 - BANK["chamfer"]), 2))
        p["checks"]["the bank and its strap fit under the roof"] = p["bank"]["roof_room_over_strap"] >= 0.5 and p["bank"]["wall_room_at_shoulder"] >= 1.0
        y_r, z_r = radio_frame(p)
        y_top, y_s, y_base = antenna_frame(p)
        _, past, straight = cable_path(p)
        half_w, z_w, zr_w, zf_w = well_frame(p)
        p["bank"]["well"] = dict(WELL, half_inside=round(half_w, 2), z_inside=round(z_w, 1), underside_steps_down=[round(zr_w, 1), round(zf_w, 1)],
                                 bottom_y=round(p["floor"] - WELL["depth"], 2))
        if POWER == "holder":
            yb, zbm = buck_frame(p)
            p["power"] = dict(kind="2 x 18650 holder + LM2596 buck", holder=HOLDER, buck=dict(BUCK, board_underside_y=round(yb, 2), middle_z=round(zbm, 1),
                              standoff_height=round(yb - p["floor"] - WALL, 2), top_y=round(yb + BUCK["top"], 2)))
        p["radio"] = {"removed": "2026-12-09, for the power bank (RADIO_ON)"} if not RADIO_ON else None
        p["radio"] = p["radio"] or dict(RADIO, pcb_y=round(y_r, 2), z=[round(z_r, 2), round(z_r + RADIO["pcb"][0], 2)], bar_y=round(radio_bar_y(p), 2),
                          plug_top=round(y_r + RADIO["pcb"][2] + RADIO["header"]["body"] + RADIO["plug"][1], 2),
                          model="vendor/SX1262LoRaNode.STEP" if RADIO_STEP.exists() else "boxes (vendor/SX1262LoRaNode.STEP missing)")
        p["antenna"] = dict(ANTENNA, sma=SMA, boss_top=round(y_top, 2), shoulder=round(y_s, 2), whip_base=round(y_base, 2),
                            whip_top=round(y_base + WHIP[-1][0], 2), to_eye=round(ANTENNA["at"], 1),
                            thread_left_for_whip=round(y_s + SMA["thread"][1] - (y_top + ANTENNA["seat"] + SMA["washer"][1] + SMA["nut"][1]), 2),
                            pigtail=dict(length=SMA["cable_len"], straight=round(straight, 1), hairpin_beyond_ufl=round(past, 1),
                                         slide_with_it_on=round(pigtail_slide(p), 1),
                                         ufl_past_the_hood_at=round(p["length"] / 2 - (radio_frame(p)[1] + RADIO["ipex"][0]), 1)))
        p["checks"]["the whip is a quarter wavelength from the eye"] = ANTENNA["at"] - EYE["base"] / 2 >= 0 and ANTENNA["at"] >= 82.0
        if RADIO_ON:
            p["checks"]["the pigtail reaches"] = straight + 8 <= SMA["cable_len"]
            pig = p["antenna"]["pigtail"]
            p["checks"]["the drawer slides out far enough to unplug the pigtail"] = pig["slide_with_it_on"] >= pig["ufl_past_the_hood_at"] + 5
        else:
            p["antenna"].pop("pigtail")
    if "drawer_esp32_clamps" in parts:
        one = esp32_clamps(p)[0]
        cq.exporters.export(one, str(out / "esp32_clamp.step"))
        cq.exporters.export(one, str(out / "esp32_clamp.stl"), tolerance=0.05, angularTolerance=0.2)
        one = led_clamps(p)[0]
        cq.exporters.export(one, str(out / "led_clamp.step"))
        cq.exporters.export(one, str(out / "led_clamp.stl"), tolerance=0.05, angularTolerance=0.2)
        if RADIO_ON:
            one = radio_clamp(p)
            cq.exporters.export(one, str(out / "radio_clamp.step"))
            cq.exporters.export(one, str(out / "radio_clamp.stl"), tolerance=0.05, angularTolerance=0.2)
        one = parts["drawer_pull_tab"]
        cq.exporters.export(one, str(out / "pull_tab.step"))
        cq.exporters.export(one, str(out / "pull_tab.stl"), tolerance=0.05, angularTolerance=0.2)
    if POWER == "bank":                                       # the holder's drawer goes in the same cap: no second copy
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
