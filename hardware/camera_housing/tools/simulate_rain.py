"""Rain simulation for the housing on the trap: where wind-driven rain lands, and where the water runs and drips.

    .venv/bin/python tools/simulate_rain.py

(.venv from tools/requirements-sim.txt.) Reads housing.json and housing.stl; writes rain.json and rain.png.

The model: the cap (housing.stl), the two roof panels as 3 mm sheets from the floor's edges up into the clips, the
floor, and the sticky card. Two stages:
1. Rain: parallel rays from straight down to 60° off vertical (wind-driven), from 12 directions around, on a 3 mm
   grid. Each ray wets the first surface it hits. Checked: does any rain reach the inside of the cap (through the
   camera hole), and how much reaches the card through the trap's open ends (as it would on the trap without a cap).
2. Run-off: drops start on the wet outside of the cap and flow downhill over the surfaces (0.5 mm steps, kept on the
   surface), until they reach a surface facing down, where they drip; each drip falls straight down. Checked: where
   the drips land (outside the trap, on its floor or card inside, on the camera), and whether any drop's path crosses
   a clip's bolt hole, a way into the gap between the clip and the panel.

Not modelled: water creeping through FDM layer lines (print with enough walls, or seal), wicking along the 0.25 mm gap
between a clip and its panel, condensation inside, splashes. These are for the real hose test.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent.parent
W = 97.5
CARD = (87.0, 99.0)


def slab(p0, p1, thick, normal, length):
    """A sheet from p0 to p1 (x, y) with thickness along `normal`, the trap's length along z."""
    p0, p1, n = np.array(p0), np.array(p1), np.array(normal) * thick
    pts2 = [p0, p1, p1 + n, p0 + n]
    verts = [(x, y, z) for z in (-length / 2, length / 2) for x, y in pts2]
    return trimesh.convex.convex_hull(np.array(verts))


def main():
    p = json.loads((HERE / "housing.json").read_text())
    cap = trimesh.load(HERE / "housing.stl")
    L, th, t = p["length"], math.radians(p["panel_angle"]), p["sheet"]
    parts = {"cap": cap}
    for sx, name in ((-1, "left panel"), (1, "right panel")):
        out = (sx * math.sin(th), math.cos(th))
        parts[name] = slab((sx * W, 0.0), (sx * p["gap"] / 2, p["edge"]), t, out, L)
    parts["floor"] = trimesh.creation.box((2 * W, 0.8, 227.0), trimesh.transformations.translation_matrix((0, -0.4, 0)))
    card = trimesh.creation.box((2 * CARD[0], 0.2, 2 * CARD[1]), trimesh.transformations.translation_matrix((0, 0.1, 0)))
    parts["card"] = card
    names = list(parts)
    scene = trimesh.util.concatenate([parts[n] for n in names])
    owner = np.concatenate([[i] * len(parts[n].faces) for i, n in enumerate(names)])
    ray = trimesh.ray.ray_triangle.RayMeshIntersector(scene)

    # regions: inside the cap (air within its outer triangle, above the floor's underside) and inside the trap
    floor = p["floor"]
    def inside_cap(q):
        y, x, z = q[:, 1], q[:, 0], q[:, 2]
        half = p["corner"] * (p["apex"] - y) / (p["apex"] - floor)
        return (y > floor + 2.0) & (y < p["apex"]) & (np.abs(x) < half) & (np.abs(z) < L / 2)   # above the floor's top: the cap's own air
    def inside_trap(q):
        y, x, z = q[:, 1], q[:, 0], q[:, 2]
        half = W - (W - p["gap"] / 2) * y / p["edge"]
        return (y > 0) & (y < floor) & (np.abs(x) < half) & (np.abs(z) < 227 / 2)

    # 1. rain
    xs, zs = np.meshgrid(np.arange(-115, 115, 3.0), np.arange(-L / 2 - 20, L / 2 + 20, 3.0))
    hits = {"inside the cap": 0, "card": 0, "rays": 0}
    inside_at = []
    wet = np.zeros(len(scene.faces), bool)
    for zen in (0, 15, 30, 45, 60):
        for az in (range(0, 360, 30) if zen else [0]):
            d = np.array([math.sin(math.radians(zen)) * math.cos(math.radians(az)), -math.cos(math.radians(zen)),
                          math.sin(math.radians(zen)) * math.sin(math.radians(az))])
            # start each ray 400 mm up-wind of the point it would reach at y = 0
            o = np.c_[xs.ravel(), np.zeros(xs.size), zs.ravel()] - d * (400 / -d[1])
            tri = ray.intersects_first(o, np.tile(d, (len(o), 1)))
            got = tri >= 0
            hits["rays"] += int(got.sum())
            if not got.any():
                continue
            wet[tri[got]] = True
            back = scene.triangles_center[tri[got]] - d * 0.3   # just in front of the wet surface
            ins = inside_cap(back)
            hits["inside the cap"] += int(ins.sum())
            inside_at += [dict(at=[round(float(v), 1) for v in c], facing=[round(float(v), 2) for v in nrm], rain=[zen, az])
                          for c, nrm in zip(scene.triangles_center[tri[got]][ins], scene.face_normals[tri[got]][ins])]
            hits["card"] += int((owner[tri[got]] == names.index("card")).sum())

    # 2. run-off from the wet outside of the cap
    cap_faces = np.where((owner == names.index("cap")) & wet)[0]
    cn = scene.face_normals[cap_faces]
    c_ = scene.triangles_center[cap_faces]
    half_out = W - (W - p["gap"] / 2) * c_[:, 1] / p["edge"] + t / math.sin(th)   # the panels' outer faces
    outside = (c_[:, 1] > floor) | (np.abs(c_[:, 0]) > half_out)
    top = cap_faces[(cn[:, 1] > 0.2) & outside]             # wet, facing up-ish, on the outside: where rain on the cap starts
    # (the clips' inner legs, inside the trap, also get wet: rain blown in through the trap's open ends, as on any delta trap)
    rng = np.random.default_rng(1)
    start = top[rng.choice(len(top), size=min(400, len(top)), replace=False)]
    pts = scene.triangles_center[start] + scene.face_normals[start] * 0.05
    alive = np.ones(len(pts), bool)
    path = [pts.copy()]
    bolts = []
    for sx in (-1, 1):
        u = np.array([sx * math.cos(th), -math.sin(th), 0])
        c0 = np.array([sx * p["gap"] / 2, p["edge"], 0]) + 18 * u
        v = np.array([sx * math.sin(th), math.cos(th), 0])
        n_b = int((L - 30) // 50)
        for k in range(n_b + 1):
            bolts.append((c0 + np.array([0, 0, (k - n_b / 2) * 50]), v))
    crossed_bolt = np.zeros(len(pts), bool)
    drip = np.full((len(pts), 3), np.nan)
    g = np.array([0, -1.0, 0])
    for _ in range(900):
        if not alive.any():
            break
        q, _, tri = trimesh.proximity.closest_point(scene, pts[alive])
        n = scene.face_normals[tri]
        gt = g - (n @ g)[:, None] * n                       # gravity along the surface
        mag = np.linalg.norm(gt, axis=1)
        idx = np.where(alive)[0]
        drops = (n[:, 1] < -0.15) | (mag < 0.05)            # under a down-facing surface, or flat: it drips
        drip[idx[drops]] = q[drops]
        alive[idx[drops]] = False
        go = ~drops
        step = q[go] + gt[go] / mag[go, None] * 0.5 + n[go] * 0.02
        pts[idx[go]] = step
        for c, v in bolts:                                  # within a bolt hole's radius, on the clip's outside
            d = pts[idx[go]] - c
            radial = np.linalg.norm(d - (d @ v)[:, None] * v, axis=1)
            crossed_bolt[idx[go]] |= radial < 1.7 + 0.5
        path.append(pts.copy())
    left_on = alive.sum()
    # where each drip lands
    leaks = []
    landed = {"outside the trap": 0, "on the trap's floor or card, inside": 0, "on the camera": 0, "stuck (no drip)": int(left_on)}
    land_pts = []
    for i_d, q in zip(np.where(~np.isnan(drip[:, 0]))[0], drip[~np.isnan(drip[:, 0])]):
        o = q + np.array([0, -0.2, 0])
        tri = ray.intersects_first(o[None], np.array([[0, -1.0, 0]]))[0]
        at = scene.triangles_center[tri] if tri >= 0 else np.array([q[0], 0, q[2]])
        land_pts.append(at)
        inside = abs(at[0]) < W - (W - p["gap"] / 2) * max(at[1], 0) / p["edge"] and abs(at[2]) < 113.5 and at[1] < floor
        if abs(at[0]) < p["hole_across"] / 2 + 3 and abs(at[2] - p["cam_z"]) < p["hole_along"] / 2 + 3 and floor - 3 < at[1] < floor + 10:
            landed["on the camera"] += 1
            leaks.append(dict(kind="camera", started=[round(float(v), 1) for v in path[0][i_d]], dripped=[round(float(v), 1) for v in q], landed=[round(float(v), 1) for v in at]))
        elif inside and (tri < 0 or owner[tri] in (names.index("card"), names.index("floor"))):
            landed["on the trap's floor or card, inside"] += 1
            leaks.append(dict(kind="inside", started=[round(float(v), 1) for v in path[0][i_d]], dripped=[round(float(v), 1) for v in q], landed=[round(float(v), 1) for v in at]))
        else:
            landed["outside the trap"] += 1
    out = dict(rain=dict(directions=49, rays_that_hit=hits["rays"], reached_inside_the_cap=hits["inside the cap"],
                         reached_the_card_through_the_open_ends=hits["card"]),
               runoff=dict(drops=len(pts), landed=landed, crossed_a_bolt_hole=int(crossed_bolt.sum()), leaks=leaks),
               rain_inside_the_cap_at=inside_at,
               verdict=("no rain reaches the inside of the cap, and the run-off drips off outside"
                        if hits["inside the cap"] == 0 and landed["on the trap's floor or card, inside"] == 0 and landed["on the camera"] == 0
                        else "water gets in: see the counts"))
    (HERE / "rain.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))

    # picture: looking along the trap, the run-off paths and where they drip
    P = np.array(path)
    fig, ax = plt.subplots(figsize=(8, 7))
    sec = cap.section(plane_origin=[0, 0, 25], plane_normal=[0, 0, 1])
    for poly in sec.discrete:
        ax.fill(poly[:, 0], poly[:, 1], color="#bbb")
    for sx in (-1, 1):
        o = np.array((sx * math.sin(th), math.cos(th))) * t
        ax.fill([sx * W, sx * p["gap"] / 2, sx * p["gap"] / 2 + o[0], sx * W + o[0]], [0, p["edge"], p["edge"] + o[1], o[1]], color="#d23a2e", alpha=.6)
    ax.plot([-CARD[0], CARD[0]], [0.3, 0.3], color="#1e9a53", lw=3)
    for i in range(0, P.shape[1], 4):
        ax.plot(P[:, i, 0], P[:, i, 1], color="#1a73d9", lw=0.5, alpha=0.5)
    if land_pts:
        lp = np.array(land_pts)
        ax.scatter(lp[:, 0], lp[:, 1], s=6, color="#0b4fa8", zorder=3, label="where drips land")
    ax.set_aspect("equal"); ax.set_xlim(-130, 130); ax.set_ylim(-10, 215); ax.legend(loc="upper right")
    inside_n = landed["on the trap's floor or card, inside"] + landed["on the camera"]
    ax.set_title(f"Run-off from the cap: {landed['outside the trap']} of {len(pts)} drops drip outside the trap, {inside_n} inside")
    fig.tight_layout()
    fig.savefig(HERE / "rain.png", dpi=110)


if __name__ == "__main__":
    main()
