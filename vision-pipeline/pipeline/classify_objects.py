"""Rigid or deformable: which tracks get a 3D model and a pose, and which stay mask + depth occluders. PROPOSED.

    python pipeline/classify_objects.py <run folder> [--clip clip_hawor_s6g] [--out object_classes.json]

Runs right after object discovery, before anything is meshed. Tracks: obj_masks_found.npz (ids found_<i>) and, when
discovery ran with --keep_big, obj_masks_big.npz (ids big_<i>); container_mask.npz is used as big_0 when there is no
obj_masks_big.npz. Agreed with the user 7 Dec: a towel or a bag is not modelled or posed; per frame it keeps its mask
and the depth map's surface under it, for hiding hands and objects, for carrying what is inside, and for contact.

Two opinions per track:
  label   inputs.json "object_labels": {"<track id>": "rigid" | "deformable" | "hinged"} (the user's labels, matched to
          the tracks by eye). The first guess.
  check   the shape over time. Per sampled frame, the depth map's points under the track's mask (eroded, hand pixels
          and their surroundings left out, depth outliers trimmed) are lifted into the world with the camera path.
          Pairs of frames --gap apart are rigidly aligned (trimmed point-to-point ICP, started from the centroids);
          the residual after alignment, as a share of the object's size, is the deformation. Raw variance is not
          used: a rigid object that moves varies too. The change before alignment says whether there was anything
          to see: an object that neither moved nor was handled gives no evidence.
            rigid       median residual share < --rigid_below
            deformable  median residual share > --deform_above
            uncertain   in between, or too few frames, or no evidence
          Occlusion looks like a shape change (hand pixels are excluded for that reason); depth is noisy by 3 to 8 cm
          in places (the share is taken against the object's own size); see-through or shiny objects give bad depth
          (their check will read deformable or uncertain: trust the label there).
  Hinged (two rigid parts) is not checked here: pipeline/obj_hinge.py finds a hinge on a meshed object.

RESULT ON THE FIRST TEST SET (the user's three iPhone clips, 5 tracks, 7 Dec) [bench]: no statistic separated the classes.
Residual after trimmed ICP: bottle 0.018, eraser 0.013 to 0.016, towel 0.009 to 0.010, bag 0.019 to 0.025 of size (the towel is
a flat sheet on a flat table and aligns whatever its folds). Every-point distance both ways and the change of the largest
3D extent point the wrong way: the rigid bottle and eraser, turned in the hand and seen from different sides through noisy
depth, change most (bottle 0.41 to 0.45 and 1.46; towel 0.05 to 0.15 and 0.46). So by default the check only reports
(--use_check to let it decide); the label decides and an unlabelled track is rigid. Large unlabelled tracks are flagged
(the towel clip's laptop, touched once, is one).
Decision with --use_check: the label when there is one; the check otherwise; "uncertain" with no label is treated as rigid (it gets a
model, which costs nothing if wrong but a wasted mesh). A confident check that disagrees with the label is flagged,
not overruled. Writes object_classes.json: per track id, class, label, check, residual share, change share, frames,
flag; and container_masks.npz: the union of the deformable tracks' masks (T, H, W), the occluders for free_space.py
and hidden_grasp.py.
"""
import argparse, json, os, sys
import cv2, numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402


def frame_index(name):
    return int("".join(ch for ch in str(name) if ch.isdigit()))


def _icp(A, tree, B, R, t, iters, keep):
    for _ in range(iters):
        Bt = B @ R.T + t; d, k = tree.query(Bt); m = d <= np.quantile(d, keep)
        P, Q = Bt[m], A[k[m]]; pc, qc = P.mean(0), Q.mean(0)
        U, _, Vt = np.linalg.svd((P - pc).T @ (Q - qc)); S = np.eye(3); S[2, 2] = np.sign(np.linalg.det(Vt.T @ U.T))
        dR = Vt.T @ S @ U.T; R = dR @ R; t = dR @ t + (qc - dR @ pc)
    d, _ = tree.query(B @ R.T + t)
    return R, t, float(np.median(np.sort(d)[: max(1, int(keep * len(d)))]))


def icp(A, B, iters=40, keep=0.7):
    """Rigid R, t taking B onto A (trimmed point-to-point), best of starts from identity and the principal axes
    (four sign choices); and the trimmed median residual."""
    tree = cKDTree(A); ca, cb = A.mean(0), B.mean(0)
    _, Va = np.linalg.eigh(np.cov((A - ca).T)); _, Vb = np.linalg.eigh(np.cov((B - cb).T)); starts = [np.eye(3)]
    for sx in (1, -1):
        for sy in (1, -1):
            F = np.diag([sx, sy, sx * sy]); starts.append(Va @ F @ Vb.T)
    best = None
    for R0 in starts:
        r = _icp(A, tree, B, R0, ca - R0 @ cb, iters, keep)
        if best is None or r[2] < best[2]:
            best = r
    return best


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run"); ap.add_argument("--clip", default="clip_hawor_s6g"); ap.add_argument("--out", default="object_classes.json")
    ap.add_argument("--step", type=int, default=3); ap.add_argument("--gap", type=int, default=15)
    ap.add_argument("--rigid_below", type=float, default=0.06); ap.add_argument("--deform_above", type=float, default=0.12)
    ap.add_argument("--min_px", type=int, default=500); ap.add_argument("--min_pairs", type=int, default=6)
    ap.add_argument("--evidence", type=float, default=0.15, help="change before alignment (share of size) below which the track shows nothing")
    ap.add_argument("--use_check", action="store_true", help="let the shape check decide unlabelled tracks and flag disagreements (off: it did not separate the classes on the first test set)")
    a = ap.parse_args(); R_ = a.run.rstrip("/")
    _, c = clipdata.load(os.path.join(R_, a.clip)); Twc = c["cam_T_world_cam"]; T = len(Twc)
    d = np.load(os.path.join(R_, "depth_metric3d_rs.npz")); D, Kh = d["depth"], d["K_half"]; di = {frame_index(f): i for i, f in enumerate(d["frames"])}
    HM = np.load(os.path.join(R_, "hand_masks_sam2.npz"))["masks"].any(0) if os.path.exists(os.path.join(R_, "hand_masks_sam2.npz")) else None
    inp = json.load(open(os.path.join(R_, "inputs.json"))) if os.path.exists(os.path.join(R_, "inputs.json")) else {}
    labels = inp.get("object_labels", {})
    tracks = []
    if os.path.exists(os.path.join(R_, "obj_masks_found.npz")):
        tracks += [("found_%d" % i, m) for i, m in enumerate(np.load(os.path.join(R_, "obj_masks_found.npz"))["masks"])]
    if os.path.exists(os.path.join(R_, "obj_masks_big.npz")):
        tracks += [("big_%d" % i, m) for i, m in enumerate(np.load(os.path.join(R_, "obj_masks_big.npz"))["masks"])]
    elif os.path.exists(os.path.join(R_, "container_mask.npz")):
        m = np.load(os.path.join(R_, "container_mask.npz"))["masks"]; tracks.append(("big_0", m[0] if m.ndim == 4 else m))

    def cloud(m, t):
        i = di.get(t)
        if i is None or t >= len(m) or m[t].sum() < a.min_px:
            return None
        mk = cv2.erode(m[t].astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
        if HM is not None and t < len(HM):
            mk &= ~(cv2.dilate(HM[t].astype(np.uint8), np.ones((21, 21), np.uint8)) > 0)
        mk = cv2.resize(mk.astype(np.uint8), (D.shape[2], D.shape[1]), interpolation=cv2.INTER_NEAREST) > 0
        v, u = np.nonzero(mk); z = D[i][v, u].astype(float); ok = np.isfinite(z) & (z > 0.05)
        if ok.sum() < 60:
            return None
        u, v, z = u[ok], v[ok], z[ok]; med = np.median(z); mad = np.median(np.abs(z - med)) + 1e-3; k = np.abs(z - med) < 4 * mad
        X = np.stack([(u[k] - Kh[0, 2]) / Kh[0, 0] * z[k], (v[k] - Kh[1, 2]) / Kh[1, 1] * z[k], z[k]], 1)
        X = X @ Twc[t, :3, :3].T + Twc[t, :3, 3]
        return X[np.random.default_rng(t).choice(len(X), min(len(X), 1500), replace=False)]

    out, cont = {}, None
    for tid, m in tracks:
        fr = [t for t in range(0, min(T, len(m)), a.step)]; C = {t: cloud(m, t) for t in fr}; C = {t: x for t, x in C.items() if x is not None}
        res, chg, size, full = [], [], [], []
        for t in C:
            u_ = t + a.gap
            if u_ in C:
                A, B = C[t], C[u_]
                sz = np.linalg.norm(np.percentile(A, 90, 0) - np.percentile(A, 10, 0)); size.append(sz)
                R1, t1, r = icp(A, B)
                d0, _ = cKDTree(A).query(B - B.mean(0) + A.mean(0)); c0 = float(np.median(d0))
                Bt = B @ R1.T + t1; dab, _ = cKDTree(Bt).query(A); dba, _ = cKDTree(A).query(Bt)   # every point, both ways: the part that
                full.append(max(np.percentile(dab, 90), np.percentile(dba, 90)) / sz)               # moved cannot be trimmed away
                res.append(r / sz); chg.append(c0 / sz)
        ext = []                                                        # the object's largest 3D extent per frame, mask clear of the border
        for t, X in C.items():
            mt = m[t]
            if mt[0].any() or mt[-1].any() or mt[:, 0].any() or mt[:, -1].any():
                continue
            q = X - X.mean(0); _, V = np.linalg.eigh(q.T @ q); e = q @ V[:, -1]; ext.append(np.percentile(e, 97) - np.percentile(e, 3))
        ext = np.array(ext); grow = float((np.percentile(ext, 90) - np.percentile(ext, 10)) / np.median(ext)) if len(ext) >= 5 else float("nan")
        n = len(res); rs = float(np.median(res)) if n else float("nan"); cs = float(np.percentile(chg, 75)) if n else float("nan")
        if n < a.min_pairs:
            check = "uncertain"; why = "too few frame pairs (%d)" % n
        elif cs < a.evidence:
            check = "uncertain"; why = "no evidence: the shape hardly changes even before alignment"
        else:
            check = "rigid" if rs < a.rigid_below else "deformable" if rs > a.deform_above else "uncertain"; why = ""
        lab = labels.get(tid)
        if not a.use_check:                                             # 7 Dec: on the user's clips no statistic here separated rigid from deformable
            check = "not used"                                          # (see the module notes); the label decides, the numbers are kept
        cls = lab or (check if check in ("rigid", "deformable") else "rigid")
        flag = bool(lab and check in ("rigid", "deformable") and check != lab and not (lab == "hinged" and check == "rigid"))
        flag_unlabelled = lab is None and tid.startswith("big_")
        fs = float(np.median(full)) if full else float("nan")
        out[tid] = dict(cls=cls, label=lab, check=check, residual_share=round(rs, 3), full_share=round(fs, 3), extent_change=round(grow, 3), change_share=round(cs, 3), pairs=n,
                        size_m=round(float(np.median(size)), 3) if size else None, flag=flag, unlabelled_large=flag_unlabelled, note=why)
        print("%-8s class %-10s label %-10s check %-10s residual %.3f full %.3f extent change %.2f (%d frames) change %.3f pairs %d%s" % (tid, cls, lab, check, rs, fs, grow, len(ext), cs, n, "  FLAG: label and check disagree" if flag else ""))
        if cls == "deformable":
            mm = m[:T].astype(bool); cont = mm if cont is None else cont | mm
    # A second opinion, reported and not used (8 Dec, the user's idea: an object that changes shape while a hand is on it is
    # deformable): rigid_by_contact.py follows picture points on the object through the frames where it is handled and
    # scores how many one rigid motion fails to explain. It does not decide: see that module's result.
    try:
        import rigid_by_contact as rbc
        ap2 = argparse.ArgumentParser(); rbc.add_args(ap2); hc = rbc.run_check(R_, ap2.parse_args([]), print)
        for tid, r in hc.items():
            if tid in out:
                out[tid]["handled_check"] = dict(verdict=r["verdict"], score=r["score_median"], score_p90=r["score_p90"], pairs=r["pairs"], handled_frames=r["handled_frames"])
    except Exception as e:                                              # a report only: it must never stop the classes being written
        print("rigid_by_contact: skipped (%s)" % e)
    json.dump(dict(tracks=out, thresholds=dict(rigid_below=a.rigid_below, deform_above=a.deform_above, evidence=a.evidence, gap=a.gap),
                   source="classify_objects.py (Proposed); thresholds set on the user's three iPhone clips"), open(os.path.join(R_, a.out), "w"), indent=1)
    if cont is not None:
        np.savez_compressed(os.path.join(R_, "container_masks.npz"), masks=cont, producer="classify_objects.py: union of the deformable tracks (occluders)")


if __name__ == "__main__":
    main()
