"""Score one run of run_clip.py against the sequence's ground truth: one line per stage. PROPOSED.

    python pipeline/eval_chain.py <chain clip folder> <dataset sequence folder> [--json out.json]

The chain folder is what run_clip.py wrote (no ground truth in it). The sequence folder holds gt.npz,
obj_gt.npz, obj_prompts.npz (the true first-frame masks) and body_gt.npz. Only this script reads them.
Found objects are matched to true ones by mask overlap on the true object's prompt frame (IoU >= 0.5).
Every number is on this one clip; the bar is the spec's.
"""
import argparse, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("seq"); ap.add_argument("--json", default=""); a = ap.parse_args()
R, S = a.run.rstrip("/"), a.seq.rstrip("/"); rows = []; out = {}
gt = np.load(S + "/gt.npz"); G = gt["cam_T_cam_world"]; K = gt["cam_K"][0]; T = len(G)
og = np.load(S + "/obj_gt.npz", allow_pickle=True); man = json.load(open(R + "/manifest.json"))["steps"] if os.path.exists(R + "/manifest.json") else {}


def row(step, what, value, bar, ok=None):
    rows.append((step, what, value, bar, "" if ok is None else ("met" if ok else "MISSED"))); out[step + " " + what] = value


def have(p): return os.path.exists(R + "/" + p)


def to_cam(Tcw, X): return np.einsum("tij,...tnj->...tni", Tcw[:, :3, :3], X) + Tcw[:, None, :3, 3]


Jt = to_cam(G, np.nan_to_num(gt["hand_joints_world"])); Jok = np.isfinite(gt["hand_joints_world"]).all((2, 3))
uv = Jt @ K.T; uv = uv[..., :2] / np.where(np.abs(uv[..., 2:]) < 1e-9, 1e-9, uv[..., 2:]); W_, H_ = 2 * K[0, 2], 2 * K[1, 2]
inview = ((uv[..., 0] >= 0) & (uv[..., 0] < W_) & (uv[..., 1] >= 0) & (uv[..., 1] < H_) & (Jt[..., 2] > 0)).any(2) & Jok

# stage 1.1 / 0b.3: camera path
import world_metrics  # noqa: E402
for name, step in (("clip_hawor", "1.1"), ("clip_hawor_m", "0b.3")):
    if have(name + "/clip.npz"):
        try:
            P = np.load(R + "/" + name + "/clip.npz")["cam_T_world_cam"]; n = min(len(P), T); m = np.isfinite(P[:n]).all((1, 2))
            r = world_metrics.camera_rows(np.linalg.inv(G)[:n][m], P[:n][m])
            row(step, "camera path (%s): rigid error mm / scale" % name, "%.0f / %.2f" % (r["ate_rigid_mm"], r["scale_pred_to_gt"]), "< 30 mm, 0.8 to 1.2", r["ate_rigid_mm"] < 30 and 0.8 <= r["scale_pred_to_gt"] <= 1.2)
        except Exception as e:  # noqa: BLE001
            row(step, "camera path (%s)" % name, "scorer failed: %r" % e, "")

# stage 1.5 to 1.7
if have("gravity_tracks.npz"):
    g = np.load(R + "/gravity_tracks.npz"); up_t = np.einsum("tij,j->ti", G[:, :3, :3], np.asarray(gt["up_axis"] if "up_axis" in gt.files else [0, 1.0, 0], float))
    n = min(T, len(g["up_cam_fused"])); ang = np.degrees(np.arccos(np.clip((g["up_cam_fused"][:n] * up_t[:n]).sum(1), -1, 1)))
    row("1.5", "gravity angle, median deg", "%.1f" % np.median(ang), "<= 3", np.median(ang) <= 3)
    fl = float(g["floor_below_plane_m"]) if "floor_below_plane_m" in g.files else np.nan
    if os.path.exists(S + "/body_gt.npz") and np.isfinite(fl):
        b = np.load(S + "/body_gt.npz", allow_pickle=True)["body_joints_world"]; upw = np.asarray(gt["up_axis"] if "up_axis" in gt.files else [0, 1.0, 0], float)
        true_h = (np.linalg.inv(G)[0, :3, 3] - b.reshape(-1, 3)[(b.reshape(-1, 3) @ upw).argmin()]) @ upw
        est_h = float(g["cam_height_above_plane"][0] - fl); row("1.6", "camera height above floor, m (true)", "%.2f (%.2f)" % (est_h, true_h), "within 0.05", abs(est_h - true_h) < 0.05)
    else:
        row("1.6", "floor", "not seen by the fit (%d points below the plane)" % 0 if not np.isfinite(fl) else "found", "50 mm", False if not np.isfinite(fl) else None)
    row("1.7", "bad-fit flag / halves spread deg", "%s / %.1f" % (bool(g["flag_bad_fit"]), float(g["halves_spread_deg"])), "flag iff angle > 5", bool(g["flag_bad_fit"]) == bool(np.median(ang) > 5))

# stage 1.3: depth at the true wrist pixel
for f, name in (("depth_metric3d.npz", "Metric3D as is"), ("depth_metric3d_rs.npz", "rescaled")):
    if have(f):
        m = np.load(R + "/" + f); D = m["depth"]; Kh = m["K_half"]; e = []
        for h in (0, 1):
            for t in np.where(inview[h][:len(D)])[0]:
                X = Jt[h, t, 0]; p = Kh @ X; u, v = int(round(p[0] / p[2])), int(round(p[1] / p[2]))
                if 0 <= u < D.shape[2] and 0 <= v < D.shape[1]:
                    e.append(float(D[t, v, u]) - X[2])
        e = 1000 * np.array(e); row("1.3", "depth at the wrist, %s: median error mm" % name, "%+.0f" % np.median(e), "(object pose bar)")

# row 2.5: left and right. Frames where an estimated hand is nearer the true OTHER hand than its own (left_right.truth_swaps)
import left_right  # noqa: E402
for clip, what in (("clip_dynhamr", "stage 2, Dyn-HaMR"), ("clip_hawor", "stage 2, HaWoR"), ("clip_reach", "final hands")):
    if have(clip + "/clip.npz"):
        try:
            near, valid, _ = left_right.truth_swaps(clipdata.load(R + "/" + clip)[1], gt)
            lr = max([e_ - s_ + 1 for h_ in (0, 1) for s_, e_ in left_right.runs(near[h_])] or [0]); sh = near.sum() / max(int(valid.sum()), 1)
            row("2.5", "left/right, %s: seen hand-frames nearer the other true hand, %% / longest run" % what, "%.2f / %d" % (100 * sh, lr),
                "< 0.5%, no run over 5", bool(sh < 0.005 and lr <= 5))
        except Exception as e:  # noqa: BLE001
            row("2.5", "left/right, %s" % what, "scorer failed: %r" % e, "")
if have("left_right.json"):
    lrj = json.load(open(R + "/left_right.json"))
    row("2.5", "left/right check (no truth): disputed share of seen hand-frames, % / flags", "%.2f / %d" % (100 * lrj["disputed_share_of_seen"], len(lrj["flags"])), "")

# stages 2 and 6: hands on observed frames; final clip on all frames
def hand_err(clip, sel=None):
    _, c = clipdata.load(R + "/" + clip); Tcw = np.linalg.inv(c["cam_T_world_cam"]); n = min(T, len(Tcw))
    E = to_cam(Tcw[:n], np.nan_to_num(c["hand_joints"][:, :n])); ok = np.isfinite(c["hand_joints"][:, :n]).all((2, 3)) & Jok[:, :n]
    if sel is not None:
        ok &= sel[:, :n]
    e = 1000 * np.linalg.norm(E - Jt[:, :n], axis=3); obs = (c["hand_source"][:, :n] >= clipdata.OBSERVED_FROM)
    return e, ok, obs, 1000 * (E[..., 0, 2] - Jt[:, :n, 0, 2])


for clip, step, what in (("clip_hawor", "2.1", "HaWoR"), ("clip_hawor_m", "2.1", "HaWoR after masked SLAM"), ("clip_dynhamr", "2.1", "Dyn-HaMR"),
                         ("clip_hawor_m_s6g", "6.1-6.3", "stage 6"), ("clip_hawor_s6g", "6.1-6.3", "stage 6"), ("clip_dynhamr_s6g", "6.1-6.3", "stage 6")):
    if have(clip + "/clip.npz"):
        e, ok, obs, dz = hand_err(clip); m = ok & obs
        row(step, "%s, observed frames: joint error mm / wrist depth error median mm" % what, "%.0f / %+.0f" % (e.mean(2)[m].mean(), np.median(dz[m])), "< 50 / within 20", e.mean(2)[m].mean() < 50 and abs(np.median(dz[m])) < 20)
if have("clip_s6b/hands_from_boxes.npz"):
    hb = np.load(R + "/clip_s6b/hands_from_boxes.npz"); e, ok, _, _ = hand_err("clip_s6b"); n = e.shape[1]; m = ok & hb["placed"][:, :n]
    row("2.1", "hands placed from Hands23 boxes: hand-frames / joint error mm / of them true hand out of the image; dropped as out of reach",
        "%d / %.0f / %d; %d" % (m.sum(), e.mean(2)[m].mean() if m.any() else np.nan, (m & ~inview[:, :n]).sum(), hb["dropped"].sum()), "")
lab = np.load(R + "/clip_s5/stage5_labels.npz")["label"] if have("clip_s5/stage5_labels.npz") else None
for clip, what in (("clip_s5", "after stage 5 (lock and constant)"), ("clip_final", "final (after the prior)")):
    if have(clip + "/clip.npz"):
        e, ok, obs, _ = hand_err(clip); n = e.shape[1]; iv = inview[:, :n]
        row("E", "%s: joint error mm, all / in view / out of view" % what, "%.0f / %.0f / %.0f" % (e.mean(2)[ok].mean(), e.mean(2)[ok & iv].mean(), e.mean(2)[ok & ~iv].mean() if (ok & ~iv).any() else np.nan), "")
        if lab is not None:
            for k, nm in ((1, "grasp lock"), (2, "empty-hand fill")):
                m = ok & (lab[:, :n] == k)
                if m.any():
                    row("5", "%s, %s frames (%d): wrist error mm" % (what, nm, m.sum()), "%.0f" % e[..., 0][m].mean(), "")

# stage 4: objects
match = {}
if have("obj_masks_found.npz") and os.path.exists(S + "/obj_prompts.npz"):
    Mf = np.load(R + "/obj_masks_found.npz")["masks"]; pr = np.load(S + "/obj_prompts.npz"); To = np.einsum("tij,otjk->otik", G, og["obj_T_world"])
    cw = og["obj_T_world"][:, :, :3, 3]; moved = np.array([np.nanmax(np.linalg.norm(c - np.nanmedian(c, 0), axis=1)) > 0.03 for c in cw])
    for j in range(len(pr["frame"])):
        f = int(pr["frame"][j])
        if f < 0 or not len(Mf):
            continue
        iou = [(Mf[i, f] & pr["masks"][j]).sum() / max((Mf[i, f] | pr["masks"][j]).sum(), 1) for i in range(len(Mf))]
        if max(iou) >= 0.5:
            match[int(np.argmax(iou))] = j
    found_handled = sum(1 for i, j in match.items() if moved[j])
    row("4.1", "handled objects found / truly handled; found tracks matching no true object", "%d of %d; %d of %d" % (found_handled, moved.sum(), len(Mf) - len(match), len(Mf)), "90% found", found_handled >= 0.9 * moved.sum())
if have("objects_found.json"):
    objs = json.load(open(R + "/objects_found.json")); rat = []
    for k, o in enumerate(objs):
        if o["index"] in match:
            p = og["obj_points"][match[o["index"]]]; rat.append(o["extents_m"][0] / np.sort(p.max(0) - p.min(0))[-1])
    if rat:
        row("4.3", "mesh size, longest side estimated / true, per matched object", " ".join("%.2f" % r for r in rat), "within 5%", all(abs(r - 1) < 0.05 for r in rat))
    for f, nm in (("obj_pose_megapose_rgb.npz", "MegaPose"), ("obj_pose_s6.npz", "after stage 6.6")):
        if have(f):
            P = np.load(R + "/" + f)["T_cam_obj"]; e = []
            for k, o in enumerate(objs):
                if o["index"] in match and k < len(P):
                    j = match[o["index"]]; n = min(T, P.shape[1])
                    # the estimated mesh's origin is not the true mesh's: compare the centre of the mesh's surface points
                    pe = np.load(R + "/obj_points.npz")["obj_points"][k].mean(0); pt = og["obj_points"][j].mean(0)
                    ce = P[k, :n, :3, :3] @ pe + P[k, :n, :3, 3]; ct = To[j, :n, :3, :3] @ pt + To[j, :n, :3, 3]
                    e.append(1000 * np.linalg.norm(ce - ct, axis=1))
            if e:
                e = np.concatenate(e); e = e[np.isfinite(e)]
                row("4.4" if nm == "MegaPose" else "6.6", "object centre error, %s: median mm / within 20 mm (%d object-frames)" % (nm, len(e)), "%.0f / %.0f%%" % (np.median(e), 100 * (e < 20).mean()), "60% within 20 mm", (e < 20).mean() >= 0.6)

# stage 5.5 contact
if have("contact_labels.npz"):
    import contact_labels as cl
    con = np.load(R + "/contact_labels.npz")["contact"].any(2); tips = Jt[:, :, cl.TIPS]
    dg, _ = cl.tip_dists(np.where(Jok[..., None, None], tips, np.nan), np.einsum("tij,otjk->otik", G, og["obj_T_world"]), og["obj_points"])
    okc = np.isfinite(dg).all(2); n = min(con.shape[1], T); true = (dg < 0.010).any(2)[:, :n][okc[:, :n]]; est = con[:, :n][okc[:, :n]]
    tp = (true & est).sum(); p, r = tp / max(est.sum(), 1), tp / max(true.sum(), 1); f1 = 2 * p * r / max(p + r, 1e-9)
    row("5.5", "contact: precision / recall / F1", "%.2f / %.2f / %.2f" % (p, r, f1), "F1 0.7", f1 >= 0.7)

# stage 3 and 6.4
if os.path.exists(S + "/body_gt.npz"):
    bt = np.load(S + "/body_gt.npz", allow_pickle=True)["body_joints_world"]; btc = to_cam(G, bt)
    for f, nm, frame in (("body_in/joints.npz", "body solve", "body_in/frame.npz"), ("body_tied.npz", "after the tie", "")):
        if have(f):
            J = np.load(R + "/" + f, allow_pickle=True)["joints"].astype(float)
            if frame:
                Mi = np.linalg.inv(np.load(R + "/" + frame, allow_pickle=True)["M"]); J = J @ Mi[:3, :3].T + Mi[:3, 3]
            _, c = clipdata.load(R + "/clip_final"); Tcw = np.linalg.inv(c["cam_T_world_cam"]); n = min(len(J), T, len(Tcw))
            e = 1000 * np.linalg.norm(to_cam(Tcw[:n], J[:n])[:, [18, 19]] - btc[:n][:, [18, 19]], axis=2)
            row("3.1" if frame else "6.4/3.3", "elbow error, camera frame, %s: mean mm" % nm, "%.0f" % e.mean(), "20% below the fixed pose", None)

print("%-9s %-88s %-22s %-22s %s" % ("row", "what", "value", "bar", ""))
for r in rows:
    print("%-9s %-88s %-22s %-22s %s" % r)
print("\nsteps: " + "; ".join("%s %s%s" % (k, str(v.get("status", "")).split(":")[0], " %.0fs" % v["seconds"] if "seconds" in v else "") for k, v in man.items()))
if a.json:
    json.dump(out, open(a.json, "w"), indent=1)
