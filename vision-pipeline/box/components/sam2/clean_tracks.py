"""Stage 4.1/0b.2, after discover_objects.py: clean the object tracks before meshes and poses are made. PROPOSED.

    ~/xray/envs/sam2/bin/python box/components/sam2/clean_tracks.py <sequence folder> [--masks obj_masks_found.npz]
        [--hand_masks hand_masks_sam2.npz] [--depth depth_metric3d_rs.npz] [--clip clip_hawor_s6g] [--out obj_masks_clean.npz]

discover_objects.py seeds SAM 2 with the hand-object detector's mask, which is often sloppy (two objects in one
mask, or an object plus a patch of table), and SAM 2 can slide from one object onto a look-alike. Four repairs,
from the masks, the depth maps and the camera path alone. No ground truth is read. The number and order of tracks
is kept (a dropped track's masks are emptied), so meshes and poses made for the old file still line up.

  1 chimera      a track that is another track for one part of the clip and a second track for another part
                 (70% or more inside it, frame by frame) was seeded on two objects at once. It is dropped.
  2 already      "it was already there". A place where the track's mask rests untouched (--rest_frames or more,
    there        still in the world to --rest_m, no hand on it) is not the object if (a) the seed mask was not at
                 that place and (b) the thing at that place, followed on its own by SAM 2 from one of those frames,
                 is at the same place --margin frames or more before the track first rested there or after it last
                 did, on frames where the track itself is not there. The place is carried to every frame through
                 the depth map and the camera path, and cut out of the track. This is what takes a glass tube's
                 track off a glass flask that never moved. A real object put down somewhere new passes: it was
                 not there before.
  3 re-seed      SAM 2 is run again from the track's own mask on its most ordinary clean frame (one blob, no
                 hand on it, away from the border, area near the track's median, nearest the first seed), and
                 repair 2 is applied to the result. Kept only if it agrees with the old track (median overlap
                 --agree or more); a seed mask that took in a patch of table does not survive this.
  4 one pixel,   where two tracks still overlap, the pixels go to the one that is smaller on that frame.
    one object

Writes <sequence>/<out>: masks (N, T, H, W), dropped (N,), why (N,), seed_frame (N,), places_cut (N,), producer.
Limits: repair 2 needs the place in view well before or after the track rests there; depth and camera path must agree
well enough to carry a place between frames (checked on one clip: 73 to 91% overlap for a flask over 1,000 frames).
"""
import argparse, os
import cv2, numpy as np, torch

ap = argparse.ArgumentParser(); ap.add_argument("seq"); ap.add_argument("--masks", default="obj_masks_found.npz"); ap.add_argument("--hand_masks", default="hand_masks_sam2.npz")
ap.add_argument("--depth", default="depth_metric3d_rs.npz"); ap.add_argument("--clip", default="clip_hawor_s6g"); ap.add_argument("--out", default="obj_masks_clean.npz")
ap.add_argument("--rest_frames", type=int, default=20); ap.add_argument("--rest_m", type=float, default=0.04); ap.add_argument("--agree", type=float, default=0.5)
ap.add_argument("--reseed", type=int, default=1); ap.add_argument("--margin", type=int, default=60, help="frames before the first or after the last sighting at a place that count as long before or after"); ap.add_argument("--max_places", type=int, default=4); ap.add_argument("--model", default="facebook/sam2.1-hiera-large")
a = ap.parse_args(); d = a.seq.rstrip("/")
z = np.load(d + "/" + a.masks); M = z["masks"].copy(); seed = z["prompt_frame"].astype(int).copy(); N, T, H, W = M.shape
HM = np.load(d + "/" + a.hand_masks)["masks"].any(0); D = np.load(d + "/" + a.depth)["depth"]
c = np.load(d + "/" + a.clip + "/clip.npz"); K = c["cam_K"]; Twc = c["cam_T_world_cam"]; Tcw = np.linalg.inv(Twc); T = min(T, len(HM), len(D), len(Twc))
k15 = np.ones((15, 15), np.uint8); dropped = np.zeros(N, bool); why = np.array([""] * N, dtype="U16"); places_cut = np.zeros(N, int)


def blobs(m, min_px=150):
    n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8))
    return [lab == i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= min_px]


def cloud(m, t, n=1500):
    """World points of the surface under mask m on frame t, from the depth map and the camera path."""
    v, u = np.where(cv2.erode(m.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0)
    if len(v) < 30:
        return np.zeros((0, 3))
    s = np.linspace(0, len(v) - 1, min(n, len(v))).astype(int); v, u = v[s], u[s]
    zc = D[t][np.minimum(v // 2, D.shape[1] - 1), np.minimum(u // 2, D.shape[2] - 1)].astype(float); g = zc > 0.05; v, u, zc = v[g], u[g], zc[g]
    X = np.stack([(u - K[0, 2]) / K[0, 0] * zc, (v - K[1, 2]) / K[1, 1] * zc, zc], 1)
    return X @ Twc[t, :3, :3].T + Twc[t, :3, 3]


def place_on(Pw, t):
    """Where the world points Pw draw on frame t: a filled mask, and the share of the points that are in the picture."""
    X = Pw @ Tcw[t, :3, :3].T + Tcw[t, :3, 3]; f = X[:, 2] > 0.05; uv = X[f] @ K.T; uv = (uv[:, :2] / uv[:, 2:]).round().astype(int)
    g = (uv[:, 0] >= 0) & (uv[:, 0] < W) & (uv[:, 1] >= 0) & (uv[:, 1] < H); m = np.zeros((H, W), np.uint8)
    if g.sum() < 30:
        return m.astype(bool), 0.0
    m[uv[g, 1], uv[g, 0]] = 1
    return cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)).astype(bool), g.sum() / len(Pw)


def chimeras():
    for i in range(N):
        fr = [t for t in range(0, T, 5) if M[i, t].sum() >= 300]; lab = []
        for t in fr:
            ov = [(M[i, t] & M[j, t]).sum() / M[i, t].sum() if j != i and not dropped[j] else 0 for j in range(N)]
            lab.append(int(np.argmax(ov)) if max(ov) >= 0.7 else -1)
        lab = np.array(lab); parts = [(j, (lab == j).mean()) for j in range(N) if len(lab) and (lab == j).mean() >= 0.15]
        if len(parts) >= 2 and sum(p for _, p in parts) >= 0.8:
            dropped[i], why[i] = True, "chimera"; M[i] = False
            print("track %d: it is %s  DROPPED (seeded on two objects)" % (i, ", then ".join("track %d on %.0f%% of its frames" % (j, 100 * p) for j, p in parts)))


def resting_places(i):
    """Places where track i's mask rests untouched: [(centre (3,), [(frame, blob mask), ...])]."""
    runs = []
    for t in range(0, T, 3):
        hand = cv2.dilate(HM[t].astype(np.uint8), k15) > 0
        for b in blobs(M[i, t]):
            if (b & hand).any():
                continue
            P = cloud(b, t, 300)
            if len(P) < 30:
                continue
            w = np.median(P, 0); r = next((r for r in runs if t - r["last"] <= 45 and np.linalg.norm(w - r["c"]) < a.rest_m), None)
            if r is None:
                runs.append(dict(c=w, last=t, s=[(t, b)]))
            else:
                r["s"].append((t, b)); r["last"] = t; r["c"] = np.median([x for x in [r["c"], w]], 0) if len(r["s"]) < 3 else r["c"]
    runs = [r for r in runs if r["s"][-1][0] - r["s"][0][0] >= a.rest_frames and len(r["s"]) >= 5]; places = []
    for r in runs:                                                   # runs at the same spot at different times are one place
        p = next((p for p in places if np.linalg.norm(p[0] - r["c"]) < 1.5 * a.rest_m), None)
        if p is None:
            places.append([r["c"], list(r["s"])])
        else:
            p[1].extend(r["s"])
    return places


def sam_track(f, mask):
    """SAM 2 seeded with one mask on frame f, carried both ways through the clip."""
    pred.reset_state(st); pred.add_new_mask(st, f, 0, mask); m = np.zeros((M.shape[1], H, W), bool)
    for rev in (False, True):
        for t, ids, logits in pred.propagate_in_video(st, start_frame_idx=f, reverse=rev):
            if t < len(m):
                m[t] = (logits[0, 0] > 0).cpu().numpy()
    return m


def already_there(i, tag=""):
    """Repair 2 on track i. Returns the world point sets cut out."""
    cut = []; judged = []
    for centre, s in sorted(resting_places(i), key=lambda p: -len(p[1])):
        if len(judged) >= a.max_places or any(np.linalg.norm(centre - c0) < 0.10 for c0 in judged):
            continue
        s = sorted(s, key=lambda x: x[0]); pick = [s[j] for j in np.linspace(0, len(s) - 1, min(8, len(s))).astype(int)]; Pw = np.concatenate([cloud(b, t) for t, b in pick])
        if len(Pw) < 100:
            continue
        ps, share = place_on(Pw, seed[i])                            # (a) the seed: was the object at this place when it was seeded?
        if share >= 0.6 and ps.sum() and (ps & M[i, seed[i]]).sum() >= 0.5 * ps.sum():
            continue
        judged.append(centre); t0, t1 = s[0][0], s[-1][0]; tm, bm = s[len(s) // 2]
        G = sam_track(tm, bm); before = 0                            # (b) the thing at this place, followed by SAM 2 on its own: was it here long before or after the track was?
        for t in list(range(0, max(t0 - a.margin, 0), 3)) + list(range(t1 + a.margin, T, 3)):
            pm, share = place_on(Pw, t)
            if share < 0.6 or pm.sum() < 100:
                continue
            near = cv2.dilate(pm.astype(np.uint8), np.ones((21, 21), np.uint8)) > 0
            before += int((G[t] & near).sum() >= 0.5 * pm.sum() and (M[i, t] & near).sum() < 0.1 * pm.sum())
        print("track %d%s: rests untouched at a place on frames %d to %d (%d sightings), not where it was seeded; the thing there is at that place on %d sampled frames more than %d frames before or after%s" % (
            i, tag, t0, t1, len(s), before, a.margin, "  CUT OUT (already there)" if before >= 5 else ""))
        if before >= 5:
            cut.append(Pw)
    apply_cuts(i, cut)
    return cut


def apply_cuts(i, cut):
    for Pw in cut:
        for t in range(T):
            if M[i, t].any():
                pm, _ = place_on(Pw, t)
                if pm.any():
                    M[i, t] &= ~(cv2.dilate(pm.astype(np.uint8), np.ones((25, 25), np.uint8)) > 0)


def ordinary_frame(i):
    """The track's most ordinary clean frame: one blob, no hand on it, off the border, area near the median; nearest the seed."""
    ok = []
    for t in range(T):
        m = M[i, t]; ar = int(m.sum())
        if ar < 300 or m[:4].any() or m[-4:].any() or m[:, :4].any() or m[:, -4:].any() or (m & (cv2.dilate(HM[t].astype(np.uint8), k15) > 0)).any():
            continue
        bl = blobs(m, 1)
        if max(b.sum() for b in bl) >= 0.9 * ar:
            ok.append((t, ar))
    if len(ok) < 5:
        return None
    med = np.median([x[1] for x in ok]); ok = [x for x in ok if 0.8 * med <= x[1] <= 1.25 * med]
    return min(ok, key=lambda x: abs(x[0] - seed[i]))[0] if ok else None


chimeras()
from sam2.sam2_video_predictor import SAM2VideoPredictor  # noqa: E402
pred = SAM2VideoPredictor.from_pretrained(a.model)
with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
    st = pred.init_state(video_path=d + "/video/extracted_images", offload_video_to_cpu=True, offload_state_to_cpu=True)
    cuts = {i: already_there(i) for i in range(N) if not dropped[i]}
    if a.reseed:
        for i in range(N):
            f = None if dropped[i] else ordinary_frame(i)
            if f is None:
                print("track %d: %s" % (i, "dropped" if dropped[i] else "no clean frame to seed again from; kept as it was")); continue
            old = M[i].copy(); c0 = list(cuts[i]); M[i] = sam_track(f, M[i, f]); s0 = seed[i]; seed[i] = f; apply_cuts(i, cuts[i]); cuts[i] = cuts[i] + already_there(i, " (seeded again)")
            fr = [t for t in range(0, T, 5) if old[t].sum() >= 300]; iou = np.array([(old[t] & M[i, t]).sum() / max((old[t] | M[i, t]).sum(), 1) for t in fr])
            ao, an = old[:T].sum((1, 2)), M[i, :T].sum((1, 2))
            if len(iou) and np.median(iou) >= a.agree:
                print("track %d: seeded again from its own mask on frame %d (was the detector's mask on frame %d): overlap with the old track median %.2f; frames changed by more than half %d; area median %d -> %d, largest %d -> %d" % (
                    i, f, s0, np.median(iou), int((iou < 0.5).sum()) * 5, np.median(ao[ao > 0]), np.median(an[an > 0]) if (an > 0).any() else 0, ao.max(), an.max()))
            else:
                M[i] = old; seed[i] = s0; cuts[i] = c0; print("track %d: seeding again from frame %d disagreed with the old track (median overlap %.2f); kept as it was" % (i, f, np.median(iou) if len(iou) else 0))
    pred.reset_state(st)
for i in range(N):
    places_cut[i] = len(cuts.get(i, []))
n_shared = 0
for t in range(T):                                                   # repair 4: one pixel, one object
    live = [i for i in range(N) if M[i, t].any()]
    for x in range(len(live)):
        for y in range(x + 1, len(live)):
            i, j = live[x], live[y]; ov = M[i, t] & M[j, t]
            if ov.any():
                n_shared += 1; big = i if M[i, t].sum() >= M[j, t].sum() else j; M[big, t] &= ~ov
print("pixels claimed by two tracks on %d track-pair-frames; given to the smaller track" % n_shared)
np.savez_compressed(d + "/" + a.out, masks=M, dropped=dropped, why=why, seed_frame=seed, places_cut=places_cut, prompt_frame=z["prompt_frame"], support=z["support"],
                    producer=str(z["producer"]) + "; cleaned by clean_tracks.py")
print("wrote %s: %d tracks, %d dropped %s" % (a.out, N, dropped.sum(), [str(w) for w in why[dropped]]))
