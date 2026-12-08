"""Dyn-HaMR world results -> our clip, every track, placed by handedness, through the camera frame and the given camera.
    DYN=<dyn-hamr dir> python dynhamr_to_clip2.py <log dir> <out clip dir> <source clip for camera> [--smooth]"""
import os, sys, glob, json, numpy as np, torch
D, OUTC, SRC = sys.argv[1:4]; SMOOTH = "--smooth" in sys.argv; PHASE = os.environ.get("PHASE", "smooth_fit")
sys.path.insert(0, os.environ["DYN"]); os.chdir(os.environ["DYN"])
from body_model import MANO, run_mano
from util.loaders import load_config_from_log, resolve_cfg_paths
from vis.tools import smooth_results
sys.path.insert(0, "/home/ubuntu/xray/pipeline"); import clipdata
cfg = resolve_cfg_paths(load_config_from_log(D))
f = sorted(glob.glob(f"{D}/{PHASE}/*_000000_world_results.npz" if PHASE == "prior" else f"{D}/{PHASE}/*_world_results.npz"))[-1]; print("reading", f); r = {k: torch.tensor(v).float() for k, v in np.load(f).items()}
ti = json.load(open(f"{D}/track_info.json")); s0, s1 = ti["meta"]["seq_interval"]; B, T = r["trans"].shape[:2]
hm = MANO(batch_size=B * T, pose2rot=True, **{k.lower(): v for k, v in dict(cfg.MANO).items()})
if SMOOTH:
    ro, pb, bt = [], [], []
    for b in range(B):
        a, p_, c_, _ = smooth_results(r["root_orient"][b:b+1], r["pose_body"][b:b+1], r["betas"][b:b+1], r["is_right"][b:b+1]); ro.append(a); pb.append(p_); bt.append(c_)
    r["root_orient"], r["pose_body"], r["betas"] = torch.cat(ro), torch.cat(pb), torch.cat(bt)
Jw = run_mano(hm, r["trans"], r["root_orient"], r["pose_body"], r["is_right"], r["betas"])["joints"].numpy()   # (B,T,21,3)
meta, c = clipdata.load(SRC); Twc = c["cam_T_world_cam"]; N = len(Twc)
R = r["cam_R"][0].numpy(); t = r["cam_t"][0].numpy()
J = np.full((2, N, 21, 3), np.nan); src = np.zeros((2, N), np.uint8); keys = sorted(ti["tracks"].keys(), key=int)
for b in range(B):
    h = 1 if float(r["is_right"][b].mean()) > 0.5 else 0
    Jc = np.einsum("tij,tkj->tki", R, Jw[b]) + t[:, None]
    Jo = np.einsum("tij,tkj->tki", Twc[s0:s1, :3, :3], Jc) + Twc[s0:s1, None, :3, 3]
    vm = np.array(ti["tracks"][keys[b]]["vis_mask"], bool)[s0:s1]
    take = np.isnan(J[h, s0:s1]).any((1, 2)) | vm                     # two tracks of one hand: a seen frame wins
    J[h, s0:s1][take] = Jo[take]
    src[h, s0:s1][take] = np.where(vm[take], clipdata.SOURCE_IMAGE_DET, clipdata.SOURCE_INFILLED)
    print("track", b, "hand", "LR"[h], "frames", s0, s1, "seen", int(vm.sum()))
oc = {k: v for k, v in c.items() if k in ("cam_K", "cam_T_world_cam")}; oc["hand_joints"] = J; oc["hand_source"] = src; oc["hand_observed"] = src >= clipdata.OBSERVED_FROM
m2 = dict(meta); m2["fields"] = {k: v for k, v in meta["fields"].items() if k in oc}
m2["fields"]["hand_joints"] = {"stage": 2, "producer": "Dyn-HaMR %s%s, camera frame through the source clip's camera" % (PHASE, " + its render smoothing" if SMOOTH else ""), "status": "estimated"}
for k in ("hand_source", "hand_observed"):
    m2["fields"][k] = dict(meta["fields"].get(k, {}), producer="Dyn-HaMR vis_mask")
clipdata.save(OUTC, m2, oc); print("wrote", OUTC)
