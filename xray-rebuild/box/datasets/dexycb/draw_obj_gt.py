"""Check the DexYCB object ground truth by eye: the textured meshes drawn at their true poses
next to the camera image, and the sensor depth compared with the drawn depth.

Run in the FoundationPose container:

    python /xray/box/datasets/dexycb/draw_obj_gt.py --meshes /work/dexycb_meshes --frame 40 --out /work/dexycb_check.jpg <video folders>

One row per video: image | meshes at true pose | the two blended. Prints, per object, the median
of sensor depth / drawn depth over the drawn object's pixels and the share of them with no depth.
"""
import argparse, os, sys
import cv2, numpy as np, torch, trimesh

sys.path.insert(0, "/opt/FoundationPose")
import nvdiffrast.torch as dr  # noqa: E402
from Utils import nvdiffrast_render, make_mesh_tensors  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("seqs", nargs="+"); ap.add_argument("--meshes", required=True)
ap.add_argument("--frame", type=int, default=40); ap.add_argument("--out", required=True)
a = ap.parse_args()
glctx = dr.RasterizeCudaContext()
rows = []
for d in a.seqs:
    d = d.rstrip("/")
    gt, og = np.load(d + "/gt.npz"), np.load(d + "/obj_gt.npz")
    src = open(d + "/frames_dir.txt").read().strip()
    im = cv2.imread("%s/color_%06d.jpg" % (src, a.frame)); h, w = im.shape[:2]
    sens = cv2.imread("%s/aligned_depth_to_color_%06d.png" % (src, a.frame), cv2.IMREAD_UNCHANGED)
    out = np.zeros_like(im); zb = np.full((h, w), np.inf); own = np.full((h, w), -1)
    for i, name in enumerate(og["obj_ids"]):
        m = trimesh.load("%s/%s/textured_simple.obj" % (a.meshes, name), process=False, force="mesh")
        T = og["obj_T_world"][i, a.frame].astype(np.float32)
        col, dep, _ = nvdiffrast_render(K=gt["cam_K"][a.frame].astype(np.float64), H=h, W=w, ob_in_cams=torch.as_tensor(T[None], device="cuda"),
                                        glctx=glctx, mesh_tensors=make_mesh_tensors(m))
        col = (col[0].cpu().numpy() * 255).clip(0, 255).astype(np.uint8)[..., ::-1]; dep = dep[0].cpu().numpy()
        sel = (dep > 0) & (dep < zb); out[sel] = col[sel]; zb[sel] = dep[sel]; own[sel] = i
    print(os.path.basename(d), "grasped", gt["grasped"])
    for i, name in enumerate(og["obj_ids"]):
        m = own == i
        if sens is None or not m.any():
            print("   %-22s px %5d  (no sensor depth file)" % (name, m.sum()) if sens is None else "   %-22s not in view" % name)
            continue
        s = sens[m].astype(np.float32) / 1000.0; got = s > 0.001
        print("   %-22s px %5d  true depth %.2f m  sensor/true median %.3f  holes %2.0f%%" % (
            name, m.sum(), np.median(zb[m]), np.median(s[got] / zb[m][got]) if got.any() else np.nan, 100 * (1 - got.mean())))
    blend = np.where((out.sum(-1, keepdims=True) > 0), (0.5 * im + 0.5 * out).astype(np.uint8), im)
    rows.append(np.hstack([im, out, blend]))
cv2.imwrite(a.out, np.vstack(rows))
print("wrote", a.out)
