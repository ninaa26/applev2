# Camera housing: a cap that turns the delta trap into a gambrel roof

A closed cap that goes on the Alpha Scents delta trap ([../TRAP.md](../TRAP.md)) and holds the camera above the
sticky card, with the battery (4.72 × 2.89 × 1.24 in) inside. Cut the trap along its apex fold so the two roof panels
come apart, trim 60 mm off each panel's top, and slide each top edge up into the clip at one of the cap's bottom
corners. The clips are R-clip-style channels the full 278 mm of the roof: a straight outer leg and a sprung inner leg
whose bump pinches the corrugated plastic. Panels and cap make one roof: the panels steep below, the cap's 45° slopes
above (a gambrel). The cap is closed except for a hole in its floor; the camera hangs inside, lens down over the hole,
and the battery lies flat on the floor beside it.

The shape so far (2026-11-01): the cap's body, clips and hole, sized for the battery. No camera, battery or ESP32
mounts yet.

## Why it's this shape

- The 120° lens has to be about 120 mm or more above the card to see its 174 mm across (estimated as an equidistant
  fisheye: f ≈ 2.17 mm on the OV5640's 1/4" sensor, 36° to the long edges). The lens is at 124 mm: it sees
  180 × 275 mm, 3 mm past the card's long edges and 14 mm past its ends.
- The cap holds the battery lying flat on its floor, long side along the trap, with 2 mm all round. At a 45° pitch
  (90° apex) that makes it 154 mm wide and 77 mm tall outside, 144 × 72 inside: that is where the panels' tops go.
- The panels, trimmed to 87 mm, reach up from the floor's edges to the cap's corners at 72.8° (they were 48.4°),
  which puts the cap's floor at 84 mm and its apex at 161 mm (the trap's peak was 110).
- Trimming lowers everything until the floor is so low that the camera's view through it needs a hole too long for
  the battery to fit beside it: at 60 mm trimmed the hole is 58 × 66 mm, the camera sits 25 mm off-centre along the
  trap, and the battery has 5 mm to spare. The sightline to the card's edge clears the clips by 36 mm, and the
  camera has 34 mm under the apex.
- Other shapes, from the same sweep: a 40° cap at a 65 mm trim is 151 mm tall but 168 mm wide; one triangle (the cap
  at the panels' slope, about 62°) is 120 mm wide but 194 mm tall at a 55 mm trim.

All of it follows from `--pitch` (or `--one-triangle`), `--cut`, `--lens`, `--cam-z`, `--sheet` and `--battery`; the
page's calculator shows other values and which checks they pass.

## Files

- `tools/build_housing.py` (run with `~/boat-sim/cad/.venv/bin/python -I`, options `--pitch`, `--one-triangle`,
  `--cut`, `--lens`, `--cam-z`, `--sheet`, `--battery`; it stops if the battery, sightline or camera don't fit) writes `housing.step`, `housing.stl` (to print), `housing.glb` and `housing.json` (the numbers).
- `apple-pi_camera-housing.html` (+ `apple-pi_camera-housing-models.js`: housing.glb in base64 and housing.json)
  shows the cap on the trap with the battery, the card and the camera's view, the cross-section, and the calculator. Serve the
  folder: `python3 -m http.server 8778 --directory .`, or the `camera-housing` preview in `.claude/launch.json`.
  After rebuilding:

  ```bash
  python3 -c "import base64,json; p=json.load(open('housing.json')); d=base64.b64encode(open('housing.glb','rb').read()).decode(); open('apple-pi_camera-housing-models.js','w').write('// GLB model for apple-pi_camera-housing.html, base64 (window.API_HOUSING.glb), and its numbers (window.API_HOUSING.p),\n// both written from tools/build_housing.py\'s output (housing.glb, housing.json).\nwindow.API_HOUSING = { p: '+json.dumps(p)+', glb: \"'+d+'\" };\n')"
  ```

## To check before printing

- The lens angle is an estimate. Take a full-resolution photo of the grid card first (as in
  [../CAMERAS.md](../CAMERAS.md)) and rebuild with the lens height that really covers it.
- The corrugated sheet's thickness (3 mm here) is a guess: measure it, then rebuild with `--sheet`.
- The lips' locking tabs were cut for the old 48.4° roof; check they still reach their slits at 72.8°: they likely don't, so the lips may need new tabs or a different lock.
- The cap is 278 mm long and 154 mm wide, larger than most print beds: it will likely print in two or more pieces.
