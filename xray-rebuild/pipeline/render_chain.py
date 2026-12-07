"""Draw one run of run_clip.py over its video, to see whether the chain works. No ground truth is read.

    python pipeline/render_chain.py <chain clip folder> [--out overlay.mp4] [--stride 2]

Drawn per frame:
  hands   as MANO meshes when <run>/clip_final_mano exists (fit_mano_joints.py) and the MANO folder is known,
          else the final clip's 21 joints with bones. Left blue and right orange = seen on this frame by the hand
          estimator; green = placed from a Hands23 box; yellow = grasp lock; magenta = filled by the motion prior; pink = moved by hidden_grasp.py towards a hidden grasp
  objects the mesh's surface points at the stage 6.6 pose (cyan; magenta where hidden_grasp.py inferred it: carried hidden or resting in a container; obj_pose_hg.npz first, obj_pose_fit.npz with its size factor when present,
          else obj_pose_s6.npz), and the outline of the SAM 2 mask (blue). A hinged object (joint_* fields from
          obj_hinge.py) is drawn with its lever turned by the frame's angle, the lever's points in orange
  arms    shoulder, elbow, wrist of the tied body (white lines)
  text    frame number and, per hand, whether any fingertip is labelled in contact
"""
import argparse, json, os, shutil, subprocess, sys
import cv2, numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

BONES = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (0, 9), (9, 10), (10, 11), (11, 12), (0, 13), (13, 14), (14, 15), (15, 16), (0, 17), (17, 18), (18, 19), (19, 20)]
ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("--out", default=""); ap.add_argument("--stride", type=int, default=2)
ap.add_argument("--mano", default="", help="MANO folder; default: mano_dir in the run's inputs.json. With it and clip_final_mano (fit_mano_joints.py), hands are drawn as meshes")
a = ap.parse_args()
R = a.run.rstrip("/"); out = a.out or R + "/overlay.mp4"
CL = R + "/" + next((k for k in ("clip_hg", "clip_fs") if os.path.exists(R + "/" + k + "/clip.npz")), "clip_final")     # hidden_grasp.py's, else free_space.py's clip when they ran
_, c = clipdata.load(CL); K = c["cam_K"]; Tcw = np.linalg.inv(c["cam_T_world_cam"]); T = len(Tcw)
lab = np.load(CL + "/stage5_labels.npz")["label"] if os.path.exists(CL + "/stage5_labels.npz") else np.zeros((2, T), int)
pf = next((R + "/" + f for f in ("obj_pose_hg.npz", "obj_pose_fit.npz", "obj_pose_s6.npz") if os.path.exists(R + "/" + f)), "")    # the mask-fitted poses when they exist
P = np.load(pf)["T_cam_obj"] if pf else np.zeros((0, T, 4, 4))
OST = np.load(pf)["state"] if pf and "state" in np.load(pf).files else np.zeros(P.shape[:2], int)    # hidden_grasp.py: 1 carried hidden, 2 resting hidden
pts = np.load(R + "/obj_points.npz")["obj_points"][:, ::8] if os.path.exists(R + "/obj_points.npz") else []
JA = None
if pf and len(pts):
    zp = np.load(pf); pts = pts * zp["mesh_scale"][:len(pts), None, None]
    if "joint_angle" in zp.files:                             # hinged objects: which points are the lever, the hinge line, the angle per frame
        from obj_hinge import bend
        JA = zp["joint_angle"]; jpart = zp["joint_part"][:, ::8]; jpt = zp["joint_point"] * zp["mesh_scale"][:, None]; jax = zp["joint_axis"]
M = np.load(R + "/obj_masks_meshed.npz")["masks"] if os.path.exists(R + "/obj_masks_meshed.npz") else None
con = np.load(R + "/contact_labels.npz")["contact"].any(2) if os.path.exists(R + "/contact_labels.npz") else None
body = np.load(R + "/body_tied.npz")["joints"] if os.path.exists(R + "/body_tied.npz") else None
placed = np.load(R + "/clip_s6b/hands_from_boxes.npz")["placed"] if os.path.exists(R + "/clip_s6b/hands_from_boxes.npz") else np.zeros((2, T), bool)
mano = a.mano or (json.load(open(R + "/inputs.json")).get("mano_dir", "") if os.path.exists(R + "/inputs.json") else "")
verts = faces = None
if mano and os.path.exists(R + "/clip_final_mano/clip.npz"):
    import render_compare as rc
    _, _, verts, faces = rc.clip_vertices(R + "/clip_final_mano", mano)
SEEN = [(235, 160, 60), (60, 150, 245)]; PLACED = (90, 200, 90); LOCK = (0, 220, 255); PRIOR = (255, 0, 255); GRASP = (180, 105, 255)   # BGR


def colour(h, t):
    return {1: LOCK, 2: PRIOR, 3: GRASP}.get(int(lab[h, t]), PLACED if placed[h, t] else SEEN[h])


def proj(X):
    uv = X @ K.T
    return (uv[:, :2] / np.maximum(uv[:, 2:], 1e-6)), X[:, 2] > 0.02


cap = cv2.VideoCapture(R + "/video.mp4"); W, H = int(cap.get(3)), int(cap.get(4)); vw = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*"mp4v"), 30 / a.stride, (W, H)); t = -1
while True:
    ok, img = cap.read(); t += 1
    if not ok or t >= T:
        break
    if t % a.stride:
        continue
    if M is not None:
        for i in range(len(M)):
            if i >= len(P) or np.isfinite(P[i]).any():      # a track the clean-up dropped (no pose on any frame) gets no outline either
                cs, _ = cv2.findContours(M[i, t].astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE); cv2.drawContours(img, cs, -1, (255, 80, 0), 1)
    for i in range(len(P)):
        if i < len(pts) and np.isfinite(P[i, t]).all():
            jointed = JA is not None and i < len(JA) and (jpart[i] == 1).any()
            uv, f = proj((bend(pts[i], jpart[i], jpt[i], jax[i], JA[i, t]) if jointed else pts[i]) @ P[i, t, :3, :3].T + P[i, t, :3, 3])
            for n, ((u, v), g) in enumerate(zip(uv, f)):
                if g and 0 <= u < W and 0 <= v < H:
                    cv2.circle(img, (int(u), int(v)), 1, (0, 165, 255) if jointed and jpart[i][n] else ((255, 0, 255) if i < len(OST) and OST[i, t] in (1, 2) else (255, 255, 0)), -1)
    if body is not None and t < len(body):
        uv, f = proj(body[t] @ Tcw[t, :3, :3].T + Tcw[t, :3, 3])
        for s, e, w in ((16, 18, 20), (17, 19, 21)):
            for p, q in ((s, e), (e, w)):
                if f[p] and f[q] and np.abs(uv[[p, q]]).max() < 5000:
                    cv2.line(img, tuple(int(x) for x in uv[p]), tuple(int(x) for x in uv[q]), (255, 255, 255), 2)
    for h in sorted((0, 1), key=lambda k: -np.nan_to_num(np.nanmean(c["hand_joints"][k, t] @ Tcw[t, 2, :3] + Tcw[t, 2, 3]), nan=1e9)):   # farther hand first
        J = c["hand_joints"][h, t]
        if not np.isfinite(J).all():
            continue
        col = colour(h, t)
        if verts is not None and t < len(verts[h]) and np.isfinite(verts[h][t]).all() and (verts[h][t][:, 2] > 0.05).all():
            rc.draw_hand(img, verts[h][t], faces[h], K, col, flip=False)
            continue
        uv, f = proj(J @ Tcw[t, :3, :3].T + Tcw[t, :3, 3])
        if f.all() and np.abs(uv).max() < 5000:
            for p, q in BONES:
                cv2.line(img, tuple(int(x) for x in uv[p]), tuple(int(x) for x in uv[q]), col, 2)
    txt = "frame %d" % t + ("  contact L:%d R:%d" % (con[0, t], con[1, t]) if con is not None and t < con.shape[1] else "")
    cv2.putText(img, txt, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2); vw.write(img)
vw.release()
if shutil.which("ffmpeg"):                                    # OpenCV writes MPEG-4 Part 2, which many players refuse; re-encode as H.264
    tmp = out + ".h264.mp4"
    if subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", out, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart", tmp]).returncode == 0:
        os.replace(tmp, out)
print("wrote", out)
