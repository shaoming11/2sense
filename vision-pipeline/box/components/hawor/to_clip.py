"""Convert one HaWoR run into the project's per-clip format (pipeline/clipdata.py).

Run inside the HaWoR container, from /opt/HaWoR, after demo_headless.py:

    python /xray/hawor/to_clip.py --seq_folder /work/hawor-demo/video_0 --out /out/demo-video_0/clip

It reads HaWoR's own files and reuses HaWoR's own functions for the camera
(load_slam_cam) and the hand model (run_mano, run_mano_left), so the quaternion
order, the metric scale and the left-hand shape fix are HaWoR's, not re-derived.

What it adds that HaWoR's output lacks:
  * Where each hand estimate came from, per frame. HaWoR's own `pred_valid` is
    true for every frame its infiller touched, so it cannot tell a hand seen in
    the image from one that was invented. The pre-infill information is still on
    disk (frame_chunks_all.npy, model_tracks.npy) and is read from there.
  * NaN on frames with no estimate. HaWoR leaves those as zeros.
  * Hand joints in the world frame.

Fields written: camera intrinsics and poses (stage 1) and the hand fields (stage 2).
Everything else in section 3.1 is absent.
"""
import argparse
import glob
import os
import sys

import joblib
import numpy as np
import torch

sys.path.insert(0, os.getcwd())            # HaWoR
sys.path.insert(0, "/xray/pipeline")       # clipdata

import clipdata  # noqa: E402
from hawor.utils.process import run_mano, run_mano_left  # noqa: E402
from lib.eval_utils.custom_utils import load_slam_cam  # noqa: E402

HAWOR_COMMIT = "66c7d41"


def one(pattern):
    hits = sorted(glob.glob(pattern))
    if len(hits) != 1:
        sys.exit("expected exactly one match for %s, found %d" % (pattern, len(hits)))
    return hits[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seq_folder", required=True, help="HaWoR's folder for the clip (<video folder>/<video name>)")
    ap.add_argument("--out", required=True, help="clip folder to write")
    ap.add_argument("--focal_given", action="store_true",
                    help="set if the run was given --img_focal; otherwise HaWoR used its default")
    args = ap.parse_args()
    seq = args.seq_folder.rstrip("/")

    # ---- HaWoR's files ----
    trans, rot, pose, betas, valid = joblib.load(os.path.join(seq, "world_space_res.pth"))
    trans, rot, pose, betas = (x.float() for x in (trans, rot, pose, betas))
    valid = np.asarray(valid).astype(bool)                      # (2, T), after the infiller
    T = trans.shape[1]
    tracks_dir = one(os.path.join(seq, "tracks_*"))
    frame_chunks = joblib.load(os.path.join(tracks_dir, "frame_chunks_all.npy"))   # {0: left, 1: right}
    tracks = np.load(os.path.join(tracks_dir, "model_tracks.npy"), allow_pickle=True).item()
    slam_path = one(os.path.join(seq, "SLAM", "hawor_slam_w_scale_*.npz"))
    slam = np.load(slam_path, allow_pickle=True)

    # ---- camera (stage 1) ----
    _, _, R_c2w, t_c2w = load_slam_cam(slam_path)               # scale already applied
    cam = np.tile(np.eye(4), (T, 1, 1))
    cam[:, :3, :3] = R_c2w.numpy()[:T]
    cam[:, :3, 3] = t_c2w.numpy()[:T]
    focal = float(slam["img_focal"])
    cx, cy = (float(v) for v in slam["img_center"])
    K = np.array([[focal, 0, cx], [0, focal, cy], [0, 0, 1.0]])

    # ---- where each estimate came from (stage 2) ----
    source = np.full((2, T), clipdata.SOURCE_MISSING, dtype=np.uint8)
    source[valid] = clipdata.SOURCE_INFILLED
    for hand in (0, 1):
        for chunk in frame_chunks.get(hand, []):
            # HaWoR ran its network on these frames. Some boxes were interpolated.
            source[hand, np.asarray(chunk, dtype=int)] = clipdata.SOURCE_IMAGE_INTERP
    det_boxes = np.full((2, T, 4), np.nan)
    for trk in tracks.values():
        det = np.array([t["det"] for t in trk], dtype=bool)
        if not det.any():
            continue
        is_right = np.concatenate([t["det_handedness"] for t in trk]).ravel()[det]
        hand = 0 if is_right.sum() / len(is_right) < 0.5 else 1    # HaWoR's own rule
        for t in trk:
            f = int(t["frame"])
            if t["det"] and f < T and source[hand, f] == clipdata.SOURCE_IMAGE_INTERP:
                source[hand, f] = clipdata.SOURCE_IMAGE_DET
                det_boxes[hand, f] = np.asarray(t["det_box"]).reshape(-1)[:4]
    observed = source >= clipdata.OBSERVED_FROM

    # ---- hand joints in the world frame, with HaWoR's own MANO calls ----
    with torch.no_grad():
        left = run_mano_left(trans[0:1], rot[0:1], pose[0:1], betas=betas[0:1])["joints"]
        right = run_mano(trans[1:2], rot[1:2], pose[1:2], betas=betas[1:2])["joints"]
    joints = torch.cat([left, right], dim=0).cpu().numpy().astype(np.float64)       # (2, T, 21, 3)
    if joints.shape != (2, T, 21, 3):
        sys.exit("unexpected joints shape %s" % (joints.shape,))

    hand = {
        "hand_global_orient": rot.numpy().astype(np.float64),
        "hand_pose": pose.numpy().astype(np.float64),
        "hand_betas": betas.numpy().astype(np.float64),
        "hand_transl": trans.numpy().astype(np.float64),
        "hand_joints": joints,
    }
    # HaWoR can emit NaN on frames it flags as valid (seen on an OakInk2 sequence: NaN shape
    # and translation over a run of frames around its infiller). Such a frame holds no
    # estimate, so it is marked missing here and counted, not passed on as a hand.
    finite = np.ones((2, T), dtype=bool)
    for arr in hand.values():
        finite &= np.isfinite(arr.reshape(2, T, -1)).all(axis=2)
    nan_frames = (~finite) & (source != clipdata.SOURCE_MISSING)
    nan_by_source = {clipdata.SOURCE_NAMES[c]: int((nan_frames & (source == c)).sum())
                     for c in sorted(clipdata.SOURCE_NAMES) if c != clipdata.SOURCE_MISSING}
    source[nan_frames] = clipdata.SOURCE_MISSING
    observed = source >= clipdata.OBSERVED_FROM
    for arr in hand.values():
        arr[source == clipdata.SOURCE_MISSING] = np.nan        # not a hand at the origin

    # ---- image size ----
    import cv2
    first = sorted(glob.glob(os.path.join(seq, "extracted_images", "*.jpg")))[0]
    h, w = cv2.imread(first).shape[:2]

    producer = "hawor@" + HAWOR_COMMIT
    fields = {
        "cam_K": {
            "stage": 1, "producer": producer,
            "status": "given" if args.focal_given else "assumed",
            "note": "" if args.focal_given else
                    "focal %.0f px is HaWoR's built-in default, used because no --img_focal was passed; "
                    "the centre is the image centre" % focal,
        },
        "cam_T_world_cam": {"stage": 1, "producer": producer + " (masked DROID-SLAM, Metric3D scale %.4f)" % float(slam["scale"]),
                            "status": "estimated"},
    }
    for name in hand:
        fields[name] = {"stage": 2, "producer": producer + " (with its infiller)", "status": "estimated"}
    fields["hand_source"] = {"stage": 2, "producer": "to_clip.py, from HaWoR's frame_chunks_all and model_tracks",
                             "status": "estimated"}
    fields["hand_observed"] = {"stage": 2, "producer": "to_clip.py, from hand_source", "status": "estimated"}

    meta = {
        "source_video": os.path.basename(seq) + ".mp4",
        "n_frames": int(T),
        "fps": 30,                       # HaWoR resamples every video to 30 fps when extracting frames
        "image_size": [int(w), int(h)],
        "world_frame": "slam_first_camera",
        "observed_granularity": "hand",  # HaWoR gives nothing per joint
        "candidate_nan_frames": {"left": int(nan_frames[0].sum()), "right": int(nan_frames[1].sum()),
                                 "by_source_before": nan_by_source},
        "mano": "smplx MANOLayer as HaWoR calls it: rotations in, no PCA; left hand with HaWoR's shapedirs sign fix",
        "fields": fields,
    }
    arrays = {"cam_K": K, "cam_T_world_cam": cam, "hand_source": source, "hand_observed": observed}
    arrays.update(hand)
    clipdata.save(args.out, meta, arrays)
    # Not part of the format: the detector's boxes, kept so the reprojection check can run.
    np.savez_compressed(os.path.join(args.out, "check_det_boxes.npz"), det_boxes=det_boxes)

    errors, warnings = clipdata.validate(args.out)
    print(clipdata.summary(args.out))
    if nan_frames.any():
        print("warning: HaWoR output NaN on %d left and %d right hand frames it flagged valid (%s); marked missing" % (
            nan_frames[0].sum(), nan_frames[1].sum(), nan_by_source))
    for wmsg in warnings:
        print("warning:", wmsg)
    for e in errors:
        print("ERROR:", e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
