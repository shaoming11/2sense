"""Run HaWoR on a DexYCB split and save camera-space hand joints for every labelled frame.

Run inside the HaWoR container, from /opt/HaWoR:

    python /xray/hawor/eval_dexycb.py --index /work/dexycb/s0_test_index.npz \
        --root /data/dexycb --out /work/dexycb/hawor_s0_test

The protocol is the one written in the project doc (Stage E, "I3 reproduction
target and protocol") BEFORE any number was computed:

  * one video per (sequence, camera); runs of consecutive labelled frames are
    chunks, each passed to HaWoR's own `model.inference`
  * boxes from the ground-truth 2D joints, by the authors' own rule in
    `detect_track_gt`: the tight box, widened by 20% of its width and height on
    each side, clipped to the image; and, as there, only for frames with at least
    2 joints inside the image (the rest get no prediction)
  * DexYCB's intrinsics: focal = mean(fx, fy), centre = (ppx, ppy)
  * left hands through HaWoR's own flip path and left-hand MANO
  * the network's camera-space output: no SLAM, no infiller

The steps after `model.inference` copy `hawor_motion_estimation` in
scripts/scripts_test_video/hawor_video.py line for line, so the left-hand
handling is HaWoR's, not re-derived.

Each video's result is saved as it finishes, so a stopped run resumes.
Output: <out>/pred.npz with `joints_mm` (N, 21, 3), NaN where there is no label.
"""
import argparse
import os
import sys
import time

import numpy as np
import torch

sys.path.insert(0, os.getcwd())

from hawor.utils.process import run_mano, run_mano_left  # noqa: E402
from hawor.utils.rotation import angle_axis_to_rotation_matrix, rotation_matrix_to_angle_axis  # noqa: E402
from scripts.scripts_test_video.hawor_video import load_hawor  # noqa: E402

W, H = 640, 480
BOX_MARGIN = 0.2       # detect_track_gt's margin
MIN_JOINTS_IN_IMAGE = 2  # detect_track_gt's validity rule


def gt_boxes(j2d):
    """(n, 21, 2) pixels -> (n, 5) boxes [x1, y1, x2, y2, conf], HaWoR's ground-truth box rule."""
    x, y = j2d[..., 0], j2d[..., 1]
    w = x.max(axis=1) - x.min(axis=1)
    h = y.max(axis=1) - y.min(axis=1)
    x1 = np.maximum(0, x.min(axis=1) - BOX_MARGIN * w)
    y1 = np.maximum(0, y.min(axis=1) - BOX_MARGIN * h)
    x2 = np.minimum(W, x.max(axis=1) + BOX_MARGIN * w)
    y2 = np.minimum(H, y.max(axis=1) + BOX_MARGIN * h)
    return np.stack([x1, y1, x2, y2, np.ones_like(x1)], axis=1).astype(np.float64)


def chunks_of_consecutive(frames):
    """Split a sorted frame list into runs of consecutive frames."""
    breaks = np.where(np.diff(frames) != 1)[0] + 1
    return np.split(np.arange(len(frames)), breaks)


@torch.no_grad()
def run_chunk(model, imgfiles, boxes, focal, center, is_right):
    """One chunk through HaWoR. Returns camera-space joints (n, 21, 3) in metres."""
    do_flip = not is_right
    results = model.inference(imgfiles, boxes, img_focal=focal, img_center=center, do_flip=do_flip)
    # From here to the MANO call: hawor_motion_estimation, unchanged.
    data_out = {
        "init_root_orient": results["pred_rotmat"][None, :, 0],
        "init_hand_pose": results["pred_rotmat"][None, :, 1:],
        "init_trans": results["pred_trans"][None, :, 0],
        "init_betas": results["pred_shape"][None, :],
    }
    init_root = rotation_matrix_to_angle_axis(data_out["init_root_orient"])
    init_hand_pose = rotation_matrix_to_angle_axis(data_out["init_hand_pose"])
    if do_flip:
        init_root[..., 1] *= -1
        init_root[..., 2] *= -1
        init_hand_pose[..., 1] *= -1
        init_hand_pose[..., 2] *= -1
    data_out["init_root_orient"] = angle_axis_to_rotation_matrix(init_root)
    data_out["init_hand_pose"] = angle_axis_to_rotation_matrix(init_hand_pose)
    data_out["init_root_orient"] = rotation_matrix_to_angle_axis(data_out["init_root_orient"])
    data_out["init_hand_pose"] = rotation_matrix_to_angle_axis(data_out["init_hand_pose"])
    mano = run_mano_left if do_flip else run_mano
    outputs = mano(data_out["init_trans"], data_out["init_root_orient"], data_out["init_hand_pose"],
                   betas=data_out["init_betas"])
    return outputs["joints"][0].cpu().numpy()


def detector_chunks(imgfiles, side):
    """HaWoR's own detector and tracker on one video, then its own track handling.

    Copies the first half of `hawor_motion_estimation`: tracks are split into left
    and right by majority vote, sorted by frame, and cut into runs of consecutive
    frames. Returns [(frame indices, boxes)] for the hand side that DexYCB labels
    (0 left, 1 right), or [] if the detector never found that hand.
    """
    from lib.eval_utils.custom_utils import interpolate_bboxes
    from lib.pipeline.tools import detect_track, parse_chunks
    _, tracks = detect_track(list(imgfiles), thresh=0.2)        # 0.2: the demo's threshold
    tracks = tracks.item()
    left_trk, right_trk = [], []
    for trk in tracks.values():
        det = np.array([t["det"] for t in trk])
        is_right = np.concatenate([t["det_handedness"] for t in trk])[det]
        (left_trk if is_right.sum() / len(is_right) < 0.5 else right_trk).extend(trk)
    trk = sorted(right_trk if side == 1 else left_trk, key=lambda x: x["frame"])
    det = np.array([t["det"] for t in trk])
    if det.sum() < 2:
        return []
    boxes = np.concatenate([t["det_box"] for t in trk])
    nz = np.where(np.any(boxes != 0, axis=1))[0]
    first, last = nz[0], nz[-1]
    boxes[first:last + 1] = interpolate_bboxes(boxes[first:last + 1])
    det[first:last + 1] = True
    boxes = boxes[first:last + 1]
    frame = np.array([t["frame"] for t in trk])[det]
    frame_chunks, boxes_chunks = parse_chunks(frame, boxes, min_len=1)
    return list(zip(frame_chunks, boxes_chunks))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--boxes", default="gt", choices=["gt", "detector"],
                    help="gt: boxes from ground-truth 2D joints (the primary protocol). detector: HaWoR's own "
                         "detector and tracker, as its demo runs; frames it misses get no prediction.")
    ap.add_argument("--index", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--checkpoint", default="./weights/hawor/checkpoints/hawor.ckpt")
    ap.add_argument("--max_videos", type=int, default=0, help="stop after this many videos (0 = all)")
    ap.add_argument("--shard", default="", help="i/n: only do videos whose number % n == i, and skip the final\n"
                    "assembly. Run n of these side by side, then once more without --shard to assemble.")
    args = ap.parse_args()

    # Read every array once. Indexing the npz object itself decompresses the whole
    # array on each access.
    with np.load(args.index, allow_pickle=False) as z:
        idx = {k: z[k] for k in z.files}
    seq, cam, frame = idx["sequence"], idx["serial_index"], idx["frame"]
    # A frame can carry a hand label while the hand is outside this camera's image.
    # HaWoR's ground-truth box rule (detect_track_gt) only makes a box when at least
    # 2 joints project inside the image; other frames get no box and no prediction.
    j2d = idx["joint_2d"]
    inside = (j2d[..., 0] >= 0) & (j2d[..., 0] < W) & (j2d[..., 1] >= 0) & (j2d[..., 1] < H)
    labelled = idx["valid"]
    valid = labelled & (inside.sum(axis=1) >= MIN_JOINTS_IN_IMAGE)       # frames that get a prediction
    if args.boxes == "detector":
        # No ground truth decides which frames are predicted: the detector does. A video's
        # result then covers every labelled frame, with NaN where the detector had nothing.
        valid = labelled
    n = len(frame)
    os.makedirs(os.path.join(args.out, "videos"), exist_ok=True)

    # Rows of the index grouped into videos. The index is already ordered video by video.
    key = np.char.add(np.char.add(seq, "/"), cam.astype(str))
    starts = np.r_[0, np.where(key[1:] != key[:-1])[0] + 1, n]
    videos = [(starts[i], starts[i + 1]) for i in range(len(starts) - 1)]
    if args.max_videos:
        videos = videos[:args.max_videos]

    shard_i, shard_n = (int(x) for x in args.shard.split("/")) if args.shard else (0, 1)
    def have(vi, a, b):      # a saved result with the right number of frames
        f = os.path.join(args.out, "videos", "%05d.npy" % vi)
        return os.path.exists(f) and len(np.load(f, mmap_mode="r")) == int(valid[a:b].sum())

    todo = [vi for vi, (a, b) in enumerate(videos)
            if vi % shard_n == shard_i and valid[a:b].any() and not have(vi, a, b)]
    model = None
    if todo:        # nothing left to infer: skip loading the model and just assemble
        model, _ = load_hawor(args.checkpoint)
        model = model.to("cuda").eval()

    t0 = time.time()
    done_frames = 0
    for vi in todo:
        a, b = videos[vi]
        vfile = os.path.join(args.out, "videos", "%05d.npy" % vi)
        rows = np.arange(a, b)[valid[a:b]]
        joints = np.full((len(rows), 21, 3), np.nan, dtype=np.float32)
        is_right = bool(idx["mano_side"][a] == 1)
        focal = float((idx["fx"][a] + idx["fy"][a]) / 2)
        center = [float(idx["ppx"][a]), float(idx["ppy"][a])]
        boxes = gt_boxes(idx["joint_2d"][rows].astype(np.float64))
        files = np.array([os.path.join(args.root, f) for f in idx["color_file"][rows]])
        if args.boxes == "gt":
            for ck in chunks_of_consecutive(frame[rows]):
                joints[ck] = run_chunk(model, files[ck], boxes[ck], focal, center, is_right)
            if not np.isfinite(joints).all():
                sys.exit("non-finite joints in video %d" % vi)
        else:
            all_files = np.array([os.path.join(args.root, f) for f in idx["color_file"][a:b]])
            per_frame = np.full((b - a, 21, 3), np.nan, dtype=np.float32)      # indexed by frame in the video
            for f_ck, b_ck in detector_chunks(all_files, int(is_right)):
                f_ck = np.asarray(f_ck, dtype=int)
                per_frame[f_ck] = run_chunk(model, all_files[f_ck], np.asarray(b_ck, dtype=np.float64),
                                            focal, center, is_right)
            joints = per_frame[rows - a]
        tmp = "%s.%d.tmp.npy" % (vfile, os.getpid())
        np.save(tmp, joints)
        os.replace(tmp, vfile)
        done_frames += len(rows)
        if vi % 20 == 0:
            dt = time.time() - t0
            print("video %d / %d | %d frames this run | %.1f frames/s" % (
                vi, len(videos), done_frames, done_frames / max(dt, 1e-6)), flush=True)

    if args.shard:
        print("shard %s done: %d frames in %.0f s (%.1f frames/s)" % (
            args.shard, done_frames, time.time() - t0, done_frames / max(time.time() - t0, 1e-6)))
        return

    # Assemble.
    joints_mm = np.full((n, 21, 3), np.nan, dtype=np.float32)
    covered = 0
    for vi, (a, b) in enumerate(videos):
        rows = np.arange(a, b)[valid[a:b]]
        if len(rows) == 0:
            continue
        joints_mm[rows] = np.load(os.path.join(args.out, "videos", "%05d.npy" % vi)) * 1000.0
        covered += len(rows)
    in_scope = np.zeros(n, dtype=bool)
    for a, b in videos:
        in_scope[a:b] = True
    want = int((valid & in_scope).sum())
    n_lab = int((labelled & in_scope).sum())
    if args.boxes == "detector":
        got = int(np.isfinite(joints_mm[labelled & in_scope]).all(axis=(1, 2)).sum())
        np.savez_compressed(os.path.join(args.out, "pred.npz"), joints_mm=joints_mm, in_scope=in_scope,
                            predictable=np.isfinite(joints_mm).all(axis=(1, 2)),
                            seconds=time.time() - t0, frames_this_run=done_frames)
        print("detector boxes: predictions for %d of %d labelled frames (%.1f%%)" % (got, n_lab, 100.0 * got / n_lab))
        return
    np.savez_compressed(os.path.join(args.out, "pred.npz"), joints_mm=joints_mm,
                        in_scope=in_scope, predictable=valid,
                        seconds=time.time() - t0, frames_this_run=done_frames)
    print("predictions for %d of %d frames with a box (%d videos). %d labelled frames in scope; %d of them have "
          "fewer than %d joints inside the image and get no box. %.0f s, %d frames inferred this run" % (
              covered, want, len(videos), n_lab, n_lab - want, MIN_JOINTS_IN_IMAGE, time.time() - t0, done_frames))
    if covered != want or not np.isfinite(joints_mm[valid & in_scope]).all():
        sys.exit("COVERAGE IS NOT 100%")


if __name__ == "__main__":
    main()
