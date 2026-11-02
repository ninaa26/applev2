"""Rain simulation for the housing on the trap: where wind-driven rain lands, and where the water runs and drips.

    .venv/bin/python tools/simulate_rain.py

(.venv from tools/requirements-sim.txt.) Reads housing.json, housing.stl and housing.glb; writes rain.json and rain.png.

The model: the cap (housing.stl), the drawer with its end plate and what it carries (housing.glb), the antenna on the
ridge with its bulkhead (housing.glb's fixed_ parts), the two roof panels as 3 mm sheets from the floor's edges up into
the clips, the floor, and the sticky card. Two stages:
1. Rain: parallel rays from straight down to 60° off vertical (wind-driven), from 12 directions around, on a 3 mm
   grid. Each ray wets the first surface it hits. Checked: does any rain reach the inside of the cap (the sealed space:
   above the drawer's floor, behind the hatch's frame, where the gasket seals), how much lands on the end plate or in
   the gap round it under the hood (outside the seal), and how much reaches the card through the trap's open ends (as
   it would on the trap without a cap).
2. Run-off: drops start on the wet outside of the cap and flow downhill over the surfaces (0.5 mm steps, kept on the
   surface), until they reach a surface facing down, where they drip; each drip falls straight down, and if it lands
   on the cap or a panel it runs on from there (up to six times). Checked: where the drips end up (outside the trap,
   on its floor or card inside, on the camera), whether any drop's path crosses a clip's bolt head (the hole and
   a washer around it), a way into the gap between the clip and the panel, and how many reach the antenna bulkhead's
   seal (its nut and washer on the boss, where the O-ring keeps water out). Drops also start on the wet whip.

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
    glb = trimesh.load(HERE / "housing.glb")                  # the drawer, its plate, and what rides on it
    parts["drawer"] = trimesh.util.concatenate([glb.geometry[n].copy().apply_transform(glb.graph.get(n)[0])
                                                for n in glb.graph.nodes_geometry if not n.startswith(("housing", "fixed_", "content_radio"))])
    # the antenna and its bulkhead, outside; the radio and the pigtail sit in the sealed space, where only a leak could
    # reach them (and the drawer's floor and the cap's inside are there to show one), so they're left out: their
    # ~45,000 small triangles slowed the run-off's surface search about tenfold
    ant = [n for n in glb.graph.nodes_geometry if n.startswith("fixed_") and not n.startswith(("fixed_cable", "fixed_shrink"))]
    if ant:
        parts["antenna"] = trimesh.util.concatenate([glb.geometry[n].copy().apply_transform(glb.graph.get(n)[0]) for n in ant])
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
    hatch = p.get("hatch", {})
    seal_z = L / 2 - hatch.get("hood", 0) - hatch.get("plate", 0) if hatch else L / 2   # the frame's face, where the gasket seals
    base = math.radians(p["pitch"])
    def in_outline(q):
        """Inside the cap's walls (their inner faces, less 0.3 mm), above the drawer floor's top, below the solid spine."""
        y, x = q[:, 1], q[:, 0]
        x_in = p["corner"] - 2.0 / math.sin(base) - (y - p["bottom"]) / math.tan(base)
        return (y > floor + 2.0) & (y < p["apex"] - p.get("hanger", {}).get("spine", 0)) & (np.abs(x) < x_in - 0.3)
    ant_p = p.get("antenna")
    def in_bore(q):
        """In the antenna boss's bore, under its plate: inside the cap too."""
        if not ant_p:
            return np.zeros(len(q), bool)
        r = np.hypot(q[:, 0], q[:, 2] - ant_p["at"])
        return (r < ant_p["bore"] / 2) & (q[:, 1] > p["apex"] - 20) & (q[:, 1] < ant_p["shoulder"])
    def inside_cap(q):
        return (in_outline(q) | in_bore(q)) & (q[:, 2] > -L / 2) & (q[:, 2] < seal_z)   # the sealed space: behind the gasket
    def at_plate(q):
        return in_outline(q) & (q[:, 2] >= seal_z) & (q[:, 2] < L / 2)    # on the end plate or in the gap round it
    def inside_trap(q):
        y, x, z = q[:, 1], q[:, 0], q[:, 2]
        half = W - (W - p["gap"] / 2) * y / p["edge"]
        return (y > 0) & (y < floor) & (np.abs(x) < half) & (np.abs(z) < 227 / 2)

    # 1. rain
    xs, zs = np.meshgrid(np.arange(-115, 115, 3.0), np.arange(-L / 2 - 20, L / 2 + 20, 3.0))
    hits = {"inside the cap": 0, "card": 0, "rays": 0, "plate": 0}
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
            hits["plate"] += int(at_plate(back).sum())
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
    if "antenna" in names:                                  # and rain on the whip, which runs down it to the bulkhead
        wa = np.where((owner == names.index("antenna")) & wet & (scene.face_normals[:, 1] > -0.15))[0]
        start = np.r_[start, wa[rng.choice(len(wa), size=min(100, len(wa)), replace=False)]]
    pts = scene.triangles_center[start] + scene.face_normals[start] * 0.05
    path = [pts.copy()]
    lip_y = p["edge"] + p.get("drip", {}).get("up", 0) * math.sin(th) + 1   # above here: run-off from the roof; below: rain on the clip itself
    from_above = pts[:, 1] > lip_y
    bolts = []
    for sx in (-1, 1):
        u = np.array([sx * math.cos(th), -math.sin(th), 0])
        c0 = np.array([sx * p["gap"] / 2, p["edge"], 0]) + 18 * u
        v = np.array([sx * math.sin(th), math.cos(th), 0])
        n_b = int((L - 30) // 50)
        for k in range(n_b + 1):
            bolts.append((c0 + np.array([0, 0, (k - n_b / 2) * 50]), v))
    crossed_bolt = np.zeros(len(pts), bool)
    at_seal = np.zeros(len(pts), bool)                      # reached the bulkhead's nut and washer on the boss
    held = np.zeros(len(pts), bool)                         # reached the O-ring and was held back by it
    crossed_at = np.full((len(pts), 3), np.nan)
    g = np.array([0, -1.0, 0])
    runs_on = {names.index(n) for n in ("cap", "drawer", "left panel", "right panel", "antenna") if n in names}   # a drip landing here keeps running

    def flow(alive):
        """Run the alive drops downhill until each drips; returns where each dripped (nan if it never did)."""
        drip = np.full((len(pts), 3), np.nan)
        for _ in range(1500):
            if not alive.any():
                break
            q, _, tri = trimesh.proximity.closest_point(scene, pts[alive])
            n = scene.face_normals[tri]
            gt = g - (n @ g)[:, None] * n                   # gravity along the surface
            mag = np.linalg.norm(gt, axis=1)
            idx = np.where(alive)[0]
            drops = n[:, 1] < -0.15                          # under a down-facing surface: it drips
            drip[idx[drops]] = q[drops] + n[drops] * 0.25    # just below that surface, in the air
            alive[idx[drops]] = False
            go = ~drops
            flat = go & (mag < 0.05)                         # a flat spot facing up: the water spreads until it finds a slope
            way = gt / np.maximum(mag, 1e-9)[:, None]
            if flat.any():
                a = rng.uniform(0, 2 * math.pi, flat.sum())
                way[flat] = np.c_[np.cos(a), np.zeros(flat.sum()), np.sin(a)]
            pts[idx[go]] = q[go] + way[go] * 0.5 + n[go] * 0.02
            for c, v in bolts:                              # within a bolt hole's radius (+ a washer), on the clip's outside
                d = pts[idx[go]] - c
                along = d @ v                               # out of the panel: the head is on the clip's outer face
                radial = np.linalg.norm(d - along[:, None] * v, axis=1)
                hit = (radial < 1.7 + 3.5) & (along > 0) & (along < t + 0.25 + 2.6 + 4)
                first = idx[go][hit & ~crossed_bolt[idx[go]]]
                crossed_at[first] = pts[first]
                crossed_bolt[idx[go]] |= hit
            if ant_p:
                # the squeezed O-ring closes the thread's 0.1 mm gap in the hole, but its mesh overlaps the thread's and a
                # 0.5 mm step slips down between them: a drop under the washer, in the countersink or the hole, is held
                # back by the ring and runs off over the washer's rim onto the boss instead
                q2 = pts[idx[go]]
                dx, dz = q2[:, 0], q2[:, 2] - ant_p["at"]
                r = np.hypot(dx, dz)
                past = (r < ant_p["csk"] / 2 + 0.3) & (q2[:, 1] < ant_p["boss_top"] + ant_p["seat"]) & (q2[:, 1] > ant_p["shoulder"] - 1)
                if past.any():
                    k = idx[go][past]
                    rim = ant_p["sma"]["washer"][0] / 2 + 0.3
                    u = np.c_[dx[past], dz[past]] / np.maximum(r[past], 1e-6)[:, None]
                    pts[k] = np.c_[u[:, 0] * rim, np.full(len(k), ant_p["boss_top"] + 0.05), ant_p["at"] + u[:, 1] * rim]
                    held[k] = True
                    q2 = pts[idx[go]]
                at_seal[idx[go]] |= (np.hypot(q2[:, 0], q2[:, 2] - ant_p["at"]) < ant_p["sma"]["washer"][0] / 2 + 1.0) & (np.abs(q2[:, 1] - ant_p["boss_top"] - 1.0) < 2.5)
            path.append(pts.copy())
        return drip

    def land(q):
        """A drop falling straight down from q (already in the air, just under the surface it dripped from): the
        triangle it hits (-1 for the ground) and where."""
        o = q
        tri = ray.intersects_first(o[None], np.array([[0, -1.0, 0]]))[0]
        if tri < 0:
            return -1, np.array([q[0], 0.0, q[2]])
        n, v0 = scene.face_normals[tri], scene.triangles[tri][0]
        return tri, o + np.array([0, -1.0, 0]) * ((n @ (v0 - o)) / (n @ np.array([0, -1.0, 0])))

    leaks = []
    landed = {"outside the trap": 0, "on the trap's floor or card, inside": 0, "on the camera": 0, "stuck (no drip)": 0}
    land_pts = []
    alive = np.ones(len(pts), bool)
    unfinished = np.zeros(len(pts), bool)
    for stage in range(6):                                  # drip, land, run again: down the clip and the panel
        drip = flow(alive)
        unfinished |= alive                                 # never dripped in this stage's steps
        alive = np.zeros(len(pts), bool)
        for i_d in np.where(~np.isnan(drip[:, 0]))[0]:
            q = drip[i_d]
            tri, at = land(q)
            inside = abs(at[0]) < W - (W - p["gap"] / 2) * max(at[1], 0) / p["edge"] and abs(at[2]) < 113.5 and at[1] < floor
            if tri >= 0 and owner[tri] in runs_on and not inside and at[1] > 0.5 and stage < 5:
                pts[i_d] = at + scene.face_normals[tri] * 0.05
                alive[i_d] = True
                continue
            land_pts.append(at)
            rec = dict(started=[round(float(v), 1) for v in path[0][i_d]], dripped=[round(float(v), 1) for v in q], landed=[round(float(v), 1) for v in at])
            rec["trace"] = [[round(float(v), 1) for v in snap[i_d]] for snap in path[::40]]
            if abs(at[0]) < p["hole_across"] / 2 + 3 and abs(at[2] - p["cam_z"]) < p["hole_along"] / 2 + 3 and floor - 3 < at[1] < floor + 10:
                landed["on the camera"] += 1
                leaks.append(dict(rec, kind="camera"))
            elif inside and (tri < 0 or owner[tri] in (names.index("card"), names.index("floor"))):
                landed["on the trap's floor or card, inside"] += 1
                leaks.append(dict(rec, kind="inside"))
            else:
                landed["outside the trap"] += 1
        if not alive.any():
            break
    for i_d in np.where(alive | unfinished)[0]:             # still running when the simulation stops: where are they
        at = pts[i_d]
        inside = abs(at[0]) < W - (W - p["gap"] / 2) * max(at[1], 0) / p["edge"] and at[1] < floor
        landed["on the trap's floor or card, inside" if inside else "outside the trap"] += 1
    landed["stuck (no drip)"] = int(len(pts) - sum(landed.values()))
    out = dict(rain=dict(directions=49, rays_that_hit=hits["rays"], reached_inside_the_cap=hits["inside the cap"],
                         on_the_end_plate_or_its_gap_under_the_hood=hits["plate"],
                         reached_the_card_through_the_open_ends=hits["card"]),
               runoff=dict(drops=len(pts), landed=landed, crossed_a_bolt_hole=int(crossed_bolt.sum()),
                           crossed_from_above_the_drip_edge=int((crossed_bolt & from_above).sum()),
                           crossed_after_rain_hit_the_clip_directly=int((crossed_bolt & ~from_above).sum()),
                           reached_the_antenna_seal=int(at_seal.sum()), held_by_the_o_ring=int(held.sum()), leaks=leaks),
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
