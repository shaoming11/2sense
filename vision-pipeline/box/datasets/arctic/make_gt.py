"""Turn the downloaded ARCTIC sequences into what the eval needs: an egocentric video and ground truth.

Run on the box with the geocalib environment (torch, cv2, smplx, scipy):

    ~/xray/envs/geocalib/bin/python make_gt.py --data ~/xray/datasets/arctic/data \
        --mano /lambda/nfs/shao/xray/licensed/mano --smplx ~/xray/licensed_local/models/smplx \
        --pipeline ~/xray/pipeline --out ~/xray/scratch/arctic

Per sequence it writes <out>/<subject>__<sequence>/ in the same layout as the OakInk2 step:
    video.mp4      the head camera's frames, UNDISTORTED, 840x600, 30 fps
    gt.npz         sequence, frame_ids, fps, up_axis, cam_K (T,3,3), cam_T_cam_world (T,4,4),
                   hand_joints_world (2,T,21,3)
    body_gt.npz    body_joints_world (T,22,3), head_R_world, wrist_R_world

Facts this rests on, each read from ARCTIC's repo (commit 49f3eb4) on 2 Dec 2026:
  * View 0 of cropped_images is the whole head-camera frame (2800x2000) at 0.3 scale, not a crop
    (src/arctic/processing.py: "egocam bbox: it has fixed dim").
  * Image file number minus misc.json's ioi_offset is the ground-truth frame index.
  * The head camera has lens distortion: `dist8` in *.egocam.dist.npy, OpenCV's 8-coefficient
    rational model (common/transforms.py). The frames are undistorted here, because every hand
    candidate assumes a pinhole camera; `intrinsics`, scaled by 0.3, then applies as it is.
  * Hands: smplx MANO, use_pca=False, flat_hand_mean=False (common/body_models.py), so the mean
    pose is added; one shape per hand per sequence. Object translations are millimetres; hands,
    body and camera are metres.
  * Body: smplx SMPL-X of the subject's gender with the subject's own v_template, flat_hand_mean=True.
"""
import argparse, glob, json, os, subprocess, sys, zipfile
import cv2, numpy as np, torch, smplx
from scipy.spatial.transform import Rotation

ap = argparse.ArgumentParser()
for k in ("data", "mano", "smplx", "pipeline", "out"):
    ap.add_argument("--" + k, required=True)
a = ap.parse_args()
sys.path.insert(0, os.path.expanduser(a.pipeline))
import mano_torch  # noqa: E402

D = os.path.expanduser(a.data)
misc = json.load(open(D + "/meta/misc.json"))
hands = [mano_torch.Mano(mano_torch.find_pkl(os.path.expanduser(a.mano), s), flat_hand_mean=False, left_shape_fix=False)
         for s in ("left", "right")]
SCALE = 0.3

def read_obj_vertices(path):
    return np.array([[float(x) for x in l.split()[1:4]] for l in open(path) if l.startswith("v ")], dtype=np.float32)

for z in sorted(glob.glob(D + "/cropped_images_zips/*/*.zip")):
    sid, seq = z.split("/")[-2], os.path.basename(z)[:-4]
    out = os.path.join(os.path.expanduser(a.out), "%s__%s" % (sid, seq))
    if os.path.exists(out + "/body_gt.npz"):
        continue
    if not os.path.exists("%s/raw_seqs/%s/%s.egocam.dist.npy" % (D, sid, seq)):
        print("skip %s/%s: no ground truth released (ARCTIC withholds its test subject)" % (sid, seq), flush=True)
        continue
    os.makedirs(out + "/frames", exist_ok=True)
    ego = np.load("%s/raw_seqs/%s/%s.egocam.dist.npy" % (D, sid, seq), allow_pickle=True).item()
    mano = np.load("%s/raw_seqs/%s/%s.mano.npy" % (D, sid, seq), allow_pickle=True).item()
    sx = np.load("%s/raw_seqs/%s/%s.smplx.npy" % (D, sid, seq), allow_pickle=True).item()
    N = len(ego["R_k_cam_np"])
    K = np.array(ego["intrinsics"], dtype=np.float64) * SCALE
    K[2, 2] = 1
    dist = np.array(ego["dist8"], dtype=np.float64)

    # frames: view 0, undistorted, kept only where a ground-truth frame exists
    with zipfile.ZipFile(z) as zf:
        names = sorted(n for n in zf.namelist() if n.startswith("0/") and n.endswith(".jpg"))
        idx = []
        for n in names:
            g = int(os.path.basename(n)[:-4]) - misc[sid]["ioi_offset"]
            if not (0 <= g < N):
                continue
            img = cv2.imdecode(np.frombuffer(zf.read(n), np.uint8), cv2.IMREAD_COLOR)
            cv2.imwrite("%s/frames/%05d.jpg" % (out, len(idx)), cv2.undistort(img, K, dist), [cv2.IMWRITE_JPEG_QUALITY, 95])
            idx.append(g)
    idx = np.array(idx)
    if (np.diff(idx) != 1).any():
        print("  note: %s has gaps in its frame numbers" % seq)
    h, w = img.shape[:2]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "30", "-i", out + "/frames/%05d.jpg", "-c:v", "libx264",
                    "-crf", "12", "-pix_fmt", "yuv420p", out + "/video.mp4"], check=True)
    subprocess.run(["rm", "-rf", out + "/frames"])

    T = np.tile(np.eye(4), (len(idx), 1, 1))
    T[:, :3, :3] = np.array(ego["R_k_cam_np"])[idx]
    T[:, :3, 3] = np.array(ego["T_k_cam_np"])[idx].reshape(-1, 3)
    joints = np.zeros((2, len(idx), 21, 3))
    for h_i, side in enumerate(("left", "right")):
        m = mano[side]
        t = lambda k: torch.as_tensor(np.array(m[k])[idx], dtype=torch.float64)  # noqa: E731
        betas = torch.as_tensor(np.array(m["shape"]), dtype=torch.float64).expand(len(idx), 10)
        with torch.no_grad():
            joints[h_i] = hands[h_i](t("rot"), t("pose"), betas, t("trans"), joints_only=True)[1].numpy()

    gender = misc[sid]["gender"]
    body = smplx.create(model_path=os.path.join(os.path.expanduser(a.smplx), "SMPLX_%s.npz" % gender.upper()), model_type="smplx",
                        gender=gender, num_pca_comps=45, flat_hand_mean=True, use_pca=False, batch_size=len(idx),
                        v_template=read_obj_vertices("%s/meta/subject_vtemplates/%s.obj" % (D, sid)))
    p = {k: torch.as_tensor(np.array(v)[idx], dtype=torch.float32) for k, v in sx.items()}
    with torch.no_grad():
        bj = body(**p).joints[:, :22].numpy()
    # global joint rotations by walking the skeleton
    parents = body.parents.numpy()[:22]
    local = np.concatenate([np.array(sx["global_orient"])[idx][:, None], np.array(sx["body_pose"])[idx].reshape(-1, 21, 3)], axis=1)
    Rl = Rotation.from_rotvec(local.reshape(-1, 3)).as_matrix().reshape(len(idx), 22, 3, 3)
    Rg = [Rl[:, 0]]
    for j in range(1, 22):
        Rg.append(Rg[parents[j]] @ Rl[:, j])
    Rg = np.stack(Rg, axis=1)

    # which world axis is up: the direction from the feet to the head
    d = np.median(bj[:, 15] - bj[:, [10, 11]].mean(axis=1), axis=0)
    up = np.zeros(3); up[np.argmax(np.abs(d))] = np.sign(d[np.argmax(np.abs(d))])
    np.savez_compressed(out + "/gt.npz", sequence="%s/%s" % (sid, seq), frame_ids=idx, fps=30.0, up_axis=up,
                        cam_K=np.tile(K, (len(idx), 1, 1)), cam_T_cam_world=T, hand_joints_world=joints)
    np.savez_compressed(out + "/body_gt.npz", body_joints_world=bj, head_R_world=Rg[:, 15], wrist_R_world=Rg[:, [20, 21]],
                        joint_names=np.array(["see box/datasets/oakink2/make_body_gt.py"]))
    w_gap = np.linalg.norm(bj[:, [20, 21]] - joints[:, :, 0].transpose(1, 0, 2), axis=2) * 1000
    cam = np.einsum("tij,htnj->htni", T[:, :3, :3], joints) + T[None, :, None, :3, 3]
    uv = np.einsum("ij,htnj->htni", K, cam); uv = uv[..., :2] / uv[..., 2:]
    inside = ((uv[..., 0] >= 0) & (uv[..., 0] < w) & (uv[..., 1] >= 0) & (uv[..., 1] < h) & (cam[..., 2] > 0)).sum(2) >= 11
    print("%s__%s: %d frames %dx%d | up %s | body wrist vs hand wrist %.0f mm | hands in view %.0f%% / %.0f%% | wrist depth median %.2f m" % (
        sid, seq, len(idx), w, h, up.astype(int).tolist(), np.median(w_gap), 100 * inside[0].mean(), 100 * inside[1].mean(),
        np.median(cam[:, :, 0, 2])), flush=True)
