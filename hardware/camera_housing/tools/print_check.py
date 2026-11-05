"""Printability of every printed part, from the STLs that build_housing.py writes.

For each part, in the orientation the README's print table gives it:
- one closed solid (watertight, consistent winding, one body);
- wall thickness: points scattered over the surface, each with a ray cast straight in through the part; where the
  ray comes out again closer than 0.8 mm (two 0.4 mm lines) the wall is thin. Thin points are grouped into patches,
  and each patch is reported with where it is, so tapered tips (a ridge, a lip's edge) can be told from real walls;
- overhangs: surface facing down more than 45 deg from upright, not on the bed, grouped into patches; a patch whose
  every point is within 2.5 mm of an edge where it's held up (a wall that carries on below it), or held on two sides
  no more than 10 mm apart, prints as a short ledge or a bridge, and anything further out needs supports;
- size on the bed and height.

Run with the simulation venv (trimesh): .venv/bin/python tools/print_check.py. Writes print_check.json.
"""
import json
import math
from pathlib import Path

import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent.parent
THIN = 0.8
OVERHANG = 45.0
FACETS = 2.0       # the STL's facets on a 45 deg curve or cone come out a degree or two steeper
BRIDGE = 10.0      # held on two sides this far apart or less, a flat face bridges
REACH = 2.5        # how far a face may overhang from where it's held up and still print without supports
# the print table's orientations: the axis that points up on the printer
PARTS = {
    "housing": (0, 0, 1),        # standing on its closed far end
    "drawer": (0, 0, -1),        # standing on its end plate's outer face
    "camera_cover": None,        # flat parts: whichever face of the thin axis sits flattest on the bed
    "esp32_clamp": None,
    "led_clamp": None,
    "radio_clamp": None,
    "pull_tab": None,
    "sensor_fin": (0, 1, 0),     # standing on its bottom end
}


def patches(points, cell):
    """Group points into patches that touch (grid cells of size `cell`, 26-connected); returns a label per point."""
    keys = np.floor(points / cell).astype(int)
    uniq, inv = np.unique(keys, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    index = {tuple(k): i for i, k in enumerate(uniq)}
    parent = list(range(len(uniq)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    offs = [(a, b, c) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1) if (a, b, c) != (0, 0, 0)]
    for i, k in enumerate(uniq):
        for o in offs:
            j = index.get((k[0] + o[0], k[1] + o[1], k[2] + o[2]))
            if j is not None:
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[ri] = rj
    roots = np.array([find(i) for i in range(len(uniq))])
    return roots[inv]


def flat_up(m):
    """For a flat part: the thin axis, pointing whichever way leaves the most area flat on the bed."""
    ax = int(np.argmin(m.extents))
    best = None
    for s in (1, -1):
        up = np.zeros(3)
        up[ax] = s
        h = m.vertices @ up
        on_bed = (m.face_normals @ up < -0.99) & (m.triangles_center @ up < h.min() + 0.05)
        area = m.area_faces[on_bed].sum()
        if best is None or area > best[1]:
            best = (up, area)
    return best[0]


def check(name, up):
    m = trimesh.load(HERE / f"{name}.stl")
    up = flat_up(m) if up is None else np.array(up, float)
    out = dict(watertight=bool(m.is_watertight), winding=bool(m.is_winding_consistent),
               bodies=len(m.split(only_watertight=False)), volume_cm3=round(m.volume / 1000, 2), up=up.tolist())
    h = m.vertices @ up
    out["height_mm"] = round(float(np.ptp(h)), 1)
    side = [a for a in range(3) if abs(up[a]) < 0.5]
    out["on_the_bed_mm"] = [round(float(m.extents[a]), 1) for a in side]

    # wall thickness
    n_pts = int(min(200_000, max(20_000, m.area * 20)))     # about 20 points a mm², at most 200,000
    pts, fi = trimesh.sample.sample_surface(m, n_pts, seed=1)
    nrm = m.face_normals[fi]
    ray = trimesh.ray.ray_triangle.RayMeshIntersector(m)
    o = pts - nrm * 1e-3
    loc, ri, _ = ray.intersects_location(o, -nrm, multiple_hits=False)
    t = np.full(len(pts), np.inf)
    t[ri] = np.linalg.norm(loc - o[ri], axis=1)
    thin = t < THIN
    per_pt = m.area / len(pts)
    found = []
    if thin.any():
        lab = patches(pts[thin], 1.0)
        for L in np.unique(lab):
            sel = np.where(thin)[0][lab == L]
            if len(sel) * per_pt < 0.5:                       # under half a mm²: a sliver at an edge
                continue
            q = pts[sel]
            found.append(dict(at=q.mean(0).round(1).tolist(), area_mm2=round(len(sel) * per_pt, 1),
                              min_mm=round(float(t[sel].min()), 2), median_mm=round(float(np.median(t[sel])), 2),
                              size_mm=np.ptp(q, axis=0).round(1).tolist()))
    found.sort(key=lambda d: -d["area_mm2"])
    out["thin"] = found

    # overhangs: each patch of faces facing down more than 45 deg, and how far it reaches from where it's held up. An
    # edge of the patch is held where the face next to it runs on downward (a wall under the ledge); where it turns
    # up, the edge is free. A point of the patch more than REACH from every held edge needs supports; one within it
    # prints as a short ledge or, held on both sides, a bridge
    nz = m.face_normals @ up
    cz = m.triangles_center @ up
    down = (nz < -math.sin(math.radians(OVERHANG + FACETS))) & (cz > h.min() + 0.3)
    over, fine = [], []
    if down.any():
        adj, adj_edges = m.face_adjacency, m.face_adjacency_edges
        both = np.all(down[adj], axis=1)
        for comp in trimesh.graph.connected_components(adj[both], nodes=np.where(down)[0]):
            comp = np.asarray(comp)
            area = float(m.area_faces[comp].sum())
            if area < 1.0:
                continue
            inside = np.zeros(len(m.faces), bool)
            inside[comp] = True
            rim = inside[adj[:, 0]] ^ inside[adj[:, 1]]          # edges between the patch and the rest
            held = []
            for (f0, f1), e in zip(adj[rim], adj_edges[rim]):
                other = f1 if inside[f0] else f0
                lowest = (m.vertices[m.faces[other]] @ up).min()
                if lowest < (m.vertices[e] @ up).min() - 1e-3:   # the face beyond runs on down: this edge is held
                    a, b = m.vertices[e]
                    held.append(a + np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) / 0.25) + 1))[:, None] * (b - a))
            pts_p = np.r_[m.triangles_center[comp], m.vertices[np.unique(m.faces[comp])]]
            if held:
                H = np.concatenate(held)
                flat = lambda q: q - (q @ up)[:, None] * up      # noqa: E731  on the bed's plane
                vec = flat(H)[None] - flat(pts_p)[:, None]          # from each point of the patch to each held point
                dist = np.linalg.norm(vec, axis=2)
                near = dist.min(axis=1)
                # held on two sides within BRIDGE / 2 (the nearest held point and one roughly opposite it): a bridge
                u = vec / np.maximum(dist, 1e-9)[..., None]
                u0 = u[np.arange(len(pts_p)), dist.argmin(axis=1)]
                opposite = np.any((np.einsum("pk,phk->ph", u0, u) < -0.5) & (dist <= BRIDGE / 2), axis=1)
                reach = float(np.max(np.where(opposite, 0.0, near)))
            else:
                reach = float("inf")
            v = m.triangles[comp].reshape(-1, 3)
            rec = dict(at=v.mean(0).round(1).tolist(), area_mm2=round(area, 1),
                       size_mm=sorted(round(float(np.ptp(v[:, a])), 1) for a in side),
                       height_mm=round(float(cz[comp].mean() - h.min()), 1), reach_mm=round(reach, 1))
            (fine if round(reach, 1) <= REACH else over).append(rec)
    over.sort(key=lambda d: -d["area_mm2"])
    out["supports_needed_mm2"] = round(sum(d["area_mm2"] for d in over))
    out["overhangs"] = over
    out["short_overhangs"] = len(fine)
    return out


def main():
    res = {k: check(k, up) for k, up in PARTS.items()}
    (HERE / "print_check.json").write_text(json.dumps(res, indent=1))
    for k, r in res.items():
        print(f"{k}: one solid {r['watertight'] and r['winding'] and r['bodies'] == 1}, up {r['up']}, "
              f"{r['on_the_bed_mm']} x {r['height_mm']} mm, thin patches {len(r['thin'])}, "
              f"supports {r['supports_needed_mm2']} mm² in {len(r['overhangs'])} patches ({r['short_overhangs']} short ones fine)")


if __name__ == "__main__":
    main()
