"""Score object poses against ground truth, in the camera frame.

    python eval_obj_pose.py --work outputs/oakink2-pilot --pose obj_pose_fp_true.npz [--only seq] [--json out.json]

Per sequence folder it needs gt.npz, obj_gt.npz and the pose file (T_cam_obj, vis_px, obj_ids).
A frame is scored when the object is truly in view (vis_px >= --min_px) and a pose was reported.

Per object and frame:
    t     distance between estimated and true object origin, mm
    c     distance between estimated and true centre of the object's surface points, mm
          (the one to read when the mesh origin is far from the object, as for ARCTIC's halves:
          a half-turn of a symmetric box then moves the origin but not the centre)
    dz    signed depth error of the origin (+ = too far), mm
    rot   angle between estimated and true rotation, degrees (meaningless about a symmetry axis)
    ADD   mean distance between the same surface points under the two poses, mm
    ADD-S mean distance from each point to the nearest point under the other pose, mm
          (the one to read for symmetric objects such as pens and bottles)
"moving" = the object's true world position ranges over more than 3 cm in the sequence.
"cover" = scored frames / frames truly in view: what the method reported a pose for.
"""
import argparse, glob, json, os
import numpy as np
from scipy.spatial import cKDTree


def errors(T_est, T_gt, pts):
    """(F,4,4), (F,4,4), (P,3) -> dict of (F,) arrays."""
    pe = pts @ T_est[:, :3, :3].transpose(0, 2, 1) + T_est[:, None, :3, 3]
    pg = pts @ T_gt[:, :3, :3].transpose(0, 2, 1) + T_gt[:, None, :3, 3]
    add = np.linalg.norm(pe - pg, axis=-1).mean(1)
    adds = np.array([cKDTree(pg[f]).query(pe[f])[0].mean() for f in range(len(pe))])
    R = T_est[:, :3, :3] @ T_gt[:, :3, :3].transpose(0, 2, 1)
    rot = np.degrees(np.arccos(np.clip((np.trace(R, axis1=1, axis2=2) - 1) / 2, -1, 1)))
    d = T_est[:, :3, 3] - T_gt[:, :3, 3]
    c = np.linalg.norm(pe.mean(1) - pg.mean(1), axis=1)
    return {"t": np.linalg.norm(d, axis=1) * 1000, "c": c * 1000, "dz": d[:, 2] * 1000, "rot": rot, "add": add * 1000, "adds": adds * 1000}


def score_sequence(d, pose_name, min_px=300, sub=400):
    gt, og, po = np.load(d + "/gt.npz"), np.load(d + "/obj_gt.npz"), np.load(d + "/" + pose_name)
    T = po["T_cam_obj"].shape[1]
    rows = []
    for i, oid in enumerate(po["obj_ids"]):
        Tg = np.einsum("tij,tjk->tik", gt["cam_T_cam_world"][:T], og["obj_T_world"][i, :T])
        inview = po["vis_px"][i] >= min_px
        ok = inview & np.isfinite(po["T_cam_obj"][i]).all((1, 2)) & np.isfinite(Tg).all((1, 2))
        tw = og["obj_T_world"][i, :T, :3, 3]; tw = tw[np.isfinite(tw).all(1)]
        pts = og["obj_points"][i][:: max(1, len(og["obj_points"][i]) // sub)].astype(np.float64)
        diam = float(np.linalg.norm(np.ptp(og["obj_points"][i], axis=0)))
        e = errors(po["T_cam_obj"][i][ok], Tg[ok], pts) if ok.any() else None
        rows.append({"seq": os.path.basename(d), "obj": str(oid), "moving": bool(len(tw) and np.ptp(tw, axis=0).max() > 0.03),
                     "diam_mm": diam * 1000, "inview": int(inview.sum()), "scored": int(ok.sum()),
                     "n_register": int(po["n_register"][i]) if "n_register" in po.files else -1, "e": e})
    return rows


def summarise(rows, label):
    es = [r for r in rows if r["e"] is not None]
    if not es:
        return "%-18s no scored frames" % label
    cat = lambda k: np.concatenate([r["e"][k] for r in es])  # noqa: E731
    rel = np.concatenate([r["e"]["adds"] / r["diam_mm"] for r in es])
    inview, scored = sum(r["inview"] for r in rows), sum(r["scored"] for r in rows)
    return "%-18s objs %3d  frames %6d  cover %3.0f%%  t %6.1f (med %5.1f)  c med %5.1f (<20mm %3.0f%%)  dz %+6.1f  rot med %5.1f  ADD %6.1f  ADD-S %6.1f (med %5.1f)  ADD-S<10%%d %3.0f%%  t<20mm %3.0f%%" % (
        label, len(rows), scored, 100 * scored / max(inview, 1), cat("t").mean(), np.median(cat("t")), np.median(cat("c")), 100 * (cat("c") < 20).mean(), cat("dz").mean(),
        np.median(cat("rot")), cat("add").mean(), cat("adds").mean(), np.median(cat("adds")), 100 * (rel < 0.1).mean(), 100 * (cat("t") < 20).mean())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True); ap.add_argument("--pose", required=True)
    ap.add_argument("--only", default=""); ap.add_argument("--json", default=""); ap.add_argument("--min_px", type=int, default=300)
    ap.add_argument("--per_object", action="store_true")
    a = ap.parse_args()
    rows = []
    for d in sorted(glob.glob(os.path.join(a.work, "*", ""))):
        d = d.rstrip("/")
        if (a.only and os.path.basename(d) not in a.only.split(",")) or not os.path.exists(d + "/" + a.pose):
            continue
        rows += score_sequence(d, a.pose, a.min_px)
    if a.per_object:
        for r in rows:
            print(summarise([r], "%s %s%s" % (r["seq"][-8:], r["obj"][-10:], " M" if r["moving"] else "")), " reg", r["n_register"])
    print(a.pose, "sequences", len({r["seq"] for r in rows}))
    print(summarise(rows, "all objects"))
    print(summarise([r for r in rows if r["moving"]], "moving"))
    print(summarise([r for r in rows if not r["moving"]], "static"))
    if a.json:
        json.dump([{k: (v if k != "e" else (None if v is None else {m: [float(np.mean(x)), float(np.median(x))] for m, x in v.items()}))
                    for k, v in r.items()} for r in rows], open(a.json, "w"), indent=1)
