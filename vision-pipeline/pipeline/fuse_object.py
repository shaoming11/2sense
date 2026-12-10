"""A rigid object's 3D model from all the frames it is seen in, not one. PROPOSED.

    python pipeline/fuse_object.py <run folder> [--poses obj_pose_fit.npz] [--clip clip_hawor_s6g] [--rounds 2]
        [--out_points obj_points_fused.npz] [--out_poses obj_pose_fused.npz]

Agreed with the user 7 Dec (their idea: "build the 3d object from all the frames instead of one frame. like the splat,
track with render and compare"). SAM 3D Objects builds the mesh from one frame; one bad frame gave the eraser a piece of
the bag. Here, per rigid object (object_classes.json, when present, says which):
  1. On every frame the object is seen (mask of at least --min_px pixels), the depth map's points under its mask
     (eroded; hand pixels and their surroundings left out; depth outliers trimmed), with their colours, are carried
     into the object's frame by that frame's pose (--poses: T_world_obj and mesh_scale; metres, the pose's own frame).
  2. Fused on a --voxel grid: a cell is kept when points from at least --min_share of the frames (and 3) land in it.
     One frame's noise does not survive; surfaces seen from many sides do.
  3. Each frame's points are aligned to the fused model (trimmed ICP from that frame's pose): new per-frame poses.
     Fused again with them. --rounds times.
Then the model is tracked against every frame by drawing it and comparing with the frame's mask and depth
(object_mask_fit.py --points obj_points_fused.npz --poses obj_pose_fused.npz), a candidate next to the single-frame
mesh. What is not built: a Gaussian splat with photometric render-and-compare (the colours are kept for it).
Limits: depth noise of 3 to 8 cm in places makes a thin object fat; only the sides the camera saw exist; frames with
the object mostly behind the hand add little.
Writes --out_points: obj_points (N, P, 3) in the object's frame, obj_colors (N, P, 3), obj_ids, the per-object point
counts; --out_poses: the refined T_cam_obj and T_world_obj with mesh_scale 1 (the model is in metres).
"""
import argparse, json, os, sys
import cv2, numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402
from classify_objects import icp, _icp, frame_index  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run"); ap.add_argument("--poses", default="obj_pose_fit.npz"); ap.add_argument("--clip", default="clip_hawor_s6g")
    ap.add_argument("--masks", default="obj_masks_meshed.npz"); ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--voxel", type=float, default=0.004); ap.add_argument("--min_share", type=float, default=0.08); ap.add_argument("--min_px", type=int, default=400)
    ap.add_argument("--out_points", default="obj_points_fused.npz"); ap.add_argument("--out_poses", default="obj_pose_fused.npz"); ap.add_argument("--n", type=int, default=4000)
    a = ap.parse_args(); R_ = a.run.rstrip("/")
    _, c = clipdata.load(os.path.join(R_, a.clip)); Twc = c["cam_T_world_cam"]; T = len(Twc)
    d = np.load(os.path.join(R_, "depth_metric3d_rs.npz")); D, Kh = d["depth"], d["K_half"]; di = {frame_index(f): i for i, f in enumerate(d["frames"])}
    HM = np.load(os.path.join(R_, "hand_masks_sam2.npz"))["masks"].any(0) if os.path.exists(os.path.join(R_, "hand_masks_sam2.npz")) else None
    M = np.load(os.path.join(R_, a.masks))["masks"]; po = np.load(os.path.join(R_, a.poses)); Tw0 = po["T_world_obj"].copy()
    sc = po["mesh_scale"] if "mesh_scale" in po.files else np.ones(len(Tw0))
    ids = [str(x) for x in po["obj_ids"]]
    cls = json.load(open(os.path.join(R_, "object_classes.json")))["tracks"] if os.path.exists(os.path.join(R_, "object_classes.json")) else {}
    cap = cv2.VideoCapture(os.path.join(R_, "video.mp4")); imgs = []
    while True:
        ok, im = cap.read()
        if not ok:
            break
        imgs.append(cv2.resize(im, (D.shape[2], D.shape[1]), interpolation=cv2.INTER_AREA))
    P_out, C_out, Tw_out = [], [], Tw0.copy()
    for o in range(len(Tw0)):
        if cls and cls.get(ids[o], {}).get("cls", "rigid") != "rigid":
            print("%s: %s, not modelled" % (ids[o], cls[ids[o]]["cls"])); P_out.append(np.zeros((a.n, 3))); C_out.append(np.zeros((a.n, 3))); continue
        frames = {}
        for t in range(min(T, len(M[o]))):
            i = di.get(t)
            if i is None or M[o, t].sum() < a.min_px or not np.isfinite(Tw0[o, t]).all():
                continue
            mk = cv2.erode(M[o, t].astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
            if HM is not None and t < len(HM):
                mk &= ~(cv2.dilate(HM[t].astype(np.uint8), np.ones((15, 15), np.uint8)) > 0)
            mk = cv2.resize(mk.astype(np.uint8), (D.shape[2], D.shape[1]), interpolation=cv2.INTER_NEAREST) > 0
            v, u = np.nonzero(mk); z = D[i][v, u].astype(float); ok = np.isfinite(z) & (z > 0.05)
            if ok.sum() < 50:
                continue
            u, v, z = u[ok], v[ok], z[ok]; med = np.median(z); mad = np.median(np.abs(z - med)) + 1e-3; k = np.abs(z - med) < 3 * mad
            X = np.stack([(u[k] - Kh[0, 2]) / Kh[0, 0] * z[k], (v[k] - Kh[1, 2]) / Kh[1, 1] * z[k], z[k]], 1) @ Twc[t, :3, :3].T + Twc[t, :3, 3]
            col = imgs[t][v[k], u[k]][:, ::-1].astype(float) / 255 if t < len(imgs) else np.full((k.sum(), 3), 0.5)
            frames[t] = (X, col)
        if len(frames) < 5:
            print("%s: seen on %d usable frames, not modelled" % (ids[o], len(frames))); P_out.append(np.zeros((a.n, 3))); C_out.append(np.zeros((a.n, 3))); continue
        Tw = Tw0[o].copy()
        for r in range(a.rounds + 1):
            pts, cols, fid = [], [], []
            for j, (t, (X, col)) in enumerate(frames.items()):
                Rm, tm = Tw[t, :3, :3], Tw[t, :3, 3]; pts.append((X - tm) @ Rm); cols.append(col); fid.append(np.full(len(X), j))
            pts, cols, fid = np.concatenate(pts), np.concatenate(cols), np.concatenate(fid)
            key = np.floor(pts / a.voxel).astype(np.int64); _, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel()
            nf = np.zeros(inv.max() + 1); pair = np.unique(np.stack([inv, fid], 1), axis=0); np.add.at(nf, pair[:, 0], 1)
            keep = nf[inv] >= max(3, a.min_share * len(frames))
            cnt = np.bincount(inv[keep], minlength=len(nf)); good = cnt > 0
            cen = np.stack([np.bincount(inv[keep], pts[keep, k], minlength=len(nf)) for k in range(3)], 1)[good] / cnt[good, None]
            cc = np.stack([np.bincount(inv[keep], cols[keep, k], minlength=len(nf)) for k in range(3)], 1)[good] / cnt[good, None]
            print("%s round %d: %d frames, %d cells kept of %d, extents %s m" % (ids[o], r, len(frames), len(cen), len(nf), np.round(np.ptp(cen, 0), 3) if len(cen) else "-"))
            if r == a.rounds or len(cen) < 50:
                break
            tree = cKDTree(cen)
            for t, (X, _) in frames.items():                                # each frame's points onto the model, from its own pose
                Rm, tm = Tw[t, :3, :3], Tw[t, :3, 3]
                R1, t1, _ = _icp(cen, tree, X, Rm.T, -Rm.T @ tm, 20, 0.7)     # world -> object, refined
                Tn = np.eye(4); Tn[:3, :3] = R1.T; Tn[:3, 3] = -R1.T @ t1; Tw[t] = Tn
        sel = np.random.default_rng(0).choice(len(cen), a.n, replace=len(cen) < a.n)
        P_out.append(cen[sel]); C_out.append(cc[sel]); Tw_out[o] = Tw
    Tcw = np.linalg.inv(Twc); Pc = np.einsum("tij,otjk->otik", Tcw, Tw_out)
    np.savez_compressed(os.path.join(R_, a.out_points), obj_points=np.array(P_out), obj_colors=np.array(C_out), obj_ids=np.array(ids))
    out = dict(po); out.update(T_cam_obj=Pc, T_world_obj=Tw_out, mesh_scale=np.ones(len(Tw_out)))
    np.savez_compressed(os.path.join(R_, a.out_poses), **out)
    print("wrote", a.out_points, a.out_poses)


if __name__ == "__main__":
    main()
