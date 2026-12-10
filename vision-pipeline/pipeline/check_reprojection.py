"""Check a clip's 3D hands against 2D boxes: do the joints land where the detector saw a hand?

    python check_reprojection.py <clip folder>

It projects hand_joints through cam_T_world_cam and cam_K and compares the 2D
joints with the detector's boxes (check_det_boxes.npz, written by the converter)
on frames where the hand was detected. A transposed rotation, a missing metric
scale, a wrong camera direction or swapped hands all fail it; a shape check
catches none of them.

It is a consistency check, not an accuracy number: the boxes come from the same
candidate's own detector, so it cannot show that the hands are right, only that
the files describe the same thing the detector saw.

The same test is repeated with left and right swapped. The real assignment has
to score clearly better than the swapped one, or the test is not telling us much.

Pass thresholds (chosen here, not from a source): on detected frames, the centre
of the joints' 2D bounding box (clipped to the image) is inside the detector's box
on at least 95% of frames, and the median overlap (IoU of the two boxes) is at least 0.3.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

MIN_CENTRE_INSIDE = 0.95
MIN_MEDIAN_IOU = 0.3


def project(joints_world, T_world_cam, K):
    """joints (T, 21, 3) world -> pixels (T, 21, 2) and depth (T, 21)."""
    T_cam_world = np.linalg.inv(T_world_cam)
    cam = np.einsum("tij,tnj->tni", T_cam_world[:, :3, :3], joints_world) + T_cam_world[:, None, :3, 3]
    z = cam[..., 2]
    uv = np.einsum("ij,tnj->tni", K, cam)[..., :2] / z[..., None]
    return uv, z


def score(uv, z, boxes, frames, image_size):
    """Compare 2D joints with boxes (x1, y1, x2, y2) on the given frames.

    A detector's box stops at the image edge, so when a hand is partly out of
    frame only the part of the joints' extent that is inside the image is
    compared. Without this, a correct hand hanging off the bottom of the frame
    counts as a miss (seen on the first clip: 15 of 112 left-hand frames).
    """
    uv, z, boxes = uv[frames], z[frames], boxes[frames]
    w, h = image_size
    jb = np.concatenate([uv.min(axis=1), uv.max(axis=1)], axis=1)
    jb = np.clip(jb, [0, 0, 0, 0], [w, h, w, h])
    centre = np.stack([(jb[:, 0] + jb[:, 2]) / 2, (jb[:, 1] + jb[:, 3]) / 2], axis=1)
    inside = ((centre[:, 0] >= boxes[:, 0]) & (centre[:, 0] <= boxes[:, 2]) &
              (centre[:, 1] >= boxes[:, 1]) & (centre[:, 1] <= boxes[:, 3]))
    ix = np.clip(np.minimum(jb[:, 2], boxes[:, 2]) - np.maximum(jb[:, 0], boxes[:, 0]), 0, None)
    iy = np.clip(np.minimum(jb[:, 3], boxes[:, 3]) - np.maximum(jb[:, 1], boxes[:, 1]), 0, None)
    area = lambda b: (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])  # noqa: E731
    iou = ix * iy / np.maximum(area(jb) + area(boxes) - ix * iy, 1e-9)
    box_centre = np.stack([(boxes[:, 0] + boxes[:, 2]) / 2, (boxes[:, 1] + boxes[:, 3]) / 2], axis=1)
    return {
        "frames": int(len(frames)),
        "centre_inside": float(inside.mean()),
        "median_iou": float(np.median(iou)),
        "median_centre_px": float(np.median(np.linalg.norm(centre - box_centre, axis=1))),
        "in_front": float((z > 0).mean()),
    }


def main(folder):
    meta, a = clipdata.load(folder)
    boxes = np.load(os.path.join(folder, "check_det_boxes.npz"))["det_boxes"]
    ok = True
    print("%s, %d frames, focal %.0f px (%s)" % (
        meta.get("source_video"), meta["n_frames"], a["cam_K"][0, 0], meta["fields"]["cam_K"]["status"]))
    for swapped in (False, True):
        print("left and right SWAPPED (should be clearly worse):" if swapped else "as written:")
        for h, hand in enumerate(clipdata.HAND_ORDER):
            j = a["hand_joints"][1 - h if swapped else h]
            frames = np.where((a["hand_source"][h] == clipdata.SOURCE_IMAGE_DET) &
                              np.isfinite(boxes[h]).all(axis=1) & np.isfinite(j).all(axis=(1, 2)))[0]
            if len(frames) == 0:
                print("  %-5s no detected frames" % hand)
                continue
            uv, z = project(j, a["cam_T_world_cam"], a["cam_K"])
            s = score(uv, z, boxes[h], frames, meta["image_size"])
            passed = (s["centre_inside"] >= MIN_CENTRE_INSIDE and s["median_iou"] >= MIN_MEDIAN_IOU
                      and s["in_front"] == 1.0)
            print("  %-5s %3d detected frames | joints' centre inside the box on %5.1f%% | median IoU %.2f | "
                  "median centre offset %5.1f px | in front of camera %5.1f%%%s" % (
                      hand, s["frames"], 100 * s["centre_inside"], s["median_iou"], s["median_centre_px"],
                      100 * s["in_front"], "" if swapped else ("  PASS" if passed else "  FAIL")))
            if not swapped and not passed:
                ok = False
    print("REPROJECTION CHECK PASSED" if ok else "REPROJECTION CHECK FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python check_reprojection.py <clip folder>")
    sys.exit(main(sys.argv[1]))
