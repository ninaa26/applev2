# Camera housing: a cap on the delta trap's apex

A closed triangular cap that goes on top of the Alpha Scents delta trap ([../TRAP.md](../TRAP.md)) and holds the
camera above the sticky card. Cut the trap along its apex fold so the two roof panels come apart (they keep their full
length), and slide each panel's top edge up into one of the cap's two clips. The clips are R-clip-style channels the
full 278 mm of the roof: a straight outer leg and a sprung inner leg whose bump pinches the corrugated plastic. The
cap is closed except for a hole in the middle of its floor; the camera sits on the floor, lens down through the hole.

This is the first pass at the shape (2026-11-01): the cap's body, clips and hole. No camera or ESP32 mounts yet.

## Why it's this shape

- The 120° lens has to be about 120 mm or more above the card to see its 174 mm across (estimated as an equidistant
  fisheye: f ≈ 2.17 mm on the OV5640's 1/4" sensor, 36° to the long edges). That is above the trap's 110 mm peak.
- The panels stay 147 mm long (floor edge to the old peak), so holding their tops apart lifts them. The clips hold
  them 28.1 mm apart: the tops reach 121 mm, the panels stand at 55.4° instead of 48.4°, and the trap gets 11 mm
  taller. The camera then sits on the cap's floor with its lens at 124 mm and sees 180 × 275 mm: 3 mm past the
  card's long edges on each side.
- From there the sightline to the card's edge clears the clips' inner legs by 9 mm.
- The cap's own slope is free; it uses the trap's 83.1° apex angle, so it is 40.4 mm wide and 22.8 mm tall.

All of it follows from `--lens` and `--apex-angle`; the page's calculator shows the result of other values.

## Files

- `tools/build_housing.py` (run with `~/boat-sim/cad/.venv/bin/python -I`, options `--lens`, `--apex-angle`,
  `--sheet`) writes `housing.step`, `housing.stl` (to print), `housing.glb` and `housing.json` (the numbers).
- `apple-pi_camera-housing.html` (+ `apple-pi_camera-housing-models.js`: housing.glb in base64 and housing.json)
  shows the cap on the trap with the card and the camera's view, the cross-section, and the calculator. Serve the
  folder: `python3 -m http.server 8778 --directory .`, or the `camera-housing` preview in `.claude/launch.json`.
  After rebuilding:

  ```bash
  python3 -c "import base64,json; p=json.load(open('housing.json')); d=base64.b64encode(open('housing.glb','rb').read()).decode(); open('apple-pi_camera-housing-models.js','w').write('// GLB model for apple-pi_camera-housing.html, base64 (window.API_HOUSING.glb), and its numbers (window.API_HOUSING.p),\n// both written from tools/build_housing.py\'s output (housing.glb, housing.json).\nwindow.API_HOUSING = { p: '+json.dumps(p)+', glb: \"'+d+'\" };\n')"
  ```

## To check before printing

- The lens angle is an estimate. Take a full-resolution photo of the grid card first (as in
  [../CAMERAS.md](../CAMERAS.md)) and rebuild with the lens height that really covers it.
- The corrugated sheet's thickness (3 mm here) is a guess: measure it, then rebuild with `--sheet`.
- The lips' locking tabs were cut for the old 48.4° roof; check they still reach their slits at 55.4°.
- The cap is 278 mm long, longer than most print beds: it may need printing in two halves.
