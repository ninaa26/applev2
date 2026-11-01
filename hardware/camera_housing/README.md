# Camera housing: a cap that makes the delta trap one taller triangle

A closed cap that goes on the apex of the Alpha Scents delta trap ([../TRAP.md](../TRAP.md)) and holds the camera
above the sticky card, with the ESP32 inside. Cut the trap along its apex fold so the two roof panels come apart (they
keep their full length), and slide each panel's top edge up into the R-clip at one of the cap's bottom corners: a
straight outer leg and a sprung inner leg whose bump pinches the corrugated plastic, as a channel the full 278 mm of
the roof. The cap's walls carry on at the panels' slope, so the trap becomes one taller triangle. The cap is closed
except for a hole in the middle of its floor; the camera sits on the floor, lens down through the hole, and the ESP32
lies on the floor beside it.

The shape so far (2026-11-01): the cap's body, clips and hole, sized for the ESP32. No mounts yet. (Earlier versions
are in git history: the small cap of its own 83° slope, commit a77e579; a gambrel that held the battery, 04930da.)

## Why it's this shape

- The cap's floor has to fit the Freenove ESP32-S3 WROOM CAM standing on its pins (57.2 × 28.2 × 17.5 mm, antenna
  included), long side along the trap, with 3 mm all round: 57 × 51 mm inside at the floor.
- That puts the panels' tops 52.2 mm apart. Each panel is 147 mm from the floor edge to the old peak, so they reach
  128.5 mm and stand at 60.9° (they were 48.4°); the cap's walls take the same slope (a 58.1° apex). The cap is
  63.8 mm wide and 57.4 mm tall, and the trap's peak goes from 110 to 187 mm.
- The camera on the cap's floor has its lens at 131.5 mm. The 120° lens (estimated as an equidistant fisheye:
  f ≈ 2.17 mm on the OV5640's 1/4" sensor, 36° to the long edges) needs 119.7 mm to see the card's 174 mm across,
  so it sees 191 × 292 mm: 8.5 mm past the card's long edges. The sightline clears the clips by 20 mm.

All of it follows from `--fit`, `--room` and `--sheet` (or `--apex-angle` and `--lens` for a separate cap); the page's
calculator shows other values.

## Files

- `tools/build_housing.py` (run with `~/boat-sim/cad/.venv/bin/python -I`, options `--fit`, `--room`, `--sheet`,
  or `--apex-angle` and `--lens` for a separate cap; it stops if the contents, sightline or view don't fit) writes `housing.step`, `housing.stl` (to print), `housing.glb` and `housing.json` (the numbers).
- `apple-pi_camera-housing.html` (+ `apple-pi_camera-housing-models.js`: housing.glb in base64 and housing.json)
  shows the cap on the trap with the ESP32, the card and the camera's view, the cross-section, and the calculator. Serve the
  folder: `python3 -m http.server 8778 --directory .`, or the `camera-housing` preview in `.claude/launch.json`.
  After rebuilding:

  ```bash
  python3 -c "import base64,json; p=json.load(open('housing.json')); d=base64.b64encode(open('housing.glb','rb').read()).decode(); open('apple-pi_camera-housing-models.js','w').write('// GLB model for apple-pi_camera-housing.html, base64 (window.API_HOUSING.glb), and its numbers (window.API_HOUSING.p),\n// both written from tools/build_housing.py\'s output (housing.glb, housing.json).\nwindow.API_HOUSING = { p: '+json.dumps(p)+', glb: \"'+d+'\" };\n')"
  ```

## To check before printing

- The lens angle is an estimate. Take a full-resolution photo of the grid card first (as in
  [../CAMERAS.md](../CAMERAS.md)) and rebuild with the lens height that really covers it.
- The corrugated sheet's thickness (3 mm here) is a guess: measure it, then rebuild with `--sheet`.
- The lips' locking tabs were cut for the old 48.4° roof; check they still reach their slits at 60.9°: they may not, so the lips may need new tabs or a different lock.
- The cap is 278 mm long, longer than most print beds: it may need printing in two halves.
