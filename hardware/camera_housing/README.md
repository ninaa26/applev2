# Camera housing: a cap on the delta trap's apex

A closed triangular cap that goes on top of the Alpha Scents delta trap ([../TRAP.md](../TRAP.md)) and holds the
camera above the sticky card, with the battery (4.72 × 2.89 × 1.24 in) inside. Cut the trap along its apex fold so
the two roof panels come apart, trim 20 mm off each panel's top, and slide each top edge up into one of the cap's two
clips. The clips are R-clip-style channels the full 278 mm of the roof: a straight outer leg and a sprung inner leg
whose bump pinches the corrugated plastic. The cap is closed except for a hole in its floor; the camera hangs inside,
lens down over the hole, and the battery lies flat on the floor beside it.

The shape so far (2026-11-01): the cap's body, clips and hole, sized for the battery. No camera, battery or ESP32
mounts yet.

## Why it's this shape

- The 120° lens has to be about 120 mm or more above the card to see its 174 mm across (estimated as an equidistant
  fisheye: f ≈ 2.17 mm on the OV5640's 1/4" sensor, 36° to the long edges). The lens is at 124 mm: it sees
  180 × 275 mm, 3 mm past the card's long edges and 24 mm past its ends.
- The cap is sized for the battery lying flat on its floor, long side along the trap, with 2 mm all round: 137 mm
  wide and 77 mm tall inside at the trap's 83.1° apex angle, so 146 × 82 mm outside. Its floor runs out past the
  clips as eaves over the panels.
- That leaves room to hang the camera high inside the cap, so the panels' tops can sit low. How low is set by the
  sightline to the card's edge, which has to clear the clips' inner legs by 2 mm. With 20 mm trimmed off each
  147 mm panel (127 mm left), the tops sit at 101 mm, 41 mm apart, at 52.8° instead of 48.4°.
  The cap's floor is at 102 mm and its apex at 184 mm (the trap's peak was 110). Every 5 mm more trimmed lowers it
  all by about 4 mm.
- The camera sits 15 mm off-centre along the trap so the battery fits beside the 33 × 37 mm hole (9.6 mm to spare).

All of it follows from `--lens`, `--cut`, `--cam-z`, `--apex-angle`, `--sheet` and `--battery`; the page's
calculator shows the result of other values.

## Files

- `tools/build_housing.py` (run with `~/boat-sim/cad/.venv/bin/python -I`, options `--lens`, `--cut`, `--cam-z`,
  `--apex-angle`, `--sheet`, `--battery`) writes `housing.step`, `housing.stl` (to print), `housing.glb` and `housing.json` (the numbers).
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
- The lips' locking tabs were cut for the old 48.4° roof; check they still reach their slits at 52.8°.
- The cap is 278 mm long and 146 mm wide, larger than most print beds: it will likely print in two or more pieces.
