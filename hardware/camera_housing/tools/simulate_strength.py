"""3D strength simulation of the housing's test slice: gmsh meshes the STEP, scikit-fem solves linear elasticity.

    .venv/bin/python tools/simulate_strength.py [--size 1.6] [--force 50]

(.venv from tools/requirements-sim.txt.) Reads housing.json and housing_test_slice.step (the middle 60 mm of the cap:
the eye, the spine, both clips with one bolt hole each). Writes strength_3d.json and strength_3d.png.

The test it simulates is the one to do for real: the slice held by one bolt through each clip, where the panels pull,
and the eye pulled up by a hook. It is harsher than the trap itself, where clips along the full 278 mm share the load.
- Load: --force N (default 50 N, 5 kg) upward on the top half of the eye's hole, as a pressure.
- Held: the inside of the two bolt holes, fixed (a bolt that doesn't move).
- Material: PETG, E = 2.1 GPa, nu = 0.38; linear (no yield, no creep), so the stress scales with the force: the steady
  load (housing.json's companion strength.json, ~7.4 N) is that fraction of the peak result.
- Elements: quadratic tetrahedra (P2), mesh size --size mm (two or more elements through the 2 mm walls).
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import gmsh
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from skfem import Basis, ElementTetP2, ElementVector, FacetBasis, LinearForm, MeshTet, asm, condense, solve
from skfem.models.elasticity import lame_parameters, linear_elasticity

HERE = Path(__file__).resolve().parent.parent
E, NU = 2100.0, 0.38
LIMITS = dict(along=45.0, across=20.0, creep=5.0)   # PETG, MPa (as in strength_check.py)


def mesh_step(path, size):
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.occ.importShapes(str(path))
    gmsh.model.occ.synchronize()
    gmsh.option.setNumber("Mesh.MeshSizeMax", size)
    gmsh.option.setNumber("Mesh.MeshSizeMin", size / 3)
    gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 12)
    gmsh.model.mesh.generate(3)
    tags, coords, _ = gmsh.model.mesh.getNodes()
    xyz = coords.reshape(-1, 3)
    idx = {t: i for i, t in enumerate(tags)}
    etypes, _, enodes = gmsh.model.mesh.getElements(3)
    tets = np.array([idx[t] for t in enodes[list(etypes).index(4)]]).reshape(-1, 4)
    gmsh.finalize()
    used = np.unique(tets)
    remap = -np.ones(len(xyz), int)
    remap[used] = np.arange(len(used))
    return MeshTet(xyz[used].T.copy(), remap[tets].T.copy())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", type=float, default=1.6)
    ap.add_argument("--force", type=float, default=50.0)
    a = ap.parse_args()
    p = json.loads((HERE / "housing.json").read_text())
    mesh = mesh_step(HERE / "housing_test_slice.step", a.size)
    print(f"mesh: {mesh.p.shape[1]} nodes, {mesh.t.shape[1]} tetrahedra")
    e = ElementVector(ElementTetP2())
    basis = Basis(mesh, e)

    # where the hook pulls: the top half of the eye's hole (axis across the trap, at mid-length)
    h = p["hanger"]
    eye_y = p["apex"] + h["height"] - h["top"] / 2
    fm = mesh.facets_satisfying
    on_eye = fm(lambda x: (np.abs(np.hypot(x[1] - eye_y, x[2]) - h["hole"] / 2) < 0.35) & (x[1] > eye_y + 0.5) & (np.abs(x[0]) < h["thick"] / 2 + 0.1))
    # where it's held: the two bolt holes (axis out of the panel, 18 mm down from each panel's edge, at mid-length)
    th = math.radians(p["panel_angle"])
    held = []
    for sx in (-1, 1):
        u_dir = np.array([sx * math.cos(th), -math.sin(th), 0.0])      # down the panel, toward its floor edge
        v_dir = np.array([sx * math.sin(th), math.cos(th), 0.0])       # out of the trap
        c = np.array([sx * p["gap"] / 2, p["edge"], 0.0]) + 18.0 * u_dir
        def near(x, c=c, v=v_dir):
            d = np.stack([x[0] - c[0], x[1] - c[1], x[2] - c[2]])
            along = (d * v[:, None]).sum(0)
            radial = np.linalg.norm(d - along * v[:, None], axis=0)
            return (np.abs(radial - 1.7) < 0.35) & (np.abs(along) < 12)
        held.append(fm(near))
    held = np.concatenate(held)
    print(f"eye facets {len(on_eye)}, bolt-hole facets {len(held)}")
    if len(on_eye) == 0 or len(held) == 0:
        raise SystemExit("couldn't find the eye's hole or the bolt holes in the mesh")

    lam, mu = lame_parameters(E, NU)
    K = asm(linear_elasticity(lam, mu), basis)
    fb = FacetBasis(mesh, e, facets=on_eye)
    # the eye's loaded area, then a uniform upward pressure that adds up to the force
    load_area = asm(LinearForm(lambda v, w: v), FacetBasis(mesh, ElementTetP2(), facets=on_eye)).sum()
    pressure = a.force / load_area
    f = asm(LinearForm(lambda v, w: pressure * v[1]), fb)
    D = basis.get_dofs(facets=held).all()
    u = solve(*condense(K, f, D=D))

    # von Mises stress at the quadrature points, max per element
    w = basis.interpolate(u)
    gu = w.grad
    eps = 0.5 * (gu + np.transpose(gu, (1, 0, 2, 3)))
    tr = eps[0, 0] + eps[1, 1] + eps[2, 2]
    sig = 2 * mu * eps
    for i in range(3):
        sig[i, i] = sig[i, i] + lam * tr
    s = sig
    vm = np.sqrt(0.5 * ((s[0, 0] - s[1, 1]) ** 2 + (s[1, 1] - s[2, 2]) ** 2 + (s[2, 2] - s[0, 0]) ** 2)
                 + 3 * (s[0, 1] ** 2 + s[1, 2] ** 2 + s[0, 2] ** 2))
    vm_el = vm.max(axis=1)
    s_z_el = np.abs(s[2, 2]).max(axis=1)        # along the trap: across the layers when printed standing on end
    disp = u[basis.nodal_dofs].T
    top = float(np.linalg.norm(disp, axis=1).max())
    worst = int(vm_el.argmax())
    where = mesh.p[:, mesh.t[:, worst]].mean(axis=1)
    steady = json.loads((HERE / "strength.json").read_text())["steady_N"] if (HERE / "strength.json").exists() else 7.4
    k = steady / a.force
    out = dict(force_N=a.force, mesh=dict(nodes=int(mesh.p.shape[1]), tets=int(mesh.t.shape[1]), size_mm=a.size),
               max_von_mises_MPa=round(float(vm_el.max()), 2), at_mm=[round(float(x), 1) for x in where],
               max_across_layers_MPa=round(float(s_z_el.max()), 2), max_move_mm=round(top, 3),
               steady_N=steady, steady_max_von_mises_MPa=round(float(vm_el.max()) * k, 2),
               limits_MPa=LIMITS,
               safety_factor_peak=round(LIMITS["along"] / float(vm_el.max()), 1),
               safety_factor_across_layers=round(LIMITS["across"] / float(s_z_el.max()), 1),
               safety_factor_creep=round(LIMITS["creep"] / (float(vm_el.max()) * k), 1))
    (HERE / "strength_3d.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))

    # a picture: the slice's elements coloured by stress, seen along the trap and from the side
    cent = mesh.p[:, mesh.t].mean(axis=1)
    fig, ax = plt.subplots(1, 2, figsize=(13, 5.2))
    order = np.argsort(vm_el)
    for axi, (i, j, lab) in zip(ax, ((0, 1, "across the trap, mm"), (2, 1, "along the trap, mm"))):
        sc = axi.scatter(cent[i, order], cent[j, order], c=vm_el[order], s=2, cmap="magma", vmin=0, vmax=float(vm_el.max()))
        axi.set_aspect("equal"); axi.set_xlabel(lab); axi.set_ylabel("height above the card, mm")
    fig.colorbar(sc, ax=ax, label="von Mises stress, MPa")
    fig.suptitle(f"Test slice: eye pulled up with {a.force:.0f} N, held at one bolt per clip. Max {vm_el.max():.1f} MPa "
                 f"(PETG ~{LIMITS['along']:.0f}); moves {top:.2f} mm")
    fig.savefig(HERE / "strength_3d.png", dpi=110)


if __name__ == "__main__":
    main()
