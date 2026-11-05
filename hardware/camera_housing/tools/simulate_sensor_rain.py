"""How much of each air sensor wind-driven rain can reach, hanging on its fin in the trap's air.

From points scattered over each board's faces, look up-wind along every rain direction: rain reaches the point if nothing's
in the way. The model is the cap, the drawer, the fin and the two roof panels (the trap's ends are open). Each direction is
weighted as one wind: `mean` is the share of the board wet over all wind directions at that slant, `worst` the worst wind.
Writes sensor_rain.json. Run with the simulation venv: .venv/bin/python tools/simulate_sensor_rain.py
"""
import json
import math
from pathlib import Path

import numpy as np
import trimesh
from shapely.geometry import Polygon

HERE = Path(__file__).resolve().parent.parent
W, L = 97.5, 278.0


def slab(p0, p1, thick, out, length):
    a, b = np.array(p0, float), np.array(p1, float)
    n = np.array(out, float)
    pts = [a, b, b + thick * n, a + thick * n]
    prof = Polygon([tuple(q) for q in pts])
    m = trimesh.creation.extrude_polygon(prof, length)
    m.apply_translation((0, 0, -length / 2))
    return m


def main():
    p = json.loads((HERE / "housing.json").read_text())
    th = math.radians(p["panel_angle"])
    parts = [trimesh.load(HERE / n) for n in ("housing.stl", "drawer.stl", "sensor_fin.stl")]
    for sx in (-1, 1):
        parts.append(slab((sx * W, 0.0), (sx * p["gap"] / 2, p["edge"]), 3.0, (sx * math.sin(th), math.cos(th)), L))
    scene = trimesh.util.concatenate(parts)
    ray = trimesh.ray.ray_triangle.RayMeshIntersector(scene)
    s = p["sensors"]
    fin_t, gap = s["fin"][0], s["gap"]
    z = s["z_mid"]
    hd = s["dht"]["pcb"][1] / 2
    y_d = s["bottom"] + s["dht"]["stop"] + hd
    y_m = s["y_mcp"]
    x_d = fin_t + gap + 0.5 + 6.1                             # the cage's face
    x_m = -(fin_t + gap + 1.6 + 1.0)                          # the MCP's chip face
    rng = np.random.default_rng(1)
    boards = {"DHT11 cage": lambda n: np.c_[np.full(n, x_d), y_d - 1.2 + rng.uniform(-8, 8, n), z + rng.uniform(-6, 6, n)],
              "MCP9808 chip side": lambda n: np.c_[np.full(n, x_m), y_m + rng.uniform(-10, 10, n), z + rng.uniform(-6, 6, n)]}
    normal = {"DHT11 cage": np.array([1.0, 0, 0]), "MCP9808 chip side": np.array([-1.0, 0, 0])}
    out = {}
    for name, sample in boards.items():
        q = sample(300) + normal[name] * 0.4
        row = {}
        for zen in (15, 30, 45, 60, 75):
            fr = []
            for az in range(0, 360, 30):
                d = np.array([math.sin(math.radians(zen)) * math.cos(math.radians(az)), -math.cos(math.radians(zen)),
                              math.sin(math.radians(zen)) * math.sin(math.radians(az))])
                if normal[name] @ -d <= 0:                    # the wind's on the board's other side
                    fr.append(0.0)
                    continue
                fr.append(float((~ray.intersects_any(q, np.tile(-d, (len(q), 1)))).mean()))
            row[f"{zen} deg from vertical"] = dict(mean=round(float(np.mean(fr)), 3), worst=round(max(fr), 3), worst_wind_deg=int(30 * int(np.argmax(fr))))
        out[name] = row
    (HERE / "sensor_rain.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
