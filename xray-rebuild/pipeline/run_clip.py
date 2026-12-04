"""Run the whole pipeline on one clip with no ground truth: video in, hands, objects and body out. PROPOSED.

    python pipeline/run_clip.py <clip folder> [--only step,step] [--from step] [--force] [--dry-run]
    python pipeline/run_clip.py --steps          # list every step, its spec rows and where it runs

The clip folder holds video.mp4 and inputs.json:

    {
      "K": [fx, fy, cx, cy],                    required: row 1.2 (intrinsics from the video) is not built
      "mano_dir": "/path/to/mano",              folder with MANO_LEFT.pkl and MANO_RIGHT.pkl
      "objects": [                              optional; without it the object steps are skipped
        {"id": "mug", "mesh": "meshes/mug.obj", "mesh_units": "m", "box": [x0, y0, x1, y1], "frame": 0}
      ],                                        row 4.1 (find handled objects) and 4.3 (mesh from video) are not built
      "cam_to_head": "cam_to_head.npy",         optional; body steps need it (measured once per mount)
      "camera_height_m": 1.55                   optional; body steps need it: row 1.6 (floor height) is not built
    }

Every step is a row (or rows) of xray-rebuild/pipeline-spec.md and runs that row's current default.
A step whose outputs exist is skipped. A step whose row is not built is recorded as ABSENT, never
filled with something unmeasured. manifest.json in the clip folder says, per step: done, skipped,
absent (not built), blocked (an input is missing) or failed, with the command that ran.

Where it runs: the GPU steps call the containers and environments under ~/xray on the box
(XRAY_HOME); the clip folder must then sit under ~/xray/scratch so the containers can see it.
CPU steps use this Python (or XRAY_PY): it needs numpy, scipy, torch, opencv and mediapipe (the stage 6
environment). Steps that cannot run on this host are reported as blocked, so the same command works
on the Mac for the CPU steps after the GPU steps ran on the box.
"""
import argparse
import datetime
import json
import os
import shlex
import subprocess
import sys

import numpy as np

PIPE = os.path.dirname(os.path.abspath(__file__))
XR = os.path.dirname(PIPE)
XRAY_HOME = os.path.expanduser(os.environ.get("XRAY_HOME", "~/xray"))
SCRATCH = os.path.join(XRAY_HOME, "scratch")
PY = os.environ.get("XRAY_PY", sys.executable)
PARAMS = os.path.join(PIPE, "params", "stage5_oakink2.json")

FRAMES = "video/extracted_images"          # where HaWoR's demo writes the frames


class Step:
    def __init__(self, name, rows, where, outputs, needs=(), keys=(), build=None, note=""):
        self.name, self.rows, self.where, self.outputs = name, rows, where, outputs
        self.needs, self.keys, self.build, self.note = needs, keys, build, note


def absent(name, rows, why):
    return Step(name, rows, "-", [], build=None, note=why)


def work_path(clip, rel=""):
    """The clip's path inside the containers (/work = ~/xray/scratch), or None if it is outside scratch."""
    r = os.path.relpath(os.path.realpath(clip), os.path.realpath(SCRATCH))
    return None if r.startswith("..") else "/work/" + os.path.join(r, rel).rstrip("/")


def mesh_points(path, units, n=4000, seed=0):
    """Points on a mesh's surface (object frame, metres). OBJ/PLY through trimesh if present, else OBJ vertices."""
    scale = 0.001 if units == "mm" else 1.0
    try:
        import trimesh
        m = trimesh.load(path, force="mesh")
        if len(getattr(m, "faces", [])):
            p, _ = trimesh.sample.sample_surface(m, n, seed=seed)
        else:
            p = np.asarray(m.vertices)
    except ImportError:
        p = np.array([[float(x) for x in ln.split()[1:4]] for ln in open(path) if ln.startswith("v ")])
        if len(p) > n:
            p = p[np.random.default_rng(seed).choice(len(p), n, replace=False)]
    return np.asarray(p, dtype=np.float64) * scale


def write_points(clip, inp):
    objs = inp["objects"]
    pts = [mesh_points(os.path.join(clip, o["mesh"]) if not os.path.isabs(o["mesh"]) else o["mesh"], o.get("mesh_units", "m")) for o in objs]
    n = min(len(p) for p in pts)
    np.savez_compressed(os.path.join(clip, "obj_points.npz"), obj_points=np.stack([p[:n] for p in pts]),
                        obj_ids=np.array([str(o.get("id", i)) for i, o in enumerate(objs)]))


def steps(clip, inp, outline):
    K = inp.get("K")
    fx = K[0] if K else None
    mano = inp.get("mano_dir", "")
    hw = os.path.join(XR, "box", "components", "hawor", "run.sh")
    sam2 = os.path.join(XRAY_HOME, "envs", "sam2", "bin", "python")
    mega = os.path.join(XRAY_HOME, "envs", "megapose", "bin", "python")
    wp = work_path(clip)
    name = os.path.basename(os.path.normpath(clip))
    body_dir = "body_in"                                     # in the clip folder; the body step copies it for OmniEgoCap
    box_body = os.path.join(SCRATCH, "body_in", name, "raw")
    objs_json = os.path.join(clip, "inputs.json")
    s6 = "clip_hawor_s6m" if outline else "clip_hawor_s6"
    s6_args = ["--masks", "hand_masks_sam2.npz", "--boxes", "clip_hawor/check_det_boxes.npz"] if outline else []

    return [
        absent("masks_to_slam", ["0b.3"], "not built: HaWoR's SLAM masks hands only"),
        absent("intrinsics", ["1.2"], "not built: K is given in inputs.json"),
        Step("hawor", ["1.1", "1.4", "2.1", "2.3"], "box: HaWoR container", ["clip_hawor/clip.npz"],
             needs=["video.mp4"], keys=["K"], note="HaWoR uses one focal length (fx) and the image centre",
             build=lambda: None if wp is None else [
                 [hw, "xvfb-run", "-a", "python", "/xray/hawor/demo_headless.py", "--video_path", wp + "/video.mp4",
                  "--img_focal", str(fx), "--vis_mode", "cam"],
                 [hw, "python", "/xray/hawor/to_clip.py", "--seq_folder", wp + "/video", "--out", wp + "/clip_hawor", "--focal_given"]]),
        absent("metric_depth", ["1.3"], "not used by the default chain; every candidate misses the bar"),
        Step("kp2d", ["2.2"], "cpu", ["kp2d_mediapipe.npz"], needs=["video.mp4"],
             build=lambda: [[PY, os.path.join(PIPE, "kp2d_mediapipe.py"), "--video", "video.mp4", "--out", "kp2d_mediapipe.npz"]]),
        Step("hand_masks", ["0b.1"], "box: sam2 env", ["hand_masks_sam2.npz"],
             needs=["clip_hawor/check_det_boxes.npz", FRAMES] if outline else [], note="used only with --outline (row 6.2)",
             build=lambda: [[sam2, os.path.join(XR, "box", "components", "sam2", "hand_masks.py"), "--frames", FRAMES,
                             "--boxes", "clip_hawor/check_det_boxes.npz", "--out", "hand_masks_sam2.npz"]] if outline else "skip"),
        Step("stage6", ["6.1"] + (["6.2"] if outline else []), "cpu", [s6 + "/clip.npz"],
             needs=["clip_hawor/clip.npz", "kp2d_mediapipe.npz"] + (["hand_masks_sam2.npz"] if outline else []), keys=["mano_dir"],
             build=lambda: [[PY, os.path.join(PIPE, "stage6_hands.py"), "--clip", "clip_hawor", "--kp2d", "kp2d_mediapipe.npz",
                             "--mano", mano, "--out", s6] + s6_args]),
        Step("gravity", ["1.5"], "cpu", ["gravity_tracks.npz"], needs=["video.mp4", s6 + "/clip.npz"],
             note="the clip stays in its SLAM frame; the body step applies this fit",
             build=lambda: [[PY, os.path.join(PIPE, "gravity_tracks.py"), "--video", "video.mp4", "--clip", s6,
                             "--out", "gravity_tracks.npz"]]),
        absent("floor", ["1.6"], "not built: camera_height_m is given in inputs.json"),
        absent("bad_fit_flag", ["1.7"], "not built"),
        absent("left_right", ["2.5"], "not scored: HaWoR's own assignment is kept"),
        absent("find_objects", ["4.1"], "not built: object boxes are given in inputs.json"),
        absent("mesh", ["4.3"], "not built: meshes are given in inputs.json"),
        Step("obj_masks", ["0b.2", "4.2"], "box: sam2 env", ["obj_masks_sam2.npz"], needs=[FRAMES], keys=["objects"],
             build=lambda: [[sam2, os.path.join(XR, "box", "components", "sam2", "object_masks_boxes.py"), "--frames", FRAMES,
                             "--objects", objs_json, "--out", "obj_masks_sam2.npz"]]),
        Step("obj_points", ["4.3 (given meshes)"], "cpu", ["obj_points.npz"], keys=["objects"], build=lambda: "points"),
        Step("obj_pose", ["4.4"], "box: megapose env", ["obj_pose_megapose_rgb.npz"], needs=[FRAMES, "obj_masks_sam2.npz"],
             keys=["objects", "K"], note="MegaPose colour only, the spec's first-to-run default; the measured end-to-end number used FoundationPose without depth",
             build=lambda: [["env", "HAPPYPOSE_DATA_DIR=" + os.path.join(os.environ.get("XRAY_FS", XRAY_HOME), "weights", "megapose"),
                             mega, os.path.join(XR, "box", "components", "megapose", "run_clip.py"), "--frames", FRAMES,
                             "--K"] + [str(k) for k in (K or [])] + ["--objects", objs_json, "--masks", "obj_masks_sam2.npz",
                                                                    "--out", "obj_pose_megapose_rgb.npz"]]),
        absent("support_surfaces", ["4.5"], "not built"),
        Step("stage5", ["5.1", "5.2", "5.3", "5.4"], "cpu", ["clip_final/clip.npz"],
             needs=[s6 + "/clip.npz", "obj_pose_megapose_rgb.npz", "obj_points.npz"],
             note="constants from %s; they were learned on OakInk2" % os.path.relpath(PARAMS, XR),
             build=lambda: [[PY, os.path.join(PIPE, "stage5_fill.py"), "--clip", s6, "--poses", "obj_pose_megapose_rgb.npz",
                             "--points", "obj_points.npz", "--params", PARAMS, "--out", "clip_final"]]),
        absent("contact_labels", ["5.5"], "not built"),
        absent("motion_prior", ["5.6"], "not built (in scope); the resting constant fills empty hands"),
        Step("body_inputs", ["3.1 inputs"], "cpu", [os.path.join(body_dir, "traj.npz")],
             needs=["video.mp4", s6 + "/clip.npz"], keys=["cam_to_head", "camera_height_m"],
             build=lambda: [[PY, os.path.join(PIPE, "body_inputs_raw.py"), "--video", "video.mp4", "--clip", s6,
                             "--calib", str(inp.get("cam_to_head")), "--camera_height_m", str(inp.get("camera_height_m")),
                             "--out", body_dir]]),
        Step("body", ["3.1", "3.2"], "box: OmniEgoCap container", [os.path.join(body_dir, "joints.npz")],
             needs=[os.path.join(body_dir, "traj.npz")],
             build=lambda: [["mkdir", "-p", box_body], ["cp", "-R", body_dir + "/.", box_body],
                            [os.path.join(XR, "box", "components", "omniegocap", "run_body.sh")],
                            ["cp", os.path.join(box_body, "joints.npz"), os.path.join(box_body, "smplh.npz"), body_dir + "/"]]),
        absent("elbows_from_image", ["3.3"], "not built"),
        absent("unseen_wrists_from_body", ["3.4"], "decided: not used"),
        absent("hand_depth", ["6.3"], "not built: the largest open error"),
        absent("wrist_body_tie", ["6.4"], "not built"),
        absent("contact_penetration", ["6.5"], "not built"),
        absent("objects_in_solve", ["6.6"], "not built"),
    ]


def exists(clip, p):
    return os.path.exists(p if os.path.isabs(p) else os.path.join(clip, p))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clip", nargs="?")
    ap.add_argument("--only", default="", help="comma-separated step names")
    ap.add_argument("--from", dest="start", default="", help="start at this step")
    ap.add_argument("--force", action="store_true", help="rerun steps whose outputs exist")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--outline", action="store_true", help="stage 6 with the SAM 2 outline term (row 6.2; its bar is not yet accepted)")
    ap.add_argument("--steps", action="store_true", help="list the steps and exit")
    a = ap.parse_args()

    clip = os.path.abspath(a.clip) if a.clip else "."
    inp = {}
    if a.clip:
        with open(os.path.join(clip, "inputs.json")) as f:
            inp = json.load(f)
    S = steps(clip, inp, a.outline)
    if a.steps or not a.clip:
        for s in S:
            print("%-24s rows %-22s %-28s %s" % (s.name, ",".join(s.rows), s.where, s.note if s.build is None else ", ".join(s.outputs)))
        return

    only = set(filter(None, a.only.split(",")))
    started = not a.start
    man_path = os.path.join(clip, "manifest.json")
    manifest = json.load(open(man_path)) if os.path.exists(man_path) else {}
    manifest.setdefault("steps", {})
    manifest["inputs"] = inp
    failed = 0
    for s in S:
        started = started or s.name == a.start
        rec = {"rows": s.rows, "where": s.where, "note": s.note}
        if s.build is None:
            rec["status"] = "absent"
            manifest["steps"][s.name] = rec
            continue
        if not started or (only and s.name not in only):
            continue
        missing = [k for k in s.keys if inp.get(k) in (None, "", [])]
        missing += [n for n in s.needs if not exists(clip, n)]
        if all(exists(clip, o) for o in s.outputs) and not a.force:
            rec["status"] = "done (outputs exist)"
            manifest["steps"].setdefault(s.name, {}).update(rec)
            print("have     %s" % s.name)
            continue
        if missing:
            rec["status"] = "blocked: needs " + ", ".join(missing)
            manifest["steps"][s.name] = rec
            print("blocked  %-14s needs %s" % (s.name, ", ".join(missing)))
            continue
        if s.where.startswith("box") and not os.path.exists(os.path.join(XRAY_HOME, "env.sh")):
            rec["status"] = "blocked: runs on the box (no %s here)" % os.path.join(XRAY_HOME, "env.sh")
            manifest["steps"][s.name] = rec
            print("blocked  %-14s %s" % (s.name, rec["status"]))
            continue
        cmds = s.build()
        if cmds == "skip":
            rec["status"] = "skipped (not requested)"
            manifest["steps"][s.name] = rec
            continue
        if cmds is None:
            rec["status"] = "blocked: the clip folder must be under %s for the containers" % SCRATCH
            manifest["steps"][s.name] = rec
            print("blocked  %-14s %s" % (s.name, rec["status"]))
            continue
        if cmds == "points":
            cmds = [["(internal) write obj_points.npz from the meshes"]]
            if not a.dry_run:
                write_points(clip, inp)
        rec["commands"] = [" ".join(shlex.quote(c) for c in cmd) for cmd in cmds]
        print("run      %s\n         %s" % (s.name, "\n         ".join(rec["commands"])))
        if a.dry_run:
            continue
        ok = True
        if not cmds[0][0].startswith("(internal)"):
            for cmd in cmds:
                r = subprocess.run(cmd, cwd=clip)
                if r.returncode != 0:
                    ok = False
                    break
        ok = ok and all(exists(clip, o) for o in s.outputs)
        rec["status"] = "done" if ok else "failed"
        rec["finished"] = datetime.datetime.now().isoformat(timespec="seconds")
        manifest["steps"][s.name] = rec
        with open(man_path, "w") as f:
            json.dump(manifest, f, indent=1)
        if not ok:
            failed += 1
            print("FAILED   %s (later steps that need its outputs will be blocked)" % s.name)
    if not a.dry_run:
        with open(man_path, "w") as f:
            json.dump(manifest, f, indent=1)
    st = manifest["steps"]
    print("\n%d steps done, %d absent (rows not built), %d blocked, %d failed; manifest: %s" % (
        sum(str(v.get("status", "")).startswith("done") for v in st.values()), sum(v.get("status") == "absent" for v in st.values()),
        sum(str(v.get("status", "")).startswith("blocked") for v in st.values()), failed, man_path))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
