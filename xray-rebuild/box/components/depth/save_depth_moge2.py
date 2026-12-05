"""Stage 1.3 candidate: metric depth per frame from MoGe-2, in depth_metric3d.npz's layout. PROPOSED.

    PYTHONPATH=~/xray/src/wuji-ego-mint/third_party/MoGe ~/xray/envs/sam3d/bin/python box/components/depth/save_depth_moge2.py \
        --frames <folder of jpg frames> --K fx fy cx cy --out depth_moge2.npz [--stride 1]
    ... --list jobs.txt [--stride 2]        # lines: "frames_folder fx fy cx cy out.npz", one model load

The MoGe code is the copy that came with MINT (it has model/v2.py); the sam3d environment has the packages it
needs. Weights: Ruicheng/moge-2-vitl from Hugging Face (the metric-scale model, no normals).
The true horizontal field of view is passed in, as the true focal length is to Metric3D in
hawor/save_depth.py, so a comparison of the two is of depth alone. MoGe takes the principal point as the image
centre; the true one is a few pixels off, which is ignored.
Output: depth (T, H/2, W/2) float16 metres, 0 where MoGe masks a pixel out and on frames skipped by --stride;
K_half; frames; producer.
"""
import argparse, glob, math, os
import cv2, numpy as np, torch
from moge.model.v2 import MoGeModel


def one(model, frames, K, out_path, stride):
    files = sorted(glob.glob(os.path.join(frames, "*.jpg")))
    if not files:
        print("no frames in", frames); return
    h, w = cv2.imread(files[0]).shape[:2]; out = np.zeros((len(files), h // 2, w // 2), np.float16); fov = math.degrees(2 * math.atan(w / (2 * K[0])))
    for i in range(0, len(files), stride):
        rgb = cv2.cvtColor(cv2.imread(files[i]), cv2.COLOR_BGR2RGB)
        with torch.no_grad():
            d = model.infer(torch.from_numpy(rgb).permute(2, 0, 1).float().cuda() / 255, fov_x=fov)["depth"].float().cpu().numpy()
        d = np.where(np.isfinite(d), d, 0).astype(np.float32); bad = cv2.resize((d <= 0).astype(np.uint8), (w // 2, h // 2), interpolation=cv2.INTER_NEAREST) > 0
        out[i] = np.where(bad, 0, cv2.resize(d, (w // 2, h // 2), interpolation=cv2.INTER_NEAREST))
        if i % (200 * stride) == 0:
            print("%s %d/%d median depth %.2f m, masked out %.0f%%" % (frames, i, len(files), float(np.median(d[d > 0])) if (d > 0).any() else 0, 100 * (d <= 0).mean()), flush=True)
    fx, fy, cx, cy = K
    np.savez_compressed(out_path, depth=out, K_half=np.array([[fx / 2, 0, cx / 2], [0, fy / 2, cy / 2], [0, 0, 1.0]]), frames=np.array([os.path.basename(x) for x in files]),
                        producer="MoGe-2 ViT-L (Ruicheng/moge-2-vitl), field of view given" + ("; every %dth frame, 0 elsewhere" % stride if stride > 1 else ""))
    print("wrote", out_path, out.shape, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--frames"); ap.add_argument("--K", nargs=4, type=float); ap.add_argument("--out")
    ap.add_argument("--list", default=""); ap.add_argument("--stride", type=int, default=1); a = ap.parse_args()
    jobs = [(a.frames, a.K, a.out)] if not a.list else [(x[0], [float(v) for v in x[1:5]], x[5]) for x in (ln.split() for ln in open(a.list) if ln.strip())]
    model = MoGeModel.from_pretrained("Ruicheng/moge-2-vitl").cuda().eval()
    for frames, K, out_path in jobs:
        if not os.path.exists(out_path):
            one(model, frames, K, out_path, a.stride)
