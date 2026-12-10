# Camera housing: a cap that makes the delta trap one taller triangle

A closed cap that goes on the apex of the Alpha Scents delta trap ([../TRAP.md](../TRAP.md)) and holds the camera
above the sticky card, with the ESP32 and a power bank inside. Cut the trap along its apex fold so the two roof panels come apart (they
keep their full length), and slide each panel's top edge up into the R-clip at one of the cap's bottom corners, as a
channel the full 278 mm of the roof. The clip's outer leg carries straight on from the cap's wall, and its inner leg
runs up its own line to the cap's floor, solid to the wall, so the outline is one clean triangle. The whole trap hangs from the cap, so the clips are built to carry it: legs
30 mm down the panel and 2.6 mm thick, three ratchet teeth on the inner leg that ramp so the panel slides in and drop
square so the plastic's flutes (which run along the trap, like the teeth) catch if it is pulled out, and M3 holes
through both legs every 50 mm (five a side): drill the panels through them and bolt or pin them.
The sheet is 2.0 mm thick, so the clip's slit is 2.5 mm wall to wall and 1.9 mm at the teeth's tips. That's on the model: the cap is sized for an F370 in ABS, whose slots come out about 0.2 mm small, so the teeth should end up pinching the sheet a little.
Along each side, just above the clips, a drip edge (a lip 16 mm long, angled 15° down, with a 2 mm downturn at its
tip) sheds the water running down the roof: drops fall from its tip and land on the clip about 30 mm down the slope,
below the bolts (18 mm down), so the roof's run-off never runs over a bolt head. The trap hangs from a solid eye on the cap's ridge, in the middle of its length: a fin 8 mm thick and 54 mm long at
the ridge, rising 22 mm, with a Ø10 mm hole across the trap for a hook, carabiner or wire; its root goes down to where the roof
is as wide as the fin, so its sides rise straight out of the walls with no ledge to drip from or print over. Under the ridge the apex is
solid 12 mm down the full length, a beam that spreads the pull into both walls and on to the clips. The cap's walls carry on at the panels' slope, so the trap becomes one taller triangle. The cap's floor is
raised a little above the clips and closed except for a hole under the camera; below it the cap is open between the
clips. The camera sits on the floor, lens down through the hole, and the ESP32 lies on the same floor beside it.

The floor is a drawer: it slides out of the cap's +z end with the camera, the ESP32 and the power bank on it. Its 4 mm end plate
closes on a 3 mm frame 18 mm in from the end, pressing a soft gasket cord (TPU or foam, in a 2 × 1.2 mm U-shaped
groove on the plate) against it, held by three M3 screws into heat-set inserts, all outside the gasket's loop so
their holes can't let water past it: one in an 11 mm bar of frame under the ridge, and one in each bottom corner of
the triangle. Below the floor the end plate carries on down 8 mm as a skirt, wall to wall, closing the end of the
space under the drawer (the cap leaves that end open between its rails); each corner screw goes through it, 5 mm below
the floor, into an insert in a triangular gusset on the rail's inner face (one straight slope from the floor's
underside, clear of the LED channel, down to the clip's inner leg), with at least 1.6 mm of plastic all round the
insert along its 8 mm. The
opening is full width (the walls less the frame) from the floor up past the LED strips' upturned ends and their
clamps, to 158.4 mm, then a column for the
ESP32 (15.1 mm either side of the middle), then the walls' slope up to the top bar. (Until 2026-11-01 there were two more screws in the frame's bottom
corners, with ribs running the cap's length; the LED ends need that room.) The
end wall is vertical, so rain runs down the seam rather than into it; the cap's walls and ridge carry on 11 mm past the
plate as a hood; water running down the plate drips off the skirt's bottom edge. To pull the drawer out there is a
tab on the plate to pinch, 32 mm wide and 8 thick, rounded all over, standing 9.5 mm out (inside the hood), with a
shallow dimple top and bottom for the thumb and a finger. It is printed on its own and glued on (two Ø2.5 mm pegs
into blind holes in the plate), so the drawer can stand flat on its plate to print. The
drawer rides on the solid rails beside the clips; the seam between them faces down, inside the trap, out of the
rain. Along each side, from the frame to the far end wall, it runs in a channel: the rail below, a face 0.3 mm
outside its edge so it can't shift across, and a lip 2 mm thick, 0.3 mm over it, reaching 1.5 mm in, so it can't lift; the lip's
front end ramps up over 4 mm so the drawer finds its way in. Checked by sliding it out 300 mm: nothing catches, and the ESP32 and the bank clear the frame by 1 mm a side.

The camera, the ESP32 and the power bank are mounted on the drawer:

- Camera: the OV5640 module, measured: a base 8.7 × 8.7 × 4.1 mm with a Ø4.5 mm lens centred on it, 4.7 mm overall. It sits
  lens down with its base on the floor, at 147.3 mm, and its lens 0.6 mm down in a countersunk hole, Ø5.2 at the top and
  widening at 62° off vertical, so its sides stay outside the 120° view. Round it goes a cover (`camera_cover.stl`) on
  three sides only: it's open on the ribbon's side and open at the back, so a heatsink can go on the module. There's room
  for one with plenty of height, 43 mm to the ridge. The walls stop 0.2 mm short of the module's back, so a heatsink wider
  than the module can sit on it. They hug the module, with crush ribs on all three that bite 0.15 mm, and key 0.6 mm into
  a groove in the floor. Two lobes take M2 × 5 self-tapping screws into bosses on the floor. So the camera can't slide or
  turn. Only the crush ribs keep it from lifting, so a heatsink's thermal tape doesn't need to hold it, but add a dab of
  silicone where the base meets the walls if it's loose. Print the cover with its lobes flat on the bed.
- ESP32 (the Freenove ESP32-S3 WROOM CAM, its dimensions from Freenove's STEP on the trap-camera branch): it lies on
  the camera's far side, its middle 48 mm from the camera (from 16.5 to 73.7 mm), toward the drawer's far end (until 2026-12-08 it was 64 mm out). It lies upside down, components down and header pins up into the cap, so
  every pin is free for the LED strips' Dupont jumper plugs and nothing goes through the drawer's floor (the space
  above it stays sealed). It rests on two ledges under its long edges, notched for the pins' stubs, with its
  components in a shallow pocket in the floor (0.9 mm of floor left under them). Side stops along its edges and a
  post past each corner keep it from sliding; a clamp tab (`esp32_clamp.stl`, print 4) on each post, with an M2
  screw, reaches back over the board's corner, inside the pin row's spacer, so it can't lift. With a plug on every
  one of the 40 pins the drawer still slides out: the build checks it. The
  plugs' bodies clear the hatch's frame by only 0.22 mm, so bend their wires flat and use only the pins you need. The USB-C ports face the far end and sit below the
  floor's top, so a cable can't go in: in the trap the board runs from the power bank through its 5V and GND pins,
  and the firmware is updated over the air; on the bench, unscrew the four tabs and lift the board out. Hold the board
  when pushing plugs on.
- Ribbon: the camera socket faces down, toward the camera, so the ribbon runs low: out of the camera cover's open side
  (on the ESP32's side), down into a groove in the floor under the board's module (the floor is thickened underneath
  there, 1.5 mm under the groove) and up into the socket. A 47.5 mm path for the 67 mm flex (from the listing; check it
  on the real parts). `ESP_MOUNT["at"]` moves the board along the trap and `ESP_MOUNT["dir"]` picks which side of the
  camera it's on.

- LED strips: two lines of 12 mm wide WS2812B strip (5 V, 60/m; since 2026-12-09, from 9.5 mm: the thickness is
  still the 9.5 mm strip's, 1/8 in at its apex from the strip's back, from `../led_strip/led_strip.json`, so measure
  the new strip). 16 LEDs (267 mm) each, under the drawer's floor, the inner edge 6.4 mm from the lens's axis (0.8 mm
  outside the camera's view at the strip's face; the middle 12.6 mm out), LEDs facing the card from 142.1 mm. Light from beside the
  camera keeps each moth's shadow short and under it (the 2026-10-06 bench test, [../CAMERAS.md](../CAMERAS.md)),
  and two sides fill each other's: a 3 mm moth's shadow is a fraction of a millimetre at the card's middle and about
  1.5 mm at its edge before the other strip fills it. Across the card the light falls off toward the long edges (the white-card
  calibration evens that out); along it 15 LEDs face the card, from −127 to +106 mm (the card is ±99). Each strip is laid in, not slid in: it sticks by its own
  adhesive to the floor's underside, against a 1 mm wall 2 mm deep along its inner edge (left out within 20 mm of
  the camera, where it would show at the image's corners). Its outer edge is free: under the floor the printed cap's
  corner gussets at the hatch leave room only out to 19.2 mm from the middle, and the strip reaches 18.6. Under the
  power bank's well the floor is 6 mm lower, so the strips step down with it at 45° just before the well (from
  10.2 to 16.2 mm along the trap), out of the camera's view.
  At the drawer's far end each strip goes up through a cutout in the floor, wrapping round a rounded nose (3.4 mm
  radius at the strip's back; the bend falls in the gap between two LEDs), and its input end (Din, +5 V, GND) lies on
  a pedestal on top, pads facing up, so the wires can be soldered on later, with the drawer out. One bar
  across both ends (`led_clamp.stl`) clamps them between their pads and their LEDs, with a single M3 screw (M3 × 6 to M3 × 8: the bar is 2.5 mm, the insert's hole 6 mm deep) in the
  middle into a heat-set insert in the block between the pedestals. The block's top is 0.3 mm below the strips', so
  tightening the screw flexes the bar down onto both. That LED faces up into the cap: keep it off (LED 0 of each
  strip). To fit the strips: thread each input end up through its cutout from underneath and lay it on its pedestal,
  put the bar on and tighten the screw, then press the rest of each strip into its channel toward the hatch. Seal round the strip in the cutout with silicone, as it opens the sealed
  space above the floor. They ride out with the drawer, under the open end of the cap below the floor. The wires
  run along the floor to the ESP32's pins. A ray trace of the camera's whole frame (2026-11-01) hits none of it.
  The glossy glue will show each strip as a bright stripe about 4–10 mm either side of the middle; any position high
  enough for short shadows does that. Diffuse the strips (a frosted cover), set the exposure so the stripe doesn't
  clip, or for none at all, cross-polarise: polariser film over the strips and a crossed one over the lens hole.

- Radio: removed from the drawer on 2026-12-09 to make room for the power bank (`RADIO_ON = False` in the build; its
  mount, bar and the 30 cm pigtail are in commit 358301a and its numbers stay in the script). The whip's boss is still
  on the cap.
- Antenna: the 915 MHz soft whip it's planned with (Slinkdsco, "17 cm", SMA male, 2 for $17.95), its profile traced
  off the listing's dimension photo (17 cm overall, a 13 mm knurled base, a boot tapering to a 4 mm whip, a 5.2 mm tip
  cap). It stands upright on the ridge 93.0 mm along from the eye (more than a quarter wavelength from the hook,
  82 mm), on the SMA female bulkhead of a 30 cm u.FL pigtail (the 10 cm one that comes with the whip no longer
  reaches the radio), through a Ø16 mm boss
  with a 45° flare toward both ends of the trap and a flat round top 3.0 mm above the ridge: a 2.0 mm plate with a
  Ø6.8 mm hole, a Ø10.5 mm bore underneath for the connector's body, and a 45° countersink (Ø9.2 at the top) round
  the hole for an O-ring (6 mm ID × 1.5 mm, stretched onto the thread). The washer rests on the O-ring 0.6 mm above
  the boss and squeezes it into the countersink, so it seals the thread as well as the boss: in the first rain run,
  with the O-ring in a face groove outside the washer, water ran down the thread inside the washer and into the trap.
  That leaves 3.6 mm of thread for the whip's nut. The whip's top is 396 mm above the card.
  The SMA's sizes are standard (1/4-36 thread, 8 mm nut), its lengths traced from the photo: check them on the part.
- Power bank (added 2026-12-08): the Miady 5000 mAh bar (USB-A out 5 V 2.4 A, micro USB in), 102 × 28 × 28 mm from
  the listings: measure yours and set `BANK["size"]`. Since 2026-12-09 the cap is the printed, ESP32-only one again
  (63.5°), so the bank sits in a well: the floor under it is 6 mm lower, from just in front of the bank (17.8 mm
  along the trap) to the end plate, its walls the bank's rails (16.6 mm from the middle inside, 18.2 outside, inside
  the 19.2 the cap's gussets leave). That drops the bank's top corners below the hatch's frame, which they hit by
  about 1.5 mm a side on the plain floor. It lies from 21.4 to 123.4 mm along the trap, both ports toward the camera
  and the ESP32; at 6 mm down its USB-A port's middle is 4 mm above the main floor, so the plug lies on the floor in
  front of the well. The cradle: an 8 mm rail along each side, 0.6 mm off it, with 1.5 mm lead-in chamfers; a 2.5 mm
  stop at each corner of its port end (the plug fits between them) and the end plate 0.6 mm behind its other end. A
  12 mm hook-and-loop strap holds it down over its middle (72 mm along), looped round a bridge on the floor beside the
  well on each side (the rail is left out there): from inside, down the bank's side, out under the bridge's beam (a
  4 mm window), up and over it and back, then over the bank and round the other bridge, closing on itself. It has
  3.9 mm to the cap's walls at its shoulders and 4.6 mm over the strap, and it, the strap and the plug pass the
  hatch's frame with the drawer (the build slides it out 300 mm). To swap it, pull the drawer out, open the strap,
  unplug the USB-A lead and lift the bank out; it charges in place through its micro USB. The USB-A plug has 15.3 mm
  to the camera cover: use a short-bodied or right-angle plug.

- Wiring: soldered wire from its pins to the LED strips' pads (22 AWG for
  5 V and GND, 26 AWG for data). Power comes from the bank through a short USB-A lead with bare 22 AWG ends: split its
  5 V and GND (solder and heat-shrink) into one pair on a 2-pin Dupont housing for the ESP32's 5V and GND pins and
  one pair soldered to the LED strips' 5 V and GND pads, so the strips' current doesn't pass through the board. The radio's pins below are the radio-link branch's defaults, kept for when a radio goes back in (it isn't on the
  drawer now); the LED pin is the one left for it, and none is proven on the real board. The wires run between the
  ESP32's header rows, as the drawer needs them to.

  | Wire | ESP32 | Goes to |
  |---|---|---|
  | 3.3 V, red | 3V3 | Radio 3V3 |
  | GND, black | GND | Radio GND, and LED strips' GND |
  | NSS, orange | GPIO41 | Radio CS |
  | SCK, yellow | GPIO47 | Radio CLK |
  | MOSI, green | GPIO21 | Radio MOSI |
  | MISO, blue | GPIO14 | Radio MISO |
  | RESET, white | GPIO3 | Radio RESET |
  | BUSY, brown | GPIO42 | Radio BUSY |
  | DIO1, purple | GPIO1 | Radio DIO1 |
  | Data, yellow | GPIO2 | DIN on both LED strips, in parallel |
  | 5 V, red | 5V | The power bank's lead (its other 5 V branch goes to both LED strips) |
  | GND, black | GND | The power bank's lead (its other GND branch goes to both LED strips) |

  The ESP32 has one GND pin, so the GND needs two wires crimped into one housing or a Y-splice. Add a 100 µF capacitor across the radio's 3V3 and GND,
  and 1000 µF across the strips' 5 V and GND. Set `LED_PIN` to 2 in the firmware. Two strips at full white draw up to 1.9 A, so power them with care.

The build checks that nothing overlaps (the camera, the ESP32's stand-in, the power bank, its strap and its USB plug,
the mounts and the clamps), that the bulkhead and whip clear the cap and everything on the drawer, that the bank
and its strap fit under the roof, and that the drawer slides out 300 mm with all of it on it.

The shape since 2026-12-09: the cap sized for the ESP32, the one that is printed (from 2026-12-08 to 12-09 it was
sized for the power bank, 13 mm taller and 6 mm wider: commit 358301a); the bank sits in a well in the drawer instead. (Earlier versions
are in git history: the small cap of its own 83° slope, commit a77e579; a gambrel that held the battery, 04930da.)

### The 18650 drawer (`--power holder`, 2026-12-09)

A second drawer for the same printed cap, powered by two 18650 cells in series instead of the power bank, laid out
as on the bench (perfboard, ESP32, buck, holder from the far end to the hatch): `build_housing.py --power holder`
writes it to [`holder/`](holder) (`drawer.stl`, `housing.glb`, `housing.json`, [`sections.png`](holder/sections.png),
and `drawer.step`, which at 7.7 MB isn't committed: rebuild it; the cap, camera cover, clamps and pull tab are the
same as above, so they aren't repeated there). In Workbench Studio it's the Apple Pi assembly "Camera trap (18650 + buck)".

- The holder: a 2 × 18650 holder, 75 × 40 × 20 mm as measured (its STEP says 76 × 41 × 19), both leads from two
  eyelets on one end. It stands on its side (open face toward −x), leads toward the camera, from 47.5 to 122.5 mm along
  the trap, which keeps the well small: on its side it passes the hatch standing up to 29 mm over the floor, so its
  well is only 14 mm deep (its bottom 1.3 mm below the cap's edges; the holder's top clears the hatch by 2.7 mm) and
  as wide as the LED strips that run under it (16.6 mm from the middle inside), with closed side walls. Its slot has
  1 mm all round: two walls 22 mm over the floor, 22 mm apart, their inner top edges chamfered 1.5 mm so it drops in,
  hold it and keep the cells in (no strap); two 4 mm corner stops in front and the end plate behind, 78 mm apart (1.5 mm each end).
  The floor's underside steps down to the well at 45°, the LED strips step down with it, and the triangle between
  the floor and that slope is closed at each side. To change the cells: pull the drawer and lift the holder out on
  its leads. (Before this it lay flat, open face up, in a 24.4 mm well whose walls had to leave a slot for the
  hatch's gussets.)
- The buck: the HW-155 (LM2596 CC/CV, 48.5 × 23 mm, from its STEP), flat over the camera's cover from −6.2 to
  42.2 mm along the trap, its IN end toward the holder and OUT toward the ESP32, the board 6.9 mm above the floor
  (2 mm over the cover's screw heads). Its four corner holes are the IN+/IN−/OUT+/OUT− pads, so nothing screws
  through them: it sits on a solid rectangular riser (from the camera cover's far side to the board's far end, with a
  pocket for the trimpots' pins; the board's camera end overhangs the cover) in a seat, a 1.2 mm rim standing 1 mm
  up round its far end and sides, stuck down with 0.8 mm foam tape. Solder its wires onto the pads from above. To
  get at the camera, peel the buck off.
- The perfboard: cut to 34 × 31 mm (from 41 × 31), flat at the far end where the radio was, from −115 to −81 mm
  along (between the LED clamp's pedestal and the ESP32's clamps), in a seat: a rectangular ring 2.5 mm wide and
  2.5 mm high under its edges (open in the middle for the solder joints), foam tape on it, and a 1.2 mm rim standing
  1 mm up round the outside. What's on it has to pass the hatch with the drawer: parts up to 10.3 mm above the floor
  (5.4 mm above the board) across its whole width, and up to 21 mm (16 mm above the board) within the middle 27 mm.
- The camera's mount: the four-walled one from the branch `claude/bold-wu-8b3405` (fit 0.20 mm a side, the best of
  the printed fit test; walls 1.2 mm). The module pops in from above and sits on the mount's lip, and two wings take
  M2 screws into the two bosses on the floor; the mount's bottom hangs in a 12.1 × 13.1 mm hole in the floor. Here
  the bosses are only 1.6 mm tall, as short as still gives an M2 screw 3 mm of thread (the boss and the floor under the
  pilot), so the mount's wings sit 0.3 mm lower than on that branch: print [`holder/camera_cover.stl`](holder/camera_cover.stl),
  not that branch's. The other loose parts are the ones above.
  Its wings run up to the walls' top, so it prints flat, upside down. To try the camera deeper or shallower in it,
  `tools/camera_depth_test.py` makes the same mount with its walls 3.1, 3.5, 4.3, 4.7 and 5.1 mm over the lip (the
  standard one is 3.9), each engraved with its depth.
- The LED strips' rails are 1 mm wider than the strip here (`LED["slot_extra"]`): the pedestals and noses at the far
  end, and the cutouts they go up through. The inner walls under the floor stay where the camera's view needs them.
- No print ramps: every peg (the camera cover's bosses, the ESP32's four posts) is a plain
  round post straight up from the floor. So the drawer can't print standing on its end plate as the bank's drawer
  does. Lying down it needs supports either way (the well hangs under the floor, the pegs and the riser stand on
  it); the orientation isn't worked out yet.
- Wiring: the holder's + and − to the buck's IN+ and IN− (up the 3.6 mm gap in front of the holder), the buck's
  OUT+ and OUT− to the ESP32's 5V and GND and to the LED strips' 5 V and GND pads. Set the buck to 5.0 V with nothing
  connected before wiring the ESP32, and turn its current limit up (or the ESP32 resets when Wi-Fi transmits). The
  cells have no cut-off here: use protected cells or add a 2S protection board.
- Checked by the build: all 18 checks (the drawer clear of the cap and sliding out 300 mm with everything on it, the
  buck clear of the camera, its cover, the ribbon and the ESP32, the perfboard clear of the ESP32 and the clamps).
  Checked separately: 3,953 rays from the lens to a grid over the whole card (174 × 198 mm) all reach it, past the
  drawer, the well, the LED strips and the cap. Not checked: printing it, and the real holder, buck and perfboard
  (measure them: some HW-155 boards' trimpots overhang the board's edge, allowed for up to 26 mm across).

## Why it's this shape

- The cap's floor has to fit the Freenove ESP32-S3 WROOM CAM standing on its pins (57.2 × 28.2 × 17.5 mm, antenna
  included), long side along the trap, with 3 mm all round: 55 mm inside at the floor. The power bank fits only
  because it sits 6 mm lower, in the drawer's well.
- The cap's walls take the panels' slope (one triangle). Each panel is 147 mm from the floor edge to the old peak; the
  trap's peak goes from 110 to 207 mm (229 to the top of the hanger).
- The camera sits on the cap's floor with its lens at 147 mm. The 120° lens (estimated as an equidistant fisheye:
  f ≈ 2.17 mm on the OV5640's 1/4" sensor, 36° to the long edges) needs 119.7 mm to see the card's 174 mm across; at
  147 mm it sees 214 × 327 mm, 20 mm past the card's long edges (`--margin`) and 65 mm past its ends, room for slop
  in aiming and the lens, cropped in software. To get it there the floor is raised 13 mm above the clips, with a 14 × 14 mm
  hole under the lens. Each clip's inner leg runs on up its own line to the raised floor, solid between it and the
  wall, tying the clip into the floor; between the clips the cap is open below the floor. The raised floor still fits the ESP32, so the cap is 75 mm wide and
  the panels stand at 63.5°, their tops 63.9 mm apart at 132 mm; the apex is at 207 mm, 229 mm to the top of the eye.
  The camera has 43 mm above it to the solid ridge, and the sightline clears the clips' inner legs by 14.3 mm.

All of it follows from `--fit`, `--room` and `--sheet` (or `--apex-angle` and `--lens` for a separate cap); the page's
calculator shows other values.

## Files

- `tools/build_housing.py` (run with `~/boat-sim/cad/.venv/bin/python -I`, options `--fit`, `--room`, `--sheet`,
  `--margin`, or `--apex-angle` and `--lens` for a separate cap; it stops if the contents, sightline, view or drawer
  don't fit) writes the cap (`housing.step`, `housing.stl`), the drawer (`drawer.step`, `drawer.stl`), `housing.glb`
  (both, with stand-ins for the camera, ribbon, ESP32 and LED strips), the camera's cover and the ESP32's and LED strips' clamps (`camera_cover.step/.stl`, `led_clamp.step/.stl`,
  `esp32_clamp.step/.stl`), the pull tab (`pull_tab.step/.stl`) and `housing.json` (the numbers); `tools/print_check.py` checks the STLs for printing (`print_check.json`). The
  antenna and bulkhead go in `housing.glb` too (`fixed_*`, the cap's). With `RADIO_ON` the radio, its bar
  (`radio_clamp.step/.stl`) and the pigtail come back.
- `apple-pi_camera-housing.html` (+ `apple-pi_camera-housing-models.js`: housing.glb in base64 and housing.json)
  shows the cap on the trap with the ESP32, the card and the camera's view, the cross-section, and the calculator; its
  Parts panel shows or hides the whole housing or each part (cap, drawer, clamps, camera, ribbon, ESP32, power
  bank, antenna).
  Its LEDs button switches the strips on at night, as when the camera takes its photo: the LEDs glow and light the
  card and the trap through an area light along each strip (soft, the right spread and fall-off; no shadows), and the
  daylight goes.
  The camera and the ESP32 on the page are the trap camera's own CAD ([../trap_camera](../trap_camera), on the
  trap-camera branch): `apple-pi_trap-camera-models.js` is a copy of that page's camera file (the module is used; the
  ribbon stays this page's, bent up over the board), and `apple-pi_trap-camera-board.js`, Freenove's board, is not in
  git (third-party, 4.5 MB): copy it from `hardware/trap_camera` after building it there. Without it the ESP32 shows as
  boxes. Checked against the mounts: the real board and camera only touch them where they rest (0.03 mm at most).
  The LED strips are that strip's own segment (`apple-pi_led-strip-models.js`, a copy from `hardware/led_strip`),
  repeated along both lines. Serve the
  folder: `python3 -m http.server 8778 --directory .`, or the `camera-housing` preview in `.claude/launch.json`.
  After rebuilding:

  ```bash
  python3 -c "import base64,json; p=json.load(open('housing.json')); d=base64.b64encode(open('housing.glb','rb').read()).decode(); open('apple-pi_camera-housing-models.js','w').write('// GLB model for apple-pi_camera-housing.html, base64 (window.API_HOUSING.glb), and its numbers (window.API_HOUSING.p),\n// both written from tools/build_housing.py\'s output (housing.glb, housing.json).\nwindow.API_HOUSING = { p: '+json.dumps(p)+', glb: \"'+d+'\" };\n')"
  ```

## Strength and rain tests (simulated, 2026-11-02)

These are for the cap as it is now (the ESP32-only cap, back since 2026-12-09). The drawer has changed since (the
radio off, the bank's well and the 12 mm strips), but the steady load already counted a 400 g battery, and the bank
is about 100–140 g.

Rerun on 2026-11-02 with the radio and antenna added: the 3D strength model on a fresh test slice (the middle 60 mm of
today's cap: the eye, the spine, both clips with one bolt hole each, and the drawer's channels), the hand checks with
the radio (3 g) and the antenna and bulkhead (16 g) in the steady load (9.4 N) and a new check of the antenna's boss,
and the rain test with the whip, bulkhead and boss on the ridge. Rerun again the same day after the print fixes (teardrop eye and antenna boss, the
under-floor sill removed): the margins barely moved. Its trap is still the simple one (flat panels, floor
and card, no lips), not the trap camera's model the page now shows.

The first rain run with the antenna found a leak: 19 of 500 drops ran down the SMA thread inside the washer, through
the hole and onto the card, because the O-ring then sat in a face groove outside the washer. The O-ring now sits in a
countersink round the thread, under the washer. In the model its mesh overlaps the thread's and a drop's 0.5 mm step
slipped between them, so the run-off treats the squeezed ring as a barrier: a drop that reaches it runs off over the
washer's rim instead (`held_by_the_o_ring` in `rain.json`). Whether the real ring seals is for the hose test.

Simulation tools: `uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python -r tools/requirements-sim.txt`
(gmsh, scikit-fem, trimesh and their helpers). Then:

- `.venv/bin/python tools/simulate_strength.py` (writes `strength_3d.json`, `strength_3d.png`): a 3D finite-element
  model of the test slice (`housing_test_slice.step`, the middle 60 mm: the eye, the spine, both clips with one bolt
  hole each), meshed by gmsh into quadratic tetrahedra (199,700 at 1.2 mm; 1.6 mm gave 1.94 MPa against 2.01, so the mesh is
  fine enough) and solved by scikit-fem. The eye is pulled up with 50 N
  (5 kg); the slice is held only by its two bolt holes. That is harsher than the trap, where the clips along all
  278 mm share the load.
- `~/boat-sim/cad/.venv/bin/python -I tools/strength_check.py` (writes `strength.json`, `strength.png`): the loads, a 2D
  model of the eye, the cap bending along its length, and hand checks of the bolts, the corrugated sheet and the
  antenna's boss (a 30 m/s gust on the whip, and 10 N pulled sideways on its tip).
- `.venv/bin/python tools/simulate_rain.py` (writes `rain.json`, `rain.png`): wind-driven rain (straight down to 60°
  off vertical, 12 directions, 3 mm apart) on the cap and panels, then 400 drops running downhill off the cap's
  outside, and 100 more off the wet whip, until they drip; a drip that lands on the cap or a panel runs on from there.

Results:

| | Load | Result | Limit | Margin |
|---|---|---|---|---|
| Whole test slice, 3D | 50 N peak | 2.0 MPa max, at a clip's bolt hole; moves 0.02 mm | PETG ~45 MPa | 22× |
| Across the layer lines, 3D | 50 N peak | 1.8 MPa | ~20 MPa layer adhesion | 11× |
| Steady (cap, drawer and clamps, trap, card, ESP32, camera, LED strips, radio, antenna, screws, a 400 g battery: 9.4 N) | steady | 0.38 MPa | 5 MPa for no creep | 13× |
| Corrugated sheet at the bolts (bearing) | 50 N peak | 3.7 MPa | ~25 MPa | 6.8× |
| Antenna boss, bending (whip in a 30 m/s gust: 0.65 N) | steady | 0.18 MPa | 5 MPa for no creep | 28× |
| Antenna boss, bending (10 N on the whip's tip) | peak | 5.8 MPa | PETG ~45 MPa | 7.8× |
| Antenna boss's plate, shear from the washer prying (10 N on the tip) | peak | 8.8 MPa | ~22.5 MPa | 2.6×: the weakest link |
| Rain into the sealed space | 311,860 rays | none | | |
| Run-off from the cap and the whip | 469 drops | all 469 drip off outside the trap, none on the card or camera; 124 reach the bulkhead, 101 of them stopped by the O-ring | | |
| Roof run-off over a bolt head | 500 drops | none: the drip edges shed it below the bolts | | |
| Rain blown straight onto the clips, below the drip edges | 500 drops | 12 run over a bolt head | | sealing washers |

What they say: the printed cap and clips are many times stronger than they need to be. The weakest part is now the
antenna boss's 2 mm plate when something pulls hard on the whip's tip (a branch, a hand): 2.6× in shear, and a
gust alone is far below it. Next is the corrugated plastic round the bolts, 6.8× with all five bolts a side. The cap keeps rain
out, and its run-off goes down the outside of the panels. Before the drip edges, 70 of 400 drops of the roof's
run-off crossed a bolt head; with them, none do. Only rain blown straight onto the clips below the drip edges still
reaches the bolts (12 of 248 drops), and water there can get into the gap between a clip and its panel: use sealing
(rubber-backed) washers under the bolt heads, or a dab of silicone. Rain still reaches the card through the trap's
open ends (19,295 rays in the model), as on any delta trap. The material values are datasheet figures and the masses estimates, so these are not a substitute
for the real tests below.

## Printing (checked 2026-11-02)

`.venv/bin/python tools/print_check.py` (writes `print_check.json`) checks every printed part's STL in the orientation
the table below gives it. It checks three things:
- that the part is one closed solid;
- wall thickness, by casting a ray straight in from points all over the surface;
- overhangs: anything facing down more than 45° that reaches more than 2.5 mm from where it's held up, or bridges
  more than 10 mm, needs supports.

As of 2026-11-02 no part needed supports. The drawer of 2026-12-09 (the well and the open LED channels) prints on a
Bambu P1P lying on its side (see below), so it hasn't been checked standing. Every part is one closed solid, and no wall or floor that matters is thinner
than 0.8 mm. The only thin readings left are edges that come to a point (the clip legs' tips, the ridge, the steps'
edges, the LED sleeves' tips), the camera hole's countersink running down to its 0.4 mm land, and the LED pedestals'
0.5 mm curbs, all of which print fine. Every screw and insert hole is there and open, with this much plastic round it:

| Hole | Size | Plastic round it |
|---|---|---|
| Cap: top hatch insert | M3 heat-set, Ø4.1 × 7 deep, in the frame's steps, 3.6 mm under the ridge's solid | 1.4 mm (to the steps' slope at its bottom) |
| Cap: the two corner hatch inserts | M3 heat-set, Ø4.1 × 8 deep, in triangular gussets | 1.6 mm |
| Drawer's end plate: the three hatch screws | Ø3.4 clearance | 1.2 mm |
| Drawer's end plate: the pull tab's two pegs | Ø2.7 × 1.6 deep, blind (outside face) | 2.4 mm of plate left |
| Drawer: LED clamp insert | M3 heat-set, Ø4.0 × 6 deep | 2.1 mm |
| Drawer: camera cover's two bosses | M2 pilot, Ø1.6 × 3.3 deep | 1.9 mm |
| Drawer: the ESP32's four posts | M2 pilot, Ø1.6 × 5 deep (0.8 mm of floor left under) | 1.3 mm |
| Camera cover, ESP32 tabs | Ø2.4 clearance | 1.0 mm or more |
| LED clamp bar | Ø3.4 clearance | 2.4 mm |
| Drawer: the radio bar's two bosses | M2 pilot, Ø1.6 × 7 deep (0.8 mm of floor left under) | 2.0 mm |
| Radio bar | Ø2.4 clearance | 1.6 mm |
| Cap: the antenna's boss | Ø6.8 through a 2 mm plate, Ø10.5 bore below, 45° countersink to Ø9.2 on top for the O-ring | 2.75 mm round the bore |
| Clips: bolt holes, 5 a side | Ø3.6, through both legs and the drilled panel | |

To make that so, on 2026-11-01: the drawer's floor is thickened by 1 mm underneath where the ribbon's groove runs (it
was 0.53 mm, now 1.5); the ESP32's posts and tabs are 0.6 mm wider (1 mm round the tab's hole, from 0.6); the
posts' pilots are drilled after the posts join the floor (the floor had filled their bottoms); the camera hole has a
0.4 mm straight land at the top instead of a knife edge (2.6 mm across, still clear of the 120° view); the LED end
curbs are 0.8 mm; the ESP32's column through the hatch is 0.4 mm narrower; and the gasket groove no longer leaves
slivers where it nears the plate's edge (along the sloped sides it runs out to the edge as a step, and the cap's wall,
0.4 mm off the plate, keeps the cord in).

On 2026-11-02, so that nothing needs supports:
- **Cap's hatch end.** The cap prints standing on its closed end, which put the hatch end's inside faces 260 mm up as
  ceilings: the frame's back (550 mm² under the sill, 310 mm² round the top bar) and the top screw's boss hanging off
  it.
  - The frame is now backed by 0.4 mm steps, each 0.4 mm further from the opening than the one above, out to the walls
    (45°). The top insert sits in them, 1.9 mm higher than before and 7 mm deep instead of 8.
  - The sill under the floor is gone, along with its notches for the LED channels and the keel. It couldn't be
    stepped: between the LED channels it hangs over open space. The end wall's strip between the clips' inner legs is
    gone too. The plate's skirt closes that end, and its corner screws tie the plate to both rails.
- **Antenna boss.** Symmetrical: a round top, a 45° flare toward both ends of the trap, and flat sides, so its round
  doesn't overhang past 45° as it prints. Its bore is round, and the bore's side toward the open end bridges 7 mm.
- **Eye.** Symmetrical: a round top and a round hole on one centre, with the fin's sides leaving the round at 45°, so
  nothing overhangs past 45° as it prints. The hole's side toward the open end bridges 7 mm.
- **Pull tab.** The rounded tab left the 264 mm drawer standing on a 2 mm strip of the tab, with 1,743 mm² of plate
  overhanging 10 mm up. It is now a separate print, glued on with two pegs.
- **Drawer mounts.** The drawer prints standing on its plate (+z down), so every post, boss, stop and pedestal stood
  out sideways from the floor. Under each one's +z face there is now a ramp of 0.4 mm steps down to the floor.
  The ramps are kept off everything that sits in or on the mounts (the boards, plugs, cover, tabs and bars).
  - The ramps cover the radio's bosses and end stops (they reached 4–6 mm), the ESP32's posts (3.8), the camera's
    bosses (3.3), and the LED pedestals and block (7.7).
  - Under the ESP32's and the radio's ends they stop at the board's underside, leaving a step under 2.5 mm.

| Part | File | Print it | Supports | Size on the bed × height |
|---|---|---|---|---|
| Cap | `housing.stl` | on the F370 in ABS, standing on its closed far end | soluble, as needed; keep the clip slots clear | 103 × 126, 278 mm tall |
| Drawer | `drawer.stl` | on a P1P: lying on its side, across the bed's diagonal (`drawer_bank_P1P_PLA.3mf`); on a taller printer, standing on its end plate | tree, from the bed and the drawer | 64 × 57 × 265 |
| Pull tab | `pull_tab.stl` | on its side, one dimple down | none (the dimple bridges) | 32 × 11 × 8 |
| Camera cover | `camera_cover.stl` | lobes flat on the bed | none | 25 × 11 × 4.3 |
| ESP32 clamp tab | `esp32_clamp.stl`, print 4 (they are flat, so a tab turned over fits the other side) | flat | none | 6 × 6 × 2 |
| LED clamp bar | `led_clamp.stl` | flat | none | 37 × 8 × 2.5 |

- The cap and the drawer need about 280 mm of build height (a Prusa XL, Bambu H2D, Creality K1 Max or similar). On a
  256 mm printer, split the cap across the middle (dovetail or pins, and glue), and lay the drawer on its side across
  the bed's diagonal. `drawer_bank_P1P_PLA.3mf` is that drawer for a Bambu P1P (sliced 2026-12-09 with Bambu Studio
  2.09's CLI from 0.20mm Strength @BBL P1P and Generic PLA: 4 walls, 5 top and bottom layers, 20% gyroid, tree(auto)
  supports at 35°, a 5 mm outer brim, textured PEI at 55 °C), on one plate with the pull tab, the camera cover, the
  four ESP32 tabs and the LED clamp: 3 h 23 min, 65 g.
- PETG or ASA, not PLA (it creeps under the steady load and softens in the sun). 0.4 mm nozzle, 0.2 mm layers, at
  least 4 walls and 5 top and bottom layers so the cap and the end plate keep water out.
- Holes print a little small: run a drill through the Ø1.6, Ø2.4, Ø3.4 and Ø3.6 holes. Set the heat-set inserts with an
  iron and its insert tip.
- No hole has threads printed in it: M2's 0.4 mm and M3's 0.5 mm pitch are too fine for a 0.4 mm nozzle. The threads come from the
  hardware: the M2 self-tapping screws cut their own in the Ø1.6 pilots (keep them to that drill size), the M3 hatch and LED
  clamp screws go into brass heat-set inserts, and the clips' M3 bolts take nuts.
- The drawer slides in 0.3 mm channels: if it binds, sand the rails' tops and the lips' undersides.

Hardware:
- 4 M3 heat-set inserts (M3 × 5.7, for the cap's Ø4.1 holes and the drawer's Ø4.0): 3 in the cap for the hatch, 1 in the drawer for the LED clamp.
- 3 M3 × 10 screws for the hatch; 1 M3 × 6–8 for the LED clamp.
- 2 M2 × 5 self-tapping screws for the camera cover, and 4 M2 × 6 for the ESP32's tabs.
- The two LED strips: 12 mm wide WS2812B, 16 LEDs each.
- The power bank (Miady 5000 mAh), a 12 mm hook-and-loop strap about 15 cm long, and a short USB-A lead with bare ends
  (22 AWG), a 2-pin Dupont housing and heat-shrink for its split.
- 10 M3 bolts (about M3 × 12) with nuts and sealing washers for the clips.
- A 2 mm gasket cord (TPU or closed-cell foam) for the hatch's groove; silicone for the LED cutouts.
- Glue for the pull tab's pegs (epoxy, or cyanoacrylate with a PETG primer).

## Real tests before it goes on a trap

1. Pull test: print `housing_test_slice.stl` (60 mm, 82 g) standing on one end, in the real material. Push two
   60 mm strips of the trap's plastic into the clips, drill and bolt one M3 each side, hang the slice by the eye and
   hang a bucket from the strips. Add water to 5 kg for a minute (the 50 N peak), then leave 1 kg on it for a week
   and measure whether the strips have slipped or the eye stretched (creep). Then the same without the bolts, to see
   what the teeth hold alone.
2. Hose test: the full cap on a trap with a sticky card and a paper towel inside the cap, sprayed from the side
   and from 45° above for 10 minutes. The towel must stay dry; check the card under each bolt for drips.
3. A week outside before trusting it, and check the clips for creep and the cap for warping in the sun.

## To check before printing

- Strength: print standing on one end, so every layer is a whole cross-section of the clip (and cuts straight across
  the hanger's fin, so its pull runs along the layers) and no layer line runs through the clip's bend (lying on its side, the loop splits along a layer line); this also suits printing it in
  lengths that fit the bed; PETG or ASA rather than PLA, which creeps under a steady load
  and softens in the sun. Load-test a short printed length with the trap's weight before trusting the friction alone.

- The lens angle is an estimate. Take a full-resolution photo of the grid card first (as in
  [../CAMERAS.md](../CAMERAS.md)) and rebuild with the lens height that really covers it.
- The corrugated sheet is 2.0 mm thick. If another batch differs, rebuild with `--sheet`. Print `housing_test_slice.stl` first and push a piece of the sheet into its clips.
- The lips' locking tabs were cut for the old 48.4° roof; check they still reach their slits at 63.5°: they may not, so the lips may need new tabs or a different lock.
