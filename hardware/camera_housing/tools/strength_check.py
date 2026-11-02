"""Strength check for the camera housing: a simulation and hand calculations, not a substitute for a pull test.

    ~/boat-sim/cad/.venv/bin/python -I tools/strength_check.py [out_dir]

Reads housing.json and housing.stl (from build_housing.py), and writes strength.json and strength.png.

The trap hangs from the eye on the cap's ridge; the panels hang from the clips. Two loads:
- steady: what hangs there all season, which PETG must carry without creeping;
- peak: 50 N (5 kg), for wind snatching the trap, a bird landing on it, or someone tugging it.

Checked:
1. The eye: a 2D plane-stress finite-element model of the fin (linear triangles on a 0.25 mm grid), the hook pulling
   up on the top of the hole, the ridge held. Layers run across the fin (printed standing on one end), so the pull is
   along the layers.
2. The cap as a beam along its length, held at the eye in the middle and loaded evenly by the panels along both
   clips: the bending stress runs along the trap, across the layer lines, so it is checked against layer adhesion.
3. The clips' walls carrying the panels' pull, the bolts' bearing on the printed legs, and the corrugated sheet
   around the bolt holes (bearing and tear-out), which is likely the weakest link.
4. The antenna's boss on the ridge, levered by the whip: wind on the whip (a 30 m/s gust) and, as the peak, a branch or
   a hand pushing its tip sideways with 10 N. The boss bends as a tube (its outside, less the bore) at the roof; with
   the cap printed standing on one end that stress runs along the layers. The plate under the nut takes the prying
   load as shear round the hole.

Material numbers are typical datasheet values, not measured: PETG ~45 MPa along the layers, ~20 MPa across them
(layer adhesion, conservative), steady stress kept under 5 MPa for creep; corrugated polypropylene (coroplast) skins
assumed 0.25 mm each, polypropylene ~25 MPa tensile, ~15 MPa shear.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import trimesh
from matplotlib.path import Path as MPath
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

HERE = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
G = 9.81
PETG = dict(E=2100.0, nu=0.38, rho=1.27e-3, along=45.0, across=20.0, creep=5.0)   # MPa, g/mm3
SHEET = dict(skin=0.25, tensile=25.0, shear=15.0)                                  # coroplast, mm and MPa
MASS_G = dict(trap=60.0, card=15.0, esp32=10.0, camera=3.0, battery=400.0, led_strips=30.0, screws=5.0,
              radio=3.0, antenna=16.0)   # g, estimates (battery: planned; radio with its header; whip, bulkhead and pigtail)
WHIP_AREA = 990.0          # mm2, the whip's side area from its profile in build_housing.py (knurl, boot, whip, tip)
WHIP_CENTRE = 70.0         # mm, that area's centre above the whip's base
WIND = dict(v=30.0, rho=1.225e-12, cd=1.2)  # m/s gust, air in t/mm3 (so N from mm/s), drag of a cylinder
PEAK_N = 50.0


def fem_plane_stress(inside, h, t, fixed, load):
    """Linear-triangle plane stress on a grid of squares (each two triangles) whose centres are inside the shape.
    inside(x, y) -> bool array; fixed(x, y) -> bool; load(nodes) -> (node index array, force array (n, 2)).
    Returns nodes, triangles, displacement and von Mises stress per triangle (MPa)."""
    E, nu = PETG["E"], PETG["nu"]
    D = E / (1 - nu ** 2) * np.array([[1, nu, 0], [nu, 1, 0], [0, 0, (1 - nu) / 2]])
    xs, ys = np.meshgrid(np.arange(-40, 40, h), np.arange(-5, 40, h))
    cx, cy = xs + h / 2, ys + h / 2
    keep = inside(cx.ravel(), cy.ravel())
    ix, iy = np.meshgrid(np.arange(xs.shape[1]), np.arange(xs.shape[0]))
    ix, iy = ix.ravel()[keep], iy.ravel()[keep]
    key = {}
    nodes = []

    def nid(i, j):
        k = (i, j)
        if k not in key:
            key[k] = len(nodes)
            nodes.append((-40 + i * h, -5 + j * h))
        return key[k]

    tris = []
    for i, j in zip(ix, iy):
        a, b, c, d = nid(i, j), nid(i + 1, j), nid(i + 1, j + 1), nid(i, j + 1)
        tris += [(a, b, c), (a, c, d)]
    nodes, tris = np.array(nodes), np.array(tris)
    n = len(nodes)
    rows, cols, vals = [], [], []
    Bs = []
    for tri in tris:
        (x1, y1), (x2, y2), (x3, y3) = nodes[tri]
        A = 0.5 * ((x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1))
        b = np.array([y2 - y3, y3 - y1, y1 - y2]) / (2 * A)
        c = np.array([x3 - x2, x1 - x3, x2 - x1]) / (2 * A)
        B = np.zeros((3, 6))
        B[0, 0::2], B[1, 1::2], B[2, 0::2], B[2, 1::2] = b, c, c, b
        Bs.append(B)
        k = t * A * B.T @ D @ B
        dofs = np.ravel([[2 * v, 2 * v + 1] for v in tri])
        for r in range(6):
            for s_ in range(6):
                rows.append(dofs[r]); cols.append(dofs[s_]); vals.append(k[r, s_])
    K = coo_matrix((vals, (rows, cols)), shape=(2 * n, 2 * n)).tocsr()
    f = np.zeros(2 * n)
    li, lf = load(nodes)
    f[2 * li], f[2 * li + 1] = lf[:, 0], lf[:, 1]
    fix = fixed(nodes[:, 0], nodes[:, 1])
    free = np.setdiff1d(np.arange(2 * n), np.ravel([[2 * i, 2 * i + 1] for i in np.where(fix)[0]]))
    u = np.zeros(2 * n)
    u[free] = spsolve(K[free][:, free].tocsc(), f[free])
    vm = []
    for tri, B in zip(tris, Bs):
        sx, sy, txy = D @ B @ u[np.ravel([[2 * v, 2 * v + 1] for v in tri])]
        vm.append(math.sqrt(sx ** 2 - sx * sy + sy ** 2 + 3 * txy ** 2))
    return nodes, tris, u, np.array(vm)


def eye(p, force):
    """The fin in its own plane: z along the trap (x here), height above the ridge (y here)."""
    e = p["hanger"]
    r_top, cy = e["top"] / 2, e["height"] - e["top"] / 2   # the rounded top's centre, above the ridge
    base, hole = e["base"] / 2, e["hole"] / 2
    outline = MPath([(-base, -4), (base, -4), (r_top, cy), (-r_top, cy)])

    def inside(x, y):
        pts = np.c_[x, y]
        body = outline.contains_points(pts) | ((x ** 2 + (y - cy) ** 2) <= r_top ** 2) | ((y >= -4) & (y <= 0) & (abs(x) <= base))
        return body & ((x ** 2 + (y - cy) ** 2) > hole ** 2) & (y >= -4)

    def load(nodes):   # the hook bears on the top half of the hole, as a cosine, pulling up
        x, y = nodes[:, 0], nodes[:, 1]
        r = np.hypot(x, y - cy)
        ring = np.where((r < hole + 0.3) & (r > hole - 0.3) & (y > cy))[0]
        w = np.clip((y[ring] - cy) / hole, 0, None)
        w = w / w.sum()
        return ring, np.c_[np.zeros(len(ring)), force * w]

    nodes, tris, u, vm = fem_plane_stress(inside, 0.25, e["thick"], lambda x, y: y <= -3.99, load)
    return nodes, tris, u, vm


def section_properties(p):
    """The cap's cross-section (between bolt holes), for bending along the trap."""
    m = trimesh.load(HERE / "housing.stl")
    s = m.section(plane_origin=[0, 0, 25.0], plane_normal=[0, 0, 1])
    polys = s.to_2D(to_2D=np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, -25.0], [0, 0, 0, 1]]))[0].polygons_full
    A = Iy = Sy = 0.0
    for poly in polys:   # shapely polygons: area-weighted sums via triangulation-free formulas
        for ring, sign in [(np.array(poly.exterior.coords), 1)] + [(np.array(r.coords), -1) for r in poly.interiors]:
            x, y = ring[:, 0], ring[:, 1]
            cross = x[:-1] * y[1:] - x[1:] * y[:-1]
            a = 0.5 * cross.sum()
            sa = abs(a) * sign
            cyy = ((y[:-1] + y[1:]) * cross).sum() / (6 * a)
            iyy = abs(((y[:-1] ** 2 + y[:-1] * y[1:] + y[1:] ** 2) * cross).sum() / 12) * sign
            A += sa; Sy += sa * cyy; Iy += iyy
    yc = Sy / A
    I = Iy - A * yc ** 2
    ys = np.concatenate([np.array(pg.exterior.coords)[:, 1] for pg in polys])
    return A, I, yc, ys.min(), ys.max(), m.volume


def main():
    p = json.loads((HERE / "housing.json").read_text())
    A, I, yc, ymin, ymax, vol = section_properties(p)
    cap_g = vol * PETG["rho"]
    # the drawer and its printed clamps and cover, where they've been built
    printed = [HERE / f for f in ("drawer.stl", "camera_cover.stl", "led_clamp.stl", "radio_clamp.stl")] + [HERE / "esp32_clamp.stl"] * 4
    drawer_g = sum(trimesh.load(f).volume for f in printed if f.exists()) * PETG["rho"]
    steady_n = (cap_g + drawer_g + sum(MASS_G.values())) * G / 1000
    out = {"masses_g": dict(MASS_G, cap=round(cap_g), drawer_and_clamps=round(drawer_g)), "steady_N": round(steady_n, 1), "peak_N": PEAK_N, "checks": {}}

    # 1. the eye
    res = {}
    for name, F in (("steady", steady_n), ("peak", PEAK_N)):
        nodes, tris, u, vm = eye(p, F)
        res[name] = (nodes, tris, u, vm)
        out["checks"][f"eye, {name}"] = dict(max_von_mises_MPa=round(float(vm.max()), 2),
                                             allowed_MPa=PETG["creep"] if name == "steady" else PETG["along"],
                                             top_moves_mm=round(float(np.abs(u[1::2]).max()), 4))
    # 2. the cap as a beam: held at the middle, loaded evenly along its length, so each half is a cantilever
    L = p["length"]
    for name, F in (("steady", steady_n), ("peak", PEAK_N)):
        M = F / 2 * (L / 2) / 2                              # N mm at the middle
        sigma = M * max(ymax - yc, yc - ymin) / I
        out["checks"][f"cap bending along the trap (across layers), {name}"] = dict(
            moment_Nmm=round(M), max_MPa=round(sigma, 3), allowed_MPa=PETG["creep"] if name == "steady" else PETG["across"])
    # 3. clips, bolts, sheet: each side carries half, spread along 278 mm or over 5 bolts
    th = math.radians(p["panel_angle"])
    for name, F in (("steady", steady_n), ("peak", PEAK_N)):
        side = F / 2 / math.sin(th)                          # along the panel, per side
        wall = side / L / 2.0                                # MPa in the 2 mm wall, per mm of length
        per_bolt = side / 5
        bolt = 3.0
        leg_bearing = per_bolt / (2 * 2.6 * bolt)            # the bolt on both printed legs
        sheet_bearing = per_bolt / (bolt * 2 * SHEET["skin"])
        tear = per_bolt / (2 * 18.0 * 2 * SHEET["skin"])     # shear-out: two planes, 18 mm to the edge, both skins
        out["checks"][f"clips and sheet, {name}"] = dict(
            per_side_N=round(side, 1), wall_MPa=round(wall, 3), per_bolt_N=round(per_bolt, 1),
            leg_bearing_MPa=round(leg_bearing, 2), sheet_bearing_MPa=round(sheet_bearing, 1),
            sheet_tear_out_MPa=round(tear, 2), sheet_bearing_allowed_MPa=SHEET["tensile"], sheet_shear_allowed_MPa=SHEET["shear"])
    # 4. the antenna's boss, levered by the whip
    a = p.get("antenna")
    if a:
        lever0 = a["whip_base"] - a["boss_top"]               # from the boss's top to the whip's base
        wind = 0.5 * WIND["rho"] * (WIND["v"] * 1000) ** 2 * WIND["cd"] * WHIP_AREA   # N (t/mm3 * (mm/s)^2 * mm2)
        root = a["boss_top"] - (a["boss"] / 2) * (p["apex"] - p["bottom"]) / p["corner"]   # where the boss leaves the roof
        D, d = a["boss"], a["bore"]
        Z = math.pi * (D ** 4 - d ** 4) / (32 * D)          # the tube's section modulus
        for name, F, arm in (("steady (30 m/s gust on the whip)", wind, lever0 + WHIP_CENTRE), ("peak (10 N on the whip's tip)", 10.0, lever0 + 170.0)):
            M_top = F * arm                                  # at the plate
            M_root = F * (arm + a["boss_top"] - root)        # where the boss meets the roof
            pry = M_top / (a["sma"]["washer"][0] / 2)        # the washer's edge prying on the plate
            shear = pry / (math.pi * a["hole"] * a["plate"])
            out["checks"][f"antenna boss, {name}"] = dict(
                force_N=round(F, 2), moment_at_roof_Nmm=round(M_root), boss_bending_MPa=round(M_root / Z, 2),
                plate_shear_MPa=round(shear, 2), allowed_MPa=PETG["creep"] if name.startswith("steady") else PETG["along"],
                plate_shear_allowed_MPa=round(PETG["along"] / 2, 1))
    out["section"] = dict(area_mm2=round(A), I_mm4=round(I), centroid_y=round(yc, 1))
    (HERE / "strength.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))

    # the eye's stress at the peak load
    nodes, tris, u, vm = res["peak"]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    tp = ax.tripcolor(nodes[:, 0], nodes[:, 1], tris, facecolors=vm, cmap="magma", shading="flat")
    fig.colorbar(tp, ax=ax, label="von Mises stress, MPa")
    ax.set_aspect("equal")
    ax.set_title(f"Hanger eye at {PEAK_N:.0f} N (5 kg): max {vm.max():.2f} MPa; PETG ~{PETG['along']:.0f} MPa along the layers")
    ax.set_xlabel("along the trap, mm"); ax.set_ylabel("above the ridge, mm")
    fig.tight_layout()
    fig.savefig(HERE / "strength.png", dpi=110)


if __name__ == "__main__":
    main()
