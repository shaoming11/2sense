"""Stage 7: an object's simulation shape from its 3D points. PROPOSED, version 0.

    python pipeline/stage7_objects.py --selftest            # synthetic box, cylinder, bottle, sphere
    python pipeline/stage7_objects.py --points obj_points.npz [--scale s ...] --out <folder>

The input is the object's surface points in its own frame (obj_points.npz, times mesh_scale from the
poses file), the same frame T_world_obj moves. One of two shapes comes out:

  * box: the smallest-volume box around the points (trimesh's oriented_bounds), used when the points
    lie on that box. Test (Proposed, thresholds not tuned on real objects):
        90th percentile of point-to-box-surface distance <= BOX_SURF * mean box edge, and
        convex hull volume >= BOX_FILL * box volume.
    A cylinder fills pi/4 = 0.785 of its box, so it fails the second test.
  * mesh: a closed surface made from the points (voxels around the points, filled inside, shrunk back,
    marching cubes), drawn as is. MuJoCo collides every mesh as its convex hull, so for collision the
    surface is cut into convex pieces with CoACD; a shape that is convex to begin with stays one piece.

Every result is in the object's own frame, so the pose file drives the simulated body directly.
"""
import argparse
import json
import os

import numpy as np
import trimesh
from scipy import ndimage

BOX_SURF = 0.05      # Proposed
BOX_FILL = 0.85      # Proposed
CONVEX_DEPTH = 0.05  # Proposed: hull no farther than this x the longest edge from the surface (99th pct) = convex


def _box_dist(q, h):
    """Unsigned distance from points q (box frame) to the surface of the box with half edges h."""
    a = np.abs(q)
    outside = np.linalg.norm(np.maximum(a - h, 0), axis=1)
    inside = np.min(h - a, axis=1)
    return np.where((a <= h).all(1), np.maximum(inside, 0), outside)


def box_test(P):
    """Smallest-volume box, made robust to noise. Returns T_obj_box (4x4), size (full edges) and the test numbers.

    trimesh's oriented_bounds gives the turn; the edges then come from the 0.5 and 99.5 percentiles along
    each axis (the extremes are noise), and turn, centre and edges are refined together so the points lie
    on the box surface (least squares, robust loss)."""
    from scipy.optimize import least_squares
    from scipy.spatial.transform import Rotation
    to_origin, _ = trimesh.bounds.oriented_bounds(P)
    R0, t0 = to_origin[:3, :3], to_origin[:3, 3]
    q = P @ R0.T + t0
    lo, hi = np.percentile(q, 0.5, 0), np.percentile(q, 99.5, 0)
    x0 = np.r_[np.zeros(3), (lo + hi) / 2, (hi - lo) / 2]
    sub = P[:: max(1, len(P) // 1500)]

    def res(x):
        R = Rotation.from_rotvec(x[:3]).as_matrix() @ R0
        qq = sub @ R.T + (Rotation.from_rotvec(x[:3]).as_matrix() @ t0) - x[3:6]
        return _box_dist(qq, np.abs(x[6:9]))

    r = least_squares(res, x0, loss="soft_l1", f_scale=0.002)
    x = r.x
    Rr = Rotation.from_rotvec(x[:3]).as_matrix()
    R = Rr @ R0
    tq = Rr @ t0 - x[3:6]                                      # box-frame coordinates: R @ p + tq
    h = np.abs(x[6:9])
    T_box_obj = np.eye(4); T_box_obj[:3, :3] = R; T_box_obj[:3, 3] = tq
    q = P @ R.T + tq
    d = _box_dist(q, h)
    ext = 2 * h
    surf = float(np.percentile(d, 90) / np.mean(ext))
    blo, bhi = np.percentile(q, 0.5, 0), np.percentile(q, 99.5, 0)   # the box that bounds the points, same turn
    try:                                            # points clipped into it, so noise outside does not count
        fill = float(trimesh.convex.convex_hull(np.clip(q, blo, bhi)).volume / np.prod(bhi - blo))
    except Exception:
        fill = 0.0
    is_box = surf <= BOX_SURF and fill >= BOX_FILL
    return dict(T_obj_box=np.linalg.inv(T_box_obj), size=ext, surf=surf, fill=fill, is_box=bool(is_box))


def mesh_from_points(P, n_vox=64, max_seal=0.15):
    """A closed surface around surface points, on a distance field.

    D = distance from each voxel to the nearest point. Growing a radius r around the points seals the gaps
    between them; r goes up from the point spacing until the grown shell encloses an inside (more than a
    fifth of the hull's volume) or reaches max_seal x the longest edge. Sealed: the surface is r in from
    the grown region's outside (a closing, so hollows narrower than 2r fill in). Never sealed: the shape
    is open (a cup with no lid), and the surface is a thin shell around the points."""
    from skimage import measure
    from scipy.spatial import cKDTree
    lo, hi = P.min(0), P.max(0)
    ext = hi - lo
    nn = cKDTree(P).query(P, k=4)[0][:, 3]
    gap = float(np.percentile(nn, 95))                          # widest usual gap between neighbouring points
    vox = ext.max() / n_vox
    rmax = max(gap, max_seal * ext.max())
    pad = int(np.ceil(rmax / vox)) + 3
    shape = np.ceil(ext / vox).astype(int) + 2 * pad + 1
    occ = np.zeros(shape, bool)
    idx = np.floor((P - lo) / vox).astype(int) + pad
    occ[idx[:, 0], idx[:, 1], idx[:, 2]] = True
    D = ndimage.distance_transform_edt(~occ) * vox
    hull_vox = trimesh.convex.convex_hull(P).volume / vox ** 3
    sealed, r = False, gap
    while r <= rmax + 1e-9:
        grown = D <= r
        filled = ndimage.binary_fill_holes(grown)
        if (filled & ~grown).sum() > 0.2 * hull_vox:
            sealed = True
            break
        r += vox
    if sealed:
        F = ndimage.distance_transform_edt(filled) * vox - r      # > 0 inside, 0 on the closed surface
    else:
        r = gap
        F = gap - D                                               # a shell about two gaps thick around the points
    occ = F > 0
    lab, n = ndimage.label(occ)
    if n > 1:                                                  # largest piece only
        keep = lab == (np.argmax(np.bincount(lab.ravel())[1:]) + 1)
        F = np.where(keep, F, np.minimum(F, -vox))
    v, f, _, _ = measure.marching_cubes(F.astype(np.float32), 0.0)
    v = (v - pad) * vox + lo + vox / 2
    m = trimesh.Trimesh(v, f, process=True)
    if m.volume < 0:
        m.invert()
    trimesh.smoothing.filter_taubin(m, iterations=10)
    if len(m.faces) > 6000:
        m = m.simplify_quadric_decimation(face_count=6000)
    seal_info = dict(sealed=sealed, seal_radius_mm=round(1000 * r, 1), point_gap_p95_mm=round(1000 * gap, 1))
    sub = P[:: max(1, len(P) // 1500)]
    # the surface sits about half a voxel outside the points: pull it back by the median signed offset
    cp, dist, tri = trimesh.proximity.closest_point(m, sub)
    signed = np.einsum("ij,ij->i", sub - cp, m.face_normals[tri])  # negative where the points lie inside
    m.vertices += m.vertex_normals * np.median(signed)
    cp, dist, _ = trimesh.proximity.closest_point(m, sub)
    return m, dict(**seal_info, voxel_m=float(vox), points_to_surface_p90_mm=float(np.percentile(dist, 90) * 1000),
                   watertight=bool(m.is_watertight), faces=int(len(m.faces)))


def convex_pieces(m, threshold=0.05, max_pieces=16):
    """CoACD convex decomposition. One hull when the surface is already nearly convex: the hull's
    surface lies within CONVEX_DEPTH of the longest edge from the surface (99th percentile)."""
    hull = m.convex_hull
    hp, _ = trimesh.sample.sample_surface(hull, 3000, seed=0)
    _, gap, _ = trimesh.proximity.closest_point(m, hp)
    depth = float(np.percentile(gap, 99))
    if depth <= CONVEX_DEPTH * m.extents.max():
        return [hull], "convex hull (hollows %.1f mm deep)" % (1000 * depth)
    import coacd
    coacd.set_log_level("error")
    parts = coacd.run_coacd(coacd.Mesh(m.vertices, m.faces), threshold=threshold, max_convex_hull=max_pieces)
    pieces = [trimesh.Trimesh(v, f).convex_hull for v, f in parts]
    return pieces, "CoACD, %d pieces (hollows %.1f mm deep)" % (len(pieces), 1000 * depth)


def build(P, name, outdir):
    """Shape for one object. Writes meshes under outdir; returns a dict the scene writer reads."""
    os.makedirs(outdir, exist_ok=True)
    bt = box_test(P)
    rec = dict(name=name, n_points=int(len(P)), box_surf=round(bt["surf"], 4), box_fill=round(bt["fill"], 3),
               box_size_m=np.round(bt["size"], 4).tolist())
    if bt["is_box"]:
        rec.update(kind="box", T_obj_geom=bt["T_obj_box"].tolist(), size=bt["size"].tolist(),
                   volume_m3=float(np.prod(bt["size"])))
        return rec
    m, info = mesh_from_points(P)
    pieces, how = convex_pieces(m)
    vis = os.path.join(outdir, "%s_visual.obj" % name)
    m.export(vis)
    files = []
    for i, p in enumerate(pieces):
        f = os.path.join(outdir, "%s_col%02d.obj" % (name, i))
        p.export(f)
        files.append(f)
    rec.update(kind="mesh", visual=vis, collision=files, collision_how=how, volume_m3=float(m.volume), **info)
    return rec


# ---------------------------------------------------------------- self-test
def _sample(mesh, n, noise, rng):
    p, _ = trimesh.sample.sample_surface(mesh, n, seed=int(rng.integers(1 << 30)))
    return p + rng.normal(0, noise, p.shape)


def box_in_mujoco(P, rec):
    """Compile a body holding the box geom the way stage7_scene.py writes it, at a random pose, move the
    points by the same pose, and return the 90th percentile distance from the points to the geom's surface."""
    import mujoco
    from scipy.spatial.transform import Rotation
    Tg = np.array(rec["T_obj_geom"])
    q = Rotation.from_matrix(Tg[:3, :3]).as_quat()
    R = Rotation.random(random_state=1)
    pos, qb = np.array([0.3, -0.2, 0.9]), R.as_quat()
    xml = ('<mujoco><worldbody><body pos="%s" quat="%s"><freejoint/><geom type="box" pos="%s" quat="%s" size="%s"/></body>'
           '</worldbody></mujoco>') % (" ".join(map(str, pos)), " ".join(map(str, [qb[3], *qb[:3]])), " ".join(map(str, Tg[:3, 3])),
                                       " ".join(map(str, [q[3], *q[:3]])), " ".join(map(str, np.array(rec["size"]) / 2)))
    m = mujoco.MjModel.from_xml_string(xml)
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    Pw = P @ R.as_matrix().T + pos                             # the object's points where the body put the object
    gx, gR = d.geom_xpos[0], d.geom_xmat[0].reshape(3, 3)
    return float(np.percentile(_box_dist((Pw - gx) @ gR, m.geom_size[0]), 90))


def selftest(outdir):
    rng = np.random.default_rng(0)
    R = trimesh.transformations.random_rotation_matrix(rng.random(3))
    shapes = {
        "box": (trimesh.creation.box([0.12, 0.08, 0.05]), "box"),
        "flat_box": (trimesh.creation.box([0.20, 0.15, 0.02]), "box"),
        "cylinder": (trimesh.creation.cylinder(0.035, 0.12, sections=48), "mesh"),
        "sphere": (trimesh.creation.icosphere(3, 0.05), "mesh"),
        "bottle": (trimesh.util.concatenate([trimesh.creation.cylinder(0.035, 0.15, sections=48),
                                             trimesh.creation.cylinder(0.012, 0.06, sections=24,
                                                                       transform=trimesh.transformations.translation_matrix([0, 0, 0.10]))]), "mesh"),
        "mug": (trimesh.creation.annulus(0.03, 0.04, 0.10, sections=48), "mesh"),
    }
    ok_all = True
    for name, (mesh, want) in shapes.items():
        mesh = mesh.copy()
        mesh.apply_transform(R)
        P = _sample(mesh, 4000, 0.0015, rng)
        rec = build(P, name, outdir)
        ok = rec["kind"] == want
        ok_all &= ok
        extra = ("size %s" % np.round(rec["size"], 3).tolist()) if rec["kind"] == "box" else \
            ("vol %.0f cm3 (true %.0f), %s, surface to points p90 %.1f mm" %
             (rec["volume_m3"] * 1e6, mesh.volume * 1e6, rec["collision_how"], rec["points_to_surface_p90_mm"]))
        if rec["kind"] == "box":                              # the box as MuJoCo places it holds the points
            in_box = box_in_mujoco(P, rec)
            ok &= in_box <= 3 * 0.0015
            ok_all &= ok
            extra += ", in MuJoCo points to the box surface p90 %.1f mm" % (1000 * in_box)
        print("%-9s -> %-4s (want %-4s) %s  surf %.3f fill %.2f  %s" % (name, rec["kind"], want, "ok" if ok else "WRONG",
                                                                         rec["box_surf"], rec["box_fill"], extra))
    return ok_all


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--points", default="")
    ap.add_argument("--scale", nargs="*", type=float, default=None, help="one per object (mesh_scale from the poses file)")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    if a.selftest:
        out = a.out or os.path.join(os.environ.get("TMPDIR", "/tmp"), "stage7_selftest")
        raise SystemExit(0 if selftest(out) else 1)
    z = np.load(a.points)
    recs = []
    for i, (P, oid) in enumerate(zip(z["obj_points"], z["obj_ids"])):
        s = a.scale[i] if a.scale else 1.0
        recs.append(build(P * s, str(oid), a.out))
        print(json.dumps({k: v for k, v in recs[-1].items() if k not in ("T_obj_geom",)}))


if __name__ == "__main__":
    main()
