"""Stage 6.6: a see-through object gets its size from its mesh, and where it stands in a holder (a test tube in its
rack) one upright pose fixed to the holder. PROPOSED. Run twice:

    # before obj_shape_match.py: which frames is it standing in a holder? Those frames' masks are blanked for the fits
    python pipeline/obj_see_through.py --mode frames --clip <clip> --poses <start poses> --points obj_points.npz --masks obj_masks_glass.npz \
        --depth depth_metric3d_rs.npz --gravity gravity_tracks.npz --out obj_masks_glass_free.npz [--hand_masks hand_masks_sam2.npz]
    # after obj_drop_arms.py, before obj_hinge.py: size and the pinned poses
    python pipeline/obj_see_through.py --clip <clip> --poses <poses with mesh_scale> --points obj_points.npz --masks obj_masks_glass.npz \
        --depth depth_metric3d_rs.npz --gravity gravity_tracks.npz --out obj_pose_glass.npz [--gt <sequence folder> --gt_pairs 4:1,1:4]

Two faults, both from treating clear glass like a solid object:

  1. Size. The depth model reads through glass to what is behind it, so the mask fit, which sizes an object from its
     mask and the depth there, makes the object too far and too big by the same factor. An object is see-through
     when, on frames with a hand at it, the depth inside its mask is the same as in a ring round it (--min_ratio;
     a solid held object reads clearly nearer than its background), and it is carried about (--min_path: something
     standing on the table reads the same as the table). For such an object the mesh's own size is kept
     (mesh_scale 1) and every pose is moved towards the camera by the old factor: the drawing does not change.
  2. In a holder. In its rack only a sliver of the tube shows, and the fit shrinks the whole tube into that sliver
     by pushing it far away (first run with the tube masked in the rack: its one size factor went from 1.52 to
     0.78 and the held frames got worse). So the fits never see those frames (--mode frames blanks them), and for
     the stretch from the clip's start until the object first leaves, and from its last return to the end:
       * holder: the other object, not carried about, that the mask sits at on those frames;
       * the holder's own frame from its mesh: long axis, upright axis (the short axis nearest the run's gravity
         estimate, --gravity), base (its lowest points along the upright axis);
       * slot: where the ray through the mask's centre cuts the holder's upright middle plane, measured along the
         long axis. A frame belongs to the stretch while the mask stays at the holder; the slot is the one most
         frames agree on (--tol m);
       * the object stands upright in the holder's frame, its lower end on the holder's base, at that slot. One
         pose, fixed to the holder, for every frame of the stretch, frames with no mask included (flagged pinned
         so the clean-up steps keep them).
     The sliver is not the tube's tip: it is whatever part of the glass shows against the rack, often the middle.
     The first version hung the mesh's top from the mask's top and drew the tube through the rack's base.
     Printed, with no truth: the share of the mask that lies on the drawn object.
  4. Width (--mode frames, --out_points). The mesh of a see-through object is made from one frame at a depth read
     through the glass, and comes out too wide (scene 3 tube: 37 mm against 16, from a mask of its bottom quarter
     read 2.19 times too far). Its masks while carried are the right width, so the width is measured there: the
     mask's area over its length, in metres at the holding hand's distance, median over frames with a long
     one-piece mask. The mesh's points are squeezed across the long axis to that width; the length is kept.
  3. Held. The mask of a held glass tube is about half of it, so the mask's size gives no distance either. The
     distance is the holding hand's (--hands_clip, the mask-sized hands): the median over the five hand joints
     that draw nearest the object's mask, or nearest the mask of a carried object touching it (the tube in the
     clamp's jaws: the hand on the clamp). Tested first on this clip: 1.13 of the true distance (1.03 to 1.23)
     against 2.22 as fitted. The centre moves along its ray; the direction is kept. Read frames are median
     filtered and carried up to --carry frames.

--gt only prints: the object's centre, and its offset from the holder (which leaves out the depth map's shared
error), against truth. Nothing is fitted to it.
"""
import argparse, os, sys
import cv2, numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clipdata  # noqa: E402

el = lambda n: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))  # noqa: E731


def depth_ratio(o, M, HM, D):
    """Median of (depth inside the mask) / (depth in a ring round it) over frames with a hand at the object, and the frame count."""
    N, T, H, W = M.shape; r = []
    for t in range(0, min(T, len(D)), 3):
        m = M[o, t].astype(np.uint8)
        if m.sum() < 800 or not D[t].any() or not (cv2.dilate(HM[t].astype(np.uint8), el(31)) > 0)[M[o, t]].any():
            continue
        oth = HM[t].copy()
        for i in range(N):
            if i != o:
                oth |= M[i, t]
        dm = cv2.resize(D[t].astype(np.float32), (W, H), interpolation=cv2.INTER_NEAREST); ring = (cv2.dilate(m, el(41)) > 0) & ~(cv2.dilate(m, el(11)) > 0) & ~(cv2.dilate(oth.astype(np.uint8), el(9)) > 0)
        x, y = dm[(cv2.erode(m, el(5)) > 0) & (dm > 0.05)], dm[ring & (dm > 0.05)]
        if len(x) > 50 and len(y) > 200:
            r.append(np.median(x) / np.median(y))
    return (float(np.median(r)), len(r)) if len(r) >= 10 else (np.nan, len(r))


def frame_of(pts_h, up_obj):
    """A standing holder's own frame from its points: centre, long axis, upright axis (the short axis nearest `up_obj`, pointing up), and its base along that axis."""
    c = pts_h.mean(0); q = pts_h - c; E = np.linalg.eigh(q.T @ q)[1]; eL = E[:, 2]; v = max((E[:, 0], E[:, 1]), key=lambda x: abs(x @ up_obj)); v = v * np.sign(v @ up_obj)
    return c, eL, v, float(np.percentile(q @ v, 2))


def slot(o, h, t, M, P, hf, K, others):
    """On frame t: None unless the object's mask is at holder h and at no other carried thing; else where the ray through the mask's centre cuts the
    holder's upright middle plane: how far along the holder's long axis (the slot) and how far up its upright axis, m from the holder's centre."""
    m = M[o, t]
    if m.sum() < 50 or not np.isfinite(P[h, t]).all():
        return None
    d = int(0.25 * np.sqrt(max(M[h, t].sum(), 1))) * 2 + 1
    if (cv2.dilate(M[h, t].astype(np.uint8), el(d)) > 0)[m].mean() < 0.5 or any((cv2.dilate(M[i, t].astype(np.uint8), el(9)) > 0)[m].sum() >= 10 for i in others):
        return None
    c, eL, v, _ = hf; ys, xs = np.where(m); ray = np.array([(xs.mean() - K[0, 2]) / K[0, 0], (ys.mean() - K[1, 2]) / K[1, 1], 1.0])
    R = P[h, t, :3, :3]; cc = R @ c + P[h, t, :3, 3]; n = R @ np.cross(eL, v); den = ray @ n
    if abs(den) < 0.15 * np.linalg.norm(ray):                          # looking along the plane: no reading from this frame
        return np.nan, np.nan
    w = ray * (cc @ n) / den - cc
    return float(w @ (R @ eL)), float(w @ (R @ v))                    # along the holder, and up it


def stretch(o, h, frames, M, P, hf, K, others, a):
    """Walk `frames` (in order from one end of the clip) while the object's mask stays at the holder, until --miss masked frames in a row are not.
    Returns [(frame, slot)] for the frames that agree on the slot most of them give."""
    got = []; miss = 0
    for t in frames:
        if M[o, t].sum() < 50:
            continue
        r = slot(o, h, t, M, P, hf, K, others)
        if r is None:
            miss += 1
            if miss > a.miss:
                break
            continue
        miss = 0
        if np.isfinite(r[0]):
            got.append((t, r[0], r[1]))
    for _ in range(3):
        if len(got) < 3:
            break
        med = np.median([x[1] for x in got]); got = [x for x in got if abs(x[1] - med) <= a.tol]
    return got


def holders(o, N, T, M, P, pts, sc, K, Twc, path, a, up_w):
    """For the clip's start and its end: (name, holder, its frame, first frame, last frame, [(frame, slot)]) where the object stands in a holder."""
    ar = M[o].sum((1, 2)); out = []
    for name, order in (("start", range(T)), ("end", range(T - 1, -1, -1))):
        first = [t for t in order if ar[t] >= 50][:30]; best = None
        for h in range(min(N, len(M))):
            if h != o and path[h] < a.min_path and np.isfinite(P[h]).any() and first:
                share = np.mean([(cv2.dilate(M[h, t].astype(np.uint8), el(int(0.25 * np.sqrt(max(M[h, t].sum(), 1))) * 2 + 1)) > 0)[M[o, t]].mean() >= 0.5 for t in first])
                if share >= 0.5 and (best is None or share > best[0]):
                    best = (share, h)
        if best is None:
            print("  %s of the clip: its mask is at no standing object; not in a holder" % name); continue
        h = best[1]; others = [i for i in range(min(N, len(M))) if i not in (o, h) and path[i] >= a.min_path]; th = next(t for t in order if np.isfinite(P[h, t]).all())
        hf = frame_of(pts[h] * sc[h], (Twc[th, :3, :3] @ P[h, th, :3, :3]).T @ up_w); got = stretch(o, h, order, M, P, hf, K, others, a)
        if len(got) < a.min_frames:
            print("  %s of the clip: its mask is at object %d but agrees on one slot on only %d frames; not in a holder" % (name, h, len(got))); continue
        ts = sorted(x[0] for x in got); lo, hi = (0, ts[-1]) if name == "start" else (ts[0], T - 1)
        while name == "start" and hi + 1 < T and ar[hi + 1] < 50:       # no mask next: it stays where it stands until it is seen somewhere else
            hi += 1
        while name == "end" and lo > 0 and ar[lo - 1] < 50:
            lo -= 1
        out.append((name, h, hf, lo, hi, got))
    return out


def hand_distance(o, T, M, P, c0, K, Tcw, J, carried):
    """Per frame, the distance (camera z) of the hand that has the object: the median over the five hand joints drawing nearest its mask, when the
    nearest is within 60 px; if none is, the same for a carried object whose mask touches this one's (the tube in the clamp: the hand on the clamp). NaN = no reading."""
    z = np.full(T, np.nan); H, W = M.shape[2:]
    for t in range(T):
        if M[o, t].sum() < 50 or not np.isfinite(P[o, t]).all():
            continue
        for m in [M[o, t]] + [M[i, t] for i in carried if (cv2.dilate(M[i, t].astype(np.uint8), el(9)) > 0)[M[o, t]].sum() >= 10]:
            ys, xs = np.where(m); ys, xs = ys[::7], xs[::7]; best = []
            for h in (0, 1):
                if np.isfinite(J[h, t]).all():
                    X = J[h, t] @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]; uv = X @ K.T; uv = uv[:, :2] / np.maximum(uv[:, 2:], 1e-6)
                    d = np.sqrt(((uv[:, None, 0] - xs[None]) ** 2 + (uv[:, None, 1] - ys[None]) ** 2).min(1)); best += [(d[i], X[i, 2]) for i in range(len(d)) if X[i, 2] > 0.05]
            best = sorted(best)[:5]
            if best and best[0][0] < 60:
                z[t] = np.median([x[1] for x in best]); break
    return z


def along_axis(o, T, M, HM, P, c0, eL, half, K, Twc, J, carried, free):
    """Where a long object sits along its own axis, on carried frames. Its mask is patches of it, so the fit can slide it along itself freely
    (scene 3 tube in the clamp: 79 px off along its length, drawn hanging below the jaws when it is gripped near its middle). Two readings:
      * one free end: when one end of the mask (along the drawn axis) has nothing at it (no hand, no carried thing, not the picture's edge) and the
        other end has, the free end is an end of the object: that is where the mesh's end belongs. With both ends free the mask is usually just
        short. This reading is used only to find the grip below, not to move frames by itself.
      * the grip: a carried thing that holds it (its mask touches the object's on 30 frames or more) grips it at one point all the while. That
        point (a share of the object's length from its middle) is the median, over the one-free-end frames, of where the jaws are (the far end
        of the carried thing's mask from the hand holding it). On every frame it is carried by that thing, the point is put at the jaws.
    Tested against truth before building (clamp frames, error along the tube): 79 px as fitted, 60 with the first reading, 27 with both.
    The move is made in the picture, along the drawn axis, at the centre's own distance: which way the axis leans towards the camera is the fit's
    weakest part, and sliding along it in 3D threw the distance off (first try: distance / true 1.01 to 0.84 on the clamp frames).
    Returns the move in px per frame (NaN = none; more than one object length is dropped), the axis direction in the picture, the grip share,
    the carried thing, the hand, and frame counts."""
    Tcw = np.linalg.inv(Twc); H, W = M.shape[2:]; px = lambda X: K[:2, :2] @ (X[:2] / X[2]) + K[:2, 2]  # noqa: E731
    touch = lambda i, t: M[o, t].sum() >= 50 and (cv2.dilate(M[i, t].astype(np.uint8), el(9)) > 0)[M[o, t]].sum() >= 10  # noqa: E731
    fr = [t for t in range(T) if free[t] and np.isfinite(P[o, t]).all()]; tch = {i: [t for t in fr if touch(i, t)] for i in carried}; g = max(tch, key=lambda i: len(tch[i])) if tch else None
    if g is not None and len(tch[g]) < 30:
        g = None
    Js = np.array([[np.nanmedian(J[hd, max(0, t - 2):t + 3], 0) for t in range(T)] for hd in (0, 1)]) if J is not None else None; hd = None
    if g is not None and Js is not None:                                 # the hand holding the carried thing: the one with the most joints drawing on it
        near = [0, 0]
        for t in tch[g][::5]:
            md = cv2.dilate(M[g, t].astype(np.uint8), el(51)) > 0
            for h_ in (0, 1):
                if np.isfinite(Js[h_, t]).all():
                    X = Js[h_, t] @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]; uv = np.round(X[:, :2] / np.maximum(X[:, 2:], 1e-6) * (K[0, 0], K[1, 1]) + (K[0, 2], K[1, 2])).astype(int)
                    ok = (X[:, 2] > 0.05) & (uv[:, 0] >= 0) & (uv[:, 0] < W) & (uv[:, 1] >= 0) & (uv[:, 1] < H); near[h_] += int(md[uv[ok, 1], uv[ok, 0]].sum())
        hd = int(np.argmax(near)) if max(near) else None
    one = np.full(T, np.nan); js = np.full(T, np.nan); Lp = np.full(T, np.nan); U = np.full((T, 2), np.nan); fe = np.full((T, 2), np.nan)      # fe: a free mask end's place along the axis (px from the drawn centre), low and high side
    for t in fr:
        R = P[o, t, :3, :3]; Xc = R @ c0 + P[o, t, :3, 3]; a_ = R @ eL
        if min(Xc[2] - half * abs(a_[2]), Xc[2]) < 0.05:
            continue
        pa, pb, pc = px(Xc - half * a_), px(Xc + half * a_), px(Xc); u = pb - pa; Lp[t] = np.linalg.norm(u)
        if Lp[t] < 20:
            continue
        u /= Lp[t]; U[t] = u
        if M[o, t].sum() >= 80:
            ys, xs = np.where(M[o, t]); d = np.stack([xs, ys], 1) - pc; sv = d @ u; nr = np.abs(d @ np.array([-u[1], u[0]])) < max(12, 0.12 * Lp[t])
            if nr.sum() >= 40:
                occ = HM[t].copy()
                for i in carried:
                    occ |= M[i, t]
                occ = cv2.dilate(occ.astype(np.uint8), el(13)) > 0; ends = []
                for e_, sg in ((np.percentile(sv[nr], 2), -1), (np.percentile(sv[nr], 98), 1)):
                    w = nr & (np.abs(sv - e_) <= 4); ex, ey = xs[w], ys[w]
                    ends.append((len(ex) >= 3 and not (occ[ey, ex].any() or ex.min() < 5 or ey.min() < 5 or ex.max() > W - 6 or ey.max() > H - 6), e_ - sg * Lp[t] / 2))
                if ends[0][0] != ends[1][0]:
                    one[t] = ends[0][1] if ends[0][0] else ends[1][1]
                for i_, sg in ((0, -1), (1, 1)):
                    if ends[i_][0]:
                        fe[t, i_] = ends[i_][1] + sg * Lp[t] / 2
        if g is not None and hd is not None and M[g, t].sum() >= 200 and np.isfinite(Js[hd, t, 0]).all():
            ys, xs = np.where(M[g, t]); dv = np.stack([xs, ys], 1) - px(Tcw[t, :3, :3] @ Js[hd, t, 0] + Tcw[t, :3, 3]); v = dv.mean(0); v /= max(np.linalg.norm(v), 1e-9); q_ = dv @ v; top = q_ >= np.percentile(q_, 95)
            if not (cv2.dilate(HM[t].astype(np.uint8), el(13)) > 0)[ys[top], xs[top]].any():      # a hand at the jaws hides their tip: no reading
                js[t] = (np.array([xs[top].mean(), ys[top].mean()]) - pc) @ u
    grip = np.nan; held = np.zeros(T, bool)
    if g is not None:
        tt = np.array(tch[g])
        for r_ in np.split(tt, np.where(np.diff(tt) > 15)[0] + 1):       # carried by it = its mask touches the object's for 30 frames or more on end
            if r_[-1] - r_[0] >= 30:
                held[r_[0]:min(T, r_[-1] + 16)] = True
        # The mask is patches of the object, so a free mask end is often short of the object's end, never past it: the farthest the mask ever
        # reaches from the jaws on a side (90th percentile over frames) is that end. (The median over one-free-end frames put the grip 29 mm
        # off the middle when truth has it at the middle, and left the tube 30 px low.)
        gs = []
        for i_, sg in ((0, -1), (1, 1)):
            m = held & np.isfinite(fe[:, i_]) & np.isfinite(js)
            if m.sum() >= 20:
                reach = np.percentile(sg * (fe[m, i_] - js[m]) / Lp[m], 90); gs.append(-sg * (0.5 - reach))
        if gs:
            grip = float(np.mean(gs))
    sl = np.full(T, np.nan)                                              # only frames in the carried thing are moved: on hand-held frames the one-free-end reading alone made the 3D centre worse (62 to 98 mm)
    if np.isfinite(grip):
        k = held & np.isfinite(js); sl[k] = js[k] - grip * Lp[k]; kk = np.where(k)[0]
        for t in np.where(held & ~k & np.isfinite(Lp))[0]:               # jaws hidden on this frame: the nearest frame's move, as a share of the length, up to 20 frames off
            if len(kk):
                j_ = kk[np.argmin(np.abs(kk - t))]
                if abs(j_ - t) <= 20:
                    sl[t] = sl[j_] / Lp[j_] * Lp[t]
    k = np.where(np.isfinite(sl))[0]; out = np.full(T, np.nan)
    for n_, t in enumerate(k):                                          # each frame is read on its own: median over its neighbours
        nb = k[max(0, n_ - 2):n_ + 3]; nb = nb[np.abs(nb - t) <= 4]; x = np.median(sl[nb] / Lp[nb])
        if abs(x) <= 1.0:
            out[t] = x * Lp[t]
    return out, U, grip, g, hd, int(np.isfinite(one).sum()), int((held & np.isfinite(js)).sum()) if np.isfinite(grip) else 0, dict(js=js, fe=fe, Lp=Lp, held=held)


def lean(o, T, M, P, c0, eL, half, K, Twc, rd, free, upright, up_w, w_side=0.05):
    """Which way, and how far, a long object leans towards or away from the camera, on carried frames. A stick leaning 35 degrees towards the camera
    draws the same as one leaning 35 degrees away, and its outline barely changes with the size of the lean, so the fit leaves both to chance
    (scene 3 tube: 5 to 15 degrees off truth in the picture, 30 to 66 degrees off in 3D). Two readings:
      * how far: foreshortening. With its distance known (the holding hand's) the object would span a known length in the picture if it lay
        across the view. The farthest its mask reaches from the jaws on a side, as a share of that length (95th percentile over the carried
        frames), is that side's share of the object; on a frame, the reach over that share is the sine of its angle to the view ray.
        Tested first: 8 to 11 degrees median error against 30 from the fit. Median over 11 frames; frames with no reading keep the fit's.
      * which way: each frame has two candidates (the lean and its mirror). The frames where the object stands in a holder are upright
        (gravity). The end nearer the camera draws wider: the slope of the mask's width along the axis votes for a side on each frame
        (tested against truth: right on 85% of hand-held frames, 77% and 60% in the clamp; too weak alone, so it is a vote of w_side per
        frame, not a decision). The candidates are chosen so the axis turns least from frame to frame in the world, votes counted.
        Continuity alone picked the wrong side for a whole stretch (frames 375 to 500: 74 degrees off): where the object swings through
        the picture plane the two candidates meet and the choice can change sides for free. Its angle to the thing carrying it was tried
        as a vote too and dropped (right on 25% there: the clamp's own lean is no better known).
    Each chosen axis is reached by the smallest turn about the object's centre. Returns frames mirrored, frames given a size, frames turned."""
    Tcw = np.linalg.inv(Twc); fr = [t for t in range(T) if (free[t] and np.isfinite(P[o, t]).all()) or upright[t]]; js, fe, Lp, held = rd["js"], rd["fe"], rd["Lp"], rd["held"]
    ang = lambda x, y: float(np.arccos(np.clip(abs(x @ y) / (np.linalg.norm(x) * np.linalg.norm(y)), 0, 1)))  # noqa: E731
    sn = np.full(T, np.nan); rho = np.full((T, 2), np.nan); vote = {}
    for t in range(T):
        if free[t] and held[t] and np.isfinite(js[t]) and np.isfinite(P[o, t]).all():
            z_ = (P[o, t, :3, :3] @ c0 + P[o, t, :3, 3])[2]
            for i_, sg in ((0, -1), (1, 1)):
                if np.isfinite(fe[t, i_]):
                    rho[t, i_] = sg * (fe[t, i_] - js[t]) / (K[0, 0] * 2 * half / z_)
    for i_ in (0, 1):
        m = np.isfinite(rho[:, i_])
        if m.sum() >= 20:
            rho[:, i_] /= np.percentile(rho[m, i_], 95)
        else:
            rho[:, i_] = np.nan
    raw = np.nanmean(rho, 1) if np.isfinite(rho).any() else np.full(T, np.nan); k = np.where(np.isfinite(raw))[0]
    for t in k:
        nb = k[np.abs(k - t) <= 5]; sn[t] = float(np.clip(np.median(raw[nb]), 0.2, 1.0))
    for t in np.where(held & ~np.isfinite(sn))[0]:                     # carried by the same thing, no reading on this frame: the nearest one within 20 frames
        if len(k):
            j_ = k[np.argmin(np.abs(k - t))]
            if abs(j_ - t) <= 20:
                sn[t] = sn[j_]
    cands = []
    for t in fr:
        if upright[t]:
            cands.append([up_w]); continue
        Xc = P[o, t, :3, :3] @ c0 + P[o, t, :3, 3]; r = Xc / np.linalg.norm(Xc); a_ = P[o, t, :3, :3] @ eL; par = a_ @ r; e = a_ - par * r; ne = np.linalg.norm(e)
        if ne < 1e-3:
            cands.append([Twc[t, :3, :3] @ a_]); continue
        e /= ne; s_ = sn[t] if np.isfinite(sn[t]) else ne; c_ = np.sqrt(max(0.0, 1 - s_ * s_)); sg = 1.0 if par >= 0 else -1.0
        cands.append([Twc[t, :3, :3] @ (s_ * e + sg * c_ * r), Twc[t, :3, :3] @ (s_ * e - sg * c_ * r)])     # the fit's side first, then its mirror
        if M[o, t].sum() >= 300:                                         # the width vote: wider towards +axis in the picture = that end nearer = the axis leans towards the camera
            px = lambda X: K[:2, :2] @ (X[:2] / X[2]) + K[:2, 2]  # noqa: E731
            pa, pb = px(Xc - half * a_), px(Xc + half * a_); u = pb - pa; L_ = np.linalg.norm(u)
            if L_ >= 20:
                u /= L_; ys, xs = np.where(M[o, t]); d = np.stack([xs, ys], 1) - px(Xc); sv = d @ u; nr = np.abs(d @ np.array([-u[1], u[0]])) < max(12, 0.12 * L_)
                if nr.sum() >= 150:
                    lo_, hi_ = np.percentile(sv[nr], [5, 95]); b = np.linspace(lo_, hi_, 7); w = [(nr & (sv >= b[i]) & (sv < b[i + 1])).sum() / max(b[i + 1] - b[i], 1e-6) for i in range(6)]
                    if hi_ - lo_ >= 40 and min(w) * (hi_ - lo_) / 6 >= 8:
                        sl = np.polyfit((b[:-1] + b[1:]) / 2 / L_, np.array(w) / np.mean(w), 1)[0]; want = -np.sign(sl); vote[t] = (0.0, w_side * min(abs(sl), 1.0)) if want == sg else (w_side * min(abs(sl), 1.0), 0.0)
    if not fr:
        return 0, 0, 0
    un = lambda i: np.array(vote[fr[i]]) if fr[i] in vote and len(cands[i]) == 2 else np.zeros(len(cands[i]))  # noqa: E731
    cost = [un(0)]; back = []
    for i in range(1, len(fr)):
        tr = np.array([[ang(x, y) for x in cands[i - 1]] for y in cands[i]]) / (1 + (fr[i] - fr[i - 1] - 1) / 10.0); tot = tr + cost[-1][None]; back.append(tot.argmin(1)); cost.append(tot.min(1) + un(i))
    k_ = int(cost[-1].argmin()); n_mir = n_turn = 0
    for i in range(len(fr) - 1, -1, -1):
        t = fr[i]
        if not upright[t]:
            b = Tcw[t, :3, :3] @ cands[i][k_]; R = P[o, t, :3, :3]; a_ = R @ eL; b = b if a_ @ b >= 0 else -b; v = np.cross(a_, b); nv = np.linalg.norm(v)
            if nv > 1e-6:
                Xc = R @ c0 + P[o, t, :3, 3]; Rn = cv2.Rodrigues(v / nv * np.arctan2(nv, a_ @ b))[0] @ R; P[o, t, :3, :3] = Rn; P[o, t, :3, 3] = Xc - Rn @ c0; n_turn += 1
            n_mir += int(k_ == 1 and len(cands[i]) == 2)
        if i:
            k_ = int(back[i - 1][k_])
    return n_mir, int((np.isfinite(sn) & free[:T]).sum()), n_turn


def lowered_in(o, h, lo, T, M, HM, P, fitted, c0, eL, half, Th, hv, K, Twc, J, up_w, carried):
    """The object's last trip into holder h, which it stands in from frame `lo`. It is in a hand (or in a carried thing a hand holds, a tube in a
    clamp) until it is let go, so it cannot be standing in the holder before that, and it is left at the height it was held at.
      * from: the last frame before lo with a fitted pose (its mask still supported one);
      * the carried thing: the one whose mask last touched the object's; the hand: the one with the most joints drawing on it (else on the object);
      * let go: the frame that hand is lowest, between `from` and the frame the carried thing's mask leaves the holder's (or lo + 60);
      * height: from `from` to let go the object moves in the picture as the jaws holding it do (the far end of the carried thing's mask from
        the hand; the camera's own motion taken out; the hand's wrist when nothing is carried). The standing pose is slid along the holder's
        upright axis until its centre draws where that puts the object on the let-go frame;
      * between `from` and let go the object moves evenly from its last fitted pose to the standing one.
    Tried and dropped: carrying the object in the hand's palm frame (it swung the tube sideways: a small error in the hand's turn is large 25 cm away),
    and holding the grip point on the object's axis at the jaws (the standing pose is 40 px to the side of the jaws, so the slide was not set by it).
    Returns None, or (from, let-go frame, slide m, px left, the slid standing pose in the holder, {frame: camera pose}, hand, carried thing, its leaving frame, px the jaws moved)."""
    ts = [t for t in range(max(0, lo - 90), lo) if fitted[t]]
    if not ts:
        return None
    t_s = ts[-1]; el9 = el(9); g = None; touch = lambda i, t: M[o, t].sum() >= 50 and (cv2.dilate(M[i, t].astype(np.uint8), el9) > 0)[M[o, t]].sum() >= 10  # noqa: E731
    for t in range(t_s, max(0, t_s - 200), -1):                          # the carried thing that last had the object
        hit = [i for i in carried if touch(i, t)]
        if hit:
            g = hit[0]; break
    Js = np.array([[np.nanmedian(J[hd, max(0, t - 2):t + 3], 0) for t in range(T)] for hd in (0, 1)]); Tcw = np.linalg.inv(Twc); near = [0, 0]
    px = lambda X: K[:2, :2] @ (X[:2] / X[2]) + K[:2, 2]  # noqa: E731
    for t in range(max(0, t_s - 30), t_s + 1):
        m = M[g, t] if g is not None else M[o, t]
        if m.sum() < 50:
            continue
        md = cv2.dilate(m.astype(np.uint8), el(51)) > 0
        for hd in (0, 1):
            if np.isfinite(Js[hd, t]).all():
                X = Js[hd, t] @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]; uv = np.round(X[:, :2] / np.maximum(X[:, 2:], 1e-6) * (K[0, 0], K[1, 1]) + (K[0, 2], K[1, 2])).astype(int)
                ok = (X[:, 2] > 0.05) & (uv[:, 0] >= 0) & (uv[:, 0] < m.shape[1]) & (uv[:, 1] >= 0) & (uv[:, 1] < m.shape[0]); near[hd] += int(md[uv[ok, 1], uv[ok, 0]].sum())
    hd = int(np.argmax(near))
    if near[hd] == 0:
        return None
    t_e = min(T - 1, lo + 60)
    if g is not None:                                                    # until the carried thing's mask leaves the holder's
        t_e = t_s; gap = 0
        for t in range(t_s + 1, min(T, lo + 200)):
            if (cv2.dilate(M[h, t].astype(np.uint8), el9) > 0)[M[g, t]].sum() >= 10:
                t_e = t; gap = 0
            else:
                gap += 1
                if gap > 8 and t > lo:
                    break
    hgt = Js[hd, :, 0] @ up_w; win = [t for t in range(t_s + 1, t_e + 1) if np.isfinite(hgt[t])]
    if not win:
        return None
    t_r = min(win, key=lambda t: hgt[t])

    def jaws(t):                                                         # the far end of the carried thing's mask from the hand's wrist
        if g is None or M[g, t].sum() < 200 or not np.isfinite(Js[hd, t, 0]).all():
            return None
        ys, xs = np.where(M[g, t]); dv = np.stack([xs, ys], 1) - px(Tcw[t, :3, :3] @ Js[hd, t, 0] + Tcw[t, :3, 3]); u = dv.mean(0); u /= max(np.linalg.norm(u), 1e-9); sv = dv @ u; top = sv >= np.percentile(sv, 95)
        if (cv2.dilate(HM[t].astype(np.uint8), el(13)) > 0)[ys[top], xs[top]].any():      # a hand at the jaws hides their tip
            return None
        return np.array([xs[top].mean(), ys[top].mean()])
    d = 0.0; miss = np.nan; moved = np.nan; Td = Th.copy(); T0 = Twc[t_s] @ P[o, t_s]; cs = T0[:3, :3] @ c0 + T0[:3, 3]; to = lambda X, t: Tcw[t, :3, :3] @ X + Tcw[t, :3, 3]  # noqa: E731
    med = lambda t0: (lambda v: np.median(v, 0) if v else None)([x for x in (jaws(t) for t in range(max(0, t0 - 2), min(T, t0 + 3))) if x is not None])  # noqa: E731
    ja, jb = med(t_s), med(t_r)
    by = "the jaws"
    if ja is not None and jb is not None:                                # where the jaws were on the first frame, seen from the let-go frame's camera (at the object's distance)
        zs = to(cs, t_s)[2]; wa = Twc[t_s, :3, :3] @ (zs * np.array([(ja[0] - K[0, 2]) / K[0, 0], (ja[1] - K[1, 2]) / K[1, 1], 1.0])) + Twc[t_s, :3, 3]; shift = jb - px(to(wa, t_r))
    else:                                                                # no carried thing, or a hand hides its jaws: the holding hand's wrist instead
        shift = px(to(Js[hd, t_r, 0], t_r)) - px(to(Js[hd, t_s, 0], t_r)); by = "the holding hand's wrist"
    if np.isfinite(shift).all():
        want = px(to(cs, t_r)) + shift; moved = float(np.linalg.norm(shift)); best = None
        for dd in np.arange(-0.03, 0.1201, 0.002):                       # slide the standing pose up its holder until its centre draws there
            Tx = Th.copy(); Tx[:3, 3] += hv * dd; Tc = P[h, t_r] @ Tx; e = np.linalg.norm(px(Tc[:3, :3] @ c0 + Tc[:3, 3]) - want)
            if best is None or e < best[0]:
                best = (e, dd, Tx)
        miss, d, Td = best
    Fw = Twc[t_r] @ P[h, t_r] @ Td; dR = cv2.Rodrigues(Fw[:3, :3] @ T0[:3, :3].T)[0].ravel(); ca, cb = T0[:3, :3] @ c0 + T0[:3, 3], Fw[:3, :3] @ c0 + Fw[:3, 3]; out = {}
    for t in range(t_s + 1, t_r + 1):
        al = (t - t_s) / (t_r - t_s); al = al * al * (3 - 2 * al); Tn = np.eye(4); Tn[:3, :3] = cv2.Rodrigues(dR * al)[0] @ T0[:3, :3]; Tn[:3, 3] = ca + al * (cb - ca) - Tn[:3, :3] @ c0; out[t] = Tcw[t] @ Tn
    return t_s, t_r, float(d), float(miss), Td, out, hd, g, t_e, moved, by


def mesh_width(p):
    """Width of a long mesh (m): twice the median distance of its surface points from the long axis, over the middle 60% of its length. Also centre and axis."""
    c = p.mean(0); q = p - c; e = np.linalg.eigh(q.T @ q)[1][:, 2]; s_ = q @ e; r = np.linalg.norm(q - np.outer(s_, e), axis=1); mid = (s_ > np.percentile(s_, 20)) & (s_ < np.percentile(s_, 80))
    return 2 * float(np.median(r[mid])), c, e


def mask_width(m):
    """Width of a long mask (px): its area over its length along its long axis. None unless it is one piece at least three times longer than wide."""
    n, lab, stat, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8))
    if n < 2 or stat[1:, cv2.CC_STAT_AREA].max() < 0.9 * m.sum():
        return None
    ys, xs = np.where(m); q = np.stack([xs, ys], 1).astype(float); q -= q.mean(0); e = np.linalg.eigh(q.T @ q)[1][:, 1]; s_ = q @ e; L = (np.percentile(s_, 98) - np.percentile(s_, 2)) / 0.96; w = len(xs) / L
    return w if L >= 3 * w else None


def run(a):
    meta, c = clipdata.load(a.clip); Twc = c["cam_T_world_cam"]; K = c["cam_K"]; Tcw = np.linalg.inv(Twc)
    po = np.load(a.poses, allow_pickle=True); out = {f: po[f] for f in po.files}; P = po["T_cam_obj"].astype(float).copy(); N, T = P.shape[0], min(P.shape[1], len(Twc))
    sc = (po["mesh_scale"] if "mesh_scale" in po.files else np.ones(N)).astype(float).copy(); pts = np.load(a.points, allow_pickle=True)["obj_points"]; mz = np.load(a.masks, allow_pickle=True); M = mz["masks"]
    HM = np.load(a.hand_masks)["masks"].any(0) if a.hand_masks and os.path.exists(a.hand_masks) else np.zeros(M.shape[1:], bool); D = np.load(a.depth)["depth"]
    up_w = np.load(a.gravity)["up_world_fused"].astype(float) if a.gravity and os.path.exists(a.gravity) else None
    pinned = out["pinned"].copy() if "pinned" in out else np.zeros(P.shape[:2], bool); st = np.zeros(N, bool); Tw = np.einsum("tij,ntjk->ntik", Twc[:T], P[:, :T]); P0 = P.copy(); sc0 = sc.copy()
    path = np.array([np.linalg.norm(np.diff(Tw[o][np.isfinite(Tw[o]).all((1, 2))][:, :3, 3], axis=0), axis=1).sum() if np.isfinite(Tw[o]).all((1, 2)).sum() > 1 else 0.0 for o in range(N)])
    fl = np.load(a.flags, allow_pickle=True) if a.flags and os.path.exists(a.flags) else None
    if fl is not None and "see_through" in fl.files and "path_m" in fl.files and len(fl["path_m"]) == N:
        # which objects are carried about and which are see-through: as the frames pass found them, from steadier poses. (9 Dec, OakInk2
        # scene_03 A007 on the Dyn-HaMR chain: after the second fit the black box's fitted path was long enough to count as carried,
        # it read 0.96 and was handled as glass; on the first fit's rest poses it travels 0.23 m and is not tested.)
        path = fl["path_m"].astype(float); st = fl["see_through"].astype(bool).copy()
        print("carried about / see-through taken from %s: path %s m, see-through %s" % (a.flags, np.round(path, 2).tolist(), np.where(st)[0].tolist()))
    for o in range(min(N, len(M)) if fl is None or "path_m" not in fl.files else 0):
        if not np.isfinite(P[o]).any():
            continue
        if path[o] < a.min_path:
            print("object %d: its centre travels %.2f m; not carried about, not tested for see-through" % (o, path[o])); continue
        r, n = depth_ratio(o, M, HM, D); st[o] = np.isfinite(r) and r >= a.min_ratio
        print("object %d: depth inside its mask / in a ring round it, hand at it, %d frames: %s%s" % (o, n, "%.2f" % r if np.isfinite(r) else "too few frames", "  SEE-THROUGH" if st[o] else ""))
    if a.mode == "frames":                                              # only: which frames stand in a holder; those masks are blanked for the fits
        Mf = M.copy(); inh = np.zeros(M.shape[:2], bool)
        for o in (np.where(st)[0] if up_w is not None else []):
            for name, h, hf, lo, hi, got in holders(o, N, T, M, P, pts, sc, K, Twc, path, a, up_w):
                inh[o, lo:hi + 1] = True; Mf[o, lo:hi + 1] = False; print("  %s of the clip: object %d stands in object %d on frames %d to %d (%d frames agree on the slot); masks blanked for the fits" % (name, o, h, lo, hi, len(got)))
        np.savez_compressed(a.out, in_holder=inh, path_m=path, **{k_: (Mf if k_ == "masks" else st if k_ == "see_through" else mz[k_]) for k_ in list(mz.files) + ([] if "see_through" in mz.files else ["see_through"])})
        if a.out_points and a.hands_clip:                               # the mesh's width from the object's own masks, at the holding hand's distance
            pz = np.load(a.points, allow_pickle=True); pn = pts.copy(); J = clipdata.load(a.hands_clip)[1]["hand_joints"]; Pd = np.where(np.isfinite(P), P, 1.0)
            for o in np.where(st)[0]:
                wm, c0, eL = mesh_width(pts[o]); zh = hand_distance(o, T, M, Pd, c0, K, Tcw, J, [i for i in range(min(N, len(M))) if i != o and path[i] >= a.min_path]); w = []
                for t in np.where(np.isfinite(zh) & ~inh[o, :T])[0]:
                    x = mask_width(M[o, t]) if M[o, t].sum() >= 300 else None
                    if x is not None:
                        w.append(x * zh[t] / K[0, 0])
                if len(w) < 20:
                    print("object %d: only %d frames with a long one-piece mask and a hand reading; its mesh's width is left as it is" % (o, len(w))); continue
                f = float(np.clip(np.median(w) / wm, 0.2, 1.5)); q = pts[o] - c0; al = np.outer(q @ eL, eL); pn[o] = c0 + al + f * (q - al)
                print("object %d: its masks at the hand's distance are %.0f mm wide (median over %d frames, 25th to 75th percentile %.0f to %.0f); its mesh is %.0f mm wide; the mesh is squeezed across its long axis by %.2f" % (
                    o, 1000 * np.median(w), len(w), *(1000 * np.percentile(w, [25, 75])), 1000 * wm, f))
            np.savez_compressed(a.out_points, **{k_: (pn if k_ == "obj_points" else pz[k_]) for k_ in pz.files})
        return
    for o in np.where(st)[0]:
        # 1. size from the mesh; every pose nearer by the old factor (the drawing does not change)
        print("object %d: size factor %.2f back to 1 (the mesh's own size); poses moved towards the camera by the same factor" % (o, sc[o])); P[o, :, :3, 3] /= sc[o]; sc[o] = 1.0
        p = pts[o]; c0 = p.mean(0); q = p - c0; eL = np.linalg.eigh(q.T @ q)[1][:, 2]; half = float(np.abs(q @ eL).max())
        # 3. held: the distance of the hand that has it (the mask is only part of the object, so its size gives no distance, and the depth map reads through it)
        if a.hands_clip:
            _, hc = clipdata.load(a.hands_clip); carried = [i for i in range(min(N, len(M))) if i != o and path[i] >= a.min_path]
            zh = hand_distance(o, T, M, P, c0, K, Tcw, hc["hand_joints"], carried); zc = (np.einsum("tij,j->ti", P[o, :T, :3, :3], c0) + P[o, :T, :3, 3])[:, 2]
            f = zh / zc; f[pinned[o, :T]] = np.nan; k = np.where(np.isfinite(f))[0]
            if len(k) >= 10:
                fm = f.copy(); fm[k] = [np.median(f[k[max(0, i - 3):i + 4]]) for i in range(len(k))]; free = np.isfinite(P[o, :T]).all((1, 2)) & ~pinned[o, :T]; n_fill = 0
                for t in np.where(free)[0]:
                    if not np.isfinite(fm[t]):
                        j = k[np.argmin(np.abs(k - t))]
                        if abs(j - t) > a.carry:
                            continue
                        fm[t] = fm[j]; n_fill += 1
                    P[o, t, :3, 3] = P[o, t, :3, 3] * fm[t] + (fm[t] - 1) * (P[o, t, :3, :3] @ c0)      # the centre moved along its ray; the direction kept
                print("  held: distance taken from the hand on %d frames (read on %d, carried up to %d frames on %d); median change of distance x%.2f; %d held frames with no hand near are left as fitted" % (
                    np.isfinite(fm[free]).sum(), len(k), a.carry, n_fill, np.nanmedian(fm[free]), (~np.isfinite(fm[free])).sum()))
        # 3b. along its own axis: one free end, and the grip of what carries it
        Jh0 = clipdata.load(a.hands_clip)[1]["hand_joints"] if a.hands_clip else None; carried0 = [i for i in range(min(N, len(M))) if i != o and path[i] >= a.min_path]
        mv, U, grip, g_, hd_, n_one, n_grip, rd = along_axis(o, T, M, HM, P, c0, eL, half, K, Twc, Jh0, carried0, ~pinned[o, :T])
        for t in np.where(np.isfinite(mv))[0]:                           # in the picture, at the centre's own distance
            Xc = P[o, t, :3, :3] @ c0 + P[o, t, :3, 3]; P[o, t, :3, 3] += Xc[2] * np.array([U[t, 0] * mv[t] / K[0, 0], U[t, 1] * mv[t] / K[1, 1], 0.0])
        print("  along its own axis: moved on %d carried frames (median %.0f px, largest %.0f); one free end read on %d frames%s" % (
            np.isfinite(mv).sum(), np.nanmedian(np.abs(mv)) if np.isfinite(mv).any() else 0, np.nanmax(np.abs(mv)) if np.isfinite(mv).any() else 0, n_one,
            "; object %d (in the %s hand) grips it %.0f mm from its middle, held at the jaws on %d frames" % (g_, clipdata.HAND_ORDER[hd_], 1000 * grip * 2 * half, n_grip) if np.isfinite(grip) else ""))
        # 3c. its lean towards or away from the camera: size from foreshortening, side from the frames around (upright where it stands in a holder)
        hl = holders(o, N, T, M, P, pts, sc, K, Twc, path, a, up_w) if up_w is not None else []; upr = np.zeros(T, bool)
        for _, _, _, lo_, hi_, _ in hl:
            upr[lo_:hi_ + 1] = True
        if up_w is not None:
            n_mir, n_mag, n_turn = lean(o, T, M, P, c0, eL, half, K, Twc, rd, ~pinned[o, :T] & ~upr, upr, up_w)
            print("  lean towards or away from the camera: size read from foreshortening on %d carried frames; side chosen over time, upright where it stands in a holder: mirrored on %d frames; %d poses turned" % (n_mag, n_mir, n_turn))
        # 2. in a holder at the clip's start and end: upright on the holder's base, at the slot the mask shows
        if up_w is None:
            print("  no gravity estimate (--gravity): which way is upright is not known; not pinned in a holder")
        slide = {}; Jh = clipdata.load(a.hands_clip)[1]["hand_joints"] if a.hands_clip else None; fitted = np.isfinite(P0[o, :T]).all((1, 2)) & ~(po["pinned"][o, :T] if "pinned" in po.files else False)
        for name, h, hf, lo, hi, got in sorted(hl, key=lambda x: x[0] != "end"):
            ch, hL, hv, base = hf; sl = float(np.median([x[1] for x in got]))
            th_ = next(t for t in range(lo, hi + 1) if np.isfinite(P[h, t]).all()); uh = (Twc[th_, :3, :3] @ P[h, th_, :3, :3]).T @ up_w      # upright = against gravity, seen from the holder (its own upright axis is only as good as its pose: 19 degrees off on scene 3)
            hm = float(np.median([x[2] for x in got])); pm = ch + hL * sl + hv * hm      # where its masks are, in the holder's middle plane
            cen = pm + uh * ((base - hm) / max(uh @ hv, 0.3) + half)     # the object's centre in the holder's own frame: an upright line through its masks, its foot at the height of the holder's base
            x_ = np.cross(uh, hL); x_ /= np.linalg.norm(x_); Rh = np.stack([x_, np.cross(uh, x_), uh], 1); b0 = np.linalg.eigh(q.T @ q)[1][:, 0]
            nb = [t for t in (range(lo - 1, max(0, lo - 200), -1) if name == "end" else range(hi + 1, min(T, hi + 200))) if fitted[t]][:1]      # which end is up: as on the carried frame next to the stretch
            sg = -1.0 if nb and (Twc[nb[0], :3, :3] @ P[o, nb[0], :3, :3] @ eL) @ up_w < 0 else 1.0; Ro = np.stack([b0, np.cross(sg * eL, b0), sg * eL], 1)      # the object's long axis onto the holder's upright one
            Rho = Rh @ Ro.T; Th = np.eye(4); Th[:3, :3] = Rho; Th[:3, 3] = cen - Rho @ c0; n_new = 0; inside = []; low = None
            if name == "end" and Jh is not None:                         # it was carried in: it follows the hand down and stays at the height it was left at
                low = lowered_in(o, h, lo, T, M, HM, P, fitted, c0, eL, half, Th, uh, K, Twc, Jh, up_w, [i for i in range(min(N, len(M))) if i not in (o, h) and path[i] >= a.min_path])
                if low is not None:
                    t_s, t_r, d, miss, Th, follow, hd, g, t_e, moved, by = low; d0 = d; Tb = Th.copy(); Tb[:3, 3] -= uh * d
                    def cover(dd, fr_=[t for t in range(lo, hi + 1) if M[o, t].sum() >= 50 and np.isfinite(P[h, t]).all()][::max(1, (hi - lo) // 40)]):   # share of its masks in the holder that the standing pose, slid dd, draws on
                        v = []
                        for t in fr_:
                            Tc = P[h, t] @ Tb; X = p[::4] @ Tc[:3, :3].T + Tc[:3, 3] + P[h, t, :3, :3] @ (uh * dd); uv = np.round(X[:, :2] / X[:, 2:] * (K[0, 0], K[1, 1]) + (K[0, 2], K[1, 2])).astype(int); im = np.zeros(M.shape[2:], np.uint8)
                            g2 = (uv[:, 0] >= 0) & (uv[:, 0] < im.shape[1]) & (uv[:, 1] >= 0) & (uv[:, 1] < im.shape[0]); im[uv[g2, 1], uv[g2, 0]] = 1; v.append((cv2.dilate(im, el(11)) > 0)[M[o, t]].mean())
                        return np.median(v) if v else 1.0
                    while d > 0 and cover(d) < a.holder_cover:                      # its masks in the holder are part of it: the slide may not take the object off them
                        d -= 0.002
                    if d != d0:
                        Th = Tb.copy(); Th[:3, 3] += uh * d; Fw = Twc[t_r] @ P[h, t_r] @ Th; T0 = Twc[t_s] @ P[o, t_s]; Tcw_ = np.linalg.inv(Twc); dR = cv2.Rodrigues(Fw[:3, :3] @ T0[:3, :3].T)[0].ravel(); ca, cb = T0[:3, :3] @ c0 + T0[:3, 3], Fw[:3, :3] @ c0 + Fw[:3, 3]
                        for t in follow:
                            al = (t - t_s) / (t_r - t_s); al = al * al * (3 - 2 * al); Tn = np.eye(4); Tn[:3, :3] = cv2.Rodrigues(dR * al)[0] @ T0[:3, :3]; Tn[:3, 3] = ca + al * (cb - ca) - Tn[:3, :3] @ c0; follow[t] = Tcw_[t] @ Tn
                    slide[(h, round(sl / a.tol))] = d
                    for t, Tn in follow.items():
                        P[o, t] = Tn; pinned[o, t] = True
                    lo = t_r + 1
                    print("  end of the clip: carried in by the %s hand%s: not standing before frame %d, the hand's lowest point (%s); from its last fitted pose on frame %d it moves evenly to the standing pose" % (
                        clipdata.HAND_ORDER[hd], " holding object %d" % g if g is not None else "", t_r, "object %d's mask leaves the holder's at %d" % (g, t_e) if g is not None else "window to %d" % t_e, t_s))
                    print("    height: " + ("%s moves %.0f px in the picture from frame %d to %d (camera motion taken out); the standing pose is slid %+.0f mm along the holder's upright axis so the object ends where that puts it (%.0f px left, sideways)%s" % (by, moved, t_s, t_r, 1000 * d0, miss, "; cut back to %+.0f mm, the most that keeps %.0f%% of its masks in the holder on it" % (1000 * d, 100 * a.holder_cover) if d != d0 else "") if np.isfinite(moved) else "the grasper's motion could not be read; left on the holder's base"))
            elif (h, round(sl / a.tol)) in slide:                         # the same slot it ends in: the same height
                Th[:3, 3] += uh * slide[(h, round(sl / a.tol))]; print("  %s of the clip: the same slot as at the end; stood at the same height (%+.0f mm)" % (name, 1000 * slide[(h, round(sl / a.tol))]))
            for t in range(lo, hi + 1):
                if np.isfinite(P[h, t]).all():
                    n_new += not np.isfinite(P0[o, t]).all(); P[o, t] = P[h, t] @ Th; pinned[o, t] = True
                    if M[o, t].sum() >= 50:                          # check: how much of the mask lies on the drawn object (grown 5 px)
                        X = p[::4] @ P[o, t, :3, :3].T + P[o, t, :3, 3]; uv = np.round(X[:, :2] / X[:, 2:] * (K[0, 0], K[1, 1]) + (K[0, 2], K[1, 2])).astype(int); im = np.zeros(M.shape[2:], np.uint8)
                        g = (uv[:, 0] >= 0) & (uv[:, 0] < im.shape[1]) & (uv[:, 1] >= 0) & (uv[:, 1] < im.shape[0]); im[uv[g, 1], uv[g, 0]] = 1; inside.append((cv2.dilate(im, el(11)) > 0)[M[o, t]].mean())
            print("  %s of the clip: stands in object %d on frames %d to %d (%d frames agree on the slot, %.0f mm along it from its middle); upright on its base, one pose fixed to it; %d frames had no pose before" % (
                name, h, lo, hi, len(got), 1000 * sl, n_new))
            print("    check, no truth: %.0f%% of the mask lies on the drawn object (median over %d masked frames; 10th percentile %.0f%%)" % (100 * np.median(inside), len(inside), 100 * np.percentile(inside, 10)) if inside else "    check: no frame with a mask")
    out["T_cam_obj"] = P; Twn = np.full(P.shape, np.nan); Twn[:, :T] = np.einsum("tij,ntjk->ntik", Twc[:T], P[:, :T]); out["T_world_obj"] = Twn; out["mesh_scale"] = sc; out["pinned"] = pinned
    np.savez_compressed(a.out, see_through=st, **out)
    if a.gt and a.gt_pairs:
        g = np.load(os.path.join(a.gt, "obj_gt.npz"), allow_pickle=True); C = np.load(os.path.join(a.gt, "gt.npz"))["cam_T_cam_world"]; pair = dict((int(x.split(":")[0]), int(x.split(":")[1])) for x in a.gt_pairs.split(","))
        tc = lambda i: np.einsum("tij,tj->ti", C[:T, :3, :3], np.einsum("tij,j->ti", g["obj_T_world"][i][:T, :3, :3], g["obj_points"][i].mean(0)) + g["obj_T_world"][i][:T, :3, 3]) + C[:T, :3, 3]  # noqa: E731
        oc = lambda Pm, s_, i: np.einsum("tij,j->ti", Pm[i][:T, :3, :3], s_[i] * pts[i].mean(0)) + Pm[i][:T, :3, 3]  # noqa: E731
        for o in np.where(st)[0]:
            if o not in pair:
                continue
            for lab, m in (("pinned frames", pinned[o, :T]), ("other frames", ~pinned[o, :T])):
                for tag, Pm, s_ in (("before", P0, sc0), ("after", P, sc)):
                    e = np.linalg.norm(oc(Pm, s_, o) - tc(pair[o]), axis=1); ok = m & np.isfinite(e); row = "  truth, object %d, %s, %s: pose on %d of %d frames" % (o, lab, tag, ok.sum(), m.sum())
                    if ok.sum():
                        row += "; centre error median %.0f mm; distance / true %.2f" % (1000 * np.median(e[ok]), np.median(oc(Pm, s_, o)[ok, 2] / tc(pair[o])[ok, 2]))
                        hs = [h for h in pair if h != o and path[h] < a.min_path]
                        if hs:
                            h = hs[0]; off = np.linalg.norm((oc(Pm, s_, o) - oc(Pm, s_, h)) - (tc(pair[o]) - tc(pair[h])), axis=1); row += "; offset from object %d against truth's, median %.0f mm" % (h, 1000 * np.nanmedian(off[ok]))
                    print(row)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for k_ in ("clip", "poses", "points", "masks", "depth", "out"):
        ap.add_argument("--" + k_, required=True)
    ap.add_argument("--mode", default="pose", choices=("pose", "frames")); ap.add_argument("--gravity", default="", help="gravity_tracks.npz of the run (up_world_fused); a standing object is drawn upright")
    ap.add_argument("--hand_masks", default=""); ap.add_argument("--gt", default=""); ap.add_argument("--gt_pairs", default="", help="ours:truth object indices, comma separated, for the --gt print only")
    ap.add_argument("--hands_clip", default="", help="clip whose hand joints give a held see-through object its distance (the mask-sized hands)"); ap.add_argument("--carry", type=int, default=15)
    ap.add_argument("--holder_cover", type=float, default=0.5, help="the share of its masks in the holder that the standing pose must still draw on when it is slid to the height the grasp gives")
    ap.add_argument("--out_points", default="", help="--mode frames: write obj_points.npz again with a see-through object's mesh squeezed to the width its masks show at the hand's distance")
    ap.add_argument("--flags", default="", help="the --mode frames output: take which objects are carried about and which are see-through from it instead of testing again")
    ap.add_argument("--min_ratio", type=float, default=0.9); ap.add_argument("--min_path", type=float, default=0.3); ap.add_argument("--tol", type=float, default=0.04)
    ap.add_argument("--miss", type=int, default=8); ap.add_argument("--min_frames", type=int, default=5)
    run(ap.parse_args())
