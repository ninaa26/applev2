# LED strip: WS2812B, 5 V, waterproof, 60 LEDs/m

Our 5 V waterproof addressable strip: WS2812B 5050 RGB LEDs on a black 9.5 mm (3/8 in) PCB, one every 16.67 mm, a cut point
(three pads: +5V, data, GND) between every two LEDs, data flowing Din → DO along the arrows, clear silicone domed over
the top from edge to edge.

`tools/build_led_strip.py` (run with `~/boat-sim/cad/.venv/bin/python -I`) starts from the "WS2812 144LED/M" STEP
(`source/ws2812-144.step`, from `ws2812-144-led-m-1.snapshot.1.zip`: 1 m of 7 mm segments) and turns it into our
strip. It keeps that model's LED and capacitor, narrows the strip to our 9.5 mm, re-lays the segments at 60/m with the LED
in the middle of each, places the larger cut pads and the capacitor, and adds the silicone dome. It writes
`led_strip.json` (the strip's sizes: the camera housing reads them, so its channels follow any change here),
`led_segment.glb` (one segment, which the page repeats) and `led_strip_10.step` (10 LEDs, 166.7 mm, coloured, mm;
pass a count as the third argument for longer, but a 1 m STEP is 1.45 MB, over the repo's 1 MB file limit).

`apple-pi_led-strip.html` (+ `apple-pi_led-strip-models.js`, the segment GLB in base64) shows any number of LEDs
from 1 to 300 (a 5 m reel) with the length and the full-white current, lights them up in a rainbow running Din to
DO, shows or hides the silicone, and draws the silkscreen from the photos ("+5V Din GND", the arrow, Ω by the
capacitor, "+5V DO GND", the cut lines). Serve the folder: `python3 -m http.server 8777 --directory .`, or the
`led-strip` preview in `.claude/launch.json`. After changing the CAD:

```bash
python3 -c "import base64,re; d=base64.b64encode(open('led_segment.glb','rb').read()).decode(); p='apple-pi_led-strip-models.js'; s=open(p).read(); open(p,'w').write(re.sub(r'seg: \"[^\"]*\"', 'seg: \"'+d+'\"', s))"
```

Measured on our strip (2026-11-01): 9.5 mm (3/8 in) wide, and the silicone one dome from edge to edge, 1/8 in
(3.18 mm) at its apex from the strip's back. From the CAD: the LED (4.9 × 4.9 × 1.7, Ø4 lens, 4 leads), the capacitor
and the 0.4 mm PCB. Estimates: 60 LEDs/m and the pads (~2 × 1.5 mm, 3 mm apart) and where the capacitor and the
labels sit, from the photos, scaled to the measured width, and the silicone's skin at the edges (0.2 mm). Measure
the LED spacing on the real strip to confirm.

Power: about 60 mA per LED at full white (~20 mA per colour), so ~3.6 A per metre at 5 V. From an ESP32, drive Din
from a GPIO through ~330 Ω with the grounds joined; the WS2812B's input-high threshold is 0.7 × VDD (3.5 V at 5 V),
so 3.3 V logic is marginal and a 74AHCT125 level shifter fixes flicker.
