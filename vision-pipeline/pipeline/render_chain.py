"""Draw one run of run_clip.py over its video, to see whether the chain works. No ground truth is read.

    python pipeline/render_chain.py <chain clip folder> [--out overlay.mp4] [--stride 2]

Drawn per frame:
  hands   as MANO meshes when <clip drawn>_mano exists (fit_mano_joints.py; e.g. clip_fs_mano) and the MANO folder is known,
          else the final clip's 21 joints with bones. Left blue and right orange = seen on this frame by the hand
          estimator; green = placed from a Hands23 box; yellow = grasp lock; magenta = filled by the motion prior; pink = moved by hidden_grasp.py towards a hidden grasp
  objects the mesh's surface points at the stage 6.6 pose (cyan; magenta where hidden_grasp.py inferred it: carried hidden or resting in a container; obj_pose_hg.npz first, obj_pose_fit.npz with its size factor when present,
          else obj_pose_s6.npz), and the outline of the SAM 2 mask (blue). A hinged object (joint_* fields from
          obj_hinge.py) is drawn with its lever turned by the frame's angle, the lever's points in orange
  arms    shoulder, elbow, wrist of the tied body (white lines)
  text    frame number and, per hand, whether any fingertip is labelled in contact
  panel   on the right: per hand, how its pose was made and what it holds (seen or inferred), resting hidden objects,
          the last grasp and release events, the current action label (contact_segments.json, hidden_grasp.json,
          action_segments.json; names from inputs.json's object_names)
"""
import argparse, json, os, shutil, subprocess, sys
import cv2, numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

BONES = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (0, 9), (9, 10), (10, 11), (11, 12), (0, 13), (13, 14), (14, 15), (15, 16), (0, 17), (17, 18), (18, 19), (19, 20)]
ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("--out", default=""); ap.add_argument("--stride", type=int, default=2)
ap.add_argument("--mano", default="", help="MANO folder; default: mano_dir in the run's inputs.json. With it and clip_final_mano (fit_mano_joints.py), hands are drawn as meshes")
ap.add_argument("--clip", default="", help="the clip to draw (default: clip_hg, else clip_fs, else clip_final)"); ap.add_argument("--poses", default="", help="object poses (default: obj_pose_hg, else obj_pose_fit, else obj_pose_s6)")
ap.add_argument("--contacts", default="contact_labels.npz")
ap.add_argument("--points", default="obj_points.npz", help="the object's points; must come from the same mesh as --poses")
a = ap.parse_args()
R = a.run.rstrip("/"); out = a.out or R + "/overlay.mp4"
CL = R + "/" + (a.clip or next((k for k in ("clip_hg", "clip_fs") if os.path.exists(R + "/" + k + "/clip.npz")), "clip_final"))     # hidden_grasp.py's, else free_space.py's clip when they ran
_, c = clipdata.load(CL); K = c["cam_K"]; Tcw = np.linalg.inv(c["cam_T_world_cam"]); T = len(Tcw)
lab = np.load(CL + "/stage5_labels.npz")["label"] if os.path.exists(CL + "/stage5_labels.npz") else np.zeros((2, T), int)
pf = R + "/" + a.poses if a.poses else next((R + "/" + f for f in ("obj_pose_hg.npz", "obj_pose_fit.npz", "obj_pose_s6.npz") if os.path.exists(R + "/" + f)), "")    # the mask-fitted poses when they exist
P = np.load(pf)["T_cam_obj"] if pf else np.zeros((0, T, 4, 4))
OST = np.load(pf)["state"] if pf and "state" in np.load(pf).files else np.zeros(P.shape[:2], int)    # hidden_grasp.py: 1 carried hidden, 2 resting hidden
if a.points == "obj_points.npz" and os.path.basename(pf) == "obj_pose_fit.npz" and os.path.exists(R + "/obj_points_fit.npz"):
    a.points = "obj_points_fit.npz"                           # the mask fit's own points: the mesh at its fitted size and shape (object_mask_fit.py --out_points)
pts = np.load(R + "/" + a.points)["obj_points"][:, ::8] if os.path.exists(R + "/" + a.points) else []
JA = None
if pf and len(pts):
    zp = np.load(pf); pts = pts * zp["mesh_scale"][:len(pts), None, None]
    if "joint_angle" in zp.files:                             # hinged objects: which points are the lever, the hinge line, the angle per frame
        from obj_hinge import bend
        JA = zp["joint_angle"]; jpart = zp["joint_part"][:, ::8]; jpt = zp["joint_point"] * zp["mesh_scale"][:, None]; jax = zp["joint_axis"]
MF = next((f for f in ("obj_masks_glass_cut.npz", "obj_masks_meshed.npz") if os.path.exists(R + "/" + f)), "")   # the cleaned, re-seeded tracks when the run has them
M = np.load(R + "/" + MF, allow_pickle=True)["masks"] if MF else None
con = np.load(R + "/" + a.contacts)["contact"].any(2) if os.path.exists(R + "/" + a.contacts) else None
body = np.load(R + "/body_tied.npz")["joints"] if os.path.exists(R + "/body_tied.npz") else None
placed = np.load(R + "/clip_s6b/hands_from_boxes.npz")["placed"] if os.path.exists(R + "/clip_s6b/hands_from_boxes.npz") else np.zeros((2, T), bool)
mano = a.mano or (json.load(open(R + "/inputs.json")).get("mano_dir", "") if os.path.exists(R + "/inputs.json") else "")
verts = faces = None
MC = CL + "_mano"                                             # fit_mano_joints.py's fit of the clip drawn (clip_hg_mano, clip_fs_mano, clip_final_mano)
if mano and os.path.exists(MC + "/clip.npz"):
    import render_compare as rc
    _, _, verts, faces = rc.clip_vertices(MC, mano)
SEEN = [(235, 160, 60), (60, 150, 245)]; PLACED = (90, 200, 90); LOCK = (0, 220, 255); PRIOR = (255, 0, 255); GRASP = (180, 105, 255)   # BGR


# Side panel (7 Dec, the user's request): per hand, what it holds at this frame, seen or inferred; the last grasp and
# release; the current action label. Sources: contact_segments.json (L.1), hidden_grasp.py's object state and events,
# action_segments.json (L.2), object names from inputs.json ("object_names", "container_name"; else the track id).
inp = json.load(open(R + "/inputs.json")) if os.path.exists(R + "/inputs.json") else {}
ids = [str(x) for x in np.load(R + "/" + a.points)["obj_ids"]] if os.path.exists(R + "/" + a.points) else []
oname = lambda o: (inp.get("object_names", {}).get(ids[o], ids[o]) if 0 <= o < len(ids) else ("the " + inp["container_name"]) if inp.get("container_name") else "an untracked thing")
LSEG = json.load(open(R + "/contact_segments.json")) if os.path.exists(R + "/contact_segments.json") else {"contacts": [], "events": []}
acts = json.load(open(R + "/action_segments.json"))["actions"] if os.path.exists(R + "/action_segments.json") else []
hg = json.load(open(R + "/hidden_grasp.json")) if os.path.exists(R + "/hidden_grasp.json") else []
camh = [h for h in (0, 1) if (lab[h] == 4).mean() > 0.5]                 # free_space.py's camera hand (holds the phone)
work = (1 - camh[0]) if camh else None                                  # with one hand in the scene, every contact is that hand's
HN = ("left", "right"); PW = 420


def holding(h, t):
    """[(text, colour)] for what hand h holds at frame t."""
    out = []
    for o in range(len(OST)):
        if OST[o, t] == 1 and any(e["hand"] == HN[h] and ids[o] == e["object"] for e in hg):
            out.append(("holds %s (inferred, hidden)" % oname(o), PRIOR))
    if not out:
        for cseg in LSEG["contacts"]:
            ch = HN.index(cseg["hand"]) if cseg["hand"] in HN else -1
            if (ch == h or (work == h and ch in (0, 1))) and cseg["start"] <= t <= cseg["end"]:
                o = int(cseg["object"])
                if 0 <= o < len(OST) and OST[o, t] in (2, 5):                 # that object rests hidden in the container: the contact is with the container
                    o = -1
                seen = o < 0 or o >= len(OST) or OST[o, t] == 0
                out.append(("%s %s (%s)" % ("holds" if cseg.get("grip") == "held" else "touches", oname(o), "seen" if seen else "inferred"), (255, 255, 255) if seen else PRIOR))
                break
    return out


def panel(t):
    pn = np.zeros((H, PW, 3), np.uint8); y = [26]
    def put(txt, col=(220, 220, 220), sc=0.55, th=1, dy=24):
        cv2.putText(pn, txt, (12, y[0]), cv2.FONT_HERSHEY_SIMPLEX, sc, col, th, cv2.LINE_AA); y[0] += dy
    put("frame %d   %.2f s" % (t, t / 30.0), (255, 255, 255), 0.6, 1, 32)
    for h in (0, 1):
        put("%s hand" % HN[h].upper(), SEEN[h], 0.62, 2, 26)
        if h in camh:
            put("  holds the phone (camera hand)", (160, 160, 160)); y[0] += 6; continue
        st = {0: "seen", 1: "grasp lock", 2: "motion model", 3: "hidden-grasp path", 4: "camera"}.get(int(lab[h, t]), "?")
        put("  pose: %s%s" % (st, ", box-placed" if placed[h, t] else ""), colour(h, t))
        hl = holding(h, t)
        for txt, col in hl or [("holds nothing", (160, 160, 160))]:
            put("  " + txt, col)
        y[0] += 6
    for o in range(len(OST)):
        if OST[o, t] in (2, 5):
            put("%s: %s" % (oname(o), "resting in the %s (inferred)" % (inp.get("container_name") or "container") if OST[o, t] == 2 else "in the %s, out of view" % (inp.get("container_name") or "container")), PRIOR)
    y[0] += 6; put("events", (255, 255, 255), 0.55, 1, 22)
    ev = [e for e in LSEG["events"] if e["frame"] <= t][-3:]
    for e in ev:
        hh = HN[work] if work is not None else e["hand"]
        o = int(e["object"]); o = -1 if 0 <= o < len(OST) and OST[o, min(e["frame"], T - 1)] in (2, 5) else o
        put("  %4d %s %s %s" % (e["frame"], hh, e["type"], oname(o)), (200, 200, 200), 0.48, 1, 20)
    for e in hg:
        f = e["grasp_frame"]
        if f <= t:
            put("  %4d %s %s %s (inferred)" % (f, e["hand"], "grasp" if e["kind"] == "pull-out" else "release", oname(ids.index(e["object"]) if e["object"] in ids else -1)), PRIOR, 0.48, 1, 20)
    cur = [x for x in acts if x["start"] <= t <= x["end"]]
    if cur:
        y[0] += 6; put("action (VLM)", (255, 255, 255), 0.55, 1, 22)
        for x in cur:
            words = ("%s: %s" % (x["hand"], x.get("desc") or x.get("verb", ""))).split(); line = ""
            for w_ in words:
                if len(line) + len(w_) > 44:
                    put("  " + line, (200, 200, 200), 0.46, 1, 19); line = ""
                line += w_ + " "
            put("  " + line, (200, 200, 200), 0.46, 1, 19)
    return pn


def colour(h, t):
    return {1: LOCK, 2: PRIOR, 3: GRASP}.get(int(lab[h, t]), PLACED if placed[h, t] else SEEN[h])


def proj(X):
    uv = X @ K.T
    return (uv[:, :2] / np.maximum(uv[:, 2:], 1e-6)), X[:, 2] > 0.02


cap = cv2.VideoCapture(R + "/video.mp4"); W, H = int(cap.get(3)), int(cap.get(4)); vw = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*"mp4v"), 30 / a.stride, (W + PW, H)); t = -1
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
    cv2.putText(img, txt, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2); vw.write(np.hstack([img, panel(t)]))
vw.release()
if shutil.which("ffmpeg"):                                    # OpenCV writes MPEG-4 Part 2, which many players refuse; re-encode as H.264
    tmp = out + ".h264.mp4"
    if subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", out, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart", tmp]).returncode == 0:
        os.replace(tmp, out)
print("wrote", out)
