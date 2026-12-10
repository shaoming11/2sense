"""Training data for the stage 5.6 motion prior from OakInk2 annotation pickles alone (no images are read).

Run in the HaWoR container (torch and manotorch), like make_gt.py:

    XRAY_PYTHONPATH=/src/manotorch box/components/hawor/run.sh python /xray/box/datasets/oakink2/make_prior_data.py \
        --anno /work/oak_anno/pkl --mano /licensed/mano_v1_2 --out /work/prior_data/oakink2

Per pickle <out>/<short name>.npz, in the layout of box/datasets/arctic/make_prior_data.py, at the video's 30 fps:
  cam_T_cam_world (T, 4, 4), cam_K (3, 3), image_size (848, 480), up_axis (0, 1, 0)
  hand_joints_world (2, T, 21, 3)   left, right; joints exactly as make_gt.py computes them
  obj_T_world (2, T, 4, 4)          the two objects whose centres move most; NaN where there is none
Only the longest run of frames on which both hands are annotated is kept (the trainer takes no gaps), and a
sequence whose run is shorter than --min_frames is skipped. Short name = make_gt.py's (scene, task, first 8 of the id).
"""
import argparse, glob, os, pickle
import numpy as np, torch
from manotorch.manolayer import ManoLayer

ap = argparse.ArgumentParser()
for k in ("anno", "mano", "out"):
    ap.add_argument("--" + k, required=True)
ap.add_argument("--min_frames", type=int, default=300)
a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
torch.set_num_threads(2)                                    # several of these run side by side on a shared box
layers = {s: ManoLayer(mano_assets_root=a.mano, rot_mode="quat", side=n, center_idx=0, use_pca=False, flat_hand_mean=True) for s, n in (("lh", "left"), ("rh", "right"))}
for f in sorted(glob.glob(a.anno + "/*.pkl")):
    seq = os.path.basename(f)[:-4]; short = seq.split("++")[0] + "_" + seq.split("__")[2][:8]; dst = os.path.join(a.out, short + ".npz")
    if os.path.exists(dst):
        continue
    try:
        with open(f, "rb") as fh:
            anno = pickle.load(fh)
        fids = list(anno["frame_id_list"]); T = len(fids); J = np.full((2, T, 21, 3), np.nan)
        for h, side in enumerate(("lh", "rh")):
            have = [i for i, fid in enumerate(fids) if fid in anno["raw_mano"]]
            if have:
                g = lambda k: torch.cat([anno["raw_mano"][fids[i]][side + "__" + k] for i in have]).float()   # noqa: E731
                with torch.no_grad():
                    J[h, have] = (layers[side](pose_coeffs=g("pose_coeffs"), betas=g("betas")).joints + g("tsl").unsqueeze(1)).numpy()
        ok = np.isfinite(J).all((0, 2, 3)); best = (0, 0); t = 0
        while t < T:
            if not ok[t]:
                t += 1; continue
            e = t
            while e < T and ok[e]:
                e += 1
            best = max(best, (e - t, t)); t = e
        n, t0 = best
        if n < a.min_frames:
            print("skip  %s: longest run with both hands is %d frames" % (short, n), flush=True); np.savez(dst + ".skip.npz", n=n); continue
        sl = slice(t0, t0 + n); ids = fids[sl]
        Tcw = np.stack([anno["cam_extr"]["egocentric"][fid] for fid in ids]); K = np.asarray(anno["cam_intr"]["egocentric"][ids[0]], float)
        objs = []
        for oid in anno["obj_list"]:
            To = np.full((n, 4, 4), np.nan)
            for i, fid in enumerate(ids):
                if int(fid) in anno["obj_transf"][oid]:
                    To[i] = anno["obj_transf"][oid][int(fid)]
            c = To[:, :3, 3]; objs.append((np.nanmax(np.linalg.norm(c - np.nanmedian(c, 0), axis=1)) if np.isfinite(c).any() else -1, To))
        objs = [o[1] for o in sorted(objs, key=lambda o: -o[0])[:2]]
        while len(objs) < 2:
            objs.append(np.full((n, 4, 4), np.nan))
        np.savez_compressed(dst, cam_T_cam_world=Tcw.astype(np.float32), cam_K=K, image_size=np.array([848, 480]), up_axis=np.array([0, 1.0, 0]),
                            hand_joints_world=J[:, sl].astype(np.float32), obj_T_world=np.stack(objs).astype(np.float32), sequence=seq)
        print("wrote %s: %d of %d frames" % (short, n, T), flush=True)
    except Exception as e:  # noqa: BLE001
        print("FAILED %s: %r" % (short, e), flush=True)
