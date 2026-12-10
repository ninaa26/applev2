"""Camera-mount depth test, for the 18650 drawer: the same mount as build_housing.camera_cover (fit 0.20, wings on the
1.6 mm bosses), with the sleeve's walls standing different heights over the lip the module sits on, so the camera
goes in shallower or deeper. The standard mount's walls stand 3.9 mm (the module's 4.1 less a 0.2 mm gap for a
heatsink). Each is engraved with its depth on the wall opposite the ribbon's. Print them, try the camera in each, and
set CAM_MOUNT["height"] in build_housing.py to the depth you keep plus 0.2.

    ~/boat-sim/cad/.venv/bin/python -I tools/camera_depth_test.py [outdir]     # from hardware/camera_housing
"""
import sys
from pathlib import Path

import cadquery as cq

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_housing as bh  # noqa: E402

DEPTHS = (3.1, 3.5, 4.3, 4.7, 5.1)


def labelled_mount(depth):
    """One mount whose walls stand `depth` over the lip, as installed (floor top at y = WALL), its depth engraved."""
    c = bh.CAM_MOUNT
    saved = c["height"]
    c["height"] = depth + c["back_gap"]
    try:
        p = dict(floor=0.0, cam_z=0.0)
        mount = bh.camera_cover(p)
        outer = c["module"] / 2 + c["fit"] + c["wall"]
        y_mid = (bh.WALL - c["lip"] + bh.WALL + depth) / 2
    finally:
        c["height"] = saved
    text = (cq.Workplane("XY").text(f"{depth:.1f}", 2.2, -0.3, combine=False, halign="center", valign="center", kind="bold")
            .translate((0, y_mid, outer)))
    if bh.ESP_MOUNT["dir"] > 0:
        text = text.rotate((0, 0, 0), (0, 1, 0), 180)
    return mount.cut(text)


def main():
    bh.use_holder()
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("depth_test")
    out.mkdir(parents=True, exist_ok=True)
    for d in DEPTHS:
        name = out / f"camera_mount_depth_{d:.1f}.stl"
        cq.exporters.export(labelled_mount(d), str(name), tolerance=0.05, angularTolerance=0.2)
        print(name)


if __name__ == "__main__":
    main()
