"""The per-clip data format (project doc, section 3.1), as files. PROPOSED, version 0.

A clip is a folder holding two files:

    clip.json   what the arrays mean: frame count, frames, units, who produced each field
    clip.npz    the arrays

Rules:
  * Every stage and every candidate writes this same format, so the eval and the
    later stages never read a candidate's own files.
  * A field no stage has produced yet is ABSENT. It is never zero-filled.
  * A frame where a hand has no estimate holds NaN, and its source code is MISSING.
    (HaWoR leaves such frames as zeros, which is a hand sitting at the world origin.)
  * The world frame is named in clip.json. Section 3.1 wants gravity along -z and
    the floor at z = 0 ("gravity_floor"). A clip still in its SLAM frame says so,
    and validate() reports it as not yet spec-compliant instead of passing it.

Only numpy and the standard library, so it runs on the Mac and inside any container.

    python clipdata.py <clip folder>      # validate and print a summary
"""
import json
import os
import sys

import numpy as np

FORMAT = "xray-clip"
VERSION = 0

HAND_ORDER = ["left", "right"]

# 21 joints per hand, OpenPose order. HaWoR's MANO wrapper already outputs this order.
HAND_JOINTS = [
    "wrist",
    "thumb_cmc", "thumb_mcp", "thumb_ip", "thumb_tip",
    "index_mcp", "index_pip", "index_dip", "index_tip",
    "middle_mcp", "middle_pip", "middle_dip", "middle_tip",
    "ring_mcp", "ring_pip", "ring_dip", "ring_tip",
    "pinky_mcp", "pinky_pip", "pinky_dip", "pinky_tip",
]

# Where a hand estimate on one frame came from. Higher = more image evidence.
SOURCE_MISSING = 0       # no estimate at all; the arrays hold NaN
SOURCE_INFILLED = 1      # invented by a motion fill, with no image evidence on this frame
SOURCE_IMAGE_INTERP = 2  # estimated from the image, inside a box interpolated between detections
SOURCE_IMAGE_DET = 3     # estimated from the image, inside a detected box
SOURCE_NAMES = {0: "missing", 1: "infilled", 2: "image, interpolated box", 3: "image, detected box"}
# Proposed rule: "observed" means the estimate used this frame's pixels.
OBSERVED_FROM = SOURCE_IMAGE_INTERP

WORLD_FRAMES = {
    "gravity_floor": "gravity along -z, floor at z = 0 (section 3.1)",
    "gravity_plane": "gravity along -z, the clip's dominant flat surface at z = 0; that surface may be a "
                     "table, so floor height is not known",
    "slam_first_camera": "the SLAM frame: the first camera's pose is the origin; not gravity-aligned",
}

# name: (shape, dtype kind). T = frames, any other letter is a fixed size.
#   f = float, b = bool, u = unsigned integer
FIELDS = {
    # Camera. OpenCV convention: x right, y down, z forward.
    "cam_K": ((3, 3), "f"),                  # pinhole intrinsics, pixels, one for the clip
    "cam_T_world_cam": (("T", 4, 4), "f"),   # camera-to-world: X_world = T @ X_cam
    # Hands, axis 0 = HAND_ORDER. MANO parameters, world frame, metres, axis-angle.
    "hand_global_orient": ((2, "T", 3), "f"),
    "hand_pose": ((2, "T", 45), "f"),        # 15 joints x 3
    "hand_betas": ((2, "T", 10), "f"),
    "hand_transl": ((2, "T", 3), "f"),       # MANO's translation parameter, NOT the wrist position
    "hand_joints": ((2, "T", 21, 3), "f"),   # HAND_JOINTS order; joint 0 is the wrist
    "hand_scale": ((2,), "f"),               # optional. Hand size against the MANO shape, one per hand: vertices = hand_scale * MANO(orient, pose, betas, transl = 0) + hand_transl
    "hand_source": ((2, "T"), "u"),          # SOURCE_* per hand per frame
    "hand_observed": ((2, "T"), "b"),        # hand_source >= OBSERVED_FROM
    # 2D evidence from a keypoint detector, in the image. Independent of the 3D estimate.
    "hand_kp2d": ((2, "T", 21, 2), "f"),     # pixels, HAND_JOINTS order; NaN where no detection
    "hand_kp2d_conf": ((2, "T"), "f"),       # the detector's score for that hand, 0 where none
}
HAND_FLOAT_FIELDS = ["hand_global_orient", "hand_pose", "hand_betas", "hand_transl", "hand_joints"]


def save(folder, meta, arrays):
    """Write a clip. meta needs n_frames, fps, image_size, world_frame and fields."""
    os.makedirs(folder, exist_ok=True)
    full = {
        "format": FORMAT,
        "version": VERSION,
        "units": "metres",
        "camera_convention": "OpenCV (x right, y down, z forward); cam_T_world_cam maps camera to world",
        "hand_order": HAND_ORDER,
        "hand_joints": HAND_JOINTS,
        "hand_source_codes": {str(k): v for k, v in SOURCE_NAMES.items()},
        "observed_rule": "hand_source >= %d (the estimate used this frame's pixels). Proposed." % OBSERVED_FROM,
    }
    full.update(meta)
    np.savez_compressed(os.path.join(folder, "clip.npz"), **arrays)
    with open(os.path.join(folder, "clip.json"), "w") as f:
        json.dump(full, f, indent=1)


def load(folder):
    with open(os.path.join(folder, "clip.json")) as f:
        meta = json.load(f)
    with np.load(os.path.join(folder, "clip.npz"), allow_pickle=False) as z:
        arrays = {k: z[k] for k in z.files}
    return meta, arrays


def validate(folder):
    """Return (errors, warnings). An empty errors list means the files are well-formed."""
    errors, warnings = [], []
    try:
        meta, a = load(folder)
    except Exception as e:  # a missing or unreadable file is the finding
        return ["cannot load clip: %r" % (e,)], warnings

    if meta.get("format") != FORMAT:
        errors.append("clip.json format is %r, expected %r" % (meta.get("format"), FORMAT))
    if meta.get("version") != VERSION:
        errors.append("clip.json version is %r, this code reads %r" % (meta.get("version"), VERSION))
    for key in ("n_frames", "fps", "image_size", "world_frame", "fields"):
        if key not in meta:
            errors.append("clip.json lacks %r" % key)
    if errors:
        return errors, warnings

    T = meta["n_frames"]
    wf = meta["world_frame"]
    if wf not in WORLD_FRAMES:
        errors.append("unknown world_frame %r" % wf)
    elif wf != "gravity_floor":
        warnings.append("world_frame is %r: %s. Section 3.1 needs gravity_floor (task I7)." % (wf, WORLD_FRAMES[wf]))

    for name, arr in a.items():
        if name not in FIELDS:
            errors.append("%s: not a field of format version %d" % (name, VERSION))
            continue
        shape, kind = FIELDS[name]
        want = tuple(T if s == "T" else s for s in shape)
        if arr.shape != want:
            errors.append("%s: shape %s, expected %s" % (name, arr.shape, want))
        if arr.dtype.kind != kind:
            errors.append("%s: dtype %s, expected kind %r" % (name, arr.dtype, kind))
        if name not in meta["fields"]:
            errors.append("%s: no entry in clip.json fields (who produced it?)" % name)
    for name, info in meta["fields"].items():
        if name not in a:
            errors.append("%s: listed in clip.json but absent from clip.npz" % name)
        if info.get("status") == "assumed":
            warnings.append("%s is assumed, not estimated: %s" % (name, info.get("note", "")))
    if errors:
        return errors, warnings

    if "cam_T_world_cam" in a:
        Tm = a["cam_T_world_cam"]
        if not np.isfinite(Tm).all():
            errors.append("cam_T_world_cam has non-finite values")
        else:
            R = Tm[:, :3, :3]
            if np.abs(R @ R.transpose(0, 2, 1) - np.eye(3)).max() > 1e-4:
                errors.append("cam_T_world_cam: rotation part is not orthonormal")
            if np.abs(np.linalg.det(R) - 1).max() > 1e-4:
                errors.append("cam_T_world_cam: rotation determinant is not +1")
            if np.abs(Tm[:, 3] - np.array([0, 0, 0, 1])).max() > 1e-6:
                errors.append("cam_T_world_cam: last row is not 0 0 0 1")

    hands = [n for n in HAND_FLOAT_FIELDS if n in a]
    if hands and "hand_source" not in a:
        errors.append("hand fields are present without hand_source")
    if "hand_source" in a:
        src = a["hand_source"]
        if src.max() > max(SOURCE_NAMES):
            errors.append("hand_source has a code above %d" % max(SOURCE_NAMES))
        missing = src == SOURCE_MISSING
        for n in hands:
            flat = a[n].reshape(2, T, -1)
            nan = np.isnan(flat).any(axis=2)
            if (nan != missing).any():
                errors.append("%s: NaN frames do not match hand_source == missing" % n)
            if not np.isfinite(flat[~missing]).all():
                errors.append("%s: non-finite values on a frame that is not missing" % n)
        if "hand_observed" in a and (a["hand_observed"] != (src >= OBSERVED_FROM)).any():
            errors.append("hand_observed disagrees with hand_source >= %d" % OBSERVED_FROM)
    if meta.get("observed_granularity") == "hand":
        warnings.append("observed/inferred is per hand per frame. Section 3.1 asks for per joint.")
    absent = [n for n in FIELDS if n not in a]
    if absent:
        warnings.append("absent fields: " + ", ".join(absent))
    return errors, warnings


def summary(folder):
    meta, a = load(folder)
    lines = ["%s: %d frames at %s fps, %sx%s, world frame %s" % (
        meta.get("source_video", "?"), meta["n_frames"], meta["fps"],
        meta["image_size"][0], meta["image_size"][1], meta["world_frame"])]
    for name in sorted(a):
        info = meta["fields"].get(name, {})
        lines.append("  %-20s %-16s %s%s" % (
            name, str(a[name].shape), info.get("producer", "?"),
            " (ASSUMED)" if info.get("status") == "assumed" else ""))
    if "hand_source" in a:
        for h, hand in enumerate(HAND_ORDER):
            counts = ", ".join("%s %d" % (SOURCE_NAMES[c], int((a["hand_source"][h] == c).sum()))
                               for c in sorted(SOURCE_NAMES, reverse=True))
            lines.append("  %-5s hand frames: %s" % (hand, counts))
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python clipdata.py <clip folder>")
    errs, warns = validate(sys.argv[1])
    if not errs:
        print(summary(sys.argv[1]))
    for w in warns:
        print("warning:", w)
    for e in errs:
        print("ERROR:", e)
    print("INVALID" if errs else "well-formed (see warnings for what is not yet spec-compliant)" if warns else "valid")
    sys.exit(1 if errs else 0)
