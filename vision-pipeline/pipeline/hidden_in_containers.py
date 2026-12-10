"""The towel and bag rules, run by every clip and applied where the clip calls for them (stages 5.7 and 5.8). PROPOSED.

    python pipeline/hidden_in_containers.py <run folder> --clip clip_prior --poses obj_pose_fit.npz --points obj_points_fit.npz \
        --masks obj_masks_glass_cut.npz --out_clip clip_final --out_poses obj_pose_final.npz

The user's rules of 7 Dec for clips with a towel or a bag, on today's chain (Dyn-HaMR hands, hidden hands from the
forearm in hand_steady.py). Decided from the clip's own files, not from a flag:

  camera hand    on a handheld clip (inputs.json has no cam_to_head): the hand that holds the phone is put at the
                 camera (free_space.py --slide 0). A head-camera clip has no camera hand.
  hidden grasp   where classify_objects.py wrote a deformable track (container_masks.npz: a towel, a bag) and the
                 clip has rigid objects: an object that goes into or comes out of the container in a hand is made
                 consistent with that hand (hidden_grasp.py --keep_hand --rest_in_hand --grip_frames 12, only for
                 unseen stretches that start or end at the container).

Not run: free_space.py's slide of unseen hands behind the seen surface. On the towel clip with today's hands it
took the working hand's acceleration from 8.2 to 60 to 174 mm/frame^2 (90th pct; three settings, 9 Dec), so it is
off. arm_wrist.py and forearm_hand.py are not run either: hand_steady.py is the later version of the same idea.

With neither a camera hand nor a container the clip and the poses are copied through unchanged. Writes --out_clip,
--out_poses and hidden_in_containers.json (what ran and why).
"""
import argparse, json, os, shutil, subprocess, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def copy_clip(src, dst):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--clip", default="clip_prior")
    ap.add_argument("--poses", default="obj_pose_fit.npz")
    ap.add_argument("--points", default="obj_points_fit.npz")
    ap.add_argument("--masks", default="obj_masks_glass_cut.npz")
    ap.add_argument("--out_clip", default="clip_final")
    ap.add_argument("--out_poses", default="obj_pose_final.npz")
    ap.add_argument("--at_container_px", type=float, default=40)
    a = ap.parse_args()
    R = os.path.abspath(a.run.rstrip("/"))
    p = lambda f: os.path.join(R, f)                                    # noqa: E731
    inp = json.load(open(p("inputs.json"))) if os.path.exists(p("inputs.json")) else {}
    rep = {"clip_in": a.clip, "poses_in": a.poses}

    handheld = not inp.get("cam_to_head")
    cur = a.clip
    if handheld:
        r = subprocess.run([sys.executable, os.path.join(HERE, "free_space.py"), R, "--clip", cur, "--out", "clip_camhand", "--slide", "0"])
        if r.returncode != 0:
            sys.exit("free_space.py failed")
        fs = json.load(open(p("clip_camhand/free_space.json")))
        rep["camera_hand"] = {"ran": True, "hand": fs.get("camera_hand", "none found"), "seen_share": fs.get("seen_share")}
        cur = "clip_camhand"
    else:
        rep["camera_hand"] = {"ran": False, "why": "head camera (inputs.json cam_to_head): no hand holds the camera"}
    rep["free_space_slide"] = "off: on the towel clip it roughened the hidden hand (acceleration p90 8.2 to 60 mm/frame^2 or worse, 9 Dec)"

    n_cont = 0
    if os.path.exists(p("container_masks.npz")):
        cm = np.load(p("container_masks.npz"))["masks"]
        n_cont = int((cm.reshape(len(cm), -1).sum(1) > 0).sum()) if cm.ndim == 4 else int(cm.any())
    n_obj = 0
    if os.path.exists(p(a.poses)) and os.path.exists(p(a.points)) and os.path.exists(p(a.masks)):
        z = np.load(p(a.poses), allow_pickle=True)
        n_obj = int(np.isfinite(z["T_world_obj"]).all((2, 3)).any(1).sum()) if len(z["obj_ids"]) else 0
    if n_cont and n_obj:
        r = subprocess.run([sys.executable, os.path.join(HERE, "hidden_grasp.py"), R, "--clip", cur, "--poses", a.poses, "--points", a.points, "--masks", a.masks,
                            "--container", p("container_masks.npz"), "--at_container_px", str(a.at_container_px),
                            "--keep_hand", "--rest_in_hand", "--grip_frames", "12", "--out_poses", a.out_poses, "--out_clip", a.out_clip])
        if r.returncode != 0:
            sys.exit("hidden_grasp.py failed")
        ev = json.load(open(p("hidden_grasp.json")))
        rep["hidden_grasp"] = {"ran": True, "containers": n_cont, "objects": n_obj, "events": ev}
    else:
        why = "no deformable track (container_masks.npz)" if not n_cont else "no rigid object with a pose"
        rep["hidden_grasp"] = {"ran": False, "why": why}
        if os.path.abspath(p(cur)) != os.path.abspath(p(a.out_clip)):
            copy_clip(p(cur), p(a.out_clip))
        if os.path.exists(p(a.poses)):
            shutil.copy2(p(a.poses), p(a.out_poses))
    rep["changed"] = bool(rep["camera_hand"].get("ran") and rep["camera_hand"].get("hand") not in (None, "none found")) or bool(rep["hidden_grasp"].get("ran") and rep["hidden_grasp"].get("events"))
    json.dump(rep, open(p("hidden_in_containers.json"), "w"), indent=1)
    print("camera hand: %s; hidden grasp: %s; %s" % (
        rep["camera_hand"].get("hand") if rep["camera_hand"]["ran"] else "not run (head camera)",
        ("%d events" % len(rep["hidden_grasp"]["events"])) if rep["hidden_grasp"]["ran"] else "not run (%s)" % rep["hidden_grasp"]["why"],
        "clip and poses changed" if rep["changed"] else "clip and poses passed through unchanged"))


if __name__ == "__main__":
    main()
