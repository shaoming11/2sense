"""Stills of a stage 7 sim from outside, two angles a quarter turn apart, to check the arms against the body.

    MUJOCO_GL=egl python analysis/sim_views.py <run>/sim <out.jpg> --frames 180,715 [--boxes] [--pose_check]

One row per frame: front-side view, the same from a quarter turn round. --boxes adds a third and fourth column with the
skin off and the body's boxes (geom group 4) and bone capsules (group 3) drawn. --pose_check adds a first row with the
shoulders at rest and both elbows bent 90 degrees: the forearms must point the way the face looks, or the hinge is the
wrong way round.
"""
import argparse

import cv2
import mujoco
import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sim")
    ap.add_argument("out")
    ap.add_argument("--frames", default="0")
    ap.add_argument("--boxes", action="store_true")
    ap.add_argument("--pose_check", action="store_true")
    ap.add_argument("--size", nargs=2, type=int, default=[480, 480])
    a = ap.parse_args()
    m = mujoco.MjModel.from_xml_path(a.sim + "/scene.xml")
    d = mujoco.MjData(m)
    z = np.load(a.sim + "/reference.npz", allow_pickle=True)
    q = z["qpos"]
    W, H = a.size
    r = mujoco.Renderer(m, H, W)
    cam = mujoco.MjvCamera()
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE
    cam.distance = 1.7
    cam.elevation = -15
    skin = mujoco.MjvOption()
    bare = mujoco.MjvOption()
    bare.flags[mujoco.mjtVisFlag.mjVIS_SKIN] = 0
    bare.geomgroup[3] = 1
    bare.geomgroup[4] = 1
    root = m.jnt_qposadr[m.joint("human_root").id]

    def row(qp, label):
        d.qpos[:] = qp
        mujoco.mj_forward(m, d)
        cam.lookat[:] = d.body("Spine3").xpos
        fwd = d.body("Spine3").xmat.reshape(3, 3)[:, 2]            # the way the chest faces
        az = np.degrees(np.arctan2(fwd[1], fwd[0])) + 180          # camera in front of the person, looking back at them
        ims = []
        for opt in ([skin, bare] if a.boxes else [skin]):
            for da in (25, 115):
                cam.azimuth = az + da
                r.update_scene(d, camera=cam, scene_option=opt)
                ims.append(r.render()[:, :, ::-1].copy())
        im = np.concatenate(ims, 1)
        cv2.putText(im, label, (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 2, cv2.LINE_AA)
        return im

    rows = []
    if a.pose_check:
        qp = q[0].copy()
        for side in ("L", "R"):
            for j in ("Collar", "Shoulder", "Wrist"):
                ad = m.jnt_qposadr[m.joint("%s_%s" % (side, j)).id]
                qp[ad:ad + 4] = [1, 0, 0, 0]
            names = [m.joint(i).name for i in range(m.njnt)]
            if "%s_Elbow_flex" % side in names:
                qp[m.jnt_qposadr[m.joint("%s_Elbow_flex" % side).id]] = np.pi / 2
                qp[m.jnt_qposadr[m.joint("%s_Elbow_twist" % side).id]] = 0
        rows.append(row(qp, "check: shoulders at rest, elbows bent 90"))
    for t in [int(x) for x in a.frames.split(",") if x]:
        rows.append(row(q[t], "frame %d" % t))
    cv2.imwrite(a.out, np.concatenate(rows, 0))
    print("wrote %s" % a.out)


if __name__ == "__main__":
    main()
