"""How well do the two "lost" signals separate lost frames from held ones? From saved poses, no tracking.

Run in the FoundationPose container:

    python /xray/box/datasets/dexycb/lost_signals.py --work /work/dexycb_obj --meshes /work/dexycb_meshes --pose obj_pose_fp_sensor.npz

For every object-frame with a pose and at least 300 true visible pixels: the see-through share and the
mask cover (run_pose.lost_signals), and whether the frame is lost (centre error over 50 mm).
Thresholds are picked on subject 03 (best balanced accuracy) and reported on subject 04.
"""
import argparse, glob, os, sys
import cv2, numpy as np, torch, trimesh

sys.path.insert(0, "/xray/foundationpose"); sys.path.insert(0, "/opt/FoundationPose")
import nvdiffrast.torch as dr  # noqa: E402
from run_pose import rasterize, lost_signals  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--work", required=True); ap.add_argument("--meshes", required=True); ap.add_argument("--pose", required=True)
ap.add_argument("--out", default="/work/dexycb_lost_signals.npz")
ap.add_argument("--report_only", action="store_true", help="skip the computing and report from --out")
a = ap.parse_args()
glctx = dr.RasterizeCudaContext(); dev = "cuda"; meshes = {}
rows = []
for d in ([] if a.report_only else sorted(glob.glob(a.work + "/*/"))):
    gt, og, po = np.load(d + "gt.npz"), np.load(d + "obj_gt.npz"), np.load(d + a.pose)
    src = open(d + "frames_dir.txt").read().strip(); subj = os.path.basename(d.rstrip("/")).split("__")[0][-2:]
    K = torch.as_tensor(gt["cam_K"][0], dtype=torch.float32, device=dev); T = po["T_cam_obj"].shape[1]
    for t in range(T):
        depth = cv2.imread("%s/aligned_depth_to_color_%06d.png" % (src, t), cv2.IMREAD_UNCHANGED).astype(np.float32) / 1000.0
        with np.load("%s/labels_%06d.npz" % (src, t)) as lab:
            seg = lab["seg"]
        for i, oid in enumerate(og["obj_ids"]):
            Te, Tg = po["T_cam_obj"][i, t], og["obj_T_world"][i, t]
            if po["vis_px"][i, t] < 300 or not np.isfinite(Te).all() or not np.isfinite(Tg).all():
                continue
            if oid not in meshes:
                m = trimesh.load("%s/%s/textured_simple.obj" % (a.meshes, oid), process=False, force="mesh")
                meshes[oid] = (torch.as_tensor(np.asarray(m.vertices), dtype=torch.float32, device=dev), torch.as_tensor(np.asarray(m.faces), dtype=torch.int32, device=dev))
            v, f = meshes[oid]; Tt = torch.as_tensor(Te, dtype=torch.float32, device=dev)
            dren, _ = rasterize(glctx, v @ Tt[:3, :3].T + Tt[:3, 3], f, K, depth.shape[0], depth.shape[1])
            th, cv_ = lost_signals(dren.cpu().numpy(), depth, seg == og["seg_ids"][i])
            c = og["obj_points"][i].mean(0)
            rows.append((int(subj), str(oid) == str(gt["grasped"]), th, cv_, 1000 * np.linalg.norm((Te[:3, :3] @ c + Te[:3, 3]) - (Tg[:3, :3] @ c + Tg[:3, 3]))))
R = np.load(a.out)["rows"] if a.report_only else np.array(rows, dtype=float)
if not a.report_only:
    np.savez_compressed(a.out, rows=R)
subj, grasped, th, cov, err = R.T; lost = err > 50; grasped = grasped > 0
print("%d object-frames; lost (over 50 mm) %d; of the lost, grasped %d" % (len(R), lost.sum(), (lost & grasped).sum()))


def auc(s, y):
    k = np.isfinite(s); s, y = s[k], y[k]; o = np.argsort(s); r = np.empty(len(s)); r[o] = np.arange(1, len(s) + 1)
    return (r[y].sum() - y.sum() * (y.sum() + 1) / 2) / (y.sum() * (~y).sum())


for name, s in (("see-through", th), ("1 - mask cover", 1 - cov)):
    tr = (subj == 3) & np.isfinite(s); te = (subj == 4) & np.isfinite(s)
    best = max(np.linspace(0.02, 0.98, 49), key=lambda q: ((s[tr] > q)[lost[tr]].mean() + (s[tr] <= q)[~lost[tr]].mean()) / 2)
    print("%-15s no value on %.1f%% of frames (%.1f%% of lost ones) | AUC subject 03 %.3f, 04 %.3f | threshold %.2f from subject 03 -> on subject 04: catches %.0f%% of lost frames, false alarms on %.2f%% of held frames (%.2f%% for table objects)" % (
        name, 100 * (~np.isfinite(s)).mean(), 100 * (~np.isfinite(s))[lost].mean(), auc(s[subj == 3], lost[subj == 3]), auc(s[subj == 4], lost[subj == 4]), best,
        100 * (s[te] > best)[lost[te]].mean(), 100 * (s[te] > best)[~lost[te]].mean(), 100 * (s[te & ~grasped] > best)[~lost[te & ~grasped]].mean()))
    for q in (0.2, 0.3, 0.5, 0.7):
        print("      threshold %.1f on subject 04: catches %.0f%%, false alarms %.2f%%" % (q, 100 * (s[te] > q)[lost[te]].mean(), 100 * (s[te] > q)[~lost[te]].mean()))
