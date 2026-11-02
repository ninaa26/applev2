"""5 V waterproof WS2812B LED strip, 60 LEDs/m: CAD for the strip in our photos, from a 144 LEDs/m model.

    ~/boat-sim/cad/.venv/bin/python -I tools/build_led_strip.py ["<WS2812 144.step>"] [out_dir] [leds]

Starts from the "WS2812 144LED/M" STEP (ws2812-144-led-m-1.snapshot.1.zip; ../source/ws2812-144.step by default):
1 m of 7 mm segments, each a black 12 mm PCB with a WS2812 5050 LED, an 0805 capacitor and three tiny pads at each
end. Kept from it: the LED (body, lens, 4 leads) and the capacitor. Changed to match our strip:

- 9.5 mm (3/8 in) wide, measured 2026-11-01 (the CAD's PCB is 12 mm).

- 60 LEDs/m: 16.67 mm segments, the LED in the middle of each one (photos: LEDs evenly between the cut points).
- Cut points with three larger pads (+5V, data, GND) either side of the cut line (~2 x 1.5 mm, 3 mm apart: estimates
  scaled to the measured width).
- The capacitor between the LED and the next cut point, toward the +5V edge, inside the dome.
- Waterproof: clear silicone over the top, measured on our strip (2026-11-01): one dome from edge to edge, 1/8 in
  (3.18 mm) at its apex from the strip's back, thinning to a skin at the edges.
- The silkscreen ("+5V Din GND", the arrow, "+5V DO GND", the cut lines) is drawn by the page, not modelled.

Writes led_strip.json (the strip's sizes, which other parts such as the camera housing read), led_segment.glb (one
segment; the page repeats it), led_strip_<leds>.step (default 10 LEDs, 166.7 mm: a 1 m
STEP is 1.45 MB, over the repo's 1 MB file limit; coloured, mm) and prints the layout. Frame: x along the strip in the data direction (Din at x = 0, the first cut), y across with +5V at +y,
z up from the PCB's top face. Nodes are named "<role>|<n>": pcb, pad, led, lens, lead, cap, capend, coat.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import cadquery as cq
import numpy as np
import trimesh
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDF import TDF_Label, TDF_LabelSequence
from OCP.TDocStd import TDocStd_Document
from OCP.TopAbs import TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TDataStd import TDataStd_Name
from OCP.XCAFDoc import XCAFDoc_DocumentTool

HERE = Path(__file__).resolve().parent.parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "source" / "ws2812-144.step"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE
N_STEP = int(sys.argv[3]) if len(sys.argv) > 3 else 10

PER_M = 60
PITCH = 1000 / PER_M          # 16.67
W = 9.5                       # strip width: 3/8 in (measured)
T = 0.4                       # PCB thickness, kept from the CAD
LED_X = PITCH / 2             # LED centred between cut points (photos)
PAD = (2.0, 1.5)              # each pad, along x and across y (estimate)
PAD_GAP = 0.5                 # cut line between the two pads of a pair
RAIL_Y = {"+5V": 3.0, "data": 0.0, "GND": -3.0}
CAP_X, CAP_Y = LED_X + 4.1, 3.0
DOME = W                      # the silicone's dome runs edge to edge (measured)
APEX = 3.18                   # its apex, from the strip's back: 1/8 in (measured)
EDGE = T + 0.2                # at the strip's edges, from its back: the PCB and a thin skin (estimate)

COLORS = {
    "pcb": (0.05, 0.05, 0.06), "pad": (0.85, 0.52, 0.36), "led": (0.95, 0.95, 0.93), "lens": (0.86, 0.86, 0.84),
    "lead": (0.82, 0.83, 0.85), "cap": (0.60, 0.52, 0.42), "capend": (0.82, 0.83, 0.85), "coat": (0.9, 0.95, 1.0),
}


def name(label):
    a = TDataStd_Name()
    return a.Get().ToExtString() if label.FindAttribute(TDataStd_Name.GetID_s(), a) else ""


def source_parts():
    """The first segment's LED and capacitor solids, in the segment's frame (LED centred at the origin)."""
    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    r = STEPCAFControl_Reader()
    r.SetNameMode(True)
    r.ReadFile(str(SRC))
    r.Transfer(doc)
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    roots = TDF_LabelSequence()
    st.GetFreeShapes(roots)
    segs = TDF_LabelSequence()
    st.GetComponents_s(roots.Value(1), segs)
    seg = TDF_Label()
    st.GetReferredShape_s(segs.Value(1), seg)
    kids = TDF_LabelSequence()
    st.GetComponents_s(seg, kids)
    led, cap = [], []
    for i in range(1, kids.Length() + 1):
        k = kids.Value(i)
        n = name(k)
        ex = TopExp_Explorer(st.GetShape_s(k), TopAbs_SOLID)
        while ex.More():
            s = cq.Shape.cast(ex.Current())
            b = s.BoundingBox()
            if n.startswith("WS2812 LED"):
                role = "led" if b.xlen > 4.5 else "lens" if b.zmin > 0.5 else "lead"
                led.append((role, s))
            elif n.startswith("SMD"):
                cap.append(("cap" if b.xlen > 0.9 else "capend", s))
            ex.Next()
    return led, cap


def segment(led, cap):
    """One segment, x from 0 (Din cut) to PITCH (DO cut)."""
    parts = [("pcb", cq.Workplane("XY").workplane(offset=-T).center(PITCH / 2, 0).rect(PITCH, W).extrude(T).val())]
    for y in RAIL_Y.values():
        for x in (PAD_GAP / 2 + PAD[0] / 2, PITCH - PAD_GAP / 2 - PAD[0] / 2):   # half-pairs: the other halves are the neighbours'
            parts.append(("pad", cq.Workplane("XY").center(x, y).rect(*PAD).extrude(0.035).edges("|Z").fillet(0.5).val()))
    for role, s in led:
        parts.append((role, s.moved(cq.Location(cq.Vector(LED_X, 0, 0)))))
    cb = cq.Compound.makeCompound([s for _, s in cap]).BoundingBox()
    for role, s in cap:   # the CAD's capacitor, recentred, turned across the strip
        c = s.moved(cq.Location(cq.Vector(-cb.center.x, -cb.center.y, 0)))
        parts.append((role, c.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), 90).moved(cq.Location(cq.Vector(CAP_X, CAP_Y, 0)))))
    coat = cq.Workplane("YZ").polyline(coat_profile()).close().extrude(PITCH).val()
    parts.append(("coat", coat))
    return parts


def coat_profile(n=16):
    """The silicone's cross-section (y across, z up from the PCB's top): half an ellipse from edge to edge, standing on
    a skin at the edges (and flat margins beside it, if the dome were narrower than the strip)."""
    m, a, d = EDGE - T, APEX - T, DOME / 2
    dome = [(d * math.cos(math.pi * i / n), m + (a - m) * math.sin(math.pi * i / n)) for i in range(n + 1)]
    if d >= W / 2 - 1e-6:
        return [(-W / 2, 0.0), (W / 2, 0.0)] + dome
    return [(-W / 2, 0.0), (W / 2, 0.0), (W / 2, m)] + dome + [(-W / 2, m)]


def tess(shape, tol=0.01, ang=0.2):
    v, f = shape.tessellate(tol, ang)
    return trimesh.Trimesh(np.array([(p.x, p.y, p.z) for p in v]), np.array(f), process=True)


def main():
    led, cap = source_parts()
    parts = segment(led, cap)
    scene = trimesh.Scene()
    for i, (role, s) in enumerate(parts):
        m = tess(s)
        rgb = [int(255 * c) for c in COLORS[role]]
        m.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(baseColorFactor=rgb + [255]))
        scene.add_geometry(m, node_name=f"{role}|{i}", geom_name=f"{role}|{i}")
    scene.export(OUT / "led_segment.glb", include_normals=False)
    sizes = dict(per_m=PER_M, pitch=round(PITCH, 3), width=W, pcb=T, dome=DOME, apex=APEX, edge=round(EDGE, 3),
                 note="mm; apex and edge are from the strip's back (the PCB's underside); measured 2026-11-01")
    (OUT / "led_strip.json").write_text(json.dumps(sizes, indent=1) + "\n")
    one = cq.Assembly(name="segment")
    for i, (role, s) in enumerate(parts):
        one.add(s, name=f"{role}_{i}", color=cq.Color(*COLORS[role]))
    strip = cq.Assembly(name=f"ws2812b_{PER_M}_per_m_waterproof_{N_STEP}_leds")
    for k in range(N_STEP):
        strip.add(one, name=f"led_{k + 1}", loc=cq.Location(cq.Vector(k * PITCH, 0, 0)))
    strip.save(str(OUT / f"led_strip_{N_STEP}.step"))
    print(f"{PER_M}/m, pitch {PITCH:.2f}, width {W}, {len(parts)} parts per segment, "
          f"{sum(len(g.faces) for g in scene.geometry.values())} triangles; LED at x {LED_X:.2f}, cap at ({CAP_X:.2f}, {CAP_Y})")


if __name__ == "__main__":
    main()
