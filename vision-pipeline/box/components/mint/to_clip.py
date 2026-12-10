"""Convert one MINT run into the project's per-clip format (pipeline/clipdata.py).

Run inside the MINT container, from /opt/mint, after `python -m mint infer`:

    python /xray/mint/to_clip.py --pred /work/x/mint/prediction.npz --video /work/x/video.mp4 --out /work/x/clip_mint

The decoding is MINT's own, the same calls its renderer makes (mint/visualization/render.py,
prepare_scene): `decode_camera_pose_enc(..., fov_mean=True)` for the camera, and
`prediction_to_hands` -> `hand6d_cam_to_world` -> `decode_hand_6d` -> `run_mano` for the hands,
including its default of one hand shape per clip (the mean of the per-frame shapes).

What MINT gives and does not give:
  * It predicts its own camera and field of view. No intrinsics are passed in, and there
    is no SLAM. The world frame is the first frame's camera.
  * It outputs a pose for both hands on every frame, plus a presence score per hand.
    There is no detector and no separate infiller, so "where the estimate came from"
    has only two values here (Proposed rule): presence at or above MINT's own
    threshold -> estimated from the image; below it -> the model's output for a hand
    it says is not there, kept and marked as not observed (the "infilled" code).
  * Run it with `--hand-mode hard`: MINT's CLI default smooths the hands (UKF + RTS),
    and smoothing is stage 6's job.
"""
import argparse
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.getcwd())
sys.path.insert(0, "/xray/pipeline")

import clipdata  # noqa: E402
from mint.visualization import geometry, mano  # noqa: E402
from mint.visualization.render import predicted_presence, prediction_to_hands  # noqa: E402

MINT_COMMIT = "1bd21e4"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", required=True)
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--orig_size", type=int, nargs=2, default=None, metavar=("W", "H"),
                    help="size of the original frames, when --video is a cropped or padded copy of them")
    ap.add_argument("--offset", type=float, nargs=2, default=(0.0, 0.0), metavar=("DX", "DY"),
                    help="where the copy's top-left corner sits in the original frame, in pixels "
                         "(crop from x=95: 95 0; pad 70 rows on top: 0 -70)")
    ap.add_argument("--focal", type=float, default=0.0,
                    help="known focal length in pixels. MINT has no input for it, so it is applied afterwards "
                         "(Proposed): each hand is moved along the camera's viewing axis so its depth is "
                         "multiplied by focal / MINT's own focal. See KNOWN FOCAL below.")
    args = ap.parse_args()

    with np.load(args.pred, allow_pickle=False) as z:
        pred = {k: z[k] for k in z.files}
    cap = cv2.VideoCapture(args.video)
    width, height = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    n_video = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = float(cap.get(cv2.CAP_PROP_FPS))
    cap.release()
    T = len(pred["pose_enc"])
    if T != n_video:
        sys.exit("MINT predicted %d frames but the video has %d: run it with --target-fps at the video's "
                 "rate and --max-frames above its length" % (T, n_video))

    mano.ensure_mano_weights()
    cam_c2w, K = geometry.decode_camera_pose_enc(pred["pose_enc"], height, width, fov_mean=True)
    cam = np.asarray(cam_c2w, dtype=np.float64)
    if cam.shape[1:] == (3, 4):
        full = np.tile(np.eye(4), (T, 1, 1))
        full[:, :3, :4] = cam
        cam = full

    hands = prediction_to_hands(pred["hand"])
    hands = {side: {**v, "betas": np.repeat(v["betas"].mean(0, keepdims=True), len(v["betas"]), axis=0)}
             for side, v in hands.items()}                       # MINT's own default: one shape per clip
    world = geometry.hand6d_cam_to_world(hands, cam_c2w)
    out = {k: [] for k in ("hand_global_orient", "hand_pose", "hand_betas", "hand_transl", "hand_joints")}
    for side in ("left", "right"):
        v = world[side]
        is_right = side == "right"
        d = mano.decode_hand_6d(v["transl_cam"], v["orient6d"], v["pose6d"], v["betas"], is_right)
        _, joints = mano.run_mano(d["trans"], d["rot"], d["hand_pose"], d["betas"], is_right)
        out["hand_transl"].append(np.asarray(d["trans"], dtype=np.float64).reshape(T, 3))
        out["hand_global_orient"].append(np.asarray(d["rot"], dtype=np.float64).reshape(T, 3))
        out["hand_pose"].append(np.asarray(d["hand_pose"], dtype=np.float64).reshape(T, 45))
        out["hand_betas"].append(np.asarray(d["betas"], dtype=np.float64).reshape(T, 10))
        out["hand_joints"].append(np.asarray(joints, dtype=np.float64)[:, :21])
    arrays = {k: np.stack(v) for k, v in out.items()}

    # KNOWN FOCAL (Proposed). A pinhole camera maps a hand of size S at depth z to S*f/z
    # pixels, at pixel offset f*x/z from the centre. MINT fits the pixels with its own
    # focal f_m. If the true focal is f_t, the same pixels are explained by the same hand
    # at depth z*f_t/f_m with x and y unchanged. So each hand is shifted along the camera's
    # z axis by (f_t/f_m - 1) * (its wrist depth). The hand's rotation and finger pose are
    # left alone (a small perspective effect is ignored), and so is MINT's camera
    # trajectory, whose scale this does not correct.
    # A cropped or padded copy is the same camera looking through a different window, so
    # the 3D output needs no change: only the principal point moves back to where it is
    # in the original frame, and the clip is described at the original frame's size.
    K = np.array(K, dtype=np.float64)
    K[0, 2] += args.offset[0]
    K[1, 2] += args.offset[1]
    if args.orig_size:
        width, height = args.orig_size
    f_mint = float(np.asarray(K)[0, 0])
    if args.focal > 0:
        ratio = args.focal / f_mint
        R_wc = cam[:, :3, :3].transpose(0, 2, 1)               # world to camera rotation
        for h in range(2):
            wrist_cam = np.einsum("tij,tj->ti", R_wc, arrays["hand_joints"][h][:, 0] - cam[:, :3, 3])
            shift_cam = np.zeros_like(wrist_cam)
            shift_cam[:, 2] = (ratio - 1.0) * wrist_cam[:, 2]
            shift_world = np.einsum("tij,tj->ti", cam[:, :3, :3], shift_cam)
            arrays["hand_joints"][h] += shift_world[:, None, :]
            arrays["hand_transl"][h] += shift_world
        K = np.array([[args.focal, 0, K[0, 2]], [0, args.focal, K[1, 2]], [0, 0, 1.0]])

    present = predicted_presence(pred, T)                         # (T, 2) [left, right], MINT's own threshold
    if present is None:
        sys.exit("this checkpoint has no hand-presence output")
    source = np.where(present.T, clipdata.SOURCE_IMAGE_DET, clipdata.SOURCE_INFILLED).astype(np.uint8)

    producer = "mint@" + MINT_COMMIT
    fields = {
        "cam_K": ({"stage": 1, "producer": "given to to_clip.py", "status": "given",
                   "note": "known focal %.1f px; MINT's own estimate was %.1f px; principal point at the image centre"
                           % (args.focal, f_mint)}
                  if args.focal > 0 else
                  {"stage": 1, "producer": producer, "status": "estimated",
                   "note": "from MINT's predicted field of view, averaged over the clip; principal point at the image centre"}),
        "cam_T_world_cam": {"stage": 1, "producer": producer + " (its own camera head, no SLAM)", "status": "estimated"},
        "hand_source": {"stage": 2, "producer": "to_clip.py, from MINT's presence output", "status": "estimated"},
        "hand_observed": {"stage": 2, "producer": "to_clip.py, from hand_source", "status": "estimated"},
    }
    for name in arrays:
        fields[name] = {"stage": 2, "producer": producer + " (hand mode hard, one shape per clip)"
                        + (", depth rescaled to the known focal" if args.focal > 0 and name in ("hand_joints", "hand_transl") else ""),
                        "status": "estimated"}
    meta = {
        "source_video": os.path.basename(args.video),
        "n_frames": int(T), "fps": fps, "image_size": [width, height],
        "world_frame": "slam_first_camera",     # the first frame's camera; no SLAM is involved for MINT
        "observed_granularity": "hand",
        "mano": "smplx MANO as MINT's visualization code calls it",
        "input_window": {"video": os.path.basename(args.video), "offset_in_original_px": list(args.offset)},
        "source_note": "MINT has no detector or infiller: code 3 = presence at or above its threshold, "
                       "code 1 = its output for a hand it says is absent",
        "fields": fields,
    }
    arrays.update({"cam_K": np.asarray(K, dtype=np.float64), "cam_T_world_cam": cam,
                   "hand_source": source, "hand_observed": source >= clipdata.OBSERVED_FROM})
    clipdata.save(args.out, meta, arrays)
    errors, warnings = clipdata.validate(args.out)
    print(clipdata.summary(args.out))
    for w in warnings:
        print("warning:", w)
    for e in errors:
        print("ERROR:", e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
