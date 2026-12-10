"""Stage 1.3 candidates: metric depth per frame from MoGe-2, Depth Pro or UniDepthV2, in depth_metric3d.npz's layout. PROPOSED.

    export PYTHONPATH=$XRAY_FS/depthcand/py:~/xray/src/wuji-ego-mint/third_party/MoGe
    ~/xray/envs/sam3d/bin/python box/components/depth/save_depth_cand.py --model moge2|depthpro|unidepth \
        --frames <folder of jpg frames> --K fx fy cx cy --out depth_<model>.npz [--stride 1]
    ... --model <m> --list jobs.txt [--stride 2]        # lines: "frames_folder fx fy cx cy out.npz", one model load

Code: MoGe is the copy that came with MINT (it has model/v2.py). Depth Pro (github.com/apple/ml-depth-pro),
UniDepth (github.com/lpiccinelli-eth/UniDepth) and MoGe's pinned utils3d were installed with
`pip install --no-deps --target $XRAY_FS/depthcand/py`, beside the sam3d environment, which has the packages
they need. Weights come from Hugging Face on first use: Ruicheng/moge-2-vitl (metric scale, no normals),
apple/DepthPro (depth_pro.pt), lpiccinelli/unidepth-v2-vitl14.
Every model is given the true camera, as Metric3D is in hawor/save_depth.py, so a comparison is of depth alone:
MoGe-2 the horizontal field of view (it takes the principal point as the image centre; the true one is a few
pixels off, which is ignored), Depth Pro the focal length in pixels, UniDepthV2 the full intrinsics.
Output: depth (T, H/2, W/2) float16 metres, 0 where the model gives no value and on frames skipped by --stride;
K_half; frames; producer.
"""
import argparse, dataclasses, glob, math, os
import cv2, numpy as np, torch


def load(name):
    """A function (rgb uint8 HxWx3, K as fx fy cx cy) -> depth HxW in metres, and the producer string."""
    if name == "moge2":
        from moge.model.v2 import MoGeModel
        m = MoGeModel.from_pretrained("Ruicheng/moge-2-vitl").cuda().eval()

        def f(rgb, K):
            return m.infer(torch.from_numpy(rgb).permute(2, 0, 1).float().cuda() / 255, fov_x=math.degrees(2 * math.atan(rgb.shape[1] / (2 * K[0]))))["depth"].float().cpu().numpy()
        return f, "MoGe-2 ViT-L (Ruicheng/moge-2-vitl), field of view given"
    if name == "depthpro":
        import depth_pro
        from depth_pro.depth_pro import DEFAULT_MONODEPTH_CONFIG_DICT as C
        from huggingface_hub import hf_hub_download
        m, tf = depth_pro.create_model_and_transforms(config=dataclasses.replace(C, checkpoint_uri=hf_hub_download("apple/DepthPro", "depth_pro.pt")), device=torch.device("cuda"), precision=torch.half)
        m.eval()

        def f(rgb, K):
            return m.infer(tf(rgb), f_px=torch.tensor(float(K[0]), device="cuda"))["depth"].float().cpu().numpy()
        return f, "Depth Pro (apple/DepthPro), focal length given, half precision"
    if name == "unidepth":
        from unidepth.models import UniDepthV2
        from unidepth.utils.camera import Pinhole
        m = UniDepthV2.from_pretrained("lpiccinelli/unidepth-v2-vitl14").cuda().eval()

        def f(rgb, K):
            cam = Pinhole(K=torch.tensor([[[K[0], 0, K[2]], [0, K[1], K[3]], [0, 0, 1]]], dtype=torch.float32))
            return m.infer(torch.from_numpy(rgb).permute(2, 0, 1), cam)["depth"].float().squeeze().cpu().numpy()
        return f, "UniDepthV2 ViT-L (lpiccinelli/unidepth-v2-vitl14), intrinsics given"
    raise SystemExit("unknown model " + name)


def one(f, producer, frames, K, out_path, stride):
    files = sorted(glob.glob(os.path.join(frames, "*.jpg")))
    if not files:
        print("no frames in", frames); return
    h, w = cv2.imread(files[0]).shape[:2]; out = np.zeros((len(files), h // 2, w // 2), np.float16)
    for i in range(0, len(files), stride):
        with torch.no_grad():
            d = f(cv2.cvtColor(cv2.imread(files[i]), cv2.COLOR_BGR2RGB), K)
        d = np.where(np.isfinite(d), d, 0).astype(np.float32)
        if d.shape != (h, w):
            d = cv2.resize(d, (w, h), interpolation=cv2.INTER_NEAREST)
        bad = cv2.resize((d <= 0).astype(np.uint8), (w // 2, h // 2), interpolation=cv2.INTER_NEAREST) > 0
        out[i] = np.where(bad, 0, cv2.resize(d, (w // 2, h // 2), interpolation=cv2.INTER_NEAREST))
        if i % (200 * stride) == 0:
            print("%s %d/%d median depth %.2f m, no value on %.0f%%" % (frames, i, len(files), float(np.median(d[d > 0])) if (d > 0).any() else 0, 100 * (d <= 0).mean()), flush=True)
    fx, fy, cx, cy = K
    np.savez_compressed(out_path, depth=out, K_half=np.array([[fx / 2, 0, cx / 2], [0, fy / 2, cy / 2], [0, 0, 1.0]]), frames=np.array([os.path.basename(x) for x in files]),
                        producer=producer + ("; every %dth frame, 0 elsewhere" % stride if stride > 1 else ""))
    print("wrote", out_path, out.shape, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--model", required=True); ap.add_argument("--frames"); ap.add_argument("--K", nargs=4, type=float); ap.add_argument("--out")
    ap.add_argument("--list", default=""); ap.add_argument("--stride", type=int, default=1); a = ap.parse_args()
    jobs = [(a.frames, a.K, a.out)] if not a.list else [(x[0], [float(v) for v in x[1:5]], x[5]) for x in (ln.split() for ln in open(a.list) if ln.strip())]
    f, producer = load(a.model)
    for frames, K, out_path in jobs:
        if not os.path.exists(out_path):
            one(f, producer, frames, K, out_path, a.stride)
