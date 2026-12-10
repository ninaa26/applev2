"""Camera-mount fit test: the same mount as build_housing.camera_cover, printed at several fits.

`fit` is the gap each side between the camera module (8.7 mm square) and the sleeve's walls; the crush ribs keep their
0.15 mm bite into it. Each mount has its fit engraved on the outer face of the wall opposite the ribbon's. Print them
all, push the camera into each and keep the fit that holds it firmly without forcing; then set CAM_MOUNT["fit"] in
build_housing.py to it and rebuild.

    ~/boat-sim/cad/.venv/bin/python -I tools/camera_fit_test.py [outdir]     # from hardware/camera_housing
"""
import sys
from pathlib import Path

import cadquery as cq

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_housing as bh  # noqa: E402

FITS = (0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40)


def labelled_mount(fit):
    """One mount at `fit`, standing as installed (floor top at y = WALL), its fit engraved 0.3 mm on the far wall."""
    c = bh.CAM_MOUNT
    saved = c["fit"]
    c["fit"] = fit
    try:
        p = dict(floor=0.0, cam_z=0.0)
        mount = bh.camera_cover(p)
        outer = c["module"] / 2 + fit + c["wall"]
    finally:
        c["fit"] = saved
    top = bh.WALL
    y_mid = (top - c["lip"] + top + c["height"] - c["back_gap"]) / 2
    side = -bh.ESP_MOUNT["dir"]                       # the wall away from the ribbon, a full-height one
    text = (cq.Workplane("XY").text(f"{fit:.2f}".lstrip("0"), 2.6, -0.3, combine=False,
                                    halign="center", valign="center", kind="bold")
            .translate((0, y_mid, outer)))
    if side < 0:
        text = text.rotate((0, 0, 0), (0, 1, 0), 180)
    return mount.cut(text)


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("fit_test")
    out.mkdir(parents=True, exist_ok=True)
    for fit in FITS:
        m = labelled_mount(fit)
        name = out / f"camera_mount_fit_{fit:.2f}.stl"
        cq.exporters.export(m, str(name))
        print(name, f"inside {bh.CAM_MOUNT['module'] + 2 * fit:.2f} mm")


if __name__ == "__main__":
    main()
