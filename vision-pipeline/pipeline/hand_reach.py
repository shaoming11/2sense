"""Physical checks on a hand clip, and a pull-back for hands the camera did not see. PROPOSED (8 Dec).

    python pipeline/hand_reach.py <run folder> --clip <clip> --body <joints.npz> --frame <frame.npz> [--shown hand_steady.npz] [--out <clip>] [--gt gt.npz]

In run_clip.py: step "hand_reach", after the body solve, clip_final -> clip_reach, which wrist_body_tie.py reads.

A hand has to be where a person can put it. Per hand-frame, three checks:
  * reach: the wrist is no farther from its shoulder than upper arm + forearm (from the body solve, left and right the
    same, times --reach_slack);
  * table: no hand joint is below the table plane where the table is (the plane's tracked points, 2nd to 98th
    percentile, grown by 2 cm);
  * floor: no hand joint is below the floor, when gravity_tracks.npz has one.
--out: on frames the camera did not see the hand (hand_steady.npz "shown" false, or hand_source < 2), a hand that fails a
check is moved the least distance that passes: a hand inside the picture along the camera ray through its wrist (so it
stays where it is drawn), a hand outside it straight towards its shoulder. A hand outside the picture may reach 1.3 times
the arm's length (--reach_slack_out): there only the body solve's shoulder says where it can be, and on OakInk2 6713 the
dataset's T-pose at the clip's ends puts the true hand at full reach (limit 1.0: 62 frames moved, 101 -> 148 mm; 1.3: none).
Tested 8 Dec against truth on the moved frames [bench]: ARCTIC s01 left 54 -> 42 mm, right 58 -> 34; s05 left 179 -> 125,
right 306 -> 235; s08 left 209 -> 143; OakInk2 6713 right 75 -> 84 (2 frames). Seen frames are never moved, only
counted. The shoulders come from the body solve before the wrist tie (wrist_body_tie.py moves them towards these hands).
Writes <out>/hand_reach.json with the counts before and after, and per moved frame the distance it was moved.
"""
import argparse, json, os, shutil, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

SH, EL, WR = (16, 17), (18, 19), (20, 21)


def table_box(g, up, d):
    """Table footprint in plane coordinates (two axes in the plane), from the plane's tracked points."""
    e1 = np.cross(up, [1.0, 0, 0]) if abs(up[0]) < 0.9 else np.cross(up, [0, 1.0, 0]); e1 /= np.linalg.norm(e1)
    e2 = np.cross(up, e1)
    P = g["points"]; uv = np.stack([P @ e1, P @ e2], 1)
    lo, hi = np.percentile(uv, 2, 0) - 0.02, np.percentile(uv, 98, 0) + 0.02
    return e1, e2, lo, hi


def violations(J, shoulder, L_arm, up, d, box, floor_h):
    """J (T, 21, 3) one hand's joints, shoulder (T, 3). Returns per frame: reach excess (m), depth under the table where
    the table is (m), depth under the floor (m); 0 where fine."""
    e1, e2, lo, hi = box
    reach = np.maximum(np.linalg.norm(J[:, 0] - shoulder, axis=1) - L_arm, 0)
    h = J @ up + d                                                        # height above the table plane, per joint
    uv = np.stack([J @ e1, J @ e2], -1)
    over = ((uv >= lo) & (uv <= hi)).all(-1)
    under_t = np.where(over, np.maximum(-h, 0), 0).max(1)
    under_f = np.maximum(-(h - floor_h), 0).max(1) if np.isfinite(floor_h) else np.zeros(len(J))
    return np.nan_to_num(reach), np.nan_to_num(under_t), np.nan_to_num(under_f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run"); ap.add_argument("--clip", required=True); ap.add_argument("--body", required=True)
    ap.add_argument("--frame", required=True, help="the body inputs' frame.npz (M: body world = M @ clip world)")
    ap.add_argument("--gravity", default="gravity_tracks.npz"); ap.add_argument("--out", default="")
    ap.add_argument("--reach_slack", type=float, default=1.0); ap.add_argument("--reach_slack_out", type=float, default=1.3,
                    help="the same for a hand outside the picture, where only the body solve's shoulder says where it can be"); ap.add_argument("--body_offset", type=int, default=0,
                    help="clip frame of the body's first frame")
    ap.add_argument("--gt", default="")
    ap.add_argument("--shown", default="", help="hand_steady.npz whose \"shown\" marks the hands the camera saw (default: <clip>/hand_steady.npz, else hand_source >= 2)")
    ap.add_argument("--move_seen", action="store_true", help="test only: move seen frames too (the rule is that they never move)")
    a = ap.parse_args()
    R = a.run.rstrip("/")
    meta, c = clipdata.load(os.path.join(R, a.clip)); T = meta["n_frames"]; Twc = c["cam_T_world_cam"]; K = c["cam_K"]; size = meta["image_size"]
    g = np.load(os.path.join(R, a.gravity), allow_pickle=True); up = g["up_world_fused"]; d = float(g["plane_d_world"])
    floor_h = float(g["floor_below_plane_m"]) if "floor_below_plane_m" in g.files else np.nan
    floor_h = -abs(floor_h) if np.isfinite(floor_h) else np.nan
    box = table_box(g, up, d)
    B = np.load(a.body)["joints"]; Minv = np.linalg.inv(np.load(a.frame)["M"])
    Bw = np.full((T, 22, 3), np.nan); n = min(len(B), T - a.body_offset)
    Bw[a.body_offset:a.body_offset + n] = B[:n] @ Minv[:3, :3].T + Minv[:3, 3]
    hs_p = os.path.join(R, a.shown) if a.shown else os.path.join(R, a.clip, "hand_steady.npz")
    shown = np.load(hs_p)["shown"].astype(bool) if os.path.exists(hs_p) else (c["hand_source"] >= 2)
    shown = shown[:, :T] if shown.shape[1] >= T else np.pad(shown, ((0, 0), (0, T - shown.shape[1])))
    unseen = ~shown | (c["hand_source"] < 2)
    J = c["hand_joints"].copy()
    rep = {"clip": a.clip, "reach_slack": a.reach_slack, "hands": {}}
    for h, side in enumerate(("left", "right")):
        Lu = np.nanmedian(np.linalg.norm(Bw[:, EL[0]] - Bw[:, SH[0]], axis=1) / 2 + np.linalg.norm(Bw[:, EL[1]] - Bw[:, SH[1]], axis=1) / 2)
        Lf = np.nanmedian(np.linalg.norm(Bw[:, WR[0]] - Bw[:, EL[0]], axis=1) / 2 + np.linalg.norm(Bw[:, WR[1]] - Bw[:, EL[1]], axis=1) / 2)
        L_arm = a.reach_slack * (Lu + Lf)
        shoulder = Bw[:, SH[h]]
        ok = np.isfinite(J[h]).all((1, 2)) & np.isfinite(shoulder).all(1)
        Qc = np.einsum("tji,tj->ti", Twc[:, :3, :3], J[h][:, 0] - Twc[:, :3, 3]); P2 = (Qc @ K.T)[:, :2] / Qc[:, 2:3]
        in_pic_t = (Qc[:, 2] > 0) & (P2[:, 0] >= 0) & (P2[:, 0] < size[0]) & (P2[:, 1] >= 0) & (P2[:, 1] < size[1])
        L_t = np.where(in_pic_t, L_arm, L_arm * a.reach_slack_out)
        r0, t0, f0 = violations(J[h], shoulder, L_t, up, d, box, floor_h)
        bad = ok & ((r0 > 0.01) | (t0 > 0.01) | (f0 > 0.01))
        moved, how = {}, {}
        for t in np.where(bad & (unseen[h] | a.move_seen))[0]:
            cam = Twc[t, :3, 3]; w = J[h, t, 0]; dist0 = np.linalg.norm(w - cam)
            q = (w - cam) @ Twc[t, :3, :3]; uv = (K @ q)[:2] / q[2]
            in_pic = q[2] > 0 and 0 <= uv[0] < size[0] and 0 <= uv[1] < size[1]
            if in_pic:                                                          # keep its place in the picture: along the camera ray
                ray = (w - cam) / dist0; cand = np.linspace(0.15, max(dist0, 1.2), 400) - dist0
            else:                                                               # out of the picture: towards the shoulder
                ray = (shoulder[t] - w) / max(np.linalg.norm(shoulder[t] - w), 1e-9); cand = np.linspace(0, np.linalg.norm(shoulder[t] - w), 400)
                ray = -ray; cand = -cand
            Jc = J[h, t][None] + cand[:, None, None] * ray[None, None]          # the whole hand moves with its wrist
            rr, tt, ff = violations(Jc, np.repeat(shoulder[t][None], len(cand), 0), L_arm * (1 if in_pic else a.reach_slack_out), up, d, box, floor_h)
            cost = rr + tt + ff
            fine = cost <= 1e-3
            k = int(np.argmin(np.abs(cand) + 1e3 * (~fine))) if fine.any() else int(np.argmin(cost))
            J[h, t] = Jc[k]; moved[int(t)] = round(1000 * float(cand[k]), 1); how[int(t)] = "ray" if in_pic else "shoulder"
        r1, t1, f1 = violations(J[h], shoulder, L_t, up, d, box, floor_h)
        def count(r, t_, f, m):
            return {"beyond_reach": int(((r > 0.01) & m).sum()), "under_table": int(((t_ > 0.01) & m).sum()), "under_floor": int(((f > 0.01) & m).sum())}
        rep["hands"][side] = {"arm_length_m": round(float(L_arm), 3),
                              "before": {"seen": count(r0, t0, f0, ok & ~unseen[h]), "unseen": count(r0, t0, f0, ok & unseen[h])},
                              "after": {"seen": count(r1, t1, f1, ok & ~unseen[h]), "unseen": count(r1, t1, f1, ok & unseen[h])},
                              "moved_frames": len(moved), "moved_along_ray": sum(v == "ray" for v in how.values()), "moved_mm_p50_max": [float(np.median(np.abs(list(moved.values())))) if moved else 0.0,
                                                                                float(np.max(np.abs(list(moved.values())))) if moved else 0.0]}
        if a.gt:
            gt = np.load(a.gt); G = gt["hand_joints_world"][h]; Ccw = gt["cam_T_cam_world"]
            gc = np.einsum("tij,tnj->tni", Ccw[:, :3, :3], G) + Ccw[:, None, :3, 3]
            def cam(X): return np.einsum("tji,tnj->tni", Twc[:, :3, :3], X - Twc[:, None, :3, 3])
            m = np.array(sorted(moved), int)
            if len(m):
                e0 = np.linalg.norm(cam(c["hand_joints"][h])[m] - gc[m], axis=2).mean(1) * 1000
                e1 = np.linalg.norm(cam(J[h])[m] - gc[m], axis=2).mean(1) * 1000
                rep["hands"][side]["moved_frames_joint_error_mm_p50_before_after"] = [round(float(np.nanmedian(e0)), 1), round(float(np.nanmedian(e1)), 1)]
                for kind in ("ray", "shoulder"):
                    sel = np.array([how[int(t)] == kind for t in m])
                    if sel.any():
                        rep["hands"][side]["moved_" + kind + "_n_error_before_after"] = [int(sel.sum()), round(float(np.nanmedian(e0[sel])), 1), round(float(np.nanmedian(e1[sel])), 1)]
        print(side, json.dumps(rep["hands"][side]))
    if a.out:
        src = os.path.join(R, a.clip); dst = os.path.join(R, a.out)
        arr = dict(c); arr["hand_joints"] = J
        if "hand_transl" in arr:                                            # keep MANO's translation in step with the wrist
            arr["hand_transl"] = c["hand_transl"] + (J[:, :, 0] - c["hand_joints"][:, :, 0])
        meta2 = dict(meta); meta2.setdefault("fields", {})["hand_joints"] = dict(meta.get("fields", {}).get("hand_joints", {}),
                                                                             note="hand_reach.py: unseen hands slid along their camera ray into reach and above the table")
        clipdata.save(dst, meta2, arr)
        for f in os.listdir(src):
            if f not in ("clip.npz", "clip.json") and not os.path.exists(os.path.join(dst, f)):
                shutil.copy(os.path.join(src, f), dst)
        json.dump(rep, open(os.path.join(dst, "hand_reach.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
