"""Best of several meshes per object (stage 4.3c; the user's idea, 7 Dec). PROPOSED.

    python pipeline/pick_mesh.py <run folder> --mega_cmd '<json list>' --fit_cmd '<json list>' [--jobs 4] [--margin 0.02]

run_meshes.py --n_views N meshes each object from N frames (objects_found_view<k>.json, obj_points_view<k>.npz;
view 0 is the usual pick and is what the run's own pose and first mask fit used). For every other view this runs
the same two steps the run did for view 0: MegaPose with that view's meshes (--mega_cmd), then the whole-clip mask
fit (--fit_cmd, object_mask_fit.py with the runner's own arguments). In both lists {objects}, {poses}, {points}
and {out} are filled in per view.

Score, per object and view: the median over the object's frames of the overlap (intersection over union, hand
pixels left out) between the fitted mesh's drawn outline and the object's mask (the same measure as
analysis/mesh_vs_mask.py). An object changes mesh only when another view beats view 0 by --margin: SAM 3D is not
deterministic, and on the eraser of 7 Dec the same frame meshed twice differed by as much as the views did.

For each object whose winner is not view 0, its rows are replaced in objects_found.json, obj_points.npz,
obj_pose_megapose_rgb.npz and obj_pose_fit1.npz, so every later step reads the picked mesh under the usual names.
View 0's files stay as objects_found_view0.json, obj_points_view0.npz, obj_pose_megapose_v0.npz and
obj_pose_fit1_v0.npz. Writes mesh_pick.json: every view's frame and score, and the pick. With one view (or a run
meshed before this step existed) nothing is changed and mesh_pick.json says so.

Limit: the pick is by the score the fit optimises, so a higher score is not evidence of a better mesh on its own;
check a pick against truth (object centre, size) where there is truth.
"""
import argparse, json, os, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np


def outline(pts, P, s, Km, shape):
    """The mesh's points drawn as a filled outline at pose P (camera from object), or None behind the camera."""
    X = (pts * s) @ P[:3, :3].T + P[:3, 3]
    if not np.isfinite(X).all() or (X[:, 2] < 0.05).any():
        return None
    uv = X @ Km.T
    uv = (uv[:, :2] / uv[:, 2:]).astype(int)
    ok = (uv[:, 0] >= 0) & (uv[:, 0] < shape[1]) & (uv[:, 1] >= 0) & (uv[:, 1] < shape[0])
    dr = np.zeros(shape, np.uint8)
    dr[uv[ok, 1], uv[ok, 0]] = 1
    dr = cv2.morphologyEx(cv2.dilate(dr, np.ones((5, 5), np.uint8)), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    return cv2.erode(dr, np.ones((3, 3), np.uint8)) > 0


def overlap(poses_file, points_file, MM, HM, Km, every=2):
    """{object id: (median, 10th percentile, frames)} of drawn outline against mask, for one poses file."""
    z = np.load(poses_file, allow_pickle=True)
    pz = np.load(points_file, allow_pickle=True)
    ids = [str(x) for x in z["obj_ids"]]
    pid = [str(x) for x in pz["obj_ids"]]
    out = {}
    for o, oid in enumerate(ids):
        if oid not in pid or o >= len(MM):
            continue
        pts = np.asarray(pz["obj_points"][pid.index(oid)], float)
        s = float(z["mesh_scale"][o]) if "mesh_scale" in z.files else 1.0
        P = z["T_cam_obj"][o]
        ious = []
        for t in range(0, min(MM.shape[1], len(P)), every):
            if MM[o, t].sum() < 150:
                continue
            dr = outline(pts, P[t], s, Km, MM[o, t].shape)
            vis = ~HM[t] if t < len(HM) else np.ones(MM[o, t].shape, bool)
            ious.append(0.0 if dr is None else (dr & MM[o, t] & vis).sum() / max(((dr | MM[o, t]) & vis).sum(), 1))
        if ious:
            out[oid] = (float(np.median(ious)), float(np.percentile(ious, 10)), len(ious))
    return out


def fill(cmd, **kw):
    return [str(c).format(**kw) if isinstance(c, str) and "{" in c else str(c) for c in cmd]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--mega_cmd", required=True, help="json list: the MegaPose command, with {objects} and {out}")
    ap.add_argument("--fit_cmd", required=True, help="json list: the mask fit command, with {poses}, {points} and {out}")
    ap.add_argument("--masks", default="obj_masks_objs.npz", help="the masks the fit used: one track per meshed object, in the poses' order")
    ap.add_argument("--jobs", type=int, default=4, help="views worked on at once")
    ap.add_argument("--margin", type=float, default=0.02, help="another view replaces view 0 only when its median overlap is this much higher")
    a = ap.parse_args()
    R = os.path.abspath(a.run.rstrip("/"))
    p = lambda f: os.path.join(R, f)                                    # noqa: E731
    mega_cmd, fit_cmd = json.loads(a.mega_cmd), json.loads(a.fit_cmd)
    pick_json = p("mesh_pick.json")
    views = sorted(int(f[len("objects_found_view"):-5]) for f in os.listdir(R) if f.startswith("objects_found_view") and f.endswith(".json"))
    if not {0} < set(views):                                            # no view beyond the first
        json.dump({"views": 1, "note": "one mesh per object (no objects_found_view<k>.json beyond view 0): nothing to pick", "objects": {}}, open(pick_json, "w"), indent=1)
        print("one mesh per object: nothing to pick")
        return
    # view 0's poses and fit are the run's own, unless this step already replaced rows in them
    last = os.path.getmtime(pick_json) if os.path.exists(pick_json) else 0
    for cur, v0 in (("obj_pose_megapose_rgb.npz", "obj_pose_megapose_v0.npz"), ("obj_pose_fit1.npz", "obj_pose_fit1_v0.npz")):
        if not os.path.exists(p(v0)) or os.path.getmtime(p(cur)) > last + 1:
            shutil.copy2(p(cur), p(v0))
    objs0 = json.load(open(p("objects_found_view0.json")))
    ids = [o["id"] for o in objs0]
    if not ids:
        json.dump({"views": len(views), "note": "no meshed objects", "objects": {}}, open(pick_json, "w"), indent=1)
        print("no meshed objects: nothing to pick")
        return
    threads = max(2, (os.cpu_count() or 8) // max(1, min(a.jobs, len(views) - 1)))

    def one(k):
        t0 = time.time()
        pose, fit = "obj_pose_megapose_v%d.npz" % k, "obj_pose_fit1_v%d.npz" % k
        src = os.path.getmtime(p("objects_found_view%d.json" % k))
        env = dict(os.environ, OMP_NUM_THREADS=str(threads), MKL_NUM_THREADS=str(threads))
        for out, cmd, name in ((pose, fill(mega_cmd, objects="objects_found_view%d.json" % k, out=pose), "mega"),
                               (fit, fill(fit_cmd, poses=pose, points="obj_points_view%d.npz" % k, out=fit), "fit")):
            if os.path.exists(p(out)) and os.path.getmtime(p(out)) > src:
                continue                                                # made from these meshes already
            with open(p("pick_mesh_v%d_%s.log" % (k, name)), "w") as lg:
                r = subprocess.run(cmd, cwd=R, stdout=lg, stderr=subprocess.STDOUT, env=env)
            if r.returncode != 0 or not os.path.exists(p(out)):
                return k, "%s failed (pick_mesh_v%d_%s.log)" % (name, k, name), time.time() - t0
        return k, "", time.time() - t0

    with ThreadPoolExecutor(max(1, a.jobs)) as ex:
        res = list(ex.map(one, [k for k in views if k > 0]))
    bad = {k: why for k, why, _ in res if why}
    for k, why, sec in res:
        print("view %d: %s (%.0f s)" % (k, why or "posed and fitted", sec), flush=True)

    inp = json.load(open(p("inputs.json")))
    K = inp["K"]
    Km = np.array([[K[0], 0, K[2]], [0, K[1], K[3]], [0, 0, 1.0]])
    MM = np.load(p(a.masks), allow_pickle=True)["masks"]
    HM = np.load(p("hand_masks_sam2.npz"))["masks"].any(0) if os.path.exists(p("hand_masks_sam2.npz")) else np.zeros(MM.shape[1:], bool)
    score = {0: overlap(p("obj_pose_fit1_v0.npz"), p("obj_points_view0.npz"), MM, HM, Km)}
    lists = {0: objs0}
    for k in views:
        if k > 0 and k not in bad:
            score[k] = overlap(p("obj_pose_fit1_v%d.npz" % k), p("obj_points_view%d.npz" % k), MM, HM, Km)
            lists[k] = json.load(open(p("objects_found_view%d.json" % k)))

    rep, win = {}, {}
    for j, oid in enumerate(ids):
        rows = {}
        for k in sorted(score):
            fr = lists[k][j]["frame"]
            if k > 0 and fr == objs0[j]["frame"] and lists[k][j]["mesh"] == objs0[j]["mesh"]:
                continue                                                # the object had no frame for this view: view 0 stood in
            if oid in score[k]:
                rows[k] = dict(frame=int(fr), overlap_median=round(score[k][oid][0], 3), overlap_p10=round(score[k][oid][1], 3), frames=score[k][oid][2])
        base = rows.get(0, {}).get("overlap_median")
        best = max(rows, key=lambda k: rows[k]["overlap_median"]) if rows else 0
        w = best if base is None or rows[best]["overlap_median"] >= base + a.margin else 0
        win[oid] = w
        rep[oid] = dict(views=rows, picked=int(w), changed=bool(w != 0))
        print("%s: %s -> view %d%s" % (oid, ", ".join("v%d (frame %d) %.2f" % (k, v["frame"], v["overlap_median"]) for k, v in rows.items()), w, "" if w else " (kept)"), flush=True)

    # the picked rows under the usual names
    out_objs = [lists[win[oid]][j] for j, oid in enumerate(ids)]
    json.dump(out_objs, open(p("objects_found.json"), "w"), indent=1)
    pts = [np.load(p("obj_points_view%d.npz" % k), allow_pickle=True) for k in views if k in lists]
    pv = {k: z for k, z in zip([k for k in views if k in lists], pts)}
    np.savez_compressed(p("obj_points.npz"), obj_points=np.array([pv[win[oid]]["obj_points"][list(map(str, pv[win[oid]]["obj_ids"])).index(oid)] for oid in ids]),
                        obj_ids=np.array(ids))
    for cur, pat in (("obj_pose_megapose_rgb.npz", "obj_pose_megapose_v%d.npz"), ("obj_pose_fit1.npz", "obj_pose_fit1_v%d.npz")):
        z = {k: np.load(p(pat % k), allow_pickle=True) for k in set(win.values()) | {0}}
        base = {f: z[0][f].copy() for f in z[0].files}
        n = len(base["obj_ids"])
        for j, oid in enumerate([str(x) for x in base["obj_ids"]]):
            k = win.get(oid, 0)
            if k == 0:
                continue
            jj = [str(x) for x in z[k]["obj_ids"]].index(oid)
            for f in base:
                if getattr(base[f], "ndim", 0) >= 1 and len(base[f]) == n and f in z[k].files and len(z[k][f]) == len(z[k]["obj_ids"]):
                    base[f][j] = z[k][f][jj]
        np.savez_compressed(p(cur), **base)
    # the losing views' large SAM 3D files go: the root disk on the box is nearly full
    kept = {os.path.dirname(o["mesh"]) for o in out_objs} | {os.path.dirname(o["mesh"]) for o in objs0}
    freed = 0
    for k in lists:
        for o in lists[k]:
            d = os.path.dirname(o["mesh"])
            g = p(os.path.join(d, "sam3d.glb"))
            if d not in kept and os.path.exists(g):
                freed += os.path.getsize(g)
                os.remove(g)
    json.dump({"views": len(views), "margin": a.margin, "failed_views": bad, "objects": rep, "changed": sorted(o for o, w in win.items() if w),
               "score": "median over frames of intersection over union, drawn outline of the fitted mesh against the object's mask, hand pixels left out",
               "note": "picked by the score the fit optimises: check a pick against truth where there is truth"}, open(pick_json, "w"), indent=1)
    print("picked: %d of %d objects changed mesh (%s); %.0f MB of losing views' files removed; wrote mesh_pick.json"
          % (sum(1 for w in win.values() if w), len(ids), ", ".join("%s view %d" % (o, w) for o, w in win.items() if w) or "none", freed / 1e6))
    if bad and len(bad) == len(views) - 1:
        sys.exit("every extra view failed: %s" % bad)


if __name__ == "__main__":
    main()
