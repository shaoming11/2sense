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
      "sim_leave_out": ["found_3"],             optional; object ids kept out of the sim scene
      "truth": "/path/to/dataset/sequence"      optional; the last step (score) reads it, nothing else does
    }

Every step is a row (or rows) of vision-pipeline/pipeline-spec.md and runs that row's current default.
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
CARRIED_M = "1.0"  # an object whose fitted centre travels this far over the clip is carried about (the see-through steps test only those).
#                    The tools' own 0.3 m was set on a fit where the resting box travelled 0.00 m; on the Dyn-HaMR chain's first fit it
#                    travels 0.23 to 0.57 m between rest stretches and was taken for glass. The carried clamp and tube travel 2.2 to 7.7 m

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


def steps(clip, inp, masked_slam=False, pose_stride=3, pose_track=5, image_elbows=False, hands="dynhamr", mesh_views=5):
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

    h23 = os.path.join(XRAY_HOME, "envs", "hands23", "bin", "python")
    s3d_env = os.path.join(XRAY_HOME, "envs", "sam3d")
    s3d = ["env", "CONDA_PREFIX=" + s3d_env, "CUDA_HOME=" + s3d_env, "PATH=%s/bin:%s" % (s3d_env, os.environ.get("PATH", "")), s3d_env + "/bin/python"]
    rtmw = os.path.join(XRAY_HOME, "envs", "rtmw", "bin", "python")
    vlm = os.path.join(os.environ.get("XRAY_FS", XRAY_HOME), "envs", "vlm", "bin", "python")   # on the shared filesystem: the root disk is near full
    comp = os.path.join(XR, "box", "components")
    hcam = "clip_hawor_m" if masked_slam else "clip_hawor"     # the HaWoR clip: camera, detector boxes, hand shape
    hc = "clip_dynhamr" if hands == "dynhamr" else hcam        # the stage 2 hands the later steps read (8 Dec: Dyn-HaMR, the user's choice)
    dyn = os.path.join(XR, "box", "components", "dynhamr", "run_clip.sh")
    s6 = hc + "_s6g"
    betas = inp.get("hand_betas")
    s6_args = ["--masks", "hand_masks_sam2.npz", "--boxes", hc + "/check_det_boxes.npz"] + (["--betas", str(betas), "--footprint_depth", "1"] if betas else [])
    s6m = s6 + "_sized"                                        # stage 6 hands sized to their SAM 2 masks (hand_mask_size.py): what hands_from_boxes reads
    s6b = "clip_s6b"                                           # the stage 6 clip after hands_from_boxes.py: what stage 5 reads
    prior = inp.get("prior_ckpt") or os.path.join(os.environ.get("XRAY_FS", XRAY_HOME), "checkpoints", "prior", "oakink2_arctic_a.pt")   # OakInk2 minus the 24 pilot sequences, ARCTIC minus s05 to s10
    mega_env = "HAPPYPOSE_DATA_DIR=" + os.path.join(os.environ.get("XRAY_FS", XRAY_HOME), "weights", "megapose")
    cam_h = inp.get("camera_height_m")
    mega_cmd = lambda objects, out: (["env", mega_env, mega, os.path.join(comp, "megapose", "run_clip.py"), "--frames", FRAMES,   # noqa: E731
                                      "--K"] + [str(k) for k in (K or [])] + ["--objects", objects, "--masks", "obj_masks_meshed.npz",
                                                                             "--out", out, "--stride", str(pose_stride), "--track", str(pose_track)])
    fit1_cmd = lambda poses, points, out: [PY, os.path.join(PIPE, "object_mask_fit.py"), "--clip", s6, "--poses", poses, "--points", points,   # noqa: E731
                                           "--masks", "obj_masks_objs.npz", "--out", out, "--hand_masks", "hand_masks_sam2.npz",
                                           "--depth", "depth_metric3d_rs.npz", "--support", "gravity_tracks.npz", "--follow_hands", "--hands_clip", s6]

    return [
        Step("intrinsics", ["1.2"], "given", [], keys=["K"], build=lambda: "skip",
             note="the spec's default: K measured once (checkerboard). The alternative, MoGe's estimate "
                  "(box/components/sam3d/intrinsics_moge.py), was 38% off on the tuning clip and is not used"),
        Step("hawor", ["1.1", "1.4", "2.1", "2.3"], "box: HaWoR container", ["clip_hawor/clip.npz"],
             needs=["video.mp4"], keys=["K"], note="HaWoR uses one focal length (fx) and the image centre",
             build=lambda: None if wp is None else [
                 [hw, "xvfb-run", "-a", "python", "/xray/hawor/demo_headless.py", "--video_path", wp + "/video.mp4",
                  "--img_focal", str(fx), "--vis_mode", "cam"],
                 [hw, "python", "/xray/hawor/to_clip.py", "--seq_folder", wp + "/video", "--out", wp + "/clip_hawor", "--focal_given"],
                 ["sudo", "chown", "-R", "%d:%d" % (os.getuid(), os.getgid()), "video", "clip_hawor"]]),
        Step("find_objects", ["4.1", "0b.2", "4.2"], "box: hands23 and sam2 envs", ["obj_masks_found.npz"], needs=[FRAMES],
             note="Hands23 on every third frame; its touched-object masks prompt SAM 2, one track per object",
             build=lambda: [["bash", "-c", "[ -f %s/hands23.npz ] || (cd %s && %s %s %s --stride 3)" % (shlex.quote(clip), shlex.quote(os.path.join(XRAY_HOME, "src", "hands23_detector")), h23,
                                                                          os.path.join(comp, "hands23", "run_seq.py"), shlex.quote(clip))],
                            [sam2, os.path.join(comp, "sam2", "discover_objects.py"), clip, "--keep_big"]]),
        Step("masks_to_slam", ["0b.3"], "box: HaWoR container", ["clip_hawor_m/clip.npz"],
             needs=["clip_hawor/clip.npz", "obj_masks_found.npz"] if masked_slam else [], keys=["K"],
             note="hands, a forearm band and the found objects are hidden from SLAM; only with --masked-slam",
             build=lambda: [[os.path.join(comp, "hawor", "run_masked.sh"), clip, str(fx), "--obj", "obj_masks_found.npz"]] if masked_slam else "skip"),
        Step("kp2d", ["2.2"], "cpu", ["kp2d_mediapipe.npz"], needs=["video.mp4"],
             build=lambda: [[PY, os.path.join(PIPE, "kp2d_mediapipe.py"), "--video", "video.mp4", "--out", "kp2d_mediapipe.npz"]]),
        Step("dynhamr", ["2.1", "2.3"], "box: dynhamr env, then cpu", ["clip_dynhamr_raw/clip.npz", "clip_dynhamr_shown/hand_steady.npz"],
             needs=[hcam + "/clip.npz", "kp2d_mediapipe.npz", FRAMES] if hands == "dynhamr" else [],
             note="Dyn-HaMR (YOLO + HaMeR, world fit) with HaWoR's camera and its HMP motion prior in 128-frame windows; then which hand-frames "
                  "MediaPipe shows (hand_steady.py without the forearm). Only with --hands dynhamr (the default)",
             build=lambda: [["bash", dyn, clip, "clip_dynhamr_raw"],
                            [PY, os.path.join(PIPE, "hand_steady.py"), ".", "--clip", "clip_dynhamr_raw", "--kp2d", "kp2d_mediapipe.npz", "--out", "clip_dynhamr_shown"]]
             if hands == "dynhamr" else "skip"),
        Step("hand_masks", ["0b.1"], "box: sam2 env", ["hand_masks_sam2.npz"], needs=[hcam + "/check_det_boxes.npz", FRAMES],
             build=lambda: [[sam2, os.path.join(comp, "sam2", "hand_masks.py"), "--frames", FRAMES,
                             "--boxes", hcam + "/check_det_boxes.npz", "--out", "hand_masks_sam2.npz"]]),
        Step("arm_masks", ["2.4"], "box: sam2 env", ["arm_masks_both.npz"],
             needs=["clip_dynhamr_raw/clip.npz", "clip_dynhamr_shown/hand_steady.npz", "hand_masks_sam2.npz", FRAMES] if hands == "dynhamr" else [],
             note="each arm (hand and forearm) as its own SAM 2 track, prompted on frames where MediaPipe shows that hand",
             build=lambda: [[sam2, os.path.join(comp, "sam2", "arm_masks.py"), clip, "--clip", "clip_dynhamr_raw", "--hand", "both",
                             "--shown", "clip_dynhamr_shown/hand_steady.npz", "--out", "arm_masks_both.npz"]] if hands == "dynhamr" else "skip"),
        Step("hidden_hands", ["2.4"], "cpu", ["clip_dynhamr/clip.npz"],
             needs=["clip_dynhamr_raw/clip.npz", "kp2d_mediapipe.npz", "arm_masks_both.npz"] if hands == "dynhamr" else [], keys=["mano_dir"],
             note="the user's rules (8 Dec), applied after Dyn-HaMR has run on the whole clip (hand_steady.py): where MediaPipe shows no hand the "
                  "fingers are held and the hand's long axis is kept within 10 deg of the forearm's axis (the arm mask's skeleton, fitted only "
                  "where a forearm is in the picture: wrist inside it, the mask without the hand reaching 60 px in), a floating wrist pulled back to "
                  "it, and the hand scaled until its wrist is as wide as the forearm's outline; where the arm's mask is (nearly) empty too, the hand is out of the picture and is slid past its edge. 3 ARCTIC clips, "
                  "truly hidden hand-frames: joint error 40 to 31 mm (s01 48 to 32; s05 and s08 unchanged); hands truly out of the picture "
                  "still drawn in it 157 to 108, none in view pushed out; axis 2.7 deg off the true forearm at the median; all frames 90 to 77 mm in the world. Then fit_mano_joints.py gives every frame MANO parameters for stage 6",
             build=lambda: [[PY, os.path.join(PIPE, "hand_steady.py"), ".", "--clip", "clip_dynhamr_raw", "--kp2d", "kp2d_mediapipe.npz",
                             "--arm_masks", "arm_masks_both.npz", "--hand_masks", "hand_masks_sam2.npz", "--h23", "hands23.npz", "--dev_deg", "10",
                             # the user's choices, 8 and 9 Dec, passed here and not left to the script's defaults: no hard snap onto
                             # the arm ("Turn snap off"), the hand sized to the forearm's outline, an axis only where a forearm is in
                             # the picture, and no axis that points backwards against the hand
                             "--hard_snap", "0", "--lam_snap", "0", "--fit_wrist", "1", "--forearm_reach", "60", "--enter_edge", "1",
                             "--toward", "1", "--stub_axis", "chords", "--max_turn_deg", "90",
                             "--out", "clip_dynhamr_st"],
                            [PY, os.path.join(PIPE, "fit_mano_joints.py"), "--clip", "clip_dynhamr_st", "--params_clip", hcam, "--mano", mano, "--out", "clip_dynhamr"],
                            ["cp", hcam + "/check_det_boxes.npz", "clip_dynhamr/"]] if hands == "dynhamr" else "skip"),
        Step("stage6", ["6.1", "6.2", "6.3"], "cpu", [s6 + "/clip.npz"],
             needs=[hc + "/clip.npz", "kp2d_mediapipe.npz", "hand_masks_sam2.npz"], keys=["mano_dir"],
             note="outline term on; with hand_betas in inputs.json the hand's measured shape is held fixed and the candidate is first moved along its ray to the 2D keypoints' size (6.3)",
             build=lambda: [[PY, os.path.join(PIPE, "stage6_hands.py"), "--clip", hc, "--kp2d", "kp2d_mediapipe.npz",
                             "--mano", mano, "--out", s6] + s6_args]),
        Step("gravity", ["1.5", "1.6", "1.7"], "cpu", ["gravity_tracks.npz"], needs=["video.mp4", s6 + "/clip.npz"],
             note="one fit gives up, the floor below the plane when the floor is seen (1.6) and the bad-fit flag (1.7)",
             build=lambda: [[PY, os.path.join(PIPE, "gravity_tracks.py"), "--video", "video.mp4", "--clip", s6,
                             "--out", "gravity_tracks.npz"]]),
        Step("support_surfaces", ["4.5"], "cpu", ["support.npz"], needs=["gravity_tracks.npz"],
             build=lambda: [[PY, os.path.join(PIPE, "support_surfaces.py"), "--tracks", "gravity_tracks.npz", "--out", "support.npz"]]),
        Step("metric_depth", ["1.3"], "box: HaWoR container, then cpu", ["depth_metric3d_rs.npz"], needs=[FRAMES, "gravity_tracks.npz"], keys=["K"],
             note="Metric3D per frame, rescaled per frame against the feature-track points",
             build=lambda: None if wp is None else [
                 ["bash", "-c", "[ -f depth_metric3d.npz ] || " + " ".join(shlex.quote(x) for x in [hw, "python", "/xray/hawor/save_depth.py", "--frames", wp + "/" + FRAMES, "--K"] + [str(k) for k in K] + ["--out", wp + "/depth_metric3d.npz"])],
                 ["sudo", "chown", "%d:%d" % (os.getuid(), os.getgid()), "depth_metric3d.npz"],
                 [PY, os.path.join(PIPE, "depth_rescale.py"), ".", "--clip", s6, "--tracks", "gravity_tracks.npz"]]),
        Step("left_right", ["2.5"], "cpu", ["left_right.json"], needs=[hc + "/clip.npz", "kp2d_mediapipe.npz", "hands23.npz"],
             note="the left/right check (the user, 9 Dec: \"include left/right check\"; left_right.py): on every hand-frame stage 2 says it saw, is "
                  "the label the true side? Asked of three sources that never saw that label: Hands23's own left/right for the box on that "
                  "hand, MediaPipe's handedness (turned round: it assumes a mirrored picture) and, with --hands dynhamr, HaWoR's label for the "
                  "hand it drew in the same place. A hand-frame is disputed when more of them say the other side; runs of 6 frames or more are "
                  "listed as flags. A check: nothing is relabelled. 8 OakInk2 clips, Dyn-HaMR hands: truly swapped on 57 of 7,324 seen "
                  "hand-frames (4 clips, runs up to 15); the check disputes 48 of the 57 and 9 of the 7,267 correct ones",
             build=lambda: [[PY, os.path.join(PIPE, "left_right.py"), ".", "--clip", hc, "--kp2d", "kp2d_mediapipe.npz", "--h23", "hands23.npz",
                             "--mp_flip", "1", "--min_run", "6", "--out", "left_right.json"]
                            + (["--other", hcam] if hc != hcam else [])]),
        Step("classify_objects", ["4.2b"], "cpu", ["object_classes.json"], needs=["obj_masks_found.npz", "depth_metric3d_rs.npz", s6 + "/clip.npz"],
             note="rigid or deformable (agreed with the user 7 Dec): inputs.json \"object_labels\" {track id: rigid | deformable | hinged} decides; an "
                  "unlabelled track is rigid. A deformable track (a towel, a bag) gets no mesh and no pose: it stays mask + depth and is written to "
                  "container_masks.npz. The shape check only reports (it did not separate the classes on the user's clips). The mesh step reads "
                  "object_classes.json; discovery keeps large tracks (--keep_big) so a towel or bag can be labelled",
             build=lambda: [[PY, os.path.join(PIPE, "classify_objects.py"), ".", "--clip", s6]]),
        Step("mesh", ["4.3"], "box: sam3d env", ["objects_found.json", "obj_masks_meshed.npz", "obj_points.npz"],
             needs=["obj_masks_found.npz", "depth_metric3d_rs.npz"],
             note="SAM 3D Objects on --mesh-views frames per object (5; the user's idea, 7 Dec: several meshes, keep the best; step pick_mesh "
                  "chooses), sized by the rescaled depth; rigid tracks only. View 0 is the usual single pick and is written under the usual names. "
                  "From the tracks as found, not the cleaned ones: "
                  "meshed from the cleaned tracks the clamp of scene_03 A007 came from another frame and had no gap between its jaws for the hinge (9 Dec)",
             build=lambda: [s3d + [os.path.join(comp, "sam3d", "run_meshes.py"), clip, "--masks", "obj_masks_found.npz", "--depth", "depth_metric3d_rs.npz",
                                   "--n_views", str(mesh_views)]]),
        Step("obj_pose", ["4.4"], "box: megapose env", ["obj_pose_megapose_rgb.npz"], needs=[FRAMES, "obj_masks_meshed.npz", "objects_found.json"],
             keys=["K"], note="MegaPose colour only on every --pose-stride-th frame",
             build=lambda: [mega_cmd("objects_found.json", "obj_pose_megapose_rgb.npz")]),
        Step("objects_in_solve", ["6.6", "6.5"], "cpu", ["obj_pose_s6.npz"], needs=[s6 + "/clip.npz", "obj_pose_megapose_rgb.npz", "objects_found.json"],
             note="object paths cleaned, gaps filled and smoothed, held still while untouched, BEFORE stage 5 so the lock has a pose on every frame. "
                  "The contact push on the hands (6.5) is computed but not applied: it made hands worse on the first full pass",
             build=lambda: [[PY, os.path.join(PIPE, "stage6_objects.py"), "--clip", s6, "--poses", "obj_pose_megapose_rgb.npz",
                             "--meshes", "objects_found.json", "--out_poses", "obj_pose_s6.npz", "--out_clip", "clip_s6_objects"]]),
        Step("clean_tracks", ["4.2c"], "box: sam2 env", ["obj_masks_objs.npz"],
             needs=["obj_masks_found.npz", "obj_masks_meshed.npz", "hand_masks_sam2.npz", "depth_metric3d_rs.npz", s6 + "/clip.npz", FRAMES],
             note="the object tracks repaired for the fits (clean_tracks.py; the user's 5 Dec faults, and 8 Dec on scene_03 A007: one track on "
                  "the box, then the tube, then the flask): a track seeded on two objects is emptied, a place where the thing was already "
                  "there is cut out, SAM 2 is run again from the track's own clean frame, one pixel goes to one object. Then one cleaned "
                  "track per meshed object, in the poses' order (obj_masks_align.py): obj_masks_objs.npz",
             build=lambda: [[sam2, os.path.join(comp, "sam2", "clean_tracks.py"), clip, "--masks", "obj_masks_found.npz", "--hand_masks", "hand_masks_sam2.npz",
                             "--depth", "depth_metric3d_rs.npz", "--clip", s6, "--out", "obj_masks_clean.npz"],
                            [PY, os.path.join(PIPE, "obj_masks_align.py"), ".", "--out", "obj_masks_objs.npz"]]),
        Step("mask_fit_first", ["6.6"], "cpu (torch)", ["obj_pose_fit1.npz"],
             needs=[s6 + "/clip.npz", "obj_pose_megapose_rgb.npz", "obj_points.npz", "obj_masks_objs.npz", "hand_masks_sam2.npz", "depth_metric3d_rs.npz", "gravity_tracks.npz"],
             note="first pass (the user's 5 and 6 Dec chain): each mesh fitted to its mask over the clip (object_mask_fit.py)",
             build=lambda: [fit1_cmd("obj_pose_megapose_rgb.npz", "obj_points.npz", "obj_pose_fit1.npz")]),
        Step("pick_mesh", ["4.3c", "6.6"], "box: megapose env, then cpu (torch)", ["mesh_pick.json", "obj_pose_rest1.npz"],
             needs=["obj_pose_fit1.npz", "obj_pose_megapose_rgb.npz", "objects_found.json", "obj_points.npz", "obj_masks_objs.npz", "obj_masks_meshed.npz", FRAMES],
             keys=["K"],
             note="best of several meshes (the user's idea, 7 Dec; pick_mesh.py): each other view of the mesh step is posed by MegaPose and "
                  "fitted to the masks exactly as view 0 was, and per object the view whose fitted outline overlaps its mask best is kept (view 0 "
                  "unless another beats it by 0.02); the picked rows replace view 0's in objects_found.json, obj_points.npz, "
                  "obj_pose_megapose_rgb.npz and obj_pose_fit1.npz, and mesh_pick.json records every view's score. Then an object that did not "
                  "move gets one pose (obj_rest_pose.py): these steady poses tell the next steps which objects are carried about. With "
                  "--mesh-views 1 nothing is picked",
             build=lambda: [[PY, os.path.join(PIPE, "pick_mesh.py"), ".", "--mega_cmd", json.dumps(mega_cmd("{objects}", "{out}")),
                             "--fit_cmd", json.dumps(fit1_cmd("{poses}", "{points}", "{out}"))],
                            [PY, os.path.join(PIPE, "obj_rest_pose.py"), "--clip", s6, "--poses", "obj_pose_fit1.npz", "--points", "obj_points.npz",
                             "--masks", "obj_masks_objs.npz", "--hand_masks", "hand_masks_sam2.npz", "--out", "obj_pose_rest1.npz"]]),
        Step("see_through", ["6.6c"], "box: sam2 env, then cpu", ["obj_masks_glass_cut.npz", "obj_masks_glass_free.npz", "obj_points_glass.npz"],
             needs=["obj_pose_rest1.npz", "obj_masks_objs.npz", "hand_masks_sam2.npz", "depth_metric3d_rs.npz", "gravity_tracks.npz", FRAMES],
             note="clear glass (the user's 6 Dec fixes, built on the test tube of scene_03 A007): an object that is carried about and that the depth "
                  "map reads straight through is followed again by SAM 2 from its first sighting (reseed_see_through.py), look-alikes are cut "
                  "from the new track (clean_tracks.py --reseed 0), the frames where it stands in a holder are blanked for the fits and its "
                  "mesh is squeezed to the width its masks show (obj_see_through.py --mode frames). Nothing changes for a clip with no such object",
             build=lambda: [[sam2, os.path.join(comp, "sam2", "reseed_see_through.py"), clip, clip, "--poses", "obj_pose_rest1.npz", "--masks", "obj_masks_objs.npz",
                             "--min_path", CARRIED_M, "--out", "obj_masks_glass.npz"],
                            [sam2, os.path.join(comp, "sam2", "clean_tracks.py"), clip, "--masks", "obj_masks_glass.npz", "--hand_masks", "hand_masks_sam2.npz",
                             "--depth", "depth_metric3d_rs.npz", "--clip", s6, "--reseed", "0", "--out", "obj_masks_glass_cut.npz"],
                            [PY, os.path.join(PIPE, "obj_see_through.py"), "--mode", "frames", "--clip", s6, "--poses", "obj_pose_rest1.npz", "--points", "obj_points.npz",
                             "--masks", "obj_masks_glass_cut.npz", "--depth", "depth_metric3d_rs.npz", "--gravity", "gravity_tracks.npz",
                             "--hand_masks", "hand_masks_sam2.npz", "--hands_clip", s6, "--min_path", CARRIED_M, "--out", "obj_masks_glass_free.npz", "--out_points", "obj_points_glass.npz"]]),
        Step("shape_match", ["6.6d"], "cpu", ["obj_pose_shape.npz"], needs=["obj_pose_rest1.npz", "obj_points_glass.npz", "obj_masks_glass_free.npz"],
             note="objects turned the way their masks show them (the user, 5 Dec: \"you have the masks, can you not plot the points that match that "
                  "shape?\"; obj_shape_match.py): only objects whose poses do not already draw their masks are touched",
             build=lambda: [[PY, os.path.join(PIPE, "obj_shape_match.py"), "--clip", s6, "--poses", "obj_pose_rest1.npz", "--points", "obj_points_glass.npz",
                             "--masks", "obj_masks_glass_free.npz", "--hand_masks", "hand_masks_sam2.npz", "--out", "obj_pose_shape.npz"]]),
        Step("mask_fit", ["6.6"], "cpu (torch)", ["obj_pose_fit_all.npz", "obj_points_fit.npz"],
             needs=[s6 + "/clip.npz", "obj_pose_shape.npz", "obj_points_glass.npz", "obj_masks_glass_free.npz", "hand_masks_sam2.npz", "depth_metric3d_rs.npz", "gravity_tracks.npz"],
             note="the user's rule (7 and 8 Dec: \"the method was to match the mesh to the mask\"). Second pass, from the turned poses: size and path "
                  "fitted to the SAM 2 mask, pixels under a hand left out, nothing below the table; then twice, the surface points that fall "
                  "outside the mask on over 30% of well-posed frames are cut and the pose is fitted again (not a see-through or a hinged object). "
                  "ALWAYS run: every later step reads the fitted poses and obj_points_fit.npz, never the pose estimator's own track",
             build=lambda: [[PY, os.path.join(PIPE, "object_mask_fit.py"), "--clip", s6, "--poses", "obj_pose_shape.npz", "--points", "obj_points_glass.npz",
                             "--masks", "obj_masks_glass_free.npz", "--out", "obj_pose_fit_all.npz", "--out_points", "obj_points_fit.npz",
                             "--hand_masks", "hand_masks_sam2.npz", "--depth", "depth_metric3d_rs.npz", "--support", "gravity_tracks.npz",
                             "--follow_hands", "--hands_clip", s6, "--carve_rounds", "2"]]),
        Step("obj_rest_drop", ["6.6e", "4.1b"], "cpu", ["obj_pose_kept.npz"], needs=["obj_pose_fit_all.npz", "obj_points_fit.npz", "obj_masks_glass_free.npz", "obj_masks_glass_cut.npz"],
             note="an object that did not move gets one pose, and a pose its mask speaks against is removed (obj_rest_pose.py, the user's 5 Dec "
                  "faults: the box wandering under a sleeve); then tracks that are not objects are dropped (obj_drop_arms.py): a sleeve or "
                  "forearm, a thing nobody handles, a second track of the same thing",
             build=lambda: [[PY, os.path.join(PIPE, "obj_rest_pose.py"), "--clip", s6, "--poses", "obj_pose_fit_all.npz", "--points", "obj_points_fit.npz",
                             "--masks", "obj_masks_glass_free.npz", "--hand_masks", "hand_masks_sam2.npz", "--out", "obj_pose_rest.npz"],
                            [PY, os.path.join(PIPE, "obj_drop_arms.py"), "--masks", "obj_masks_glass_cut.npz", "--hand_masks", "hand_masks_sam2.npz",
                             "--poses", "obj_pose_rest.npz", "--out", "obj_pose_kept.npz"]]),
        Step("obj_glass_hinge", ["6.6c", "6.6f"], "cpu", ["obj_pose_fit.npz"], needs=["obj_pose_kept.npz", "obj_points_fit.npz", "obj_masks_glass_cut.npz", "obj_masks_glass_free.npz"],
             note="the user's 6 Dec fixes, last object steps. A see-through object keeps its mesh's size, takes its distance from the hand that "
                  "holds it, is held at the jaws of what carries it, and where it stands in a holder gets one upright pose fixed to the holder "
                  "(obj_see_through.py; which objects: as the frames pass found them). Then a hinged object opens the way its mask shows "
                  "(obj_hinge.py: the hinge from its own mesh, one angle per frame; the poses file gains joint_* fields and the overlay draws "
                  "the lever turned). This is the final object file",
             build=lambda: [[PY, os.path.join(PIPE, "obj_see_through.py"), "--clip", s6, "--poses", "obj_pose_kept.npz", "--points", "obj_points_fit.npz",
                             "--masks", "obj_masks_glass_cut.npz", "--flags", "obj_masks_glass_free.npz", "--depth", "depth_metric3d_rs.npz",
                             "--gravity", "gravity_tracks.npz", "--hand_masks", "hand_masks_sam2.npz", "--hands_clip", s6, "--min_path", CARRIED_M, "--out", "obj_pose_glass.npz"],
                            [PY, os.path.join(PIPE, "obj_hinge.py"), "--clip", s6, "--poses", "obj_pose_glass.npz", "--points", "obj_points_fit.npz",
                             "--masks", "obj_masks_glass_cut.npz", "--hand_masks", "hand_masks_sam2.npz", "--min_open", "6", "--out", "obj_pose_fit.npz"]]),
        Step("hand_mask_size", ["6.2b"], "cpu", [s6m + "/clip.npz"],
             needs=[s6 + "/clip.npz", "hand_masks_sam2.npz", "obj_masks_glass_cut.npz", "obj_pose_fit.npz"], keys=["mano_dir"],
             note="the user's rule (5 Dec, again 8 Dec: \"make sure run clip runs hand mask size\"): each hand mesh is sized to its SAM 2 mask, cut at the "
                  "wrist, by moving it along its camera ray (hand_mask_size.py); the object masks say where a hand may be covered. Against truth it has "
                  "gone both ways: OakInk2 82 to 67 and 41 to 49 mm (5 Dec), ARCTIC s01 47 to 83 mm with the box's masks (8 Dec)",
             build=lambda: [[PY, os.path.join(PIPE, "hand_mask_size.py"), "--clip", s6, "--hand_masks", "hand_masks_sam2.npz", "--mano", mano,
                             "--obj_masks", "obj_masks_glass_cut.npz", "--obj_poses", "obj_pose_fit.npz", "--out", s6m]]),
        Step("hands_from_boxes", ["2.1"], "cpu", [s6b + "/clip.npz"], needs=[s6m + "/clip.npz", "hands23.npz"],
             note="observed wrists farther than 0.9 m from the camera are dropped; hands HaWoR gave nothing for are placed from Hands23's hand boxes (direction from the box, distance from the seen frames either side)",
             build=lambda: [[PY, os.path.join(PIPE, "hands_from_boxes.py"), "--clip", s6m, "--boxes", "hands23.npz", "--out", s6b]]),
        Step("stage5", ["5.1", "5.2", "5.3", "5.4"], "cpu", ["clip_s5/clip.npz"],
             needs=[s6b + "/clip.npz", "obj_pose_fit.npz", "obj_points_fit.npz"],
             note="constants from %s; they were learned on OakInk2" % os.path.relpath(PARAMS, XR),
             build=lambda: [[PY, os.path.join(PIPE, "stage5_fill.py"), "--clip", s6b, "--poses", "obj_pose_fit.npz",
                             "--points", "obj_points_fit.npz", "--params", PARAMS, "--out", "clip_s5"]]),
        Step("motion_prior", ["5.6"], "cpu (torch)", ["clip_prior/clip.npz"], needs=["clip_s5/clip.npz", "gravity_tracks.npz", prior],
             note="the empty-hand unseen frames (the resting constant's) are replaced by the learned prior's sample; this is the final hand clip",
             build=lambda: [[PY, os.path.join(PIPE, "prior_fill.py"), "--clip", "clip_s5", "--gravity", "gravity_tracks.npz",
                             "--poses", "obj_pose_fit.npz", "--ckpt", prior, "--out", "clip_prior"]]),
        Step("hidden_in_containers", ["5.7", "5.8"], "cpu", ["clip_final/clip.npz", "obj_pose_final.npz", "hidden_in_containers.json"],
             needs=["clip_prior/clip.npz", "obj_pose_fit.npz", "obj_points_fit.npz", "obj_masks_glass_cut.npz", "gravity_tracks.npz", "depth_metric3d_rs.npz"],
             note="the user's towel and bag rules of 7 Dec, in every run and applied where the clip calls for them (hidden_in_containers.py). "
                  "Handheld clip (no cam_to_head): the hand holding the phone goes to the camera (free_space.py --slide 0). A deformable track "
                  "(container_masks.npz from classify_objects) and a rigid object: an object that goes into or comes out of the towel or bag in a "
                  "hand is made consistent with that hand (hidden_grasp.py --keep_hand --rest_in_hand --grip_frames 12). Neither: clip and poses "
                  "copied through unchanged. Off, measured 9 Dec: free_space.py's slide of unseen hands behind the seen surface (towel clip, "
                  "today's hands: acceleration p90 8.2 to 60 mm/frame^2 or worse). Not run: arm_wrist.py, forearm_hand.py (hand_steady.py is "
                  "the later version of the same forearm idea). Later steps read clip_final and obj_pose_final.npz",
             build=lambda: [[PY, os.path.join(PIPE, "hidden_in_containers.py"), ".", "--clip", "clip_prior", "--poses", "obj_pose_fit.npz",
                             "--points", "obj_points_fit.npz", "--masks", "obj_masks_glass_cut.npz", "--out_clip", "clip_final",
                             "--out_poses", "obj_pose_final.npz"]]),
        Step("contact_labels", ["5.5"], "cpu", ["contact_labels.npz"], needs=["clip_final/clip.npz", "obj_pose_final.npz", "obj_points_fit.npz"],
             build=lambda: [[PY, os.path.join(PIPE, "contact_labels.py"), "--clip", "clip_final", "--poses", "obj_pose_final.npz",
                             "--points", "obj_points_fit.npz", "--out", "contact_labels.npz"]]),
        Step("contact_segments", ["L.1"], "cpu", ["contact_segments.json"], needs=["contact_labels.npz", "hands23.npz"],
             note="Hands23's contact where it saw the hand, counting only 'held' and 'used' touches (8 Dec: 'touched' was right less than half "
                  "the time), else the fingertip distance of 5.5; runs under 15 frames merged. 24 clips: grasp / release off 30 / 22 frames "
                  "(was 64 / 71), precision 0.79 (0.58), frame F1 0.70 (0.70)",
             build=lambda: [[PY, os.path.join(PIPE, "contact_segments.py"), clip, "--source", "h23_else_geom", "--min_len", "15", "--h23_kinds", "held,used"]]),
        Step("action_segments", ["L.2"], "box: vlm env", ["action_segments.json"], needs=["video.mp4", "hands23.npz"],
             note="Qwen3-VL-32B in 4 bits over bare frames at 2 fps, 448 px, each with its time; open vocabulary. 16 sweep 3 clips: names judged right "
                  "on a median 0.78 of true action frames (8B: 0.33), boundaries F1@0.25 0.53 (bar 0.6). About 2.5 min a clip on the A100",
             build=lambda: [[vlm, os.path.join(comp, "vlm", "label_actions.py"), clip, "--model", inp.get("vlm_model", "Qwen/Qwen3-VL-32B-Instruct"), "--quant4", "--no_tags"]]),
        Step("action_cleanup", ["L.2"], "cpu", ["action_segments_clean.json"], needs=["action_segments.json"],
             note="drops segments where a hand only moves to or rests on the table or mat (object = the hand or a surface). F1@0.25 0.53 to 0.69 "
                  "on the 16 clips it was shaped on, 0.57 to 0.76 on 8 held out; no name changed. The same-object merge (--merge_gap) is off: "
                  "no gain held out",
             build=lambda: [[PY, os.path.join(PIPE, "action_cleanup.py"), clip, "--in", "action_segments.json", "--out", "action_segments_clean.json"]]),
        Step("body_inputs", ["3.1 inputs", "1.6"], "cpu", [os.path.join(body_dir, "traj.npz")],
             needs=["video.mp4", "clip_final/clip.npz"], keys=["cam_to_head"],
             note="camera height: the floor of 1.6 when the fit saw one, else camera_height_m from inputs.json, else 1.5 m assumed",
             build=lambda: [[PY, os.path.join(PIPE, "body_inputs_raw.py"), "--video", "video.mp4", "--clip", "clip_final",
                             "--calib", str(inp.get("cam_to_head")), "--camera_height_m", str(cam_h if cam_h else 1.5),
                             "--floor_from", "gravity_tracks.npz", "--orient_clip", s6, "--out", body_dir]]),
        Step("body", ["3.1", "3.2"], "box: OmniEgoCap container", [os.path.join(body_dir, "joints.npz")],
             needs=[os.path.join(body_dir, "traj.npz")],
             build=lambda: [["mkdir", "-p", box_body], ["cp", "-R", body_dir + "/.", box_body],
                            # run_body.sh skips a folder that already has joints.npz: without this a rerun (--force, new hands) kept the old body
                            ["rm", "-f", os.path.join(box_body, "joints.npz"), os.path.join(box_body, "smplh.npz"), os.path.join(box_body, "seq_input.npz")],
                            [os.path.join(XR, "box", "components", "omniegocap", "run_body.sh")],
                            ["cp", os.path.join(box_body, "joints.npz"), os.path.join(box_body, "smplh.npz"), body_dir + "/"]]),
        Step("elbows_2d", ["3.3 input"], "box: rtmw env", ["elbows2d.npz"], needs=[FRAMES, "clip_final/clip.npz"] if image_elbows else [],
             note="only with --image-elbows",
             build=lambda: [[rtmw, os.path.join(comp, "rtmw", "run_elbows.py"), clip, "--clip", "clip_final"]] if image_elbows else "skip"),
        Step("hand_reach", ["6.4b"], "cpu", ["clip_reach/clip.npz"], needs=[os.path.join(body_dir, "joints.npz"), "clip_final/clip.npz", "gravity_tracks.npz"],
             note="hands a body can reach (Proposed, 8 Dec, the user's \"the hand cannot be there\"): wrist within arm's length of its shoulder "
                  "(the body solve), no hand joint under the table where the table is or under the floor; an unseen hand that fails slides along "
                  "the least distance that passes (in the picture along its camera ray, out of it towards the shoulder, which may be 1.3 arm "
                  "lengths away); seen hands never move. Against truth on moved frames: ARCTIC s01 54 to 42 and 58 to 34 mm, s05 179 to 125 and "
                  "306 to 235, s08 209 to 143; OakInk2 6713 2 frames, 75 to 84. Contact labels still read clip_final",
             build=lambda: [[PY, os.path.join(PIPE, "hand_reach.py"), ".", "--clip", "clip_final", "--body", os.path.join(body_dir, "joints.npz"),
                             "--frame", os.path.join(body_dir, "frame.npz"), "--out", "clip_reach"]
                            + (["--shown", "clip_dynhamr_st/hand_steady.npz"] if hands == "dynhamr" else [])]),
        Step("wrist_body_tie", ["6.4", "3.3"], "cpu", ["body_tied.npz"], needs=[os.path.join(body_dir, "joints.npz"), "clip_reach/clip.npz"] + (["elbows2d.npz"] if image_elbows else []),
             note="the body's wrists go to the hand solve's and the elbow follows by two-bone IK. Image elbows (3.3) only with --image-elbows: on the first full pass they made elbows worse (71 to 123 mm)",
             build=lambda: [[PY, os.path.join(PIPE, "wrist_body_tie.py"), "--clip", "clip_reach", "--body", os.path.join(body_dir, "joints.npz"),
                             "--frame", os.path.join(body_dir, "frame.npz"), "--out", "body_tied.npz"] + (["--elbows2d", "elbows2d.npz"] if image_elbows else [])]),
        absent("unseen_wrists_from_body", ["3.4"], "decided: not used"),
        Step("left_right_final", ["2.5"], "cpu", ["left_right_final.json"], needs=["clip_reach/clip.npz", "kp2d_mediapipe.npz", "hands23.npz"],
             note="the same left/right check on the final hands: later steps place hands from Hands23's boxes and its left/right, so a label can "
                  "also go wrong after stage 2",
             build=lambda: [[PY, os.path.join(PIPE, "left_right.py"), ".", "--clip", "clip_reach", "--kp2d", "kp2d_mediapipe.npz", "--h23", "hands23.npz",
                             "--mp_flip", "1", "--min_run", "6", "--other", hcam, "--out", "left_right_final.json"]]),
        Step("sim", ["7"], "cpu (torch, mujoco)", ["sim/scene.xml", "sim/reference.npz", "sim/playback.mp4"],
             needs=["clip_reach/clip.npz", "body_tied.npz", "gravity_tracks.npz", "obj_pose_final.npz", "obj_points_fit.npz"], keys=["mano_dir"],
             note="retargeted in simulation (the user: \"use my mujoco retargeting stuff\", \"retarget in sim\"; stage7_scene.py, version 0): the final "
                  "hands as MANO hands on a MuJoCo human fitted to the clip's body, the table, the objects at their fitted poses, and a head "
                  "camera; kinematic playback written as sim/playback.mp4 (source | the sim through the head camera | from outside). The body "
                  "is fixed (the user, 7 and 9 Dec: \"assume human stands still\", \"keep the human pose fixed, and only move the arms\"): "
                  "--stance still, one standing pose for the clip, only the arms move (collarbones, shoulders, elbows, wrists: --collarbones "
                  "move), and the sim step stops if any other joint moves. Arm limits built in and written into the model (--joint_limits on: "
                  "collarbone 30 deg, elbow a hinge 0 to 150 deg, forearm and upper arm twist 90 deg), and the arms and hands kept out of "
                  "boxes around the body (--arm_clear 5000), all the user's, 9 Dec. inputs.json \"sim_leave_out\": object ids kept out of "
                  "the scene. SMPL-X: "
                  "inputs.json \"smplx\", else %s" % os.path.join(XRAY_HOME, "licensed_local", "models", "smplx", "SMPLX_NEUTRAL.npz"),
             build=lambda: [[PY, os.path.join(PIPE, "fit_mano_joints.py"), "--clip", "clip_reach", "--params_clip", hcam, "--mano", mano, "--out", "clip_reach_mano"],
                            ["env", "MUJOCO_GL=egl", PY, os.path.join(PIPE, "stage7_scene.py"), ".", "--mano", mano,
                             "--smplx", str(inp.get("smplx") or os.path.join(XRAY_HOME, "licensed_local", "models", "smplx", "SMPLX_NEUTRAL.npz")),
                             "--clip", "clip_reach_mano", "--poses", "obj_pose_final.npz", "--out", "sim", "--video", "--stance", "still", "--collarbones", "move",
                             "--joint_limits", "on", "--arm_clear", "5000", "--hand_clear", "1", "--body_targets", "elbows"]
                            + (["--leave_out", ",".join(inp["sim_leave_out"])] if inp.get("sim_leave_out") else [])]),
        Step("overlay", ["E view"], "cpu", ["overlay.mp4", "mesh_vs_mask.jpg"], needs=["clip_reach/clip.npz", "obj_pose_final.npz", "obj_pose_fit.npz", "obj_points_fit.npz", "obj_masks_glass_cut.npz"],
             keys=["mano_dir"],
             note="what the run made, to look at (the user asks to see it after every run): overlay.mp4, the final hands as meshes, the objects at the "
                  "fitted pose and the contact and action labels over the video (render_chain.py); mesh_vs_mask.jpg, each object's mesh drawn "
                  "against its mask on six frames with the overlap (analysis/mesh_vs_mask.py)",
             build=lambda: [[PY, os.path.join(PIPE, "fit_mano_joints.py"), "--clip", "clip_reach", "--params_clip", hcam, "--mano", mano, "--out", "clip_reach_mano"],
                            [PY, os.path.join(PIPE, "render_chain.py"), ".", "--stride", "1", "--clip", "clip_reach", "--poses", "obj_pose_final.npz",
                             "--points", "obj_points_fit.npz", "--mano", mano, "--out", "overlay.mp4"],
                            [PY, os.path.join(PIPE, "analysis", "mesh_vs_mask.py"), ".", "mesh_vs_mask.jpg", "--masks=obj_masks_glass_cut.npz",
                             "obj_pose_s6.npz" + (":obj_points_view0.npz" if os.path.exists(os.path.join(clip, "obj_points_view0.npz")) else ""),   # before any fit: view 0's mesh
                             "obj_pose_fit.npz:obj_points_fit.npz"]]),
        Step("scene3d", ["E view"], "cpu", ["scene3d.mp4"],
             needs=["clip_reach/clip.npz", "depth_metric3d_rs.npz", "gravity_tracks.npz", "overlay.mp4", "video.mp4"],
             note="the whole clip from outside (the user, 6 Dec: \"a third person view of the entire scene and u can also see the cameras "
                  "trajectory\", \"add a 3d arrow showing the direction of gravity\", \"right below the top right video ... another video with "
                  "all the overlays\"; render_scene3d.py): the depth maps lifted into the world, the camera and its path, the final hands, the "
                  "objects at their fitted poses, gravity as an arrow, the source frame in the corner with overlay.mp4 under it. With inputs.json "
                  "\"truth\" the true camera, hands and objects are drawn in grey",
             build=lambda: [[PY, os.path.join(PIPE, "render_scene3d.py"), ".", "--clip", "clip_reach", "--overlay", "overlay.mp4", "--out", "scene3d.mp4"]
                            + (["--poses", next(f for f in ("obj_pose_final.npz", "obj_pose_fit.npz") if os.path.exists(os.path.join(clip, f)))]
                               if any(os.path.exists(os.path.join(clip, f)) for f in ("obj_pose_final.npz", "obj_pose_fit.npz")) else [])
                            + (["--gt", str(inp["truth"])] if inp.get("truth") else [])]),
        Step("score", ["E"], "cpu, scoring only", ["scores.json", "eval_chain.txt", "eval_labels.txt"], needs=["clip_final/clip.npz"], keys=["truth"],
             note="only when inputs.json names \"truth\": a dataset sequence folder with gt.npz, obj_gt.npz, obj_prompts.npz, body_gt.npz and "
                  "labels_gt.json. Scoring only, last, so nothing the pipeline makes depends on it (scene3d only draws the truth in grey): every stage's row against the truth "
                  "(eval_chain.py -> scores.json, eval_chain.txt) and the contact and action labels against the dataset's (eval_labels.py -> "
                  "eval_labels.txt). A clip with no truth is blocked here, which is not a failure",
             build=lambda: [["bash", "-c", "%s -W ignore %s . %s --json scores.json > eval_chain.txt 2>&1; rc=$?; tail -40 eval_chain.txt; exit $rc"
                             % (PY, os.path.join(PIPE, "eval_chain.py"), inp["truth"])],
                            ["bash", "-c", "if [ -f %s/labels_gt.json ]; then %s -W ignore %s --clip . --gt %s --contacts contact_segments.json "
                                           "--actions action_segments_clean.json > eval_labels.txt 2>&1; rc=$?; tail -25 eval_labels.txt; exit $rc; "
                                           "else echo 'no labels_gt.json in the truth folder: labels not scored' | tee eval_labels.txt; fi"
                             % (inp["truth"], PY, os.path.join(PIPE, "eval_labels.py"), inp["truth"])]]),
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
    ap.add_argument("--masked-slam", action="store_true", help="row 0b.3: rerun HaWoR's SLAM with hands, forearms and found objects hidden, and use that clip. Off by default: on the "
                    "tuning clip it met the path bar (29 mm, scale 1.05) but left half as many feature points to triangulate and put gravity 13 to 20 degrees off")
    ap.add_argument("--image-elbows", action="store_true", help="row 3.3: pull elbows towards RTMW's 2D elbows in the tie")
    ap.add_argument("--pose-track", type=int, default=5, help="MegaPose: full search every Nth estimated frame, refine the last pose in between (0 = full search every time)")
    ap.add_argument("--mesh-views", type=int, default=5, help="meshes per object, each from another frame; pick_mesh keeps the one that fits its masks best "
                                                               "(the user's idea, 7 Dec). 1: the single pick, as before 9 Dec. Each extra view costs a MegaPose run and a mask fit")
    ap.add_argument("--pose-stride", type=int, default=3, help="MegaPose on every Nth frame (about 2.5 s per object per frame)")
    ap.add_argument("--hands", default="dynhamr", choices=["dynhamr", "hawor"], help="row 2.1, the stage 2 hands: Dyn-HaMR with its motion prior and the "
                    "hidden-hand hold (default since 8 Dec, the user's choice), or HaWoR's own (the default before)")
    ap.add_argument("--steps", action="store_true", help="list the steps and exit")
    a = ap.parse_args()

    clip = os.path.abspath(a.clip) if a.clip else "."
    inp = {}
    if a.clip:
        with open(os.path.join(clip, "inputs.json")) as f:
            inp = json.load(f)
    S = steps(clip, inp, a.masked_slam, a.pose_stride, a.pose_track, a.image_elbows, a.hands, a.mesh_views)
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
        t_start = datetime.datetime.now()
        if not cmds[0][0].startswith("(internal)"):
            for cmd in cmds:
                r = subprocess.run(cmd, cwd=clip)
                if r.returncode != 0:
                    ok = False
                    break
        ok = ok and all(exists(clip, o) for o in s.outputs)
        rec["status"] = "done" if ok else "failed"
        rec["seconds"] = (datetime.datetime.now() - t_start).total_seconds()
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
