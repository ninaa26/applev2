"""Splits the cap (housing.step) in two across the trap, for printers under 280 mm tall (the P1P prints 250).

The cut is at CUT along the trap, halfway between two of the clips' bolt holes (at -100 and -50) and clear of the
hanger, where the cap's section is the same all along (the walls, the ridge's solid and the clips). Three blind holes
across the cut take pins of 1.75 mm filament: one in the ridge's solid and one in each block where a clip meets the
wall, the three thickest places in the section (3.5 to 3.9 mm from the middle to the nearest face).

Writes housing_far.step/.stl (the closed far end, z -139 to CUT) and housing_hatch.step/.stl (CUT to the hatch, 139).
Print both standing as the whole cap does, the far piece on its closed end and the hatch piece on the cut face, glue
them with the pins in (CA or epoxy) and run a bead of silicone round the seam outside.

Run with the CAD venv from hardware/camera_housing:  python -I tools/split_cap.py
"""
from pathlib import Path

import cadquery as cq

HERE = Path(__file__).resolve().parent.parent
CUT = -75.0
PIN_HOLE = 2.0            # for 1.75 mm filament, a slip fit
PIN_DEPTH = 8.0           # into each piece, so a 15 mm length of filament
PINS = [(0.0, 211.0), (-33.0, 140.0), (33.0, 140.0)]   # (x, y): the section's three thickest spots


def main():
    cap = cq.importers.importStep(str(HERE / "housing.step"))
    big = 1000.0
    far = cap.intersect(cq.Workplane("XY").box(big, big, big, centered=(True, True, False)).translate((0, 0, CUT - big)))
    hatch = cap.intersect(cq.Workplane("XY").box(big, big, big, centered=(True, True, False)).translate((0, 0, CUT)))
    for x, y in PINS:
        pin = cq.Workplane("XY").center(x, y).circle(PIN_HOLE / 2).extrude(2 * PIN_DEPTH).translate((0, 0, CUT - PIN_DEPTH))
        far, hatch = far.cut(pin), hatch.cut(pin)
    for name, part in (("housing_far", far), ("housing_hatch", hatch)):
        solids = part.solids().vals()
        assert len(solids) == 1, f"{name} came out as {len(solids)} pieces"
        bb = part.val().BoundingBox()
        cq.exporters.export(part, str(HERE / f"{name}.step"))
        cq.exporters.export(part, str(HERE / f"{name}.stl"), tolerance=0.02, angularTolerance=0.1)
        print(f"{name}: {bb.xlen:.1f} x {bb.ylen:.1f} x {bb.zlen:.1f} mm, z {bb.zmin:.1f} to {bb.zmax:.1f}, "
              f"{part.val().Volume() / 1000:.1f} cm3")


if __name__ == "__main__":
    main()
